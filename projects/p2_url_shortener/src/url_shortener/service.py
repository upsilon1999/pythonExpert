"""P2-mini-url-shortener 核心业务服务：Cache-Aside 读/写、防穿透、预热与 ZSet 实时热榜。"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import UTC, datetime

from url_shortener.base62 import is_valid_short_code
from url_shortener.protocols import CacheBackend, ShortLinkRecord, StorageBackend

NULL_SENTINEL = "__NULL__"
RANK_KEY = "p2:rank:short_clicks"


@dataclass(slots=True)
class ResolveStats:
    """短链解析命中率观测指标。"""

    total_resolves: int = 0
    cache_hits: int = 0
    null_cache_hits: int = 0
    rejected_invalid: int = 0

    @property
    def hit_rate(self) -> float:
        return (self.cache_hits / self.total_resolves * 100.0) if self.total_resolves else 0.0


class ShortLinkService:
    """短链核心业务服务（与具体存储、缓存及 Web 框架彻底解耦）。"""

    def __init__(
        self,
        storage: StorageBackend,
        cache: CacheBackend,
        *,
        base_ttl: int = 3600,
        jitter_sec: int = 300,
        null_ttl: int = 30,
    ) -> None:
        self._storage = storage
        self._cache = cache
        self._base_ttl = base_ttl
        self._jitter_sec = jitter_sec
        self._null_ttl = null_ttl
        self.stats = ResolveStats()

    @staticmethod
    def _cache_key(short_code: str) -> str:
        return f"p2:short:{short_code}"

    @staticmethod
    def _hash_url(url: str) -> str:
        return hashlib.sha256(url.encode("utf-8")).hexdigest()

    def _random_ttl(self) -> int:
        return self._base_ttl + random.randint(0, self._jitter_sec)

    def create_short_link(
        self,
        original_url: str,
        *,
        expires_at: datetime | None = None,
        deduplicate: bool = True,
    ) -> ShortLinkRecord:
        """创建短链：校验协议前缀、支持 SHA-256 防重复生成、创建后预热缓存。"""
        url = original_url.strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            raise ValueError("仅允许以 http:// 或 https:// 开头的合法 URL")

        url_hash = self._hash_url(url)
        if deduplicate:
            existing = self._storage.find_active_by_hash(url_hash)
            if existing is not None:
                return existing

        record = self._storage.create_link(url, url_hash, expires_at=expires_at)
        self._cache.set(self._cache_key(record.short_code), record.original_url, ttl_sec=self._random_ttl())
        return record

    def resolve_short_code(self, short_code: str) -> str | None:
        """
        核心读路径（Cache-Aside + 双重防穿透 + ZSet 实时热榜计数）：
          1. 格式前置校验（0 成本拦掉非法短码）；
          2. 查 Redis -> 命中直接计数并返回；命中空值哨兵 `__NULL__` 直接返回 None；
          3. 未命中 -> 回源查 PostgreSQL -> 有效且未过期则回填缓存（带随机 TTL），无效则写短 TTL 空值哨兵！
        """
        self.stats.total_resolves += 1

        if not is_valid_short_code(short_code):
            self.stats.rejected_invalid += 1
            return None

        key = self._cache_key(short_code)
        cached = self._cache.get(key)
        if cached is not None:
            self.stats.cache_hits += 1
            if cached == NULL_SENTINEL:
                self.stats.null_cache_hits += 1
                return None
            self._cache.zincrby(RANK_KEY, 1.0, short_code)
            return cached

        # 缓存未命中 -> 回源 DB
        record = self._storage.get_by_code(short_code)
        now = datetime.now(UTC)
        is_expired = record is not None and record.expires_at is not None and record.expires_at <= now

        if record is None or not record.is_active or is_expired:
            self._cache.set(key, NULL_SENTINEL, ttl_sec=self._null_ttl)
            return None

        # 如果短链自带过期时间，缓存 TTL 不能超过剩余有效时间！
        ttl = self._random_ttl()
        if record.expires_at is not None:
            remaining = max(1, int((record.expires_at - now).total_seconds()))
            ttl = min(ttl, remaining)

        self._cache.set(key, record.original_url, ttl_sec=ttl)
        self._cache.zincrby(RANK_KEY, 1.0, short_code)
        return record.original_url

    def disable_short_link(self, short_code: str) -> bool:
        """Cache-Aside 写策略：先在数据库标记失效，再删除缓存 Key！"""
        updated = self._storage.deactivate(short_code)
        if updated:
            self._cache.delete(self._cache_key(short_code))
        return updated

    def warmup_recent_links(self, limit: int = 50) -> int:
        """系统启动缓存预热：将近期活跃短链批量加载进 Redis（带错峰随机 TTL）。"""
        records = self._storage.list_recent_active(limit=limit)
        now = datetime.now(UTC)
        warmed = 0
        for rec in records:
            if rec.expires_at is not None and rec.expires_at <= now:
                continue
            self._cache.set(self._cache_key(rec.short_code), rec.original_url, ttl_sec=self._random_ttl())
            warmed += 1
        return warmed

    def get_top_links(self, top_n: int = 5) -> list[tuple[str, int]]:
        """从 Redis ZSet 秒级获取点击量 Top-N 热门短链。"""
        pairs = self._cache.zrevrange_withscores(RANK_KEY, 0, max(0, top_n - 1))
        return [(code, int(score)) for code, score in pairs]
