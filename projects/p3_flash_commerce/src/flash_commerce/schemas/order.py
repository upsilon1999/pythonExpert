"""订单下单与查询接口 Pydantic v2 契约。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from flash_commerce.models.order import OrderStatus


class OrderItemCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(..., ge=1)
    quantity: int = Field(..., ge=1, le=99)


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[OrderItemCreateRequest] = Field(..., min_length=1, max_length=20)


class OrderItemPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name_snapshot: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal


class OrderPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_no: str
    user_id: int
    status: OrderStatus
    total_amount: Decimal
    items: list[OrderItemPublic]
    created_at: datetime
    updated_at: datetime
