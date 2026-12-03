from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aurelia.config import get_settings
from aurelia.db import Base, EmbeddingType

EMBEDDING_DIM = get_settings().embedding_dim


class Book(Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(512), index=True)
    author: Mapped[str] = mapped_column(String(512), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="en", index=True)
    genres: Mapped[list[str]] = mapped_column(JSON, default=list)
    year: Mapped[int | None] = mapped_column(Integer)
    # Prior popularity from the source catalog (e.g. ratings count). Shelf likes are added on top.
    popularity: Mapped[int] = mapped_column(Integer, default=0)

    embedding: Mapped["BookEmbedding | None"] = relationship(
        back_populates="book", cascade="all, delete-orphan", passive_deletes=True
    )


class BookEmbedding(Base):
    __tablename__ = "book_embeddings"

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    model_name: Mapped[str] = mapped_column(String(255))
    embedding = mapped_column(EmbeddingType(EMBEDDING_DIM), nullable=False)

    book: Mapped[Book] = relationship(back_populates="embedding")
