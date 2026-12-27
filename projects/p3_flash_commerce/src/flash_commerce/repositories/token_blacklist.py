"""Refresh Token 吊销黑名单实现（Redis 带 TTL 自动清理 + 纯内存单测实现）。"""

from __future__ import annotations

import time
from typing import Any


class RedisTokenBlacklist:
    """将已吊销 Refresh Token 的 jti 写入 Redis，并按剩余有效期设置 EX 自动过期，绝不爆内存！"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _key(jti: str) -> str:
        return f"p3:auth:revoked_jti:{jti}"

    async def revoke(self, jti: str, *, ttl_sec: int) -> None:
        await self._redis.set(self._key(jti), "1", ex=max(1, ttl_sec))

    async def is_revoked(self, jti: str) -> bool:
        return bool(await self._redis.exists(self._key(jti)))


class InMemoryTokenBlacklist:
    def __init__(self) -> None:
        self._revoked: dict[str, float] = {}

    async def revoke(self, jti: str, *, ttl_sec: int) -> None:
        self._revoked[jti] = time.monotonic() + max(1, ttl_sec)

    async def is_revoked(self, jti: str) -> bool:
        exp = self._revoked.get(jti)
        if exp is None:
            return False
        if time.monotonic() >= exp:
            del self._revoked[jti]
            return False
        return True
