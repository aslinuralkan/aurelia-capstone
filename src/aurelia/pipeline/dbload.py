"""Load a prepared dataset into the app database, and keep stored embeddings on one model.

Used by ``aurelia load-goodreads`` and ``aurelia seed-db``.
"""

import numpy as np
import pandas as pd
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book, BookEmbedding, CatalogLike
from aurelia.embeddings import Embedder, book_text
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.shelf.models import LIKE_THRESHOLD

SOURCE_PREFIX = "gr:"


def load_catalog(
    session: Session,
    books: pd.DataFrame,
    embeddings: np.ndarray,
    model_name: str,
    interactions: pd.DataFrame | None = None,
    batch: int = 2000,
) -> tuple[int, int]:
    """Insert books (with their precomputed embeddings) and the dataset's likes.

    Idempotent: books whose external id is already present are skipped, and their likes are
    not loaded twice. Returns (books added, likes added).
    """
    if len(books) != len(embeddings):
        raise ValueError(f"{len(books)} books but {len(embeddings)} embeddings")
    books = books.reset_index(drop=True)
    ext = [f"{SOURCE_PREFIX}{b}" for b in books["book_id"]]
    existing = set(session.scalars(select(Book.external_id)).all())
    new_rows = [i for i, e in enumerate(ext) if e not in existing]

    added_ids: dict[str, int] = {}
    for start in range(0, len(new_rows), batch):
        chunk = new_rows[start : start + batch]
        objs = []
        for i in chunk:
            r = books.iloc[i]
            book = Book(
                external_id=ext[i],
                title=str(r["title"] or "")[:512] or "(untitled)",
                author=str(r.get("author") or "")[:512],
                description=str(r.get("description") or ""),
                language=str(r.get("language") or "")[:8],
                genres=[str(g) for g in (r.get("genres") if r.get("genres") is not None else [])],
                year=None,
                popularity=int(r.get("popularity") or 0),
            )
            book.embedding = BookEmbedding(
                model_name=model_name, embedding=np.asarray(embeddings[i], dtype=np.float32)
            )
            objs.append(book)
        session.add_all(objs)
        session.flush()
        added_ids.update({b.external_id: b.id for b in objs})
        session.commit()

    likes_added = 0
    if interactions is not None and added_ids:
        liked = interactions[interactions["rating"] >= LIKE_THRESHOLD]
        book_id = liked["book_id"].map(lambda b: added_ids.get(f"{SOURCE_PREFIX}{b}"))
        liked = liked.assign(db_book=book_id).dropna(subset=["db_book"])
        # Pseudonyms instead of the dataset's user ids: CF needs only "same reader".
        start_at = (
            session.scalar(
                select(CatalogLike.source_user).order_by(CatalogLike.source_user.desc()).limit(1)
            )
            or 0
        ) + 1
        codes, _ = pd.factorize(liked["user_id"])
        rows = pd.DataFrame(
            {"source_user": codes + start_at, "book_id": liked["db_book"].astype(int)}
        ).drop_duplicates()
        records = rows.to_dict("records")
        for start in range(0, len(records), 50_000):
            session.execute(insert(CatalogLike), records[start : start + 50_000])
        session.commit()
        likes_added = len(records)
    return len(added_ids), likes_added


def reembed_stale(session: Session, embedder: Embedder, batch: int = 256) -> tuple[int, int]:
    """Re-embed books and notes whose stored vector came from another model (or is missing).

    Vectors from different models live in different spaces, so mixing them would make the
    similarity scores meaningless. Returns (books re-embedded, notes re-embedded).
    """
    stale_books = session.scalars(
        select(Book)
        .outerjoin(BookEmbedding, BookEmbedding.book_id == Book.id)
        .where((BookEmbedding.book_id.is_(None)) | (BookEmbedding.model_name != embedder.name))
    ).all()
    for start in range(0, len(stale_books), batch):
        chunk = stale_books[start : start + batch]
        vecs = embedder.encode(
            [book_text(b.title, b.author, b.description, list(b.genres or [])) for b in chunk]
        )
        for b, v in zip(chunk, vecs, strict=True):
            if b.embedding is None:
                b.embedding = BookEmbedding(model_name=embedder.name, embedding=v)
            else:
                b.embedding.model_name = embedder.name
                b.embedding.embedding = v
        session.commit()

    stale_notes = session.scalars(
        select(Note)
        .outerjoin(NoteEmbedding, NoteEmbedding.note_id == Note.id)
        .where((NoteEmbedding.note_id.is_(None)) | (NoteEmbedding.model_name != embedder.name))
    ).all()
    for start in range(0, len(stale_notes), batch):
        chunk = stale_notes[start : start + batch]
        vecs = embedder.encode([n.text for n in chunk])
        for n, v in zip(chunk, vecs, strict=True):
            if n.embedding is None:
                n.embedding = NoteEmbedding(model_name=embedder.name, embedding=v)
            else:
                n.embedding.model_name = embedder.name
                n.embedding.embedding = v
        session.commit()
    return len(stale_books), len(stale_notes)
