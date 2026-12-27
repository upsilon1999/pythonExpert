"""P3 MS-2 分布式令牌桶限流器（Redis 7 + Lua 原子算桶 + Fail-Open 容错 + 纯内存单测实现）。"""

from __future__ import annotations

import math
import time
from typing import Any

from redis.exceptions import RedisError

from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import RateLimitDecision

rl_log = get_logger("flash_commerce.ratelimit")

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


class RedisTokenBucketLimiter:
    """生产级 Redis 7 + Lua 分布式令牌桶限流器（支持 Fail-Open 容错）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _key(bucket_key: str) -> str:
        return f"p3:rl:tb:{bucket_key}"

    async def allow(
        self,
        *,
        bucket_key: str,
        capacity: int,
        refill_rate: float,
        requested: int = 1,
    ) -> RateLimitDecision:
        now_ms = int(time.time() * 1000)
        try:
            res = await self._redis.eval(
                TOKEN_BUCKET_LUA,
                1,
                self._key(bucket_key),
                str(capacity),
                str(refill_rate),
                str(now_ms),
                str(requested),
            )
            return RateLimitDecision(
                allowed=bool(int(res[0])),
                limit=capacity,
                remaining=int(res[1]),
                retry_after_ms=int(res[2]),
            )
        except RedisError as exc:
            rl_log.warning("ratelimit.redis_failed_open", bucket_key=bucket_key, error=str(exc))
            return RateLimitDecision(
                allowed=True,
                limit=capacity,
                remaining=capacity,
                retry_after_ms=0,
            )


class InMemoryTokenBucketLimiter:
    """毫秒级单元测试专用纯内存令牌桶限流器（单调时钟精确补桶）。"""

    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, float]] = {}

    async def allow(
        self,
        *,
        bucket_key: str,
        capacity: int,
        refill_rate: float,
        requested: int = 1,
    ) -> RateLimitDecision:
        now = time.monotonic()
        entry = self._buckets.get(bucket_key)
        if entry is None:
            tokens = float(capacity)
            last_t = now
        else:
            prev_tokens, last_t = entry
            elapsed = max(0.0, now - last_t)
            tokens = min(float(capacity), prev_tokens + elapsed * refill_rate)
            last_t = now

        if tokens >= requested:
            tokens -= requested
            self._buckets[bucket_key] = (tokens, last_t)
            return RateLimitDecision(
                allowed=True,
                limit=capacity,
                remaining=int(math.floor(tokens)),
                retry_after_ms=0,
            )

        deficit = requested - tokens
        retry_ms = int(math.ceil((deficit / refill_rate) * 1000.0))
        self._buckets[bucket_key] = (tokens, last_t)
        return RateLimitDecision(
            allowed=False,
            limit=capacity,
            remaining=int(math.floor(tokens)),
            retry_after_ms=retry_ms,
        )
