"""P3-flash-commerce MS-4 可观测性三大支柱专项测试（Prometheus 黄金信号 + 防高基数 + 慢链路守卫）。"""

from __future__ import annotations

import httpx
import pytest

from flash_commerce.api.dependencies import (
    get_flash_sale_store,
    get_product_cache,
    get_product_repo,
)
from flash_commerce.core.config import get_settings
from flash_commerce.main import create_app
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.repositories.product_repo import InMemoryProductRepository


async def test_metrics_exposes_golden_signals_with_low_cardinality_routes() -> None:
    app = create_app()
    repo = InMemoryProductRepository()
    cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    app.dependency_overrides[get_product_repo] = lambda: repo
    app.dependency_overrides[get_product_cache] = lambda: cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            assert (await client.get("/healthz")).status_code == 200
            # 故意用多个不同的动态 ID 访问商品详情，验证不会产生高基数路径标签
            assert (await client.get("/api/v1/products/9001")).status_code == 404
            assert (await client.get("/api/v1/products/9002")).status_code == 404

            metrics_resp = await client.get("/metrics")
            assert metrics_resp.status_code == 200
            text_body = metrics_resp.text
            assert "p3_http_requests_total" in text_body
            assert "p3_http_request_duration_seconds_bucket" in text_body
            assert "p3_http_requests_in_flight" in text_body
            # 防高基数核心断言：必须聚合为路由模板，绝不能出现真实 ID 9001 / 9002！
            assert 'route="/api/v1/products/{product_id}"' in text_body
            assert "/api/v1/products/9001" not in text_body
            assert "/api/v1/products/9002" not in text_body
    finally:
        app.dependency_overrides.clear()


async def test_slow_trace_demo_endpoint_guarded_by_default_and_toggleable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 清除外部终端可能残留的演练开关，确保单测隔离校验默认关闭基线
    monkeypatch.delenv("ENABLE_SLOW_TRACE_DEMO", raising=False)
    get_settings.cache_clear()
    app = create_app()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. 默认安全基线：未显式开启 ENABLE_SLOW_TRACE_DEMO 时必须返回 404
        r_disabled = await client.get("/api/v1/_debug/slow-trace?delay_ms=10")
        assert r_disabled.status_code == 404

        # 2. 显式开启排障演练开关后正常返回并可注入可控延迟
        monkeypatch.setenv("ENABLE_SLOW_TRACE_DEMO", "true")
        get_settings.cache_clear()
        r_enabled = await client.get("/api/v1/_debug/slow-trace?delay_ms=10")
        assert r_enabled.status_code == 200
        body = r_enabled.json()
        assert body["status"] == "ok"
        assert body["injected_delay_ms"] == 10
    get_settings.cache_clear()
