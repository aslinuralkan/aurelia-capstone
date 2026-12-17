"""Private notes. There are deliberately no sharing or public endpoints.

Every query filters on the signed-in user, and a note owned by someone else answers 404 (not
403) so its existence is not revealed. Note text is never logged.
"""

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.db import get_db
from aurelia.deps import current_user, get_embedder_dep
from aurelia.embeddings import Embedder
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.schemas import NoteCreate, NoteHit, NoteIn, NoteOut, NoteSearch
from aurelia.users.models import User

router = APIRouter(tags=["notes"])


def _own_note(db: Session, user: User, note_id: int) -> Note:
    note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user.id))
    if note is None:
        raise HTTPException(404, "note not found")
    return note


def _embed(note: Note, embedder: Embedder) -> None:
    vec = embedder.encode([note.text])[0]
    if note.embedding is None:
        note.embedding = NoteEmbedding(model_name=embedder.name, embedding=vec)
    else:
        note.embedding.model_name = embedder.name
        note.embedding.embedding = vec


@router.get("/books/{book_id}/notes", response_model=list[NoteOut])
def list_notes_for_book(
    book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    stmt = (
        select(Note)
        .where(Note.user_id == user.id, Note.book_id == book_id)
        .order_by(Note.created_at.desc())
    )
    return db.scalars(stmt).all()


@router.post("/books/{book_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def create_note(
    book_id: int,
    body: NoteCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder_dep),
):
    if db.get(Book, book_id) is None:
        raise HTTPException(404, "book not found")
    note = Note(
        user_id=user.id,
        book_id=book_id,
        text=body.text,
        quote=body.quote,
        chapter=body.chapter,
        paragraph=body.paragraph,
    )
    _embed(note, embedder)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@router.get("/notes", response_model=list[NoteOut])
def list_my_notes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Note).where(Note.user_id == user.id).order_by(Note.created_at.desc())
    ).all()


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(
    note_id: int,
    body: NoteIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder_dep),
):
    note = _own_note(db, user, note_id)
    note.text = body.text
    _embed(note, embedder)
    db.commit()
    db.refresh(note)
    return note


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own_note(db, user, note_id))  # the embedding row goes with it (cascade)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/notes", status_code=status.HTTP_204_NO_CONTENT)
def delete_all_my_notes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(Note).where(Note.user_id == user.id))  # DB-level ON DELETE CASCADE
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/notes/search", response_model=list[NoteHit])
def search_my_notes(
    body: NoteSearch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    embedder: Embedder = Depends(get_embedder_dep),
):
    """Semantic search over the user's own notes only."""
    notes = db.scalars(select(Note).where(Note.user_id == user.id)).all()
    notes = [n for n in notes if n.embedding is not None]
    if not notes:
        return []
    q = embedder.encode([body.query])[0]
    sims = np.stack([n.embedding.embedding for n in notes]) @ q
    order = np.argsort(-sims)[: body.limit]
    return [
        NoteHit(**NoteOut.model_validate(notes[i]).model_dump(), score=float(sims[i]))
        for i in order
    ]
