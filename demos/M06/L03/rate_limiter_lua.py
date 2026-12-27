"""M06-L03 L3 核心实验室：Redis + Lua 分布式限流算法对决（固定窗口突刺 vs 滑动窗口 vs 令牌桶）+ 熔断器状态机。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L03\docker-compose.yml up -d --wait
    2. python .\demos\M06\L03\rate_limiter_lua.py
    3. docker compose -f .\demos\M06\L03\docker-compose.yml down -v

你将亲眼看到 3 组硬核实证：
    1. 固定窗口临界突刺事故 vs 滑动窗口（ZSet + Lua）：
       限额“每 1 秒最多 5 次”——固定窗口在 0.90s 和 1.05s 跨边界瞬间放过 10 次（2 倍突刺！）；
       Redis ZSet 滑动窗口精准拦截后 5 次，任意连续 1 秒内绝不超过 5 次！
    2. Redis + Lua 分布式令牌桶（Token Bucket）：
       支持合法瞬时突发（桶容量 5 瞬间放行 5 次、拒绝 3 次并返回 retry_after_ms），
       0.45 秒后匀速补充 2 个令牌再次放行 2 次！
    3. 熔断器（Circuit Breaker）三态自动演进：CLOSED -> OPEN（快速失败保护上游）-> HALF_OPEN -> CLOSED！
"""

from __future__ import annotations

import asyncio
import math
import os
import time
import uuid
from enum import StrEnum

import redis.asyncio as aioredis

REDIS_URL = os.getenv("M06_L03_REDIS_URL", "redis://127.0.0.1:16403/0")

# ==============================================================================
# 1. Redis + Lua 分布式滑动窗口日志限流（ZSet：score=毫秒时间戳，member=唯一请求ID）
#    KEYS[1] = 限流 ZSet Key
#    ARGV[1] = 当前毫秒时间戳 now_ms
#    ARGV[2] = 窗口长度毫秒 window_ms
#    ARGV[3] = 窗口内最大允许次数 limit
#    ARGV[4] = 本次请求唯一 member
#    返回：{allowed(1/0), current_count}
# ==============================================================================
SLIDING_WINDOW_LUA = """
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call("ZREMRANGEBYSCORE", KEYS[1], 0, now_ms - window_ms)
local count = redis.call("ZCARD", KEYS[1])
if count >= limit then
    return {0, count}
end
redis.call("ZADD", KEYS[1], now_ms, member)
redis.call("PEXPIRE", KEYS[1], window_ms + 1000)
return {1, count + 1}
"""

# ==============================================================================
# 2. Redis + Lua 分布式令牌桶限流（Hash 存 tokens 与 last_refill_ms，原子计算补桶+扣减）
#    KEYS[1] = 令牌桶 Hash Key
#    ARGV[1] = 桶最大容量 capacity（允许的最大瞬时突发量）
#    ARGV[2] = 每秒补充令牌速率 refill_rate（tokens/sec）
#    ARGV[3] = 当前毫秒时间戳 now_ms
#    ARGV[4] = 本次请求消耗令牌数 requested（通常为 1）
#    返回：{allowed(1/0), remaining_floor, retry_after_ms}
# ==============================================================================
TOKEN_BUCKET_LUA = """
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now_ms = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local data = redis.call("HMGET", KEYS[1], "tokens", "last_ms")
local tokens = tonumber(data[1])
local last_ms = tonumber(data[2])

if tokens == nil or last_ms == nil then
    tokens = capacity
    last_ms = now_ms
else
    local elapsed_ms = math.max(0, now_ms - last_ms)
    local refilled = (elapsed_ms / 1000.0) * refill_rate
    tokens = math.min(capacity, tokens + refilled)
    last_ms = now_ms
end

local allowed = 0
local retry_after_ms = 0
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
else
    local deficit = requested - tokens
    retry_after_ms = math.ceil((deficit / refill_rate) * 1000.0)
end

local ttl_ms = math.ceil((capacity / refill_rate) * 1000.0 * 2) + 1000
redis.call("HSET", KEYS[1], "tokens", tostring(tokens), "last_ms", tostring(last_ms))
redis.call("PEXPIRE", KEYS[1], ttl_ms)
return {allowed, math.floor(tokens), retry_after_ms}
"""


async def exp1_fixed_window_spike_vs_sliding_window(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验一：固定窗口“临界突刺（2倍超载）”事故 vs Redis ZSet+Lua 滑动窗口限流")
    print("=" * 78)
    await rds.flushdb()

    limit = 5
    window_ms = 1000
    sliding_script = rds.register_script(SLIDING_WINDOW_LUA)

    async def fixed_window_allow(user: str, ts_ms: int) -> bool:
        bucket = ts_ms // window_ms
        key = f"rl:fixed:{user}:{bucket}"
        cnt = await rds.incr(key)
        if cnt == 1:
            await rds.pexpire(key, window_ms + 500)
        return cnt <= limit

    async def sliding_window_allow(user: str, ts_ms: int) -> bool:
        res = await sliding_script(
            keys=[f"rl:slide:{user}"],
            args=[str(ts_ms), str(window_ms), str(limit), uuid.uuid4().hex],
        )
        return int(res[0]) == 1

    # 模拟真实临界攻击：t = 900ms 发 5 次，紧接着跨过整秒边界在 t = 1050ms 再发 5 次（间隔仅 150ms！）
    timestamps = [900, 910, 920, 930, 940, 1050, 1060, 1070, 1080, 1090]
    fixed_allowed = sum([1 for ts in timestamps if await fixed_window_allow("u1", ts)])
    sliding_allowed = sum([1 for ts in timestamps if await sliding_window_allow("u1", ts)])

    print(
        f"  [❌ 固定窗口限流(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 = {fixed_allowed:2d} 次！"
        f"（严重超载 2 倍突刺！）"
    )
    print(
        f"  [✅ 滑动窗口 Lua(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 = {sliding_allowed:2d} 次，"
        f"拦截 = {10 - sliding_allowed} 次！（严格守住任意 1 秒红线）\n"
    )
    assert fixed_allowed == 10 and sliding_allowed == 5


async def exp2_token_bucket_lua(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（核心 L3）：Redis + Lua 分布式令牌桶（容忍合法突发 + 匀速补充 + Retry-After）")
    print("=" * 78)
    await rds.flushdb()

    bucket_script = rds.register_script(TOKEN_BUCKET_LUA)
    capacity = 5
    refill_rate = 5.0  # 每秒匀速补 5 个令牌（即每 200ms 补 1 个）

    async def take_token() -> tuple[bool, int, int]:
        now_ms = int(time.time() * 1000)
        res = await bucket_script(
            keys=["rl:tb:flash_sale:user_42"],
            args=[str(capacity), str(refill_rate), str(now_ms), "1"],
        )
        return bool(int(res[0])), int(res[1]), int(res[2])

    # 1. 第 1 波：瞬间突发 8 个并发请求（桶满=5 -> 放行 5 个，拒绝 3 个！）
    wave1 = await asyncio.gather(*(take_token() for _ in range(8)))
    w1_ok = sum(1 for ok, _, _ in wave1 if ok)
    w1_denied = [(rem, retry) for ok, rem, retry in wave1 if not ok]
    print(
        f"  [第 1 波突发 8 并发] 放行={w1_ok} | 限流429={len(w1_denied)} | "
        f"建议重试等待 retry_after_ms={w1_denied[0][1]} ms（约 {math.ceil(w1_denied[0][1] / 1000)}s）"
    )
    assert w1_ok == 5 and len(w1_denied) == 3

    # 2. 等待 0.45 秒 -> 匀速补充约 2.25 个令牌 -> 第 2 波发 4 个请求，精准放行 2 个、拒绝 2 个！
    await asyncio.sleep(0.45)
    wave2 = await asyncio.gather(*(take_token() for _ in range(4)))
    w2_ok = sum(1 for ok, _, _ in wave2 if ok)
    w2_denied = sum(1 for ok, _, _ in wave2 if not ok)
    print(f"  [等待 0.45s 后再发 4 并发] 自动补桶约 2 个令牌 -> 放行={w2_ok} | 限流429={w2_denied}\n")
    assert w2_ok == 2 and w2_denied == 2


class BreakerState(StrEnum):
    CLOSED = "CLOSED"        # 正常闭合：请求全部放行
    OPEN = "OPEN"            # 熔断跳闸：0ms 快速失败降级，保护上游不雪崩
    HALF_OPEN = "HALF_OPEN"  # 半开试探：冷却期后放行探针检查下游是否恢复


class SimpleCircuitBreaker:
    """极简熔断器状态机：连续失败达阈值自动跳闸，冷却后半开探针自愈。"""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 0.25) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout_s = recovery_timeout_s
        self.state = BreakerState.CLOSED
        self.failure_count = 0
        self.opened_at = 0.0

    def allow_request(self) -> bool:
        if self.state is BreakerState.OPEN:
            if time.monotonic() - self.opened_at >= self.recovery_timeout_s:
                self.state = BreakerState.HALF_OPEN
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = BreakerState.CLOSED

    def record_failure(self) -> None:
        self.failure_count += 1
        if self.state is BreakerState.HALF_OPEN or self.failure_count >= self.failure_threshold:
            self.state = BreakerState.OPEN
            self.opened_at = time.monotonic()


async def exp3_circuit_breaker_demo() -> None:
    print("=" * 78)
    print("实验三（L2）：熔断器（Circuit Breaker）三态自保演进（CLOSED -> OPEN -> HALF_OPEN -> CLOSED）")
    print("=" * 78)
    cb = SimpleCircuitBreaker(failure_threshold=3, recovery_timeout_s=0.25)

    # 1. 下游支付服务连续失败 3 次 -> 触发熔断跳闸 OPEN
    for i in range(1, 4):
        assert cb.allow_request()
        cb.record_failure()
        print(f"  [第 {i} 次调用下游超时] failure_count={cb.failure_count} -> 状态={cb.state.value}")
    assert cb.state is BreakerState.OPEN

    # 2. 熔断期间请求直接 0ms 快速失败降级（绝不傻等 30 秒超时拖垮线程池！）
    fast_rejected = not cb.allow_request()
    print(f"  [熔断期内新请求到达] 是否直接快速降级拒绝={fast_rejected}（状态={cb.state.value}，0ms 返回兜底提示）")
    assert fast_rejected

    # 3. 冷却 0.30s 后进入 HALF_OPEN 放行 1 个探针 -> 下游恢复成功 -> 熔断器自愈闭合 CLOSED！
    await asyncio.sleep(0.30)
    assert cb.allow_request() and cb.state is BreakerState.HALF_OPEN
    print(f"  [冷却期满探针放行  ] 进入试探态={cb.state.value}")
    cb.record_success()
    print(f"  [探针调用恢复正常  ] 自动自愈闭合 -> 状态={cb.state.value}（恢复全量放行！）")
    assert cb.state is BreakerState.CLOSED


async def main() -> None:
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_fixed_window_spike_vs_sliding_window(rds)
        await exp2_token_bucket_lua(rds)
        await exp3_circuit_breaker_demo()
    finally:
        await rds.aclose()


if __name__ == "__main__":
    asyncio.run(main())
