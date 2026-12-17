"""Folded title and author, so search forgives case, accents and Turkish letters.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17
"""

import sqlalchemy as sa
from alembic import op

from aurelia.catalog.search import fold

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("title_key", "author_key"):
        op.add_column("books", sa.Column(name, sa.Text, nullable=False, server_default=""))
    books = sa.table(
        "books",
        sa.column("id", sa.Integer),
        sa.column("title", sa.String),
        sa.column("author", sa.String),
        sa.column("title_key", sa.Text),
        sa.column("author_key", sa.Text),
    )
    conn = op.get_bind()
    rows = [
        {"b_id": r.id, "t": fold(r.title), "a": fold(r.author)}
        for r in conn.execute(sa.select(books.c.id, books.c.title, books.c.author))
    ]
    if rows:
        stmt = (
            books.update()
            .where(books.c.id == sa.bindparam("b_id"))
            .values(title_key=sa.bindparam("t"), author_key=sa.bindparam("a"))
        )
        conn.execute(stmt, rows)


def downgrade() -> None:
    op.drop_column("books", "author_key")
    op.drop_column("books", "title_key")
