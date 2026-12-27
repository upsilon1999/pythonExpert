"""M05-L06 工业级核心夹具（conftest.py）：外层事务 + SQLAlchemy 2.0 Savepoint 自动回滚！

魔法原理（3 步零脏数据闭环）：
  1. 每个测试用例开始：借 1 条独立 PG 连接，开启最外层事务 `outer_tx = await conn.begin()`；
  2. 给 FastAPI 注入绑定在该连接上的 AsyncSession，并声明 `join_transaction_mode="create_savepoint"`：
     -> 业务代码每次调用 `await session.commit()`，只释放内层 SAVEPOINT，绝不真正提交外层事务！
     -> 业务代码调用 `await session.rollback()`，也只会回滚到最近的 SAVEPOINT，外层事务毫发无损！
  3. 每个测试用例结束：执行 `await outer_tx.rollback()`，毫秒级彻底抹除本用例一切写入，零脏数据！
"""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from app import TEST_DB_URL, Base, app, get_db_session  # noqa: E402


@pytest_asyncio.fixture(scope="session")
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """整个测试会话只初始化一次引擎与表结构，大幅提速！"""
    engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """每个测试用例独占一个外层事务 + Savepoint 会话，用例结束 100% 回滚零脏数据！"""
    async with db_engine.connect() as conn:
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
async def async_client(db_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """通过 dependency_overrides 把 Savepoint 会话注入 FastAPI 应用。"""

    async def _override_get_db_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_get_db_session
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
