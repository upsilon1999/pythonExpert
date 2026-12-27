"""SQLAlchemy 2.0 声明式 ORM 模型（Mapped + mapped_column）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """P2 项目所有 ORM 模型的统一元数据基类（供 Alembic autogenerate 扫描）。"""


class ShortLink(Base):
    __tablename__ = "short_links"
    __table_args__ = (
        CheckConstraint("click_count >= 0", name="ck_short_links_click_count_non_negative"),
        Index(
            "idx_short_links_active_url_hash",
            "url_hash",
            postgresql_where=text("is_active = true"),
        ),
        Index("idx_short_links_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    short_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    click_count: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
