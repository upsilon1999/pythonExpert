"""底层的价格计算模块。"""

from __future__ import annotations

from decimal import Decimal


def calc_discounted_price(unit_price: Decimal, quantity: int, discount: Decimal) -> Decimal:
    if quantity <= 0:
        raise ValueError("商品数量必须大于 0")
    return (unit_price * quantity * discount).quantize(Decimal("0.01"))
