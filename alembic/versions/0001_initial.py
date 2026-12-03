"""Initial schema: users, books, book embeddings, shelf, notes, note embeddings.

Revision ID: 0001
Revises:
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

from aurelia.config import get_settings

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DIM = get_settings().embedding_dim


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "books",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("external_id", sa.String(64)),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("author", sa.String(512), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("genres", sa.JSON, nullable=False),
        sa.Column("year", sa.Integer),
        sa.Column("popularity", sa.Integer, nullable=False),
    )
    op.create_index("ix_books_external_id", "books", ["external_id"], unique=True)
    op.create_index("ix_books_title", "books", ["title"])
    op.create_index("ix_books_language", "books", ["language"])

    op.create_table(
        "book_embeddings",
        sa.Column(
            "book_id", sa.Integer, sa.ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("model_name", sa.String(255), nullable=False),
        sa.Column("embedding", Vector(DIM), nullable=False),
    )
    # HNSW index for cosine search (proposal R4: keep p95 latency under 2 s).
    op.execute(
        "CREATE INDEX ix_book_embeddings_hnsw ON book_embeddings "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "shelf_items",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "book_id", sa.Integer, sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("rating", sa.Integer),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "book_id", name="uq_shelf_user_book"),
        sa.CheckConstraint("rating IS NULL OR (rating BETWEEN 1 AND 5)", name="ck_shelf_rating"),
    )
    op.create_index("ix_shelf_items_user_id", "shelf_items", ["user_id"])
    op.create_index("ix_shelf_items_book_id", "shelf_items", ["book_id"])

    op.create_table(
        "notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "book_id", sa.Integer, sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notes_user_id", "notes", ["user_id"])
    op.create_index("ix_notes_book_id", "notes", ["book_id"])

    op.create_table(
        "note_embeddings",
        sa.Column(
            "note_id", sa.Integer, sa.ForeignKey("notes.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("model_name", sa.String(255), nullable=False),
        sa.Column("embedding", Vector(DIM), nullable=False),
    )


def downgrade() -> None:
    for table in ("note_embeddings", "notes", "shelf_items", "book_embeddings", "books", "users"):
        op.drop_table(table)
