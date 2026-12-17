from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aurelia.catalog.models import Book
from aurelia.db import Base
from aurelia.users.models import utcnow

LIKE_THRESHOLD = 4  # a rating of 4 or more counts as liked (proposal Section 3.1)
DISLIKE_THRESHOLD = 2  # a rating of 2 or less feeds the negative term of the hybrid


class ShelfItem(Base):
    __tablename__ = "shelf_items"
    __table_args__ = (
        UniqueConstraint("user_id", "book_id", name="uq_shelf_user_book"),
        CheckConstraint("rating IS NULL OR (rating BETWEEN 1 AND 5)", name="ck_shelf_rating"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="want")  # want | reading | read
    rating: Mapped[int | None] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Where the reader left off in the in-app reader (NULL: never opened there).
    chapter: Mapped[int | None] = mapped_column(Integer)
    paragraph: Mapped[int | None] = mapped_column(Integer)
    progress: Mapped[float | None] = mapped_column(Float)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    book: Mapped[Book] = relationship()
