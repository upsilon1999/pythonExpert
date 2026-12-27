"""P3 MS-2 商品详情高并发缓存层（防穿透空值占位 + 防击穿互斥锁 + Lua 原子释放 + 降级容错）。"""

from __future__ import annotations

import json
import time
from datetime import datetime
from decimal import Decimal
from typing import Any

from redis.exceptions import RedisError

from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import (
    CacheLookupStatus,
    ProductCacheLookupResult,
    ProductDTO,
)

cache_log = get_logger("flash_commerce.cache")

NULL_SENTINEL = "__NULL__"

# 原子释放互斥重建锁 Lua 脚本：仅当锁内令牌匹配才 DEL，绝不误删其他协程刚拿到的新锁！
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


def _serialize_product(product: ProductDTO) -> str:
    payload = {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "description": product.description,
        "price": str(product.price),
        "stock": product.stock,
        "is_active": product.is_active,
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _deserialize_product(raw: str) -> ProductDTO:
    data = json.loads(raw)
    return ProductDTO(
        id=int(data["id"]),
        sku=str(data["sku"]),
        name=str(data["name"]),
        description=str(data["description"]),
        price=Decimal(str(data["price"])),
        stock=int(data["stock"]),
        is_active=bool(data["is_active"]),
        created_at=datetime.fromisoformat(str(data["created_at"])),
        updated_at=datetime.fromisoformat(str(data["updated_at"])),
    )


class RedisProductCache:
    """生产级 Redis 7 商品详情缓存：支持 Fail-Open 降级（Redis 抖动时不拖垮商品查询）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _detail_key(product_id: int) -> str:
        return f"p3:product:detail:{product_id}"

    @staticmethod
    def _lock_key(product_id: int) -> str:
        return f"p3:lock:product:detail:{product_id}"

    async def get_product(self, product_id: int) -> ProductCacheLookupResult:
        try:
            raw = await self._redis.get(self._detail_key(product_id))
        except RedisError as exc:
            cache_log.warning("cache.redis_read_failed", product_id=product_id, error=str(exc))
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)

        if raw is None:
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        if raw == NULL_SENTINEL:
            return ProductCacheLookupResult(status=CacheLookupStatus.NULL_HIT)
        try:
            return ProductCacheLookupResult(
                status=CacheLookupStatus.HIT,
                product=_deserialize_product(raw),
            )
        except Exception as exc:
            cache_log.warning("cache.deserialize_failed", product_id=product_id, error=str(exc))
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)

    async def set_product(self, product: ProductDTO, *, ttl_sec: int) -> None:
        try:
            await self._redis.set(
                self._detail_key(product.id),
                _serialize_product(product),
                ex=max(1, ttl_sec),
            )
        except RedisError as exc:
            cache_log.warning("cache.redis_write_failed", product_id=product.id, error=str(exc))

    async def set_null(self, product_id: int, *, ttl_sec: int) -> None:
        try:
            await self._redis.set(
                self._detail_key(product_id),
                NULL_SENTINEL,
                ex=max(1, ttl_sec),
            )
        except RedisError as exc:
            cache_log.warning("cache.redis_set_null_failed", product_id=product_id, error=str(exc))

    async def delete_product(self, product_id: int) -> None:
        try:
            await self._redis.delete(self._detail_key(product_id))
        except RedisError as exc:
            cache_log.warning("cache.redis_delete_failed", product_id=product_id, error=str(exc))

    async def acquire_rebuild_lock(self, product_id: int, *, token: str, ttl_ms: int) -> bool:
        try:
            acquired = await self._redis.set(
                self._lock_key(product_id),
                token,
                nx=True,
                px=max(100, ttl_ms),
            )
            return bool(acquired)
        except RedisError as exc:
            cache_log.warning("cache.redis_lock_failed", product_id=product_id, error=str(exc))
            return True  # Fail-Open：Redis 故障时放行回源查 DB，避免接口卡死

    async def release_rebuild_lock(self, product_id: int, *, token: str) -> None:
        try:
            await self._redis.eval(RELEASE_LOCK_LUA, 1, self._lock_key(product_id), token)
        except RedisError as exc:
            cache_log.warning("cache.redis_unlock_failed", product_id=product_id, error=str(exc))


class InMemoryProductCache:
    """毫秒级单元测试与高并发防击穿验证专用纯内存缓存（精确模拟 TTL 与 SET NX 锁语义）。"""

    def __init__(self) -> None:
        self._store: dict[int, tuple[str, float]] = {}
        self._locks: dict[int, tuple[str, float]] = {}
        self.hits = 0
        self.null_hits = 0
        self.misses = 0
        self.invalidations = 0

    async def get_product(self, product_id: int) -> ProductCacheLookupResult:
        entry = self._store.get(product_id)
        if entry is None:
            self.misses += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        raw, expires_at = entry
        if time.monotonic() >= expires_at:
            del self._store[product_id]
            self.misses += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        if raw == NULL_SENTINEL:
            self.null_hits += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.NULL_HIT)
        self.hits += 1
        return ProductCacheLookupResult(
            status=CacheLookupStatus.HIT,
            product=_deserialize_product(raw),
        )

    async def set_product(self, product: ProductDTO, *, ttl_sec: int) -> None:
        self._store[product.id] = (
            _serialize_product(product),
            time.monotonic() + max(1, ttl_sec),
        )

    async def set_null(self, product_id: int, *, ttl_sec: int) -> None:
        self._store[product_id] = (NULL_SENTINEL, time.monotonic() + max(1, ttl_sec))

    async def delete_product(self, product_id: int) -> None:
        self._store.pop(product_id, None)
        self.invalidations += 1

    async def acquire_rebuild_lock(self, product_id: int, *, token: str, ttl_ms: int) -> bool:
        now = time.monotonic()
        existing = self._locks.get(product_id)
        if existing is not None and now < existing[1]:
            return False
        self._locks[product_id] = (token, now + max(0.1, ttl_ms / 1000.0))
        return True

    async def release_rebuild_lock(self, product_id: int, *, token: str) -> None:
        existing = self._locks.get(product_id)
        if existing is not None and existing[0] == token:
            del self._locks[product_id]
