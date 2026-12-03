"""Builds the in-memory item index from the database and serves recommendations for one user."""

import threading
import time
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book, BookEmbedding, CatalogLike
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.recommender.algorithms import ItemIndex, UserProfile, Weights, recommend, score
from aurelia.shelf.models import DISLIKE_THRESHOLD, LIKE_THRESHOLD, ShelfItem


@dataclass
class Served:
    book_ids: list[int]
    scores: list[float]
    because: list[int | None]  # book id of the most similar liked book
    cold_start: bool


# Weights tuned on validation users in the offline study (reports/poetry-v3, Section 3.6 of the
# proposal). Validation switched the separate note term off (nu = 0); notes still enter through
# the content profile (eta).
TUNED_WEIGHTS = Weights(alpha=0.5, beta=1.0, gamma=0.2, delta=0.3, eta=0.25, nu=0.0, lam=0.6)


class RecommenderService:
    """Caches the item index; it is rebuilt after ``ttl_seconds`` (precompute, proposal R4)."""

    def __init__(self, ttl_seconds: float = 60.0, weights: Weights | None = None):
        self.ttl = ttl_seconds
        self.weights = weights or TUNED_WEIGHTS
        self._index: ItemIndex | None = None
        self._built_at = 0.0
        self._lock = threading.Lock()
        # Catalog likes are large and only change when a dataset is (re)loaded, so they are
        # kept in memory and re-read only when their count changes.
        self._catalog_likes: list[tuple[object, int]] = []
        self._catalog_count = -1
        self._rebuilding = False

    def invalidate(self) -> None:
        self._index = None

    def index(self, db: Session) -> ItemIndex:
        """The cached index. A stale one keeps serving while a fresh one is built in the
        background, so readers wait only for the very first build."""
        with self._lock:
            if self._index is None or self.ttl <= 0:  # ttl 0: always fresh (tests, dev)
                self._index = self._build(db)
                self._built_at = time.monotonic()
            elif time.monotonic() - self._built_at > self.ttl and not self._rebuilding:
                self._rebuilding = True
                bind = db.get_bind()
                threading.Thread(target=self._rebuild, args=(bind,), daemon=True).start()
            return self._index

    def _rebuild(self, bind) -> None:
        try:
            with Session(bind) as db:
                fresh = self._build(db)
            with self._lock:
                self._index, self._built_at = fresh, time.monotonic()
        finally:
            self._rebuilding = False

    def _load_catalog_likes(self, db: Session) -> list[tuple[object, int]]:
        count = db.scalar(select(func.count()).select_from(CatalogLike)) or 0
        if count != self._catalog_count:
            rows = db.execute(select(CatalogLike.source_user, CatalogLike.book_id)).all()
            # Prefix the pseudonyms so they can never collide with app user ids.
            self._catalog_likes = [(("c", u), b) for u, b in rows]
            self._catalog_count = count
        return self._catalog_likes

    def _build(self, db: Session) -> ItemIndex:
        rows = db.execute(
            select(Book.id, Book.genres, Book.popularity, BookEmbedding.embedding)
            .join(BookEmbedding, BookEmbedding.book_id == Book.id)
            .order_by(Book.id)
        ).all()
        likes = db.execute(
            select(ShelfItem.user_id, ShelfItem.book_id).where(ShelfItem.rating >= LIKE_THRESHOLD)
        ).all()
        if not rows:
            return ItemIndex([], np.zeros((0, 1), dtype=np.float32), [], np.zeros(0))
        return ItemIndex.build(
            item_ids=[r.id for r in rows],
            embeddings=np.stack([np.asarray(r.embedding, dtype=np.float32) for r in rows]),
            genres=[r.genres or [] for r in rows],
            likes=[(u, b) for u, b in likes] + self._load_catalog_likes(db),
            prior_popularity=[r.popularity or 0 for r in rows],
        )

    def profile(
        self, db: Session, user_id: int, index: ItemIndex, use_notes: bool
    ) -> tuple[UserProfile, set[int]]:
        shelf = db.execute(
            select(ShelfItem.book_id, ShelfItem.rating).where(ShelfItem.user_id == user_id)
        ).all()
        liked = [
            index.pos[b]
            for b, r in shelf
            if r is not None and r >= LIKE_THRESHOLD and b in index.pos
        ]
        disliked = [
            index.pos[b]
            for b, r in shelf
            if r is not None and r <= DISLIKE_THRESHOLD and b in index.pos
        ]
        on_shelf = {index.pos[b] for b, _ in shelf if b in index.pos}
        notes = None
        if use_notes:
            vecs = db.scalars(
                select(NoteEmbedding.embedding)
                .join(Note, Note.id == NoteEmbedding.note_id)
                .where(Note.user_id == user_id)
            ).all()
            if vecs:
                notes = np.stack([np.asarray(v, dtype=np.float32) for v in vecs])
        return UserProfile(liked=liked, disliked=disliked, note_embeddings=notes), on_shelf

    def recommend(self, db: Session, user_id: int, system: str, use_notes: bool, k: int) -> Served:
        index = self.index(db)
        if len(index) == 0:
            return Served([], [], [], True)
        profile, on_shelf = self.profile(db, user_id, index, use_notes)
        has_signal = bool(profile.liked) or profile.note_embeddings is not None
        # A brand-new reader has nothing to go on yet: fall back to popularity.
        effective = system if has_signal else "B0"
        positions = recommend(
            effective, index, profile, k, self.weights, use_notes, exclude=on_shelf
        )
        raw = score(effective, index, profile, self.weights, use_notes)
        because: list[int | None] = []
        for p in positions:
            if profile.liked:
                sims = index.embeddings[profile.liked] @ index.embeddings[p]
                because.append(index.item_ids[profile.liked[int(np.argmax(sims))]])
            else:
                because.append(None)
        return Served(
            book_ids=[index.item_ids[p] for p in positions],
            scores=[float(raw[p]) for p in positions],
            because=because,
            cold_start=not profile.liked,
        )
