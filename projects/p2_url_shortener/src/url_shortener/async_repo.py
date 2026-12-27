"""P2 v1.0.0 异步持久层与异步缓存层（SQLAlchemy 2.0 Async + redis.asyncio + 内存测试实现）。"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy import desc, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from url_shortener.base62 import encode_base62
from url_shortener.orm_models import ShortLink


@dataclass(slots=True)
class ShortLinkDTO:
    """跨 Repository / Service / Router 流转的纯短链数据对象。"""

    id: int
    short_code: str
    original_url: str
    url_hash: str
    is_active: bool
    expires_at: datetime | None
    click_count: int
    description: str | None
    created_at: datetime


class AsyncLinkRepositoryProtocol(Protocol):
    async def find_active_by_hash(self, url_hash: str) -> ShortLinkDTO | None: ...

    async def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
        description: str | None = None,
    ) -> ShortLinkDTO: ...

    async def get_by_code(self, short_code: str) -> ShortLinkDTO | None: ...

    async def deactivate(self, short_code: str) -> bool: ...


class AsyncCacheProtocol(Protocol):
    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, *, ttl_sec: int) -> None: ...

    async def delete(self, *keys: str) -> None: ...

    async def zincrby(self, key: str, amount: float, member: str) -> float: ...

    async def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]: ...


# ==============================================================================
# 1. 生产实现：SQLAlchemy 2.0 Async + PostgreSQL 16
# ==============================================================================
class SqlAlchemyShortLinkRepository:
    """基于 SQLAlchemy 2.0 AsyncSession 的 PostgreSQL 16 异步短链仓储。"""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_dto(row: ShortLink) -> ShortLinkDTO:
        return ShortLinkDTO(
            id=row.id,
            short_code=row.short_code,
            original_url=row.original_url,
            url_hash=row.url_hash,
            is_active=row.is_active,
            expires_at=row.expires_at,
            click_count=row.click_count,
            description=row.description,
            created_at=row.created_at,
        )

    async def find_active_by_hash(self, url_hash: str) -> ShortLinkDTO | None:
        now = datetime.now(UTC)
        stmt = (
            select(ShortLink)
            .where(
                ShortLink.url_hash == url_hash,
                ShortLink.is_active.is_(True),
                or_(ShortLink.expires_at.is_(None), ShortLink.expires_at > now),
            )
            .order_by(desc(ShortLink.id))
            .limit(1)
        )
        row = await self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    async def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
        description: str | None = None,
    ) -> ShortLinkDTO:
        # 单事务原子创建：先 flush 拿到数据库全局唯一自增 ID，再 Base62 编码回填短码，最后统一 commit！
        placeholder = f"_t{secrets.token_hex(6)}"
        entity = ShortLink(
            short_code=placeholder,
            original_url=original_url,
            url_hash=url_hash,
            is_active=True,
            expires_at=expires_at,
            description=description,
        )
        self._session.add(entity)
        await self._session.flush()  # 发送 INSERT 并立即回填 entity.id 与 entity.created_at（尚未提交事务）
        entity.short_code = encode_base62(entity.id)
        await self._session.commit()
        return self._to_dto(entity)

    async def get_by_code(self, short_code: str) -> ShortLinkDTO | None:
        stmt = select(ShortLink).where(ShortLink.short_code == short_code)
        row = await self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    async def deactivate(self, short_code: str) -> bool:
        stmt = (
            update(ShortLink)
            .where(ShortLink.short_code == short_code, ShortLink.is_active.is_(True))
            .values(is_active=False)
        )
        result = await self._session.execute(stmt)
        await self._session.commit()
        return bool(result.rowcount and result.rowcount > 0)


# ==============================================================================
# 2. 生产实现：redis.asyncio（Redis 7 异步客户端）
# ==============================================================================
class AsyncRedisCache:
    """基于 redis.asyncio 的异步 Redis 7 缓存后端。"""

    def __init__(self, client: Any) -> None:
        self._redis = client

    async def get(self, key: str) -> str | None:
        val = await self._redis.get(key)
        return str(val) if val is not None else None

    async def set(self, key: str, value: str, *, ttl_sec: int) -> None:
        await self._redis.set(key, value, ex=ttl_sec)

    async def delete(self, *keys: str) -> None:
        if keys:
            await self._redis.unlink(*keys)

    async def zincrby(self, key: str, amount: float, member: str) -> float:
        return float(await self._redis.zincrby(key, amount, member))

    async def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]:
        pairs = await self._redis.zrevrange(key, start, end, withscores=True)
        return [(str(member), float(score)) for member, score in pairs]


# ==============================================================================
# 3. 纯内存异步测试实现（用于毫秒级零 Docker 异步集成测试）
# ==============================================================================
class InMemoryAsyncLinkRepository:
    def __init__(self) -> None:
        self._next_id = 1
        self._by_code: dict[str, ShortLinkDTO] = {}
        self.db_read_count = 0

    async def find_active_by_hash(self, url_hash: str) -> ShortLinkDTO | None:
        now = datetime.now(UTC)
        for rec in reversed(list(self._by_code.values())):
            if rec.url_hash == url_hash and rec.is_active:
                if rec.expires_at is None or rec.expires_at > now:
                    return rec
        return None

    async def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
        description: str | None = None,
    ) -> ShortLinkDTO:
        new_id = self._next_id
        self._next_id += 1
        code = encode_base62(new_id)
        dto = ShortLinkDTO(
            id=new_id,
            short_code=code,
            original_url=original_url,
            url_hash=url_hash,
            is_active=True,
            expires_at=expires_at,
            click_count=0,
            description=description,
            created_at=datetime.now(UTC),
        )
        self._by_code[code] = dto
        return dto

    async def get_by_code(self, short_code: str) -> ShortLinkDTO | None:
        self.db_read_count += 1
        return self._by_code.get(short_code)

    async def deactivate(self, short_code: str) -> bool:
        rec = self._by_code.get(short_code)
        if rec is None or not rec.is_active:
            return False
        rec.is_active = False
        return True


class InMemoryAsyncCache:
    def __init__(self) -> None:
        self._kv: dict[str, tuple[str, float]] = {}
        self._zsets: dict[str, dict[str, float]] = {}

    async def get(self, key: str) -> str | None:
        item = self._kv.get(key)
        if item is None:
            return None
        val, expire_at = item
        if time.monotonic() >= expire_at:
            del self._kv[key]
            return None
        return val

    async def set(self, key: str, value: str, *, ttl_sec: int) -> None:
        self._kv[key] = (value, time.monotonic() + ttl_sec)

    async def delete(self, *keys: str) -> None:
        for k in keys:
            self._kv.pop(k, None)

    async def zincrby(self, key: str, amount: float, member: str) -> float:
        board = self._zsets.setdefault(key, {})
        board[member] = board.get(member, 0.0) + amount
        return board[member]

    async def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]:
        board = self._zsets.get(key, {})
        ordered = sorted(board.items(), key=lambda kv: (-kv[1], kv[0]))
        return ordered[start : end + 1]
