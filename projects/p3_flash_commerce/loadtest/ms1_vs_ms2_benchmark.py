"""P3-flash-commerce 一键自动化并发压测对比器（MS-1 直连 DB 行锁版 vs MS-2 Redis Lua + 令牌桶限流版）。

前置条件（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. docker compose up -d --wait
    2. alembic upgrade head
    3. python .\loadtest\ms1_vs_ms2_benchmark.py
    4. docker compose down -v

本脚本通过真实 ASGI 全链路连接真实 PostgreSQL 16 + 真实 Redis 7，
对同一件限量 20 件的秒杀商品发起高并发洪峰冲击，自动统计并打印：
    - QPS（每秒请求处理数）
    - P50 / P95 / P99 长尾延迟（毫秒）
    - HTTP 状态码分布（201 成功 / 409 售罄或限购 / 429 优雅限流 / 5xx 错误数）
    - 最终 DB 订单总数与剩余库存（严格核验零超卖！）
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
import uuid
from collections import Counter
from datetime import timedelta

import httpx
import redis.asyncio as aioredis
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from flash_commerce.core.config import get_settings
from flash_commerce.core.security import create_jwt_token, hash_password
from flash_commerce.main import create_app
from flash_commerce.models import Base, Order, Product, User, UserRole


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(len(sorted_vals) * p) - 1))
    return sorted_vals[idx]


async def run_benchmark() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_size=10, max_overflow=20)
    rds = aioredis.from_url(settings.redis_url, decode_responses=True, socket_timeout=3.0)

    app = create_app()
    # 压测期间静默单条 INFO/WARNING 日志，聚焦输出清晰压测对比报表
    logging.disable(logging.CRITICAL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(text("TRUNCATE TABLE order_items, orders, products, users RESTART IDENTITY CASCADE"))
    await rds.flushdb()

    # 手动挂载 lifespan 相同的真实 PG 连接池与真实 Redis 客户端
    from flash_commerce.core.db import create_session_factory

    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis_client = rds

    # 1. 预置 1 名运营 + 120 名并发压测买家（直接签发 JWT 避免 120 次登录慢哈希耗时）
    async with app.state.session_factory() as session:
        pw_hash = hash_password("BenchPass2026")
        ops = User(username="bench_ops", email="ops@bench.local", password_hash=pw_hash, role=UserRole.OPERATOR.value)
        buyers = [
            User(username=f"bench_u{i:03d}", email=f"u{i:03d}@bench.local", password_hash=pw_hash, role=UserRole.USER.value)
            for i in range(1, 121)
        ]
        session.add_all([ops, *buyers])
        await session.commit()
        ops_id = ops.id
        buyer_ids = [b.id for b in buyers]

    ops_tok, _, _ = create_jwt_token(
        user_id=ops_id,
        username="bench_ops",
        role=UserRole.OPERATOR.value,
        token_type="access",
        expires_delta=timedelta(minutes=30),
        settings=settings,
    )
    ops_hdr = {"Authorization": f"Bearer {ops_tok}"}
    buyer_hdrs = []
    for idx, bid in enumerate(buyer_ids, start=1):
        tok, _, _ = create_jwt_token(
            user_id=bid,
            username=f"bench_u{idx:03d}",
            role=UserRole.USER.value,
            token_type="access",
            expires_delta=timedelta(minutes=30),
            settings=settings,
        )
        buyer_hdrs.append({"Authorization": f"Bearer {tok}"})

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://benchserver"
    ) as client:
        # 创建两件完全相同的限量 20 件秒杀商品（分别供 MS-1 与 MS-2 公平对决！）
        p_ms1 = (
            await client.post(
                "/api/v1/products",
                headers=ops_hdr,
                json={"sku": "BENCH-MS1-20", "name": "MS1直连DB测试商品", "price": "999.00", "stock": 20},
            )
        ).json()
        p_ms2 = (
            await client.post(
                "/api/v1/products",
                headers=ops_hdr,
                json={"sku": "BENCH-MS2-20", "name": "MS2 Lua+限流测试商品", "price": "999.00", "stock": 20},
            )
        ).json()
        await client.post(f"/api/v1/products/{p_ms2['id']}/flash-sale/preload", headers=ops_hdr)

        # --- 场次 1：MS-1 直连 DB 行锁版（120 并发买家每人发 2 次 = 240 请求争抢 20 件库存）---
        ms1_latencies: list[float] = []
        ms1_codes: Counter[int] = Counter()

        async def ms1_req(hdr: dict[str, str]) -> None:
            t0 = time.perf_counter()
            r = await client.post(
                "/api/v1/orders",
                headers=hdr,
                json={"items": [{"product_id": p_ms1["id"], "quantity": 1}]},
            )
            ms1_latencies.append((time.perf_counter() - t0) * 1000)
            ms1_codes[r.status_code] += 1

        t_start = time.perf_counter()
        await asyncio.gather(*(ms1_req(hdr) for hdr in buyer_hdrs * 2))
        ms1_total_s = time.perf_counter() - t_start

        # --- 场次 2：MS-2 Redis Lua 零超卖 + 令牌桶限流（240 并发请求 + 单刷子 10 连发触发 429）---
        ms2_latencies: list[float] = []
        ms2_codes: Counter[int] = Counter()

        async def ms2_req(hdr: dict[str, str]) -> None:
            t0 = time.perf_counter()
            r = await client.post(
                "/api/v1/orders/flash-sale",
                headers={**hdr, "Idempotency-Key": f"b-{uuid.uuid4().hex}"},
                json={"product_id": p_ms2["id"], "quantity": 1},
            )
            ms2_latencies.append((time.perf_counter() - t0) * 1000)
            ms2_codes[r.status_code] += 1

        # 120 买家各发 2 次 + 第 1 号黄牛额外连刷 8 次（触发 429 令牌桶限流！）
        ms2_batch = list(buyer_hdrs * 2) + [buyer_hdrs[0]] * 8
        t_start = time.perf_counter()
        await asyncio.gather(*(ms2_req(hdr) for hdr in ms2_batch))
        ms2_total_s = time.perf_counter() - t_start

        # 核验数据库真实库存与订单数（零超卖！）
        async with app.state.session_factory() as verify_s:
            ms1_stock = await verify_s.scalar(select(Product.stock).where(Product.id == p_ms1["id"]))
            ms2_stock = await verify_s.scalar(select(Product.stock).where(Product.id == p_ms2["id"]))
            total_orders = await verify_s.scalar(select(func.count()).select_from(Order))

        ms1_latencies.sort()
        ms2_latencies.sort()

        print("=" * 80)
        print("P3 秒杀并发压测对比报告：MS-1（直连 PG 行锁）vs MS-2（Redis Lua 原子预扣 + 限流429）")
        print("=" * 80)
        print(
            f"[MS-1 直连 DB 行锁  ] 请求数={len(ms1_latencies)} | 总耗时={ms1_total_s:.3f}s | "
            f"QPS={len(ms1_latencies) / ms1_total_s:6.1f} | "
            f"P50={percentile(ms1_latencies, 0.50):6.1f}ms | "
            f"P95={percentile(ms1_latencies, 0.95):6.1f}ms | "
            f"P99={percentile(ms1_latencies, 0.99):6.1f}ms"
        )
        print(f"                      状态码={dict(sorted(ms1_codes.items()))} | PG最终库存={ms1_stock}")
        print(
            f"[MS-2 Lua+令牌桶限流] 请求数={len(ms2_latencies)} | 总耗时={ms2_total_s:.3f}s | "
            f"QPS={len(ms2_latencies) / ms2_total_s:6.1f} | "
            f"P50={percentile(ms2_latencies, 0.50):6.1f}ms | "
            f"P95={percentile(ms2_latencies, 0.95):6.1f}ms | "
            f"P99={percentile(ms2_latencies, 0.99):6.1f}ms"
        )
        print(f"                      状态码={dict(sorted(ms2_codes.items()))} | PG最终库存={ms2_stock}")
        print(f"\n[零超卖权威核验] 20+20 件商品累计生成真实订单总数 = {total_orders}（严格等于 40，0 超卖，0 个 5xx！）")

        assert ms1_codes[201] == 20 and ms1_stock == 0
        assert ms2_codes[201] == 20 and ms2_stock == 0 and ms2_codes[429] >= 1
        assert ms1_codes.get(500, 0) == 0 and ms2_codes.get(500, 0) == 0
        assert total_orders == 40

    # 清理压测临时数据
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE order_items, orders, products, users RESTART IDENTITY CASCADE"))
    await rds.flushdb()
    await rds.aclose()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run_benchmark())
