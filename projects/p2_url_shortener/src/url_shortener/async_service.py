"""P2 v1.0.0 异步核心业务服务（Cache-Aside + 双重防穿透 + ZSet 实时热榜）。"""

from __future__ import annotations

import hashlib
import random
from datetime import UTC, datetime

from url_shortener.async_repo import AsyncCacheProtocol, AsyncLinkRepositoryProtocol, ShortLinkDTO
from url_shortener.base62 import is_valid_short_code

NULL_SENTINEL = "__NULL__"
RANK_KEY = "p2:rank:short_clicks"


class AsyncShortLinkService:
    """全异步短链业务服务（与 FastAPI、PostgreSQL、Redis 具体实现彻底解耦）。"""

    def __init__(
        self,
        repo: AsyncLinkRepositoryProtocol,
        cache: AsyncCacheProtocol,
        *,
        base_ttl: int = 3600,
        jitter_sec: int = 300,
        null_ttl: int = 30,
    ) -> None:
        self._repo = repo
        self._cache = cache
        self._base_ttl = base_ttl
        self._jitter_sec = jitter_sec
        self._null_ttl = null_ttl

    @staticmethod
    def _cache_key(short_code: str) -> str:
        return f"p2:short:{short_code}"

    @staticmethod
    def _hash_url(url: str) -> str:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    def _random_ttl(self) -> int:
        return self._base_ttl + random.randint(0, self._jitter_sec)

    async def create_short_link(
        self,
        original_url: str,
        *,
        expires_at: datetime | None = None,
        description: str | None = None,
        deduplicate: bool = True,
    ) -> ShortLinkDTO:
        url = original_url.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("仅允许以 http:// 或 https:// 开头的合法 URL")

        url_hash = self._hash_url(url)
        if deduplicate:
            existing = await self._repo.find_active_by_hash(url_hash)
            if existing is not None:
                return existing

        record = await self._repo.create_link(
            url,
            url_hash,
            expires_at=expires_at,
            description=description,
        )
        ttl = self._random_ttl()
        if record.expires_at is not None:
            remaining = int((record.expires_at - datetime.now(UTC)).total_seconds())
            if remaining > 0:
                ttl = min(ttl, remaining)
            else:
                ttl = 0

        if ttl > 0:
            await self._cache.set(self._cache_key(record.short_code), record.original_url, ttl_sec=ttl)
        return record

    async def get_link_detail(self, short_code: str) -> ShortLinkDTO | None:
        if not is_valid_short_code(short_code):
            return None
        return await self._repo.get_by_code(short_code)

    async def resolve_short_code(self, short_code: str) -> str | None:
        """异步 Cache-Aside 读路径 + 双重防穿透 + ZSet 实时热榜计数。"""
        if not is_valid_short_code(short_code):
            return None

        key = self._cache_key(short_code)
        cached = await self._cache.get(key)
        if cached is not None:
            if cached == NULL_SENTINEL:
                return None
            await self._cache.zincrby(RANK_KEY, 1.0, short_code)
            return cached

        record = await self._repo.get_by_code(short_code)
        now = datetime.now(UTC)
        is_expired = record is not None and record.expires_at is not None and record.expires_at <= now

        if record is None or not record.is_active or is_expired:
            await self._cache.set(key, NULL_SENTINEL, ttl_sec=self._null_ttl)
            return None

        ttl = self._random_ttl()
        if record.expires_at is not None:
            remaining = max(1, int((record.expires_at - now).total_seconds()))
            ttl = min(ttl, remaining)

        await self._cache.set(key, record.original_url, ttl_sec=ttl)
        await self._cache.zincrby(RANK_KEY, 1.0, short_code)
        return record.original_url

    async def disable_short_link(self, short_code: str) -> bool:
        """Cache-Aside 写策略：先更新 PostgreSQL 软删除，再删除 Redis 缓存 Key！"""
        if not is_valid_short_code(short_code):
            return False
        updated = await self._repo.deactivate(short_code)
        if updated:
            await self._cache.delete(self._cache_key(short_code))
        return updated

    async def get_top_links(self, top_n: int = 10) -> list[tuple[str, int]]:
        pairs = await self._cache.zrevrange_withscores(RANK_KEY, 0, max(0, top_n - 1))
        return [(code, int(score)) for code, score in pairs]
