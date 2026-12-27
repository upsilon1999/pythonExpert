"""P3-flash-commerce 全局 pytest 夹具：提供真实 PostgreSQL 16 外层事务 + Savepoint 自动回滚隔离！"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from flash_commerce.api.dependencies import (
    get_db_session,
    get_flash_sale_store,
    get_idempotency_store,
    get_product_cache,
    get_rate_limiter,
    get_token_blacklist,
)
from flash_commerce.core.config import get_settings
from flash_commerce.main import create_app
from flash_commerce.models import Base
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.idempotency_store import InMemoryIdempotencyStore
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.repositories.rate_limiter import InMemoryTokenBucketLimiter
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist


@pytest_asyncio.fixture(scope="session")
async def pg_engine() -> AsyncIterator[AsyncEngine]:
    """尝试连接 P3 PostgreSQL 16；若本地未启动容器则优雅跳过带 @pytest.mark.integration 的用例。"""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:
        await engine.dispose()
        pytest.skip(
            f"未检测到运行中的 P3 PostgreSQL 16 容器（{exc}），已跳过 PG 集成测试；"
            "启动容器后可全量执行：docker compose up -d --wait"
        )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def pg_session(pg_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """外层事务 + Savepoint 零脏数据隔离：业务代码照常 commit()，测试结束 100% 回滚！"""
    async with pg_engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(
            bind=conn,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()


@pytest_asyncio.fixture(scope="function")
async def pg_client(pg_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """将真实 PostgreSQL Savepoint 会话通过 dependency_overrides 注入 P3 FastAPI 应用。"""
    app = create_app()
    blacklist = InMemoryTokenBlacklist()
    product_cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    idem_store = InMemoryIdempotencyStore()
    rate_limiter = InMemoryTokenBucketLimiter()

    async def _override_db_session() -> AsyncIterator[AsyncSession]:
        yield pg_session

    app.dependency_overrides[get_db_session] = _override_db_session
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist
    app.dependency_overrides[get_product_cache] = lambda: product_cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store
    app.dependency_overrides[get_idempotency_store] = lambda: idem_store
    app.dependency_overrides[get_rate_limiter] = lambda: rate_limiter
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
