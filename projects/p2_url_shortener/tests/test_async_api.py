"""P2-mini-url-shortener v1.0.0 FastAPI 异步集成测试套件（httpx.AsyncClient + ASGITransport）。"""

from __future__ import annotations

import httpx
import pytest

from url_shortener.api import create_app
from url_shortener.async_repo import InMemoryAsyncCache, InMemoryAsyncLinkRepository
from url_shortener.dependencies import get_cache, get_link_repo


@pytest.fixture
def async_test_env():
    """通过 FastAPI dependency_overrides 注入纯内存异步存储与缓存，零依赖毫秒级验证全链路 HTTP 接口。"""
    app = create_app()
    repo = InMemoryAsyncLinkRepository()
    cache = InMemoryAsyncCache()
    app.dependency_overrides[get_link_repo] = lambda: repo
    app.dependency_overrides[get_cache] = lambda: cache
    yield app, repo, cache
    app.dependency_overrides.clear()


async def test_create_redirect_stats_and_disable_flow(async_test_env) -> None:
    app, repo, _cache = async_test_env
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. 创建短链（201 Created）
        r_create = await client.post(
            "/api/v1/links",
            json={
                "original_url": "https://docs.python.org/3.12/library/asyncio.html",
                "description": "Python 异步官方文档",
            },
        )
        assert r_create.status_code == 201
        created = r_create.json()
        code = created["short_code"]
        assert created["description"] == "Python 异步官方文档"
        assert created["short_url"].endswith(f"/{code}")

        # 2. 防重复生成：相同 URL 返回同一个短码
        r_dup = await client.post(
            "/api/v1/links",
            json={"original_url": "https://docs.python.org/3.12/library/asyncio.html"},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["short_code"] == code

        # 3. 高并发 302 跳转（关闭自动跟随重定向，直接断言 302 与 Location 头）
        repo.db_read_count = 0
        for _ in range(5):
            r_redir = await client.get(f"/{code}", follow_redirects=False)
            assert r_redir.status_code == 302
            assert r_redir.headers["location"] == "https://docs.python.org/3.12/library/asyncio.html"
        # 创建时已预热缓存，5 次 302 跳转全部命中缓存，0 次回源 DB！
        assert repo.db_read_count == 0

        # 4. 热门点击排行（Redis ZSet 统计准确为 5 次）
        r_top = await client.get("/api/v1/stats/top?top_n=5")
        assert r_top.status_code == 200
        assert r_top.json() == [{"short_code": code, "clicks": 5}]

        # 5. 软删除停用短链（204 No Content）并同步清缓存 -> 再跳转应返回 404
        r_del = await client.delete(f"/api/v1/links/{code}")
        assert r_del.status_code == 204
        r_after = await client.get(f"/{code}", follow_redirects=False)
        assert r_after.status_code == 404


async def test_validation_and_penetration_guard(async_test_env) -> None:
    app, repo, _cache = async_test_env
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 非法协议被 Pydantic v2 强校验直接拦在 422
        r_bad = await client.post("/api/v1/links", json={"original_url": "javascript:alert(1)"})
        assert r_bad.status_code == 422

        # 批量赋值攻击：夹带未声明字段被 extra="forbid" 拦在 422
        r_extra = await client.post(
            "/api/v1/links",
            json={"original_url": "https://example.com/ok", "is_active": False},
        )
        assert r_extra.status_code == 422

        # 非法格式短码：被格式守卫拦截，0 次打到 DB
        repo.db_read_count = 0
        for _ in range(10):
            r_invalid = await client.get("/bad$code", follow_redirects=False)
            assert r_invalid.status_code == 404
        assert repo.db_read_count == 0

        # 合法格式但不存在的短码：仅首次回源 DB，后续 9 次命中空值哨兵
        for _ in range(10):
            r_missing = await client.get("/zzzzzz", follow_redirects=False)
            assert r_missing.status_code == 404
        assert repo.db_read_count == 1
