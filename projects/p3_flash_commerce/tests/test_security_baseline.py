"""P3-flash-commerce MS-4 v4.0.0 OWASP API Top 10 安全基线自动化验证套件。

覆盖项：
  1. API8 安全响应头（nosniff / DENY / Referrer-Policy / Permissions-Policy + 鉴权 no-store）
  2. API8 精确白名单 CORS（放行合法白名单 Origin，拒绝恶意第三方 Origin）
  3. API2 & API8 生产弱 JWT 密钥与危险 CORS '*' 启动熔断器
  4. API7 SSRF 外链网段防御校验器（拦截 127.0.0.1 / 169.254.169.254 / 10.0.0.1 / [::1] / file://）
  5. API9 生产环境支持一键关闭 OpenAPI /docs 暴露面
"""

from __future__ import annotations

import httpx
import pytest
from pydantic import ValidationError

from flash_commerce.api.dependencies import get_token_blacklist, get_user_repo
from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.security_utils import UnsafeOutboundUrlError, validate_safe_outbound_url
from flash_commerce.main import create_app
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


async def test_owasp_security_headers_and_auth_no_store() -> None:
    app = create_app()
    app.dependency_overrides[get_user_repo] = lambda: InMemoryUserRepository()
    app.dependency_overrides[get_token_blacklist] = lambda: InMemoryTokenBlacklist()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            r_health = await client.get("/healthz")
            assert r_health.status_code == 200
            assert r_health.headers["x-content-type-options"] == "nosniff"
            assert r_health.headers["x-frame-options"] == "DENY"
            assert r_health.headers["referrer-policy"] == "strict-origin-when-cross-origin"
            assert "geolocation=()" in r_health.headers["permissions-policy"]

            # 鉴权路径强制附带 Cache-Control: no-store 防止代理/浏览器缓存敏感 Token
            r_auth = await client.post("/api/v1/auth/login", json={})
            assert r_auth.status_code == 422
            assert r_auth.headers.get("cache-control") == "no-store"
    finally:
        app.dependency_overrides.clear()


async def test_cors_strict_allowlist_blocks_untrusted_origin() -> None:
    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. 白名单内的本地前端域名允许跨域
        r_ok = await client.get("/healthz", headers={"Origin": "http://localhost:3000"})
        assert r_ok.status_code == 200
        assert r_ok.headers.get("access-control-allow-origin") == "http://localhost:3000"

        # 2. 恶意第三方站点绝不回显 access-control-allow-origin！
        r_evil = await client.get("/healthz", headers={"Origin": "https://evil-phishing.example"})
        assert r_evil.status_code == 200
        assert "access-control-allow-origin" not in r_evil.headers


def test_production_startup_rejects_default_jwt_secret_and_wildcard_cors() -> None:
    # 1. 生产环境使用包含 dev-only / change-me 的默认密钥必须直接拒绝启动
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(
            app_env="production",
            jwt_secret_key="dev-only-change-me-in-prod-at-least-32-random-bytes-2026",
        )

    # 2. 生产环境禁止配置 CORS 通配符 '*'
    with pytest.raises(ValidationError, match="CORS_ALLOW_ORIGINS"):
        Settings(
            app_env="production",
            jwt_secret_key="prod-strong-random-key-9f8e7d6c5b4a32109876543210abcdef",
            cors_allow_origins=["*"],
        )

    # 3. 强随机密钥 + 精确白名单域名正常通过
    ok_settings = Settings(
        app_env="production",
        jwt_secret_key="prod-strong-random-key-9f8e7d6c5b4a32109876543210abcdef",
        cors_allow_origins=["https://shop.example.com"],
    )
    assert ok_settings.app_env == "production"


@pytest.mark.parametrize(
    "malicious_url",
    [
        "http://127.0.0.1:16393/",
        "http://localhost:5432/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.8:8000/metrics",
        "http://192.168.1.1/admin",
        "http://[::1]:8000/healthz",
        "file:///etc/passwd",
        "https://user:pass@cdn.example.com/a.png",
    ],
)
def test_ssrf_validator_blocks_internal_and_unsafe_urls(malicious_url: str) -> None:
    with pytest.raises(UnsafeOutboundUrlError):
        validate_safe_outbound_url(malicious_url)


def test_ssrf_validator_allows_public_https_url() -> None:
    url = "https://cdn.example.com/products/rtx5090.png"
    assert validate_safe_outbound_url(url) == url


async def test_docs_can_be_disabled_to_reduce_attack_surface(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCS_ENABLED", "false")
    get_settings.cache_clear()
    try:
        app = create_app()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            assert (await client.get("/docs")).status_code == 404
            assert (await client.get("/openapi.json")).status_code == 404
    finally:
        get_settings.cache_clear()
