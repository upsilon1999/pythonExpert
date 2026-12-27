"""M06-L02 L3 核心实验一：500 并发秒杀零超卖（Redis Lua 原子预扣）+ 分布式锁 Watchdog 续期防误删。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait
    2. python .\demos\M06\L02\redis_lua_stock.py
    3. docker compose -f .\demos\M06\L02\docker-compose.yml down -v

你将亲眼看到两大震撼实证：
    1. 500 并发抢 10 件秒杀库存：
       - 天真 GET + DECR 两步非原子写法 -> 严重超卖（几十~上百人中签、库存跌成大负数）！
       - Redis Lua 原子预扣脚本（校验库存 + 一人一单 + 扣减一步原子执行）-> 严格恰好 10 人成功，剩余库存=0！
    2. 分布式锁误删事故 vs Watchdog 自动续期 + Lua 原子释放：
       - 慢任务超过锁 TTL 且直接 DEL -> 误删他人锁导致两个协程同时闯入临界区（互斥彻底失效）！
       - Watchdog 每 TTL/3 自动续期 + Lua 校验 token 释放 -> 全程严格互斥（最大同时进入临界区 = 1）！
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
import uuid

import redis.asyncio as aioredis

REDIS_URL = os.getenv("M06_L02_REDIS_URL", "redis://127.0.0.1:16402/0")

# ==============================================================================
# 1. 秒杀原子预扣库存 Lua 脚本（Redis 单线程内不可分割地执行完毕！）
#    KEYS[1] = 库存 Key（如 flash:stock:1）
#    KEYS[2] = 已中签用户集合 Key（如 flash:buyers:1，防同一用户刷多单）
#    ARGV[1] = 用户 ID
#    ARGV[2] = 购买数量
#    返回值：-1 未预热 | -2 重复购买 | -3 库存不足 | >=0 扣减后剩余库存
# ==============================================================================
FLASH_DEDUCT_LUA = """
local stock_raw = redis.call("GET", KEYS[1])
if not stock_raw then
    return -1
end
if redis.call("SISMEMBER", KEYS[2], ARGV[1]) == 1 then
    return -2
end
local stock = tonumber(stock_raw)
local qty = tonumber(ARGV[2])
if stock < qty then
    return -3
end
local remaining = redis.call("DECRBY", KEYS[1], qty)
redis.call("SADD", KEYS[2], ARGV[1])
return remaining
"""

# 2. 分布式锁 Lua 原子续期脚本（Watchdog 专用：仅当令牌仍归自己所有才延长过期时间）
RENEW_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("PEXPIRE", KEYS[1], ARGV[2])
else
    return 0
end
"""

# 3. 分布式锁 Lua 原子释放脚本（绝不误删别人刚抢到的新锁！）
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


async def exp1_seckill_500_concurrency(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验一（核心 L3）：500 并发抢购 10 件限量库存（非原子超卖 vs Redis Lua 零超卖）")
    print("=" * 78)

    # --- 1A. 反面教材：先 GET 判断库存 > 0，再 DECR（经典 TOCTOU 竞态超卖！）---
    await rds.flushdb()
    await rds.set("naive:stock:1", 10)

    async def naive_buy() -> bool:
        cur = int(await rds.get("naive:stock:1") or 0)
        if cur <= 0:
            return False
        # 模拟极短的业务处理/网络切换窗口，把真实高并发竞态彻底暴露出来
        await asyncio.sleep(0.005)
        await rds.decr("naive:stock:1")
        return True

    t0 = time.perf_counter()
    naive_results = await asyncio.gather(*(naive_buy() for _ in range(500)))
    naive_ms = (time.perf_counter() - t0) * 1000
    naive_wins = sum(1 for ok in naive_results if ok)
    naive_left = int(await rds.get("naive:stock:1") or 0)
    print(
        f"  [❌ 天真 GET+DECR 非原子] 500 并发抢 10 件 -> 成功下单={naive_wins:3d} 人 | "
        f"Redis最终库存={naive_left:4d} | 耗时 {naive_ms:5.1f} ms  <-- 灾难性超卖！"
    )

    # --- 1B. 工业标准：Redis Lua 原子预扣库存 + 一人一单防刷 ---
    await rds.flushdb()
    await rds.set("flash:stock:1", 10)
    deduct_script = rds.register_script(FLASH_DEDUCT_LUA)

    async def lua_buy(user_id: int) -> int:
        return int(await deduct_script(keys=["flash:stock:1", "flash:buyers:1"], args=[str(user_id), "1"]))

    t0 = time.perf_counter()
    lua_results = await asyncio.gather(*(lua_buy(uid) for uid in range(1, 501)))
    lua_ms = (time.perf_counter() - t0) * 1000
    lua_wins = sum(1 for r in lua_results if r >= 0)
    lua_out_of_stock = sum(1 for r in lua_results if r == -3)
    lua_left = int(await rds.get("flash:stock:1") or 0)
    buyers_cnt = await rds.scard("flash:buyers:1")
    print(
        f"  [✅ Redis Lua 原子预扣 ] 500 并发抢 10 件 -> 成功下单={lua_wins:3d} 人 | "
        f"优雅拒单={lua_out_of_stock:3d} 人 | Redis剩余库存={lua_left} | 已购集合={buyers_cnt} | 耗时 {lua_ms:5.1f} ms"
    )
    assert lua_wins == 10 and lua_out_of_stock == 490 and lua_left == 0 and buyers_cnt == 10

    # 追加验证：已中签用户再次抢购（即使补货后）也会被 Lua 一人一单拦截返回 -2
    await rds.set("flash:stock:1", 5)
    dup_code = await lua_buy(next(uid for uid, code in enumerate(lua_results, start=1) if code >= 0))
    print(f"  [✅ 一人一单防刷校验   ] 已中签用户二次抢购返回码 = {dup_code}（-2 表示已拦截重复抢购）\n")
    assert dup_code == -2


class WatchdogDistributedLock:
    """工业级 Redis 分布式锁：SET NX PX + 后台 Watchdog 自动续期 + Lua 原子释放。"""

    def __init__(self, rds: aioredis.Redis, key: str, ttl_ms: int = 250) -> None:
        self._rds = rds
        self._key = key
        self._ttl_ms = ttl_ms
        self._token = uuid.uuid4().hex
        self._watchdog_task: asyncio.Task[None] | None = None
        self.renew_count = 0

    async def _watchdog_loop(self) -> None:
        interval_s = max(0.03, (self._ttl_ms / 1000.0) / 3.0)
        while True:
            await asyncio.sleep(interval_s)
            renewed = int(
                await self._rds.eval(RENEW_LOCK_LUA, 1, self._key, self._token, str(self._ttl_ms))
            )
            if renewed == 1:
                self.renew_count += 1
            else:
                break

    async def acquire(self, *, wait_timeout_s: float = 3.0) -> bool:
        deadline = time.monotonic() + wait_timeout_s
        while time.monotonic() < deadline:
            if await self._rds.set(self._key, self._token, nx=True, px=self._ttl_ms):
                self._watchdog_task = asyncio.create_task(self._watchdog_loop())
                return True
            await asyncio.sleep(0.02)
        return False

    async def release(self) -> None:
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog_task
            self._watchdog_task = None
        await self._rds.eval(RELEASE_LOCK_LUA, 1, self._key, self._token)


async def exp2_distributed_lock_misdelete_vs_watchdog(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（L3/L2）：分布式锁超时误删事故 vs Watchdog 自动续期 + Lua 原子释放")
    print("=" * 78)

    # --- 2A. 反面教材：锁 TTL=200ms 但业务耗时 450ms，且释放直接 DEL（不校验 token）---
    await rds.flushdb()
    lock_key = "lock:bad:settlement"
    active_workers = 0
    max_concurrent = 0

    async def bad_worker(name: str, work_s: float, delay_start_s: float) -> None:
        nonlocal active_workers, max_concurrent
        await asyncio.sleep(delay_start_s)
        while not await rds.set(lock_key, name, nx=True, px=200):
            await asyncio.sleep(0.02)
        active_workers += 1
        max_concurrent = max(max_concurrent, active_workers)
        try:
            await asyncio.sleep(work_s)
        finally:
            active_workers -= 1
            # 致命错误：不校验 token 直接 DEL！若自己锁已超时，这里会删掉别人的新锁！
            await rds.delete(lock_key)

    await asyncio.gather(
        bad_worker("Worker-A", work_s=0.45, delay_start_s=0.0),
        bad_worker("Worker-B", work_s=0.35, delay_start_s=0.25),
        bad_worker("Worker-C", work_s=0.10, delay_start_s=0.48),
    )
    print(
        f"  [❌ 无续期 + 直接 DEL ] 临界区最大同时进入协程数 = {max_concurrent} "
        f"（>1 表示互斥彻底失效、发生并发穿透与误删他人锁！）"
    )
    assert max_concurrent >= 2

    # --- 2B. 工业标准：Watchdog 自动续期 + Lua 原子比对释放 ---
    await rds.flushdb()
    safe_key = "lock:safe:settlement"
    safe_active = 0
    safe_max = 0
    total_renews = 0

    async def safe_worker(work_s: float, delay_start_s: float) -> None:
        nonlocal safe_active, safe_max, total_renews
        await asyncio.sleep(delay_start_s)
        lock = WatchdogDistributedLock(rds, safe_key, ttl_ms=200)
        assert await lock.acquire(wait_timeout_s=5.0)
        safe_active += 1
        safe_max = max(safe_max, safe_active)
        try:
            await asyncio.sleep(work_s)
        finally:
            safe_active -= 1
            total_renews += lock.renew_count
            await lock.release()

    await asyncio.gather(
        safe_worker(work_s=0.45, delay_start_s=0.0),
        safe_worker(work_s=0.25, delay_start_s=0.10),
        safe_worker(work_s=0.10, delay_start_s=0.20),
    )
    print(
        f"  [✅ Watchdog + Lua释放] 临界区最大同时进入协程数 = {safe_max} "
        f"（严格互斥！Watchdog 后台自动续期次数 = {total_renews} 次）"
    )
    assert safe_max == 1 and total_renews >= 4


async def main() -> None:
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_seckill_500_concurrency(rds)
        await exp2_distributed_lock_misdelete_vs_watchdog(rds)
    finally:
        await rds.aclose()


if __name__ == "__main__":
    asyncio.run(main())
