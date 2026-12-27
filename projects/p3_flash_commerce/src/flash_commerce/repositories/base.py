"""P3 仓储层与 Token 吊销黑名单抽象协议（依赖倒置）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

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
