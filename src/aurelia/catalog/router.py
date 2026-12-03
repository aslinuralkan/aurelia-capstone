from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.db import get_db
from aurelia.schemas import BookOut

router = APIRouter(prefix="/books", tags=["catalog"])


@router.get("", response_model=list[BookOut])
def search_books(
    q: str = Query(default="", max_length=200),
    language: str | None = Query(default=None, pattern="^(tr|en)$"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Book)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(func.lower(Book.title).like(like), func.lower(Book.author).like(like))
        )
    if language:
        stmt = stmt.where(Book.language == language)
    return db.scalars(stmt.order_by(Book.popularity.desc(), Book.title).limit(limit)).all()


@router.get("/{book_id}", response_model=BookOut)
def get_book(book_id: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(404, "book not found")
    return book
