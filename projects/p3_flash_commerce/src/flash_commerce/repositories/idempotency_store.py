"""P3 MS-2 接口幂等键（Idempotency-Key）存储：防弱网连点重复下单 + SHA-256 指纹防篡改。"""

from __future__ import annotations

import json
import time
from typing import Any

from flash_commerce.repositories.base import IdempotencyClaimResult, IdempotencyClaimStatus


class RedisIdempotencyStore:
    """生产级 Redis 7 幂等键存储（SET NX EX 原子抢占 + 缓存最终响应体）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _key(scope_key: str) -> str:
        return f"p3:idem:{scope_key}"

    async def claim(
        self, *, scope_key: str, fingerprint: str, ttl_sec: int = 86400
    ) -> IdempotencyClaimResult:
        key = self._key(scope_key)
        placeholder = json.dumps(
            {"state": "processing", "fingerprint": fingerprint},
            separators=(",", ":"),
        )
        claimed = await self._redis.set(key, placeholder, nx=True, ex=max(60, ttl_sec))
        if claimed:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.ACQUIRED)

        existing_raw = await self._redis.get(key)
        if existing_raw is None:
            # 极罕见竞态：刚过期被清，保守按进行中提示客户端重试
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

        existing = json.loads(existing_raw)
        if existing.get("fingerprint") != fingerprint:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.FINGERPRINT_MISMATCH)
        if existing.get("state") == "completed":
            return IdempotencyClaimResult(
                status=IdempotencyClaimStatus.REPLAY,
                cached_body=existing.get("response"),
            )
        return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

    async def complete(
        self,
        *,
        scope_key: str,
        fingerprint: str,
        response_body: dict[str, Any],
        ttl_sec: int = 86400,
    ) -> None:
        record = json.dumps(
            {
                "state": "completed",
                "fingerprint": fingerprint,
                "response": response_body,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        await self._redis.set(self._key(scope_key), record, ex=max(60, ttl_sec))

    async def release(self, *, scope_key: str) -> None:
        await self._redis.delete(self._key(scope_key))


class InMemoryIdempotencyStore:
    """毫秒级单元测试专用纯内存幂等键存储。"""

    def __init__(self) -> None:
        self._records: dict[str, tuple[dict[str, Any], float]] = {}

    async def claim(
        self, *, scope_key: str, fingerprint: str, ttl_sec: int = 86400
    ) -> IdempotencyClaimResult:
        now = time.monotonic()
        existing = self._records.get(scope_key)
        if existing is not None and now >= existing[1]:
            del self._records[scope_key]
            existing = None

        if existing is None:
            self._records[scope_key] = (
                {"state": "processing", "fingerprint": fingerprint},
                now + max(60, ttl_sec),
            )
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.ACQUIRED)

        rec = existing[0]
        if rec["fingerprint"] != fingerprint:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.FINGERPRINT_MISMATCH)
        if rec["state"] == "completed":
            return IdempotencyClaimResult(
                status=IdempotencyClaimStatus.REPLAY,
                cached_body=rec["response"],
            )
        return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

    async def complete(
        self,
        *,
        scope_key: str,
        fingerprint: str,
        response_body: dict[str, Any],
        ttl_sec: int = 86400,
    ) -> None:
        self._records[scope_key] = (
            {
                "state": "completed",
                "fingerprint": fingerprint,
                "response": response_body,
            },
            time.monotonic() + max(60, ttl_sec),
        )

    async def release(self, *, scope_key: str) -> None:
        self._records.pop(scope_key, None)
