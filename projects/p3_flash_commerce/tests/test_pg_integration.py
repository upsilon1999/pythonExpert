"""P3-flash-commerce 真实 PostgreSQL 16 异步集成测试（外层事务 + Savepoint 自动回滚零脏数据）。"""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest
import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from flash_commerce.api.dependencies import (
    get_db_session,
    get_flash_sale_store,
    get_idempotency_store,
    get_product_cache,
    get_rate_limiter,
    get_token_blacklist,
)
from flash_commerce.core.config import get_settings
from flash_commerce.core.security import hash_password
from flash_commerce.main import create_app
from flash_commerce.models import Order, Product, User, UserRole
from flash_commerce.repositories.flash_sale_store import RedisFlashSaleStore
from flash_commerce.repositories.idempotency_store import RedisIdempotencyStore
from flash_commerce.repositories.product_cache import NULL_SENTINEL, RedisProductCache
from flash_commerce.repositories.rate_limiter import RedisTokenBucketLimiter
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist

pytestmark = pytest.mark.integration


async def test_pg_register_duplicate_and_rollback(pg_client: httpx.AsyncClient) -> None:
    payload = {"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"}
    r1 = await pg_client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == 201
    assert r1.json()["username"] == "pg_alice"

    # 同用例内重复注册 -> 命中真实 PG 查重，返回 RFC 7807 409
    r2 = await pg_client.post("/api/v1/auth/register", json=payload)
    assert r2.status_code == 409
    assert r2.json()["code"] == "AUTH_DUPLICATE_USER"


async def test_pg_repeat_same_username_zero_dirty_data(pg_client: httpx.AsyncClient) -> None:
    """再次注册完全相同的 pg_alice 与 pg_alice@example.com：全绿证明上个用例已彻底回滚！"""
    payload = {"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"}
    resp = await pg_client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201


async def test_pg_full_auth_and_refresh_lifecycle(pg_client: httpx.AsyncClient) -> None:
    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"},
    )
    assert reg.status_code == 201

    login = await pg_client.post(
        "/api/v1/auth/login",
        json={"username": "pg_alice", "password": "FlashBuy2026"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = await pg_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "pg_alice@example.com"

    ref = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    # 旧 Refresh Token 重放被拦截 401
    replay = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401


async def test_pg_ms1_end_to_end_products_orders_and_cancel_restore(
    pg_client: httpx.AsyncClient,
    pg_session: AsyncSession,
) -> None:
    """真实 PostgreSQL 16 全链路验证：运营建商品 -> 游标分页 -> 买家下单扣库存 -> 取消回补 -> 0 脏数据！"""
    # 在同一 Savepoint 会话内预置运营账号（测试结束随外层事务一起自动回滚）
    ops_user = User(
        username="pg_ops",
        email="pg_ops@shop.com",
        password_hash=hash_password("FlashOps2026"),
        role=UserRole.OPERATOR.value,
        is_active=True,
    )
    pg_session.add(ops_user)
    await pg_session.commit()

    # 注册普通买家并分别登录
    assert (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"username": "pg_buyer", "email": "pg_buyer@shop.com", "password": "FlashBuy2026"},
        )
    ).status_code == 201

    ops_hdr = {
        "Authorization": f"Bearer {(await pg_client.post('/api/v1/auth/login', json={'username': 'pg_ops', 'password': 'FlashOps2026'})).json()['access_token']}"
    }
    buyer_hdr = {
        "Authorization": f"Bearer {(await pg_client.post('/api/v1/auth/login', json={'username': 'pg_buyer', 'password': 'FlashBuy2026'})).json()['access_token']}"
    }

    # 运营创建 2 件商品
    p1 = (
        await pg_client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "PG-ITEM-001", "name": "真库秒杀耳机", "price": "399.00", "stock": 6},
        )
    ).json()
    p2 = (
        await pg_client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "PG-ITEM-002", "name": "真库充电头", "price": "99.50", "stock": 4},
        )
    ).json()

    # 真实 PG 游标分页（limit=1 连续两页）
    page1 = (await pg_client.get("/api/v1/products", params={"limit": 1})).json()
    assert len(page1["items"]) == 1 and page1["has_more"] is True
    page2 = (
        await pg_client.get("/api/v1/products", params={"limit": 1, "cursor": page1["next_cursor"]})
    ).json()
    assert len(page2["items"]) == 1
    assert page1["items"][0]["id"] > page2["items"][0]["id"]

    # 买家真实事务下单（同时买 2 件 p1 + 1 件 p2）
    order_resp = await pg_client.post(
        "/api/v1/orders",
        headers=buyer_hdr,
        json={"items": [{"product_id": p1["id"], "quantity": 2}, {"product_id": p2["id"], "quantity": 1}]},
    )
    assert order_resp.status_code == 201
    order = order_resp.json()
    assert Decimal(order["total_amount"]) == Decimal("897.50")

    # 校验真实 PG 库存已扣减（p1: 6->4, p2: 4->3）
    assert (await pg_client.get(f"/api/v1/products/{p1['id']}")).json()["stock"] == 4
    assert (await pg_client.get(f"/api/v1/products/{p2['id']}")).json()["stock"] == 3

    # 查询“我的订单”游标列表（验证 selectinload 零 N+1 与零 MissingGreenlet）
    my_orders = (await pg_client.get("/api/v1/orders", headers=buyer_hdr)).json()
    assert len(my_orders["items"]) == 1
    assert len(my_orders["items"][0]["items"]) == 2

    # 取消订单 -> 真实 PG 同事务回补库存（p1: 4->6, p2: 3->4）
    cancel_resp = await pg_client.post(f"/api/v1/orders/{order['id']}/cancel", headers=buyer_hdr)
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"
    assert (await pg_client.get(f"/api/v1/products/{p1['id']}")).json()["stock"] == 6
    assert (await pg_client.get(f"/api/v1/products/{p2['id']}")).json()["stock"] == 4

    # 运营调整库存（真实 PG 行锁 UPDATE + updated_at 不触发 MissingGreenlet）
    patch_resp = await pg_client.patch(
        f"/api/v1/products/{p1['id']}/stock",
        headers=ops_hdr,
        json={"delta": 4},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["stock"] == 10

    # 已取消订单再次尝试支付 -> 状态机在真实 PG 下铁拳拦截 409！
    revive_resp = await pg_client.post(f"/api/v1/orders/{order['id']}/pay", headers=buyer_hdr)
    assert revive_resp.status_code == 409
    assert revive_resp.json()["code"] == "ORDER_INVALID_STATE_TRANSITION"


async def test_pg_and_real_redis7_product_cache_invalidation(
    pg_session: AsyncSession,
) -> None:
    """真实 PG 16 + 真实 Redis 7 联调：验证 JSON 缓存写入、随机 TTL 范围、空值占位与补货失效！"""
    settings = get_settings()
    rds = aioredis.from_url(settings.redis_url, decode_responses=True, socket_timeout=2.0)
    try:
        await rds.ping()
    except Exception as exc:
        await rds.aclose()
        pytest.skip(f"未检测到运行中的 P3 Redis 7 容器（{exc}），已跳过真 Redis 联调测试")

    app = create_app()

    async def _override_db() -> AsyncSession:  # type: ignore[misc]
        yield pg_session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_token_blacklist] = lambda: InMemoryTokenBlacklist()
    app.dependency_overrides[get_product_cache] = lambda: RedisProductCache(rds)
    app.dependency_overrides[get_flash_sale_store] = lambda: RedisFlashSaleStore(rds)
    app.dependency_overrides[get_idempotency_store] = lambda: RedisIdempotencyStore(rds)
    app.dependency_overrides[get_rate_limiter] = lambda: RedisTokenBucketLimiter(rds)

    created_pid: int | None = None
    missing_pid = 88888888
    try:
        ops = User(
            username="pg_redis_ops",
            email="pg_redis_ops@shop.com",
            password_hash=hash_password("FlashOps2026"),
            role=UserRole.OPERATOR.value,
            is_active=True,
        )
        pg_session.add(ops)
        await pg_session.commit()

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            tok = (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "pg_redis_ops", "password": "FlashOps2026"},
                )
            ).json()["access_token"]
            ops_hdr = {"Authorization": f"Bearer {tok}"}

            prod = (
                await client.post(
                    "/api/v1/products",
                    headers=ops_hdr,
                    json={"sku": "REDIS-REAL-01", "name": "真Redis缓存商品", "price": "199.00", "stock": 10},
                )
            ).json()
            created_pid = prod["id"]
            detail_key = f"p3:product:detail:{created_pid}"
            missing_key = f"p3:product:detail:{missing_pid}"

            # 1. 首次查询写入真 Redis 7，且 TTL 落在 [base, base+jitter] 随机防雪崩区间内
            r_get = await client.get(f"/api/v1/products/{created_pid}")
            assert r_get.status_code == 200
            assert await rds.get(detail_key) is not None
            ttl = await rds.ttl(detail_key)
            assert settings.product_cache_ttl_sec - 5 <= ttl <= (
                settings.product_cache_ttl_sec + settings.product_cache_jitter_sec
            )

            # 2. 不存在的商品写入 __NULL__ 防穿透占位符
            assert (await client.get(f"/api/v1/products/{missing_pid}")).status_code == 404
            assert await rds.get(missing_key) == NULL_SENTINEL

            # 3. 调整库存触发先改 DB 再删真 Redis 缓存，缓存 key 立刻消失且下次查到最新 stock=18
            assert (
                await client.patch(
                    f"/api/v1/products/{created_pid}/stock",
                    headers=ops_hdr,
                    json={"delta": 8},
                )
            ).status_code == 200
            assert await rds.get(detail_key) is None
            assert (await client.get(f"/api/v1/products/{created_pid}")).json()["stock"] == 18

            # 4. 真实 Redis 7 Lua 秒杀预热 + 原子预扣 + Idempotency-Key 幂等重放联调！
            assert (
                await client.post(f"/api/v1/products/{created_pid}/flash-sale/preload", headers=ops_hdr)
            ).status_code == 200
            idem_hdr = {**ops_hdr, "Idempotency-Key": "pg-redis-real-idem-2026"}
            f1 = await client.post(
                "/api/v1/orders/flash-sale",
                headers=idem_hdr,
                json={"product_id": created_pid, "quantity": 2},
            )
            assert f1.status_code == 201
            f2 = await client.post(
                "/api/v1/orders/flash-sale",
                headers=idem_hdr,
                json={"product_id": created_pid, "quantity": 2},
            )
            assert f2.status_code == 201
            assert f2.json()["order_no"] == f1.json()["order_no"]
            assert await rds.get(f"p3:flash:stock:{created_pid}") == "16"
    finally:
        app.dependency_overrides.clear()
        keys_to_clean = [f"p3:product:detail:{missing_pid}"]
        if created_pid is not None:
            keys_to_clean.extend(
                [
                    f"p3:product:detail:{created_pid}",
                    f"p3:flash:stock:{created_pid}",
                    f"p3:flash:buyers:{created_pid}",
                ]
            )
        # 清理本次真实 Redis 幂等键与令牌桶限流键
        idem_keys = [k async for k in rds.scan_iter(match="p3:idem:flash:*:pg-redis-real-idem-2026")]
        rl_keys = [k async for k in rds.scan_iter(match="p3:rl:tb:flash_sale:user:*")]
        keys_to_clean.extend(idem_keys)
        keys_to_clean.extend(rl_keys)
        if keys_to_clean:
            await rds.delete(*keys_to_clean)
        await rds.aclose()


async def test_pg_tables_clean_after_rollbacks(pg_engine: AsyncEngine) -> None:
    """绕过测试夹具直查真实 PostgreSQL 16，证明用户、商品、订单全表零残留！"""
    async with pg_engine.connect() as fresh_conn:
        u_cnt = await fresh_conn.scalar(
            select(func.count()).select_from(User).where(User.username.in_(["pg_alice", "pg_ops", "pg_buyer"]))
        )
        p_cnt = await fresh_conn.scalar(
            select(func.count()).select_from(Product).where(Product.sku.in_(["PG-ITEM-001", "PG-ITEM-002"]))
        )
        o_cnt = await fresh_conn.scalar(select(func.count()).select_from(Order))
    assert u_cnt == 0
    assert p_cnt == 0
    assert o_cnt == 0
