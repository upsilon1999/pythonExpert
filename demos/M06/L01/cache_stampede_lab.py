"""M06-L01 L3 核心实验室：缓存三大灾难（穿透/击穿/雪崩）与双写一致性真库实证。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L01\docker-compose.yml up -d --wait
    2. python .\demos\M06\L01\cache_stampede_lab.py
    3. docker compose -f .\demos\M06\L01\docker-compose.yml down -v

你将亲眼看到 4 组真实 PG 16 + Redis 7 并发对照实验：
    1. 缓存穿透（100 并发查不存在商品）：无防护 100 次打穿 PG -> 空值占位缓存 + 互斥锁仅 1 次查 PG！
    2. 缓存击穿（200 并发热点过期）：天真 Cache-Aside 200 次雪崩打穿 PG -> 分布式互斥锁仅 1 次回源 PG（降压 99.5%）！
    3. 缓存雪崩（100 个商品批量预热）：固定 TTL 全部挤在同一秒过期 -> 随机抖动 TTL 均匀打散 60 秒！
    4. 双写一致性竞态复现：先删缓存再更新 DB 必留长期脏缓存 -> 先更新 DB 再删缓存读取即刻一致！
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
import uuid
from dataclasses import dataclass

import asyncpg
import redis.asyncio as aioredis

PG_DSN = os.getenv(
    "M06_L01_PG_DSN",
    "postgresql://cache_user:cache_pass@127.0.0.1:15461/cache_shop_db",
)
REDIS_URL = os.getenv("M06_L01_REDIS_URL", "redis://127.0.0.1:16401/0")

NULL_SENTINEL = "__NULL__"

# 原子释放锁 Lua 脚本：仅当锁的 value 等于自己的 token 时才 DEL，绝不误删别人的锁！
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


@dataclass
class DbMetrics:
    queries: int = 0

    def reset(self) -> None:
        self.queries = 0


async def init_schema(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hot_products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                price NUMERIC(10, 2) NOT NULL,
                stock INTEGER NOT NULL
            );
            TRUNCATE TABLE hot_products;
            INSERT INTO hot_products (id, name, price, stock)
            VALUES (1, 'RTX 5090 限量秒杀版', 15999.00, 100);
            """
        )


async def query_product_from_pg(
    pool: asyncpg.Pool,
    metrics: DbMetrics,
    product_id: int,
    *,
    simulated_db_latency_s: float = 0.06,
) -> dict[str, object] | None:
    """模拟一次真实的商品详情 DB 查询（含统计计数与可控耗时，放大并发击穿效应）。"""
    metrics.queries += 1
    if simulated_db_latency_s > 0:
        await asyncio.sleep(simulated_db_latency_s)
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, name, price::text AS price, stock FROM hot_products WHERE id = $1",
            product_id,
        )
    return dict(row) if row is not None else None


async def naive_get_product(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    metrics: DbMetrics,
    product_id: int,
    *,
    cache_null: bool = False,
) -> dict[str, object] | None:
    """天真版 Cache-Aside：无互斥重建锁，高并发缓存过期瞬间全部同时击穿到 PostgreSQL！"""
    cache_key = f"lab:product:{product_id}"
    cached = await rds.get(cache_key)
    if cached is not None:
        return None if cached == NULL_SENTINEL else json.loads(cached)

    data = await query_product_from_pg(pool, metrics, product_id)
    if data is not None:
        await rds.set(cache_key, json.dumps(data, ensure_ascii=False), ex=60)
    elif cache_null:
        await rds.set(cache_key, NULL_SENTINEL, ex=30)
    return data


async def safe_get_product_with_mutex(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    metrics: DbMetrics,
    product_id: int,
    *,
    base_ttl: int = 60,
    jitter_ttl: int = 15,
    null_ttl: int = 30,
    lock_ttl_ms: int = 5000,
) -> dict[str, object] | None:
    """工业级防穿透 + 防击穿 + 防雪崩 Cache-Aside 读取：
    1. 先读缓存（命中真实数据或 __NULL__ 占位符立即返回）；
    2. 抢 Redis SET NX PX 分布式互斥重建锁（附唯一 token）；
    3. 抢到锁后做二次检查（Double-Check），仍未命中才回源 PG 并写入带随机抖动 TTL 的缓存；
    4. 没抢到锁的协程短暂退避重试读缓存，绝不蜂拥冲向 PG；
    5. finally 用 Lua 脚本原子比对 token 后释放锁。
    """
    if product_id <= 0:
        return None  # 前置参数合法性拦截：非法负数 ID 连 Redis 都不查！

    cache_key = f"lab:product:{product_id}"
    lock_key = f"lab:lock:product:{product_id}"

    for _attempt in range(40):
        cached = await rds.get(cache_key)
        if cached is not None:
            return None if cached == NULL_SENTINEL else json.loads(cached)

        token = uuid.uuid4().hex
        acquired = await rds.set(lock_key, token, nx=True, px=lock_ttl_ms)
        if acquired:
            try:
                # Double-Check：防止抢锁前 1 毫秒刚被上一个持锁者重建完缓存
                cached_again = await rds.get(cache_key)
                if cached_again is not None:
                    return None if cached_again == NULL_SENTINEL else json.loads(cached_again)

                data = await query_product_from_pg(pool, metrics, product_id)
                if data is not None:
                    ttl = base_ttl + random.randint(0, jitter_ttl)
                    await rds.set(cache_key, json.dumps(data, ensure_ascii=False), ex=ttl)
                else:
                    # 缓存空值占位符（短 TTL），彻底防缓存穿透！
                    await rds.set(cache_key, NULL_SENTINEL, ex=null_ttl)
                return data
            finally:
                await rds.eval(RELEASE_LOCK_LUA, 1, lock_key, token)

        # 未抢到锁：错峰退避 15~30ms 再重新查缓存，等待持锁者重建完成
        await asyncio.sleep(0.015 + random.uniform(0.0, 0.015))

    # 极端兜底：超过最大等待轮次直接回源查库，保证可用性不卡死
    return await query_product_from_pg(pool, metrics, product_id)


async def exp1_cache_penetration(pool: asyncpg.Pool, rds: aioredis.Redis, metrics: DbMetrics) -> None:
    print("=" * 78)
    print("实验一：缓存穿透（100 并发请求不存在的商品 ID=999999）")
    print("=" * 78)

    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_bad = await asyncio.gather(
        *(naive_get_product(pool, rds, metrics, 999999, cache_null=False) for _ in range(100))
    )
    t_bad = (time.perf_counter() - t0) * 1000
    assert all(r is None for r in res_bad)
    print(f"  [无防护 Cache-Aside  ] 100 并发查不存在商品 -> PG 实际被击穿次数 = {metrics.queries:3d} 次 | 耗时 {t_bad:6.1f} ms")

    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_good = await asyncio.gather(
        *(safe_get_product_with_mutex(pool, rds, metrics, 999999) for _ in range(100))
    )
    t_good = (time.perf_counter() - t0) * 1000
    assert all(r is None for r in res_good)
    stored_val = await rds.get("lab:product:999999")
    print(
        f"  [空值占位 + 互斥重建锁] 100 并发查不存在商品 -> PG 实际回源次数   = {metrics.queries:3d} 次 "
        f"| 耗时 {t_good:6.1f} ms | Redis占位={stored_val}"
    )
    print()


async def exp2_cache_breakdown_stampede(
    pool: asyncpg.Pool, rds: aioredis.Redis, metrics: DbMetrics
) -> None:
    print("=" * 78)
    print("实验二（核心 L3）：缓存击穿（热点商品 id=1 过期瞬间，200 并发请求洪峰！）")
    print("=" * 78)

    # 1. 反面教材：天真 Cache-Aside，200 并发全部击穿 PG
    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_bad = await asyncio.gather(
        *(naive_get_product(pool, rds, metrics, 1) for _ in range(200))
    )
    t_bad = (time.perf_counter() - t0) * 1000
    assert len(res_bad) == 200 and all(r is not None and r["id"] == 1 for r in res_bad)
    bad_hits = metrics.queries
    print(f"  [天真 Cache-Aside（无锁）] 200 并发抢读热点 -> PG 回源次数 = {bad_hits:3d} 次 | 总耗时 {t_bad:6.1f} ms")

    # 2. 工业标准：分布式互斥重建锁（SET NX PX + Double-Check + Lua 释放）
    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_good = await asyncio.gather(
        *(safe_get_product_with_mutex(pool, rds, metrics, 1) for _ in range(200))
    )
    t_good = (time.perf_counter() - t0) * 1000
    assert len(res_good) == 200 and all(r is not None and r["id"] == 1 for r in res_good)
    good_hits = metrics.queries
    reduction = (1 - good_hits / bad_hits) * 100
    print(
        f"  [分布式互斥重建锁（防击穿）] 200 并发抢读热点 -> PG 回源次数 = {good_hits:3d} 次 | "
        f"总耗时 {t_good:6.1f} ms | DB 压力骤降 {reduction:.1f}%！"
    )
    print()


async def exp3_cache_avalanche_ttl_jitter(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验三：缓存雪崩（100 个商品批量预热：固定 TTL vs 随机抖动 TTL 过期分布）")
    print("=" * 78)
    await rds.flushdb()

    # 固定 TTL=300s：100 个 Key 在同一秒集体过期
    pipe = rds.pipeline()
    for i in range(1, 101):
        pipe.set(f"fixed:item:{i}", "1", ex=300)
    await pipe.execute()
    fixed_ttls = [await rds.ttl(f"fixed:item:{i}") for i in range(1, 101)]

    # 随机抖动 TTL = 300 + [0, 60]：把过期洪峰打散到 60 秒窗口
    pipe = rds.pipeline()
    for i in range(1, 101):
        pipe.set(f"jitter:item:{i}", "1", ex=300 + random.randint(0, 59))
    await pipe.execute()
    jitter_ttls = [await rds.ttl(f"jitter:item:{i}") for i in range(1, 101)]

    print(f"  [固定 TTL=300s      ] 唯一过期秒数个数 = {len(set(fixed_ttls)):2d} | 全部挤在 [{min(fixed_ttls)}s .. {max(fixed_ttls)}s] 同秒雪崩！")
    buckets = {f"{b}-{b + 9}s": 0 for b in range(300, 360, 10)}
    for t in jitter_ttls:
        bucket_start = max(300, min(350, (t // 10) * 10))
        buckets[f"{bucket_start}-{bucket_start + 9}s"] += 1
    dist_str = "  ".join(f"{k}:{v:2d}个" for k, v in buckets.items())
    print(f"  [随机抖动 300~359s ] 过期时间分桶分布 -> {dist_str}")
    print()


async def exp4_dual_write_consistency_race(pool: asyncpg.Pool, rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验四：双写一致性竞态复现（先删缓存再改 DB 的脏数据事故 vs 先改 DB 再删缓存）")
    print("=" * 78)

    cache_key = "lab:price:1"

    # --- 4A. 错误顺序：先删缓存 -> 再更新 DB（被并发读一脚踹进永久脏缓存！）---
    await rds.flushdb()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 599.00 WHERE id = 1")
    await rds.set(cache_key, "599.00", ex=300)

    cache_deleted = asyncio.Event()
    stale_refilled = asyncio.Event()

    async def bad_writer() -> None:
        # 1) 错误地先删缓存
        await rds.delete(cache_key)
        cache_deleted.set()
        # 2) 等待并发读完成（模拟真实网络/事务延迟）
        await stale_refilled.wait()
        # 3) 更新 PG 价格为 299.00
        async with pool.acquire() as conn:
            await conn.execute("UPDATE hot_products SET price = 299.00 WHERE id = 1")

    async def concurrent_reader() -> None:
        await cache_deleted.wait()
        # 缓存刚被删，读协程直接回源 PG，读到的还是旧值 599.00 并回填进 Redis！
        async with pool.acquire() as conn:
            old_price = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
        await rds.set(cache_key, old_price, ex=300)
        stale_refilled.set()

    await asyncio.gather(bad_writer(), concurrent_reader())
    async with pool.acquire() as conn:
        pg_price_bad = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
    redis_price_bad = await rds.get(cache_key)
    print(
        f"  [❌ 先删缓存再改 DB] 并发读写结束后 -> PG真实价格={pg_price_bad} | "
        f"Redis缓存价格={redis_price_bad}  <-- 事故！长期残留脏数据直到 TTL 过期！"
    )

    # --- 4B. 工业标准：先更新 DB 提交 -> 再删除缓存（Cache-Aside Write-Invalidate）---
    await rds.flushdb()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 599.00 WHERE id = 1")
    await rds.set(cache_key, "599.00", ex=300)

    # 写请求严格先改 DB，提交成功后再删 Redis 缓存
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 299.00 WHERE id = 1")
    await rds.delete(cache_key)

    # 下一次读请求未命中缓存 -> 回源 PG 读到最新 299.00 并回填
    cached_after = await rds.get(cache_key)
    if cached_after is None:
        async with pool.acquire() as conn:
            fresh_price = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
        await rds.set(cache_key, fresh_price, ex=300)
        cached_after = await rds.get(cache_key)
    print(
        f"  [✅ 先改 DB 再删缓存] 更新后下次读取 -> PG真实价格=299.00 | "
        f"Redis缓存价格={cached_after}  <-- 一致！无脏缓存残留！"
    )


async def main() -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=5, max_size=40)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    metrics = DbMetrics()
    try:
        await init_schema(pool)
        await exp1_cache_penetration(pool, rds, metrics)
        await exp2_cache_breakdown_stampede(pool, rds, metrics)
        await exp3_cache_avalanche_ttl_jitter(rds)
        await exp4_dual_write_consistency_race(pool, rds)
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
