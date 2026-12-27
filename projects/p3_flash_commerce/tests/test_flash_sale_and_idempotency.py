"""P3-flash-commerce MS-2 秒杀原子预扣零超卖、一人一单防刷与 Idempotency-Key 幂等防重测试套件。"""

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
async def flash_env():
    app = create_app()
    user_repo = InMemoryUserRepository()
    product_repo = InMemoryProductRepository()
    order_repo = InMemoryOrderRepository(product_repo)
    product_cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    idem_store = InMemoryIdempotencyStore()
    rate_limiter = InMemoryTokenBucketLimiter()
    blacklist = InMemoryTokenBlacklist()

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_product_repo] = lambda: product_repo
    app.dependency_overrides[get_order_repo] = lambda: order_repo
    app.dependency_overrides[get_product_cache] = lambda: product_cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store
    app.dependency_overrides[get_idempotency_store] = lambda: idem_store
    app.dependency_overrides[get_rate_limiter] = lambda: rate_limiter
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist

    await user_repo.create_user(
        username="flash_ops",
        email="flash_ops@shop.com",
        password_hash=hash_password("Pass1234"),
        role=UserRole.OPERATOR.value,
    )
    # 创建 50 名秒杀买家
    pw_hash = hash_password("Pass1234")
    for idx in range(1, 51):
        await user_repo.create_user(
            username=f"buyer_{idx:02d}",
            email=f"b{idx:02d}@shop.com",
            password_hash=pw_hash,
            role=UserRole.USER.value,
        )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        ops_tok = (
            await client.post("/api/v1/auth/login", json={"username": "flash_ops", "password": "Pass1234"})
        ).json()["access_token"]
        buyer_hdrs = []
        for idx in range(1, 51):
            tok = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": f"buyer_{idx:02d}", "password": "Pass1234"},
                )
            ).json()["access_token"]
            buyer_hdrs.append({"Authorization": f"Bearer {tok}"})

        yield client, flash_store, {"Authorization": f"Bearer {ops_tok}"}, buyer_hdrs

    app.dependency_overrides.clear()


async def test_50_buyers_concurrent_flash_sale_for_10_items_zero_oversell(flash_env) -> None:
    """50 名并发买家疯抢 10 件限量显卡 -> 严格 10 人成功、40 人缺货、库存精准为 0、一人一单拦截！"""
    client, flash_store, ops_hdr, buyer_hdrs = flash_env

    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "FLASH-5090", "name": "秒杀显卡 10 台", "price": "9999.00", "stock": 10},
        )
    ).json()
    pid = prod["id"]

    # 未预热直接秒杀 -> 409 FLASH_SALE_NOT_ACTIVE
    r_not_ready = await client.post(
        "/api/v1/orders/flash-sale",
        headers=buyer_hdrs[0],
        json={"product_id": pid, "quantity": 1},
    )
    assert r_not_ready.status_code == 409
    assert r_not_ready.json()["code"] == "FLASH_SALE_NOT_ACTIVE"

    # 运营预热库存至秒杀池
    r_pre = await client.post(f"/api/v1/products/{pid}/flash-sale/preload", headers=ops_hdr)
    assert r_pre.status_code == 200
    assert r_pre.json()["preloaded_stock"] == 10

    # 50 名买家并发开抢
    responses = await asyncio.gather(
        *(
            client.post(
                "/api/v1/orders/flash-sale",
                headers=hdr,
                json={"product_id": pid, "quantity": 1},
            )
            for hdr in buyer_hdrs
        )
    )
    wins = [r for r in responses if r.status_code == 201]
    sold_out = [r for r in responses if r.status_code == 409 and r.json()["code"] == "STOCK_INSUFFICIENT"]

    assert len(wins) == 10
    assert len(sold_out) == 40
    assert await flash_store.get_remaining_stock(pid) == 0
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 0

    # 找出一名已中签买家，即使补货后再抢也会被“一人一单”拦截 409 FLASH_SALE_DUPLICATE_PURCHASE
    winner_idx = next(i for i, r in enumerate(responses) if r.status_code == 201)
    await flash_store.preload_stock(pid, stock=5)  # 模拟非重置买家场景：先验证同池未清空前拦截
    # 重新建一个 5 件商品专门验一人一单
    p2 = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "LIMIT-ONE", "name": "一人一单测试商品", "price": "99.00", "stock": 5},
        )
    ).json()
    await client.post(f"/api/v1/products/{p2['id']}/flash-sale/preload", headers=ops_hdr)
    r_first = await client.post(
        "/api/v1/orders/flash-sale",
        headers=buyer_hdrs[winner_idx],
        json={"product_id": p2["id"], "quantity": 1},
    )
    assert r_first.status_code == 201
    r_dup = await client.post(
        "/api/v1/orders/flash-sale",
        headers=buyer_hdrs[winner_idx],
        json={"product_id": p2["id"], "quantity": 1},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["code"] == "FLASH_SALE_DUPLICATE_PURCHASE"


async def test_idempotency_key_replay_and_fingerprint_conflict(flash_env) -> None:
    """验证 Idempotency-Key：同 Key 同参数重放原样返回同一订单，同 Key 篡改参数返回 409！"""
    client, _flash_store, ops_hdr, buyer_hdrs = flash_env
    buyer_hdr = buyer_hdrs[0]

    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "IDEM-ITEM", "name": "幂等测试商品", "price": "199.00", "stock": 20},
        )
    ).json()
    pid = prod["id"]

    idem_headers = {**buyer_hdr, "Idempotency-Key": "client-req-uuid-20261227"}

    # 第 1 次提交 -> 201 建单成功，库存 20 -> 18
    r1 = await client.post(
        "/api/v1/orders",
        headers=idem_headers,
        json={"items": [{"product_id": pid, "quantity": 2}]},
    )
    assert r1.status_code == 201
    order1 = r1.json()
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 18

    # 第 2 次重放（相同 Idempotency-Key + 相同参数）-> 原样返回同一 order_no，库存仍为 18（绝不重复扣！）
    r2 = await client.post(
        "/api/v1/orders",
        headers=idem_headers,
        json={"items": [{"product_id": pid, "quantity": 2}]},
    )
    assert r2.status_code == 201
    assert r2.json()["order_no"] == order1["order_no"]
    assert (await client.get(f"/api/v1/products/{pid}")).json()["stock"] == 18

    # 第 3 次拿同一个 Idempotency-Key 偷偷改数量为 5 -> 指纹不匹配直接 409 IDEMPOTENCY_CONFLICT！
    r3 = await client.post(
        "/api/v1/orders",
        headers=idem_headers,
        json={"items": [{"product_id": pid, "quantity": 5}]},
    )
    assert r3.status_code == 409
    assert r3.json()["code"] == "IDEMPOTENCY_CONFLICT"
