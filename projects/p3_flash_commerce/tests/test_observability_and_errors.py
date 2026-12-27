"""P3-flash-commerce MS-1 全局异常治理（RFC 7807）、Request-ID 追踪与 500 防泄密测试套件。"""

from __future__ import annotations

import httpx
import pytest

from flash_commerce.api.dependencies import get_token_blacklist, get_user_repo
from flash_commerce.main import create_app
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


@pytest.fixture
def obs_app():
    app = create_app()
    user_repo = InMemoryUserRepository()
    blacklist = InMemoryTokenBlacklist()
    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist

    @app.get("/api/v1/_test_crash")
    async def _trigger_unhandled_500() -> dict[str, str]:
        raise RuntimeError("secret_db_password=super_secret_do_not_leak")

    yield app
    app.dependency_overrides.clear()


async def test_request_id_generation_and_passthrough(obs_app) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=obs_app), base_url="http://testserver") as c:
        # 1. 不带 X-Request-ID 时自动生成 32 位 hex UUID
        r_auto = await c.get("/health")
        assert r_auto.status_code == 200
        assert len(r_auto.headers["x-request-id"]) == 32

        # 2. 携带上游网关传入的 X-Request-ID 时原样透传
        r_pass = await c.get("/health", headers={"X-Request-ID": "gw-trace-20261227"})
        assert r_pass.status_code == 200
        assert r_pass.headers["x-request-id"] == "gw-trace-20261227"


async def test_rfc7807_domain_and_validation_errors(obs_app) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=obs_app), base_url="http://testserver") as c:
        # 注册触发 422 校验统一格式
        r_422 = await c.post(
            "/api/v1/auth/register",
            headers={"X-Request-ID": "trace-422"},
            json={"username": "ab", "email": "not-an-email", "password": "weak"},
        )
        assert r_422.status_code == 422
        assert r_422.headers["content-type"].startswith("application/problem+json")
        body_422 = r_422.json()
        assert body_422["code"] == "VALIDATION_ERROR"
        assert body_422["request_id"] == "trace-422"
        assert len(body_422["errors"]) >= 2

        # 重复注册触发 DomainError -> 统一 409 RFC 7807
        payload = {"username": "dup_user", "email": "dup@example.com", "password": "FlashBuy2026"}
        assert (await c.post("/api/v1/auth/register", json=payload)).status_code == 201
        r_409 = await c.post("/api/v1/auth/register", headers={"X-Request-ID": "trace-409"}, json=payload)
        assert r_409.status_code == 409
        body_409 = r_409.json()
        assert body_409["code"] == "AUTH_DUPLICATE_USER"
        assert body_409["request_id"] == "trace-409"
        assert body_409["instance"] == "/api/v1/auth/register"


async def test_unhandled_500_hides_traceback_and_keeps_request_id(obs_app) -> None:
    transport = httpx.ASGITransport(app=obs_app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        r_500 = await c.get("/api/v1/_test_crash", headers={"X-Request-ID": "trace-crash-500"})
        assert r_500.status_code == 500
        assert r_500.headers["x-request-id"] == "trace-crash-500"
        body = r_500.json()
        assert body["code"] == "INTERNAL_SERVER_ERROR"
        assert body["request_id"] == "trace-crash-500"
        # 安全底线断言：绝不泄露原始异常内容、密钥或 Python 堆栈！
        assert "super_secret_do_not_leak" not in r_500.text
        assert "RuntimeError" not in r_500.text
        assert "Traceback" not in r_500.text
