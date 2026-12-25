"""业务服务模块：演示包内推荐使用绝对导入（也可使用显式相对导入）。"""

from __future__ import annotations

from decimal import Decimal

# 推荐的绝对导入：从顶级包名 mini_shop 开始写，清晰无歧义
from mini_shop.pricing import calc_discounted_price


def quote_order(sku: str, unit_price: Decimal, quantity: int, *, is_vip: bool = False) -> dict[str, str]:
    discount = Decimal("0.85") if is_vip else Decimal("1.00")
    total = calc_discounted_price(unit_price, quantity, discount)
    return {
        "sku": sku,
        "quantity": str(quantity),
        "total": f"{total:.2f} CNY",
    }
