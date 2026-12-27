"""SQLAlchemy 2.0 异步引擎工厂与会话构造器。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from url_shortener.config import ShortenerSettings


def create_async_db_engine(settings: ShortenerSettings) -> AsyncEngine:
    """创建带生产级连接池参数的 PostgreSQL AsyncEngine（底层驱动 asyncpg）。"""
    return create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=30,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """铁律：异步会话必须设置 expire_on_commit=False，防止 commit 后读字段炸 MissingGreenlet！"""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
