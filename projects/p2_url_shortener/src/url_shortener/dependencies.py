"""P2 v1.0.0 FastAPI 异步依赖注入装配中心（AsyncSession + Redis 生命周期管理）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from url_shortener.async_repo import (
    AsyncCacheProtocol,
    AsyncLinkRepositoryProtocol,
    AsyncRedisCache,
    SqlAlchemyShortLinkRepository,
)
from url_shortener.async_service import AsyncShortLinkService
from url_shortener.config import ShortenerSettings, get_settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """异步 yield 依赖：每个请求独占独立 AsyncSession，异常自动 rollback、结束必释放连接回池！"""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_link_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncLinkRepositoryProtocol:
    return SqlAlchemyShortLinkRepository(session)


async def get_cache(request: Request) -> AsyncCacheProtocol:
    return AsyncRedisCache(request.app.state.redis_client)


async def get_short_link_service(
    repo: Annotated[AsyncLinkRepositoryProtocol, Depends(get_link_repo)],
    cache: Annotated[AsyncCacheProtocol, Depends(get_cache)],
    settings: Annotated[ShortenerSettings, Depends(get_settings)],
) -> AsyncShortLinkService:
    return AsyncShortLinkService(
        repo=repo,
        cache=cache,
        base_ttl=settings.cache_base_ttl,
        jitter_sec=settings.cache_jitter_sec,
        null_ttl=settings.cache_null_ttl,
    )
