"""P3-flash-commerce MS-2 分布式令牌桶限流（HTTP 429 + Retry-After + RFC 7807）异步测试套件。"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from flash_commerce.api.dependencies import (
    get_flash_sale_store,
    get_idempotency_store,
    get_order_repo,
    get_product_cache,
    get_product_repo,
    get_rate_limiter,
    get_token_blacklist,
    get_user_repo,
)
from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.security import hash_password
from flash_commerce.main import create_app
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.idempotency_store import InMemoryIdempotencyStore
from flash_commerce.repositories.order_repo import InMemoryOrderRepository
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.repositories.product_repo import InMemoryProductRepository
from flash_commerce.repositories.rate_limiter import InMemoryTokenBucketLimiter
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


@pytest.fixture
async def rate_limit_env():
    app = create_app()
    user_repo = InMemoryUserRepository()
    product_repo = InMemoryProductRepository()
    order_repo = InMemoryOrderRepository(product_repo)
    product_cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    idem_store = InMemoryIdempotencyStore()
    limiter = InMemoryTokenBucketLimiter()
    blacklist = InMemoryTokenBlacklist()

    # 使用紧致限流参数（桶容 3、每秒补 5 个令牌）快速精准测试 429 触发与恢复！
    tight_settings = Settings(
        rate_limit_enabled=True,
        flash_sale_rate_capacity=3,
        flash_sale_rate_refill_per_sec=5.0,
    )

    app.dependency_overrides[get_settings] = lambda: tight_settings
    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_product_repo] = lambda: product_repo
    app.dependency_overrides[get_order_repo] = lambda: order_repo
    app.dependency_overrides[get_product_cache] = lambda: product_cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store
    app.dependency_overrides[get_idempotency_store] = lambda: idem_store
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist

    await user_repo.create_user(
        username="rl_ops",
        email="rl_ops@shop.com",
        password_hash=hash_password("Pass1234"),
        role=UserRole.OPERATOR.value,
    )
    await user_repo.create_user(
        username="rl_buyer",
        email="rl_buyer@shop.com",
        password_hash=hash_password("Pass1234"),
        role=UserRole.USER.value,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        ops_tok = (
            await client.post("/api/v1/auth/login", json={"username": "rl_ops", "password": "Pass1234"})
        ).json()["access_token"]
        buyer_tok = (
            await client.post("/api/v1/auth/login", json={"username": "rl_buyer", "password": "Pass1234"})
        ).json()["access_token"]
        yield client, {"Authorization": f"Bearer {ops_tok}"}, {"Authorization": f"Bearer {buyer_tok}"}

    app.dependency_overrides.clear()


async def test_flash_sale_token_bucket_returns_429_and_recovers(rate_limit_env) -> None:
    """单用户突发 5 次秒杀请求（桶容 3）：前 3 次放行、第 4~5 次优雅返回 429 + Retry-After，等待后自动恢复！"""
    client, ops_hdr, buyer_hdr = rate_limit_env

    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "RL-TEST-01", "name": "限流测试商品", "price": "99.00", "stock": 10},
        )
    ).json()
    pid = prod["id"]
    await client.post(f"/api/v1/products/{pid}/flash-sale/preload", headers=ops_hdr)

    # 连续发 5 次请求（桶容 3 -> 第 1 次 201 中签，第 2~3 次放行到业务报 409 限购，第 4~5 次被限流 429！）
    results = []
    for _ in range(5):
        results.append(
            await client.post(
                "/api/v1/orders/flash-sale",
                headers=buyer_hdr,
                json={"product_id": pid, "quantity": 1},
            )
        )

    assert results[0].status_code == 201
    assert results[0].headers["x-ratelimit-limit"] == "3"
    assert results[1].status_code == 409
    assert results[2].status_code == 409

    # 第 4~5 次触发令牌桶限流 -> RFC 7807 429 Too Many Requests + Retry-After 响应头！
    for blocked in results[3:]:
        assert blocked.status_code == 429
        assert blocked.headers["content-type"].startswith("application/problem+json")
        assert int(blocked.headers["retry-after"]) >= 1
        assert blocked.headers["x-ratelimit-remaining"] == "0"
        assert blocked.json()["code"] == "RATE_LIMIT_EXCEEDED"

    # 等待 0.25s（每秒补 5 个令牌 -> 补出 1 个新令牌）-> 恢复放行（不再报 429，而是进入业务返回 409）！
    await asyncio.sleep(0.25)
    recovered = await client.post(
        "/api/v1/orders/flash-sale",
        headers=buyer_hdr,
        json={"product_id": pid, "quantity": 1},
    )
    assert recovered.status_code == 409
    assert recovered.json()["code"] == "FLASH_SALE_DUPLICATE_PURCHASE"
