"""商品与库存接口 Pydantic v2 契约（强制 Decimal 精度，拒绝 float 金额误差）。"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sku: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    price: Decimal = Field(..., gt=Decimal("0"), max_digits=10, decimal_places=2)
    stock: int = Field(..., ge=0, le=1_000_000)


class ProductStockAdjustRequest(BaseModel):
    """库存增量调整（正数=补货入库，负数=人工核销；禁止传 0）。"""

    model_config = ConfigDict(extra="forbid")

    delta: int = Field(..., ge=-100_000, le=100_000, description="库存变化量（正数补货，负数扣减）")

    @field_validator("delta")
    @classmethod
    def validate_non_zero(cls, value: int) -> int:
        if value == 0:
            raise ValueError("库存变化量 delta 不能为 0")
        return value


class ProductPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    description: str
    price: Decimal
    stock: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
