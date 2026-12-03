"""Imports every ORM model so that ``Base.metadata`` is complete (used by Alembic and tests)."""

from aurelia.catalog.models import Book, BookEmbedding, CatalogLike
from aurelia.db import Base
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.shelf.models import ShelfItem
from aurelia.users.models import User

__all__ = [
    "Base",
    "Book",
    "BookEmbedding",
    "CatalogLike",
    "Note",
    "NoteEmbedding",
    "ShelfItem",
    "User",
]
