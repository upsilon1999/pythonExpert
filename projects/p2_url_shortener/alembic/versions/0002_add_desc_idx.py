"""add optional description column and created_at index

Revision ID: 0002_add_desc_idx
Revises: 0001_create_short_links
Create Date: 2026-12-27 10:58:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_desc_idx"
down_revision: str | Sequence[str] | None = "0001_create_short_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "short_links",
        sa.Column("description", sa.String(length=200), nullable=True),
    )
    op.create_index(
        "idx_short_links_created_at",
        "short_links",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_short_links_created_at", table_name="short_links")
    op.drop_column("short_links", "description")
