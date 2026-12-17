"""Reading public-domain books in the app, and where the reader left off."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.db import get_db
from aurelia.deps import current_user
from aurelia.reader.library import load_text, progress_at
from aurelia.schemas import BookContents, ChapterInfo, ChapterText, ReadingPosition, ShelfItemOut
from aurelia.shelf.models import ShelfItem
from aurelia.users.models import User, utcnow

router = APIRouter(prefix="/books/{book_id}", tags=["reader"])


def _text(db: Session, book_id: int) -> dict:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(404, "book not found")
    text = load_text(book.external_id) if book.external_id else None
    if text is None:
        raise HTTPException(404, "no text for this book")
    return text


@router.get("/contents", response_model=BookContents)
def get_contents(book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    text = _text(db, book_id)
    return BookContents(
        source=text["source"],
        source_url=text["source_url"],
        chapters=[
            ChapterInfo(title=c["title"], chars=sum(map(len, c["paragraphs"])))
            for c in text["chapters"]
        ],
    )


@router.get("/chapters/{chapter}", response_model=ChapterText)
def get_chapter(
    book_id: int, chapter: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    chapters = _text(db, book_id)["chapters"]
    if not 0 <= chapter < len(chapters):
        raise HTTPException(404, "chapter not found")
    return ChapterText(**chapters[chapter])


@router.put("/position", response_model=ShelfItemOut)
def save_position(
    book_id: int,
    body: ReadingPosition,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Remember where the reader is. Opening a book puts it on the shelf as "reading"."""
    text = _text(db, book_id)
    if body.chapter >= len(text["chapters"]):
        raise HTTPException(422, "chapter out of range")
    item = db.scalar(
        select(ShelfItem).where(ShelfItem.user_id == user.id, ShelfItem.book_id == book_id)
    )
    if item is None:
        item = ShelfItem(user_id=user.id, book_id=book_id, status="reading")
        db.add(item)
    elif item.status == "want":
        item.status = "reading"
    item.chapter = body.chapter
    item.paragraph = body.paragraph
    item.progress = 1.0 if body.finished else progress_at(text, body.chapter, body.paragraph)
    item.last_read_at = utcnow()
    db.commit()
    db.refresh(item)
    return item
