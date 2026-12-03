"""Likes from the source dataset, for collaborative filtering over a loaded catalog.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "catalog_likes",
        sa.Column("source_user", sa.Integer, primary_key=True),
        sa.Column(
            "book_id", sa.Integer, sa.ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
        ),
    )
    op.create_index("ix_catalog_likes_book_id", "catalog_likes", ["book_id"])


def downgrade() -> None:
    op.drop_index("ix_catalog_likes_book_id", table_name="catalog_likes")
    op.drop_table("catalog_likes")
