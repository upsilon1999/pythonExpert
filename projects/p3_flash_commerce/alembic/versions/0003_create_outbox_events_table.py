"""create outbox_events table for P3 MS-3 transactional outbox

Revision ID: 0003_outbox_events
Revises: 0002_products_and_orders
Create Date: 2026-12-27 16:15:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_outbox_events"
down_revision: str | Sequence[str] | None = "0002_products_and_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True),
        sa.Column("aggregate_type", sa.String(length=40), nullable=False),
        sa.Column("aggregate_id", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'published', 'failed')",
            name="ck_outbox_events_valid_status",
        ),
        sa.CheckConstraint("retry_count >= 0", name="ck_outbox_events_non_negative_retry"),
    )
    op.create_index("ix_outbox_events_status_id", "outbox_events", ["status", "id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_outbox_events_status_id", table_name="outbox_events")
    op.drop_table("outbox_events")
