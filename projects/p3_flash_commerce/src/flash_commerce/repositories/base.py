"""P3 仓储层与 Token 吊销黑名单抽象协议（依赖倒置）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Protocol

from flash_commerce.models.order import OrderStatus


@dataclass(slots=True)
class UserDTO:
    """跨层传递的用户纯数据对象。"""

    id: int
    username: str
    email: str
    password_hash: str
    role: str
    is_active: bool
    created_at: datetime


@dataclass(slots=True)
class ProductDTO:
    """跨层传递的商品纯数据对象。"""

    id: int
    sku: str
    name: str
    description: str
    price: Decimal
    stock: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(slots=True)
class OrderItemDTO:
    """跨层传递的订单明细纯数据对象（含下单瞬间的商品名称与单价快照）。"""

    id: int
    product_id: int
    product_name_snapshot: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal


@dataclass(slots=True)
class OrderDTO:
    """跨层传递的订单聚合纯数据对象。"""

    id: int
    order_no: str
    user_id: int
    status: OrderStatus
    total_amount: Decimal
    items: list[OrderItemDTO]
    created_at: datetime
    updated_at: datetime


class AsyncUserRepositoryProtocol(Protocol):
    async def get_by_id(self, user_id: int) -> UserDTO | None: ...

    async def get_by_username(self, username: str) -> UserDTO | None: ...

    async def get_by_email(self, email: str) -> UserDTO | None: ...

    async def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        role: str,
    ) -> UserDTO: ...


class TokenBlacklistProtocol(Protocol):
    """Refresh Token 吊销黑名单协议（生产用 Redis SET EX 自动过期，测试用内存集合）。"""

    async def revoke(self, jti: str, *, ttl_sec: int) -> None: ...

    async def is_revoked(self, jti: str) -> bool: ...


class CacheLookupStatus(StrEnum):
    """缓存查询三态结果：命中真实对象 / 命中防穿透空占位符 / 未命中。"""

    HIT = "hit"
    NULL_HIT = "null_hit"
    MISS = "miss"


@dataclass(slots=True)
class ProductCacheLookupResult:
    status: CacheLookupStatus
    product: ProductDTO | None = None


class ProductCacheProtocol(Protocol):
    """商品详情缓存与分布式互斥重建锁协议（生产 Redis 7 / 单测纯内存）。"""

    async def get_product(self, product_id: int) -> ProductCacheLookupResult: ...

    async def set_product(self, product: ProductDTO, *, ttl_sec: int) -> None: ...

    async def set_null(self, product_id: int, *, ttl_sec: int) -> None: ...

    async def delete_product(self, product_id: int) -> None: ...

    async def acquire_rebuild_lock(self, product_id: int, *, token: str, ttl_ms: int) -> bool: ...

    async def release_rebuild_lock(self, product_id: int, *, token: str) -> None: ...


class FlashDeductStatus(StrEnum):
    """Redis Lua 秒杀原子预扣库存返回状态。"""

    OK = "ok"
    NOT_ACTIVE = "not_active"
    DUPLICATE_BUYER = "duplicate_buyer"
    INSUFFICIENT_STOCK = "insufficient_stock"


@dataclass(slots=True)
class FlashDeductResult:
    status: FlashDeductStatus
    remaining_stock: int | None = None


class FlashSaleStoreProtocol(Protocol):
    """秒杀库存预热、Lua 原子预扣与异常回滚协议（生产 Redis 7 / 单测纯内存）。"""

    async def preload_stock(
        self, product_id: int, *, stock: int, ttl_sec: int = 86400
    ) -> None: ...

    async def try_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> FlashDeductResult: ...

    async def rollback_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> None: ...

    async def get_remaining_stock(self, product_id: int) -> int | None: ...


class IdempotencyClaimStatus(StrEnum):
    """Idempotency-Key 幂等占位四态结果。"""

    ACQUIRED = "acquired"
    REPLAY = "replay"
    IN_PROGRESS = "in_progress"
    FINGERPRINT_MISMATCH = "fingerprint_mismatch"


@dataclass(slots=True)
class IdempotencyClaimResult:
    status: IdempotencyClaimStatus
    cached_body: dict[str, Any] | None = None


class IdempotencyStoreProtocol(Protocol):
    """API 接口幂等键存储协议（生产 Redis 7 SET NX EX / 单测纯内存）。"""

    async def claim(
        self, *, scope_key: str, fingerprint: str, ttl_sec: int = 86400
    ) -> IdempotencyClaimResult: ...

    async def complete(
        self,
        *,
        scope_key: str,
        fingerprint: str,
        response_body: dict[str, Any],
        ttl_sec: int = 86400,
    ) -> None: ...

    async def release(self, *, scope_key: str) -> None: ...


@dataclass(slots=True)
class RateLimitDecision:
    """令牌桶限流裁决结果（含剩余配额与建议重试等待毫秒数）。"""

    allowed: bool
    limit: int
    remaining: int
    retry_after_ms: int


class RateLimiterProtocol(Protocol):
    """分布式限流器协议（生产 Redis 7 + Lua 令牌桶 / 单测纯内存）。"""

    async def allow(
        self,
        *,
        bucket_key: str,
        capacity: int,
        refill_rate: float,
        requested: int = 1,
    ) -> RateLimitDecision: ...


class AsyncProductRepositoryProtocol(Protocol):
    async def get_by_id(self, product_id: int) -> ProductDTO | None: ...

    async def get_by_sku(self, sku: str) -> ProductDTO | None: ...

    async def create_product(
        self,
        *,
        sku: str,
        name: str,
        description: str,
        price: Decimal,
        stock: int,
    ) -> ProductDTO: ...

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO: ...

    async def list_cursor(
        self,
        *,
        cursor_id: int | None,
        limit: int,
        active_only: bool = True,
    ) -> tuple[list[ProductDTO], bool]: ...


class AsyncOrderRepositoryProtocol(Protocol):
    async def get_by_id(self, order_id: int) -> OrderDTO | None: ...

    async def list_by_user_cursor(
        self,
        *,
        user_id: int,
        cursor_id: int | None,
        limit: int,
    ) -> tuple[list[OrderDTO], bool]: ...

    async def create_order_with_stock_deduction(
        self,
        *,
        user_id: int,
        order_no: str,
        items_by_product_id: list[tuple[int, int]],
    ) -> OrderDTO: ...

    async def transition_status(
        self,
        *,
        order_id: int,
        target_status: OrderStatus,
        restore_stock: bool = False,
    ) -> OrderDTO: ...
