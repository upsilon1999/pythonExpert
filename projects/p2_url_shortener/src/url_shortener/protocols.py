"""存储层与缓存层抽象协议（Protocol 解耦，呼应 M02-L05 组合优于继承原则）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class ShortLinkRecord:
    """短链映射实体记录。"""

    id: int
    short_code: str
    original_url: str
    url_hash: str
    is_active: bool = True
    expires_at: datetime | None = None
    click_count: int = 0


class StorageBackend(Protocol):
    """持久层存储协议（可无缝切换 InMemoryStorage / PostgresStorage / M05 AsyncSQLAlchemy）。"""

    db_read_count: int

    def find_active_by_hash(self, url_hash: str) -> ShortLinkRecord | None: ...

    def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
    ) -> ShortLinkRecord: ...

    def get_by_code(self, short_code: str) -> ShortLinkRecord | None: ...

    def deactivate(self, short_code: str) -> bool: ...

    def list_recent_active(self, limit: int = 100) -> list[ShortLinkRecord]: ...


class CacheBackend(Protocol):
    """缓存层协议（支持 KV 读写删 + ZSet 实时点击排行）。"""

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str, *, ttl_sec: int) -> None: ...

    def delete(self, *keys: str) -> None: ...

    def zincrby(self, key: str, amount: float, member: str) -> float: ...

    def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]: ...
