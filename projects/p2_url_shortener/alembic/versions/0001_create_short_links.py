"""create short_links table and partial hash index

Revision ID: 0001_create_short_links
Revises:
Create Date: 2026-12-27 10:55:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_create_short_links"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "short_links",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True),
        sa.Column("short_code", sa.String(length=16), nullable=False),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column("url_hash", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("click_count", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("click_count >= 0", name="ck_short_links_click_count_non_negative"),
        sa.UniqueConstraint("short_code", name="uq_short_links_short_code"),
    )
    # PostgreSQL 部分索引：仅索引活跃短链的 url_hash，极小体积实现 O(log N) 防重复生成！
    op.create_index(
        "idx_short_links_active_url_hash",
        "short_links",
        ["url_hash"],
        unique=False,
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("idx_short_links_active_url_hash", table_name="short_links")
    op.drop_table("short_links")
