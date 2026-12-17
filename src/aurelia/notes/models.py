from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aurelia.catalog.models import EMBEDDING_DIM
from aurelia.db import Base, EmbeddingType
from aurelia.users.models import utcnow


class Note(Base):
    """A private note a reader writes next to a book.

    Privacy rules (proposal Sections 3.2 and 8):
    * notes are private by default and there are no sharing endpoints;
    * note text is never written to logs (see aurelia.logging_setup);
    * the embedding lives in a separate table and is deleted with the note, the book or the user.
    """

    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    # Set when the note was written inside the reader: the selected passage and its place.
    # Only ``text`` is embedded; the quote is the author's words, not the reader's.
    quote: Mapped[str | None] = mapped_column(Text)
    chapter: Mapped[int | None] = mapped_column(Integer)
    paragraph: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    embedding: Mapped["NoteEmbedding | None"] = relationship(
        back_populates="note", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:  # never leak the text through a repr in a traceback or log
        return f"Note(id={self.id}, user_id={self.user_id}, book_id={self.book_id})"


class NoteEmbedding(Base):
    """Embeddings can be inverted back to text (Morris et al., 2023), so this is personal data."""

    __tablename__ = "note_embeddings"

    note_id: Mapped[int] = mapped_column(
        ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True
    )
    model_name: Mapped[str] = mapped_column(String(255))
    embedding = mapped_column(EmbeddingType(EMBEDDING_DIM), nullable=False)

    note: Mapped[Note] = relationship(back_populates="embedding")

    def __repr__(self) -> str:
        return f"NoteEmbedding(note_id={self.note_id})"
