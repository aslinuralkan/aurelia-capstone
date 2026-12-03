from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from aurelia.catalog.models import Book
from aurelia.db import get_db
from aurelia.deps import current_user
from aurelia.schemas import ShelfItemOut, ShelfUpdate
from aurelia.shelf.models import ShelfItem
from aurelia.users.models import User

router = APIRouter(prefix="/shelf", tags=["shelf"])


@router.get("", response_model=list[ShelfItemOut])
def list_shelf(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(ShelfItem).where(ShelfItem.user_id == user.id).order_by(ShelfItem.added_at.desc())
    return db.scalars(stmt).all()


@router.put("/{book_id}", response_model=ShelfItemOut)
def put_on_shelf(
    book_id: int,
    body: ShelfUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if db.get(Book, book_id) is None:
        raise HTTPException(404, "book not found")
    item = db.scalar(
        select(ShelfItem).where(ShelfItem.user_id == user.id, ShelfItem.book_id == book_id)
    )
    if item is None:
        item = ShelfItem(user_id=user.id, book_id=book_id)
        db.add(item)
    item.status = body.status
    item.rating = body.rating
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_shelf(
    book_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    item = db.scalar(
        select(ShelfItem).where(ShelfItem.user_id == user.id, ShelfItem.book_id == book_id)
    )
    if item is None:
        raise HTTPException(404, "not on your shelf")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
