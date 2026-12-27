"""P3-flash-commerce MS-2 高并发商品详情缓存测试（200并发防击穿 / 防穿透 / 双写失效一致性）。"""

from __future__ import annotations

import asyncio
from decimal import Decimal

import httpx
import pytest

from flash_commerce.api.dependencies import (
    get_flash_sale_store,
    get_idempotency_store,
    get_order_repo,
    get_product_cache,
    get_product_repo,
    get_token_blacklist,
    get_user_repo,
)
from flash_commerce.core.security import hash_password
from flash_commerce.main import create_app
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import ProductDTO
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.idempotency_store import InMemoryIdempotencyStore
from flash_commerce.repositories.order_repo import InMemoryOrderRepository
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.repositories.product_repo import InMemoryProductRepository
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


class InstrumentedSlowProductRepo(InMemoryProductRepository):
    """可观测慢查商品仓储：统计 get_by_id 真实回源次数并模拟 40ms 数据库查询耗时。"""

    def __init__(self, latency_s: float = 0.04) -> None:
        super().__init__()
        self.latency_s = latency_s
        self.get_by_id_calls = 0

    async def get_by_id(self, product_id: int) -> ProductDTO | None:
        self.get_by_id_calls += 1
        if self.latency_s > 0:
            await asyncio.sleep(self.latency_s)
        return await super().get_by_id(product_id)


@pytest.fixture
async def cache_test_env():
    app = create_app()
    user_repo = InMemoryUserRepository()
    product_repo = InstrumentedSlowProductRepo(latency_s=0.04)
    order_repo = InMemoryOrderRepository(product_repo)
    product_cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    idem_store = InMemoryIdempotencyStore()
    blacklist = InMemoryTokenBlacklist()

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_product_repo] = lambda: product_repo
    app.dependency_overrides[get_order_repo] = lambda: order_repo
    app.dependency_overrides[get_product_cache] = lambda: product_cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store
    app.dependency_overrides[get_idempotency_store] = lambda: idem_store
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist

    await user_repo.create_user(
        username="ops_cache",
        email="ops_c@shop.com",
        password_hash=hash_password("Pass1234"),
        role=UserRole.OPERATOR.value,
    )
    await user_repo.create_user(
        username="buyer_cache",
        email="buyer_c@shop.com",
        password_hash=hash_password("Pass1234"),
        role=UserRole.USER.value,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        ops_tok = (
            await client.post("/api/v1/auth/login", json={"username": "ops_cache", "password": "Pass1234"})
        ).json()["access_token"]
        buyer_tok = (
            await client.post("/api/v1/auth/login", json={"username": "buyer_cache", "password": "Pass1234"})
        ).json()["access_token"]
        yield (
            client,
            product_repo,
            product_cache,
            {"Authorization": f"Bearer {ops_tok}"},
            {"Authorization": f"Bearer {buyer_tok}"},
        )

    app.dependency_overrides.clear()


async def test_200_concurrent_requests_single_db_fallback_anti_stampede(cache_test_env) -> None:
    """核心 L3 防缓存击穿验证：200 并发请求同一热点商品，底层 DB 仅回源 1 次！"""
    client, product_repo, product_cache, ops_hdr, _buyer_hdr = cache_test_env

    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "HOT-5090", "name": "秒杀旗舰显卡", "price": "15999.00", "stock": 50},
        )
    ).json()
    product_repo.get_by_id_calls = 0

    # 200 并发同时涌向空缓存的热点商品详情接口
    responses = await asyncio.gather(
        *(client.get(f"/api/v1/products/{prod['id']}") for _ in range(200))
    )
    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["sku"] == "HOT-5090" for r in responses)
    assert product_repo.get_by_id_calls == 1
    assert product_cache.hits >= 199


async def test_penetration_protection_negative_id_and_null_sentinel(cache_test_env) -> None:
    """防缓存穿透验证：非法负数 ID 连缓存/DB 都不碰；不存在正整数 ID 50 并发仅查 DB 1 次！"""
    client, product_repo, product_cache, _ops_hdr, _buyer_hdr = cache_test_env

    # 1. 非法负数 ID 直接 404，0 次查 DB，0 次查缓存
    r_neg = await client.get("/api/v1/products/-999")
    assert r_neg.status_code == 404
    assert product_repo.get_by_id_calls == 0
    assert product_cache.misses == 0

    # 2. 不存在的正整数 ID 999999，50 并发仅回源 DB 1 次，其余 49 次命中 __NULL__ 占位拦截
    responses = await asyncio.gather(
        *(client.get("/api/v1/products/999999") for _ in range(50))
    )
    assert all(r.status_code == 404 for r in responses)
    assert product_repo.get_by_id_calls == 1
    assert product_cache.null_hits >= 49


async def test_dual_write_invalidation_on_stock_adjust_and_order_lifecycle(cache_test_env) -> None:
    """双写一致性验证：补货、下单扣库存、取消回补库存均严格先改 DB 再删缓存，读即最新！"""
    client, product_repo, product_cache, ops_hdr, buyer_hdr = cache_test_env
    product_repo.latency_s = 0.0

    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "CONSIST-001", "name": "一致性验证商品", "price": "100.00", "stock": 10},
        )
    ).json()
    pid = prod["id"]

    # 第 1 次查 -> 回源并写入缓存（stock=10）；第 2 次查 -> 命中缓存不查 DB
    product_repo.get_by_id_calls = 0
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 10
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 10
    assert product_repo.get_by_id_calls == 1

    # 运营补货 +5 -> 主动删缓存 -> 下次查询立即可见 stock=15
    assert (
        await client.patch(f"/api/v1/products/{pid}/stock", headers=ops_hdr, json={"delta": 5})
    ).status_code == 200
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 15

    # 买家下单扣 3 件 -> 订单服务联动删缓存 -> 详情页立即可见 stock=12
    order = (
        await client.post(
            "/api/v1/orders",
            headers=buyer_hdr,
            json={"items": [{"product_id": pid, "quantity": 3}]},
        )
    ).json()
    assert Decimal(order["total_amount"]) == Decimal("300.00")
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 12

    # 买家取消订单回补 3 件 -> 订单服务联动删缓存 -> 详情页立即可见 stock=15
    assert (
        await client.post(f"/api/v1/orders/{order['id']}/cancel", headers=buyer_hdr)
    ).status_code == 200
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 15
    assert product_cache.invalidations >= 4
