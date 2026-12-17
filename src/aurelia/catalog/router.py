from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.catalog.search import matches, rank
from aurelia.db import get_db
from aurelia.reader.library import readable_ids
from aurelia.schemas import BookOut

router = APIRouter(prefix="/books", tags=["catalog"])


@router.get("", response_model=list[BookOut])
def search_books(
    q: str = Query(default="", max_length=200),
    language: str | None = Query(default=None, pattern="^(tr|en)$"),
    readable: bool = Query(default=False, description="only books with a full text in the app"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Book)
    order = [Book.popularity.desc(), Book.title]
    if q.strip():
        stmt = stmt.where(matches(Book.title_key, Book.author_key, q))
        order.insert(0, rank(Book.title_key, q))
    if language:
        stmt = stmt.where(Book.language == language)
    if readable:
        stmt = stmt.where(Book.external_id.in_(readable_ids()))
    return db.scalars(stmt.order_by(*order).limit(limit)).all()


@router.get("/{book_id}", response_model=BookOut)
def get_book(book_id: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(404, "book not found")
    return book
