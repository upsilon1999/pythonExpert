"""P3-flash-commerce MS-4 生产探针（/healthz 存活探针 & /readyz 就绪探针）单元测试。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from flash_commerce.main import create_app


class _FakeConn:
    def __init__(self, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    async def execute(self, _stmt: Any) -> int:
        if self._should_fail:
            raise ConnectionError("postgres unreachable")
        return 1


class _FakeEngine:
    def __init__(self, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[_FakeConn]:
        yield _FakeConn(should_fail=self._should_fail)


class _FakeRedis:
    def __init__(self, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    async def ping(self) -> bool:
        if self._should_fail:
            raise TimeoutError("redis timeout")
        return True


async def test_healthz_is_zero_io_liveness_probe() -> None:
    app = create_app()
    # 即使尚未连接任何数据库/Redis，/healthz 也必须秒级返回 200 alive
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "alive"
        assert body["service"] == "p3-flash-commerce"
        assert isinstance(body["pid"], int) and body["pid"] > 0
        assert isinstance(body["instance"], str) and len(body["instance"]) > 0


async def test_readyz_returns_200_when_dependencies_are_healthy() -> None:
    app = create_app()
    app.state.engine = _FakeEngine(should_fail=False)
    app.state.redis_client = _FakeRedis(should_fail=False)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp = await client.get("/readyz")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["checks"] == {"postgres": "ok", "redis": "ok"}


async def test_readyz_returns_503_when_postgres_or_redis_is_down() -> None:
    app = create_app()
    app.state.engine = _FakeEngine(should_fail=True)
    app.state.redis_client = _FakeRedis(should_fail=False)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp_pg = await client.get("/readyz")
        assert resp_pg.status_code == 503
        body_pg = resp_pg.json()
        assert body_pg["status"] == "not_ready"
        assert body_pg["checks"]["postgres"].startswith("error:")
        assert body_pg["checks"]["redis"] == "ok"

        app.state.engine = _FakeEngine(should_fail=False)
        app.state.redis_client = _FakeRedis(should_fail=True)
        resp_redis = await client.get("/readyz")
        assert resp_redis.status_code == 503
        body_redis = resp_redis.json()
        assert body_redis["status"] == "not_ready"
        assert body_redis["checks"]["postgres"] == "ok"
        assert body_redis["checks"]["redis"].startswith("error:")
