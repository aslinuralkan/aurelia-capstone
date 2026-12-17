from sqlalchemy import JSON, ForeignKey, Integer, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aurelia.catalog.search import fold
from aurelia.config import get_settings
from aurelia.db import Base, EmbeddingType
from aurelia.reader.library import has_text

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
    # Folded copies for search (catalog/search.py), kept up to date by _set_search_keys below.
    title_key: Mapped[str] = mapped_column(Text, default="", server_default="")
    author_key: Mapped[str] = mapped_column(Text, default="", server_default="")

    embedding: Mapped["BookEmbedding | None"] = relationship(
        back_populates="book", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def readable(self) -> bool:
        """True when the full text is available in the app (public-domain books only)."""
        return has_text(self.external_id)


@event.listens_for(Book, "before_insert")
@event.listens_for(Book, "before_update")
def _set_search_keys(_mapper, _connection, book: Book) -> None:
    book.title_key = fold(book.title or "")
    book.author_key = fold(book.author or "")


class BookEmbedding(Base):
    __tablename__ = "book_embeddings"

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    model_name: Mapped[str] = mapped_column(String(255))
    embedding = mapped_column(EmbeddingType(EMBEDDING_DIM), nullable=False)

    book: Mapped[Book] = relationship(back_populates="embedding")


class CatalogLike(Base):
    """A like from the source dataset (e.g. Goodreads), used only for collaborative filtering.

    ``source_user`` is a small integer pseudonym assigned at load time; the dataset's own user
    ids are not stored. These rows are not app users and have no shelf, notes or account.
    """

    __tablename__ = "catalog_likes"

    source_user: Mapped[int] = mapped_column(Integer, primary_key=True)
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True, index=True
    )
