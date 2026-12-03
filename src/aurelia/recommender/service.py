"""Builds the in-memory item index from the database and serves recommendations for one user."""

import threading
import time
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book, BookEmbedding
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.recommender.algorithms import ItemIndex, UserProfile, Weights, recommend, score
from aurelia.shelf.models import DISLIKE_THRESHOLD, LIKE_THRESHOLD, ShelfItem


@dataclass
class Served:
    book_ids: list[int]
    scores: list[float]
    because: list[int | None]  # book id of the most similar liked book
    cold_start: bool


class RecommenderService:
    """Caches the item index; it is rebuilt after ``ttl_seconds`` (precompute, proposal R4)."""

    def __init__(self, ttl_seconds: float = 60.0, weights: Weights | None = None):
        self.ttl = ttl_seconds
        self.weights = weights or Weights()
        self._index: ItemIndex | None = None
        self._built_at = 0.0
        self._lock = threading.Lock()

    def invalidate(self) -> None:
        self._index = None

    def index(self, db: Session) -> ItemIndex:
        with self._lock:
            if self._index is None or time.monotonic() - self._built_at > self.ttl:
                self._index = self._build(db)
                self._built_at = time.monotonic()
            return self._index

    @staticmethod
    def _build(db: Session) -> ItemIndex:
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
            likes=[(u, b) for u, b in likes],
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
