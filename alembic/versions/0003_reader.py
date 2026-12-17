"""Reading position on the shelf, and the quoted passage a note belongs to.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("shelf_items", sa.Column("chapter", sa.Integer))
    op.add_column("shelf_items", sa.Column("paragraph", sa.Integer))
    op.add_column("shelf_items", sa.Column("progress", sa.Float))
    op.add_column("shelf_items", sa.Column("last_read_at", sa.DateTime(timezone=True)))
    op.add_column("notes", sa.Column("quote", sa.Text))
    op.add_column("notes", sa.Column("chapter", sa.Integer))
    op.add_column("notes", sa.Column("paragraph", sa.Integer))


def downgrade() -> None:
    for column in ("paragraph", "chapter", "quote"):
        op.drop_column("notes", column)
    for column in ("last_read_at", "progress", "paragraph", "chapter"):
        op.drop_column("shelf_items", column)
