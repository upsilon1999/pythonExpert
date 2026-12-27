"""SQLAlchemy 2.0 领域 ORM 模型包（集中导出以便 Alembic autogenerate 扫描全部元数据）。"""

from __future__ import annotations

from flash_commerce.models.order import Order, OrderItem, OrderStatus
from flash_commerce.models.outbox import OutboxEvent, OutboxEventStatus
from flash_commerce.models.product import Product
from flash_commerce.models.user import Base, User, UserRole

__all__ = [
    "Base",
    "Order",
    "OrderItem",
    "OrderStatus",
    "OutboxEvent",
    "OutboxEventStatus",
    "Product",
    "User",
    "UserRole",
]
