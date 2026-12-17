from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.config import Settings
from aurelia.db import get_db
from aurelia.deps import current_user, get_settings_dep
from aurelia.notes.models import Note
from aurelia.schemas import Credentials, Token, UserOut
from aurelia.security import create_token, hash_password, verify_password
from aurelia.shelf.models import ShelfItem
from aurelia.users.models import User

router = APIRouter(tags=["account"])


@router.post("/auth/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(
    body: Credentials, db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep)
):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(status.HTTP_409_CONFLICT, "username taken")
    user = User(username=body.username, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return Token(
        access_token=create_token(user.id, settings.secret_key, settings.token_ttl_seconds)
    )


@router.post("/auth/login", response_model=Token)
def login(
    body: Credentials, db: Session = Depends(get_db), settings: Settings = Depends(get_settings_dep)
):
    user = db.scalar(select(User).where(User.username == body.username))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
    return Token(
        access_token=create_token(user.id, settings.secret_key, settings.token_ttl_seconds)
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.get("/me/export")
def export_my_data(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """KVKK art. 11 / GDPR art. 15 and 20: a copy of everything we store about the user.

    Embeddings are derived from the note text and are listed by note id; they are deleted with
    the note.
    """
    shelf = db.scalars(select(ShelfItem).where(ShelfItem.user_id == user.id)).all()
    notes = db.scalars(select(Note).where(Note.user_id == user.id)).all()
    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "user": {
            "id": user.id,
            "username": user.username,
            "created_at": user.created_at.isoformat(),
        },
        "shelf": [
            {
                "book_id": s.book_id,
                "title": s.book.title,
                "status": s.status,
                "rating": s.rating,
                "added_at": s.added_at.isoformat(),
                "reading_progress": s.progress,
                "last_read_at": s.last_read_at.isoformat() if s.last_read_at else None,
            }
            for s in shelf
        ],
        "notes": [
            {
                "id": n.id,
                "book_id": n.book_id,
                "text": n.text,
                "quote": n.quote,
                "chapter": n.chapter,
                "created_at": n.created_at.isoformat(),
                "updated_at": n.updated_at.isoformat(),
                "has_embedding": n.embedding is not None,
            }
            for n in notes
        ],
    }


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Right to erasure: shelf, notes and note embeddings go with the user (ON DELETE CASCADE)."""
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
