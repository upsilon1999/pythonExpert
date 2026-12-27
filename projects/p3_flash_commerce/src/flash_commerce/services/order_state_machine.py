"""订单有限状态机（FSM）：集中声明合法状态转移图，杜绝散落的 if/else 乱改状态。"""

from __future__ import annotations

from flash_commerce.core.exceptions import InvalidOrderStateError
from flash_commerce.models.order import OrderStatus

ORDER_ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.PAID, OrderStatus.CANCELLED}),
    OrderStatus.PAID: frozenset({OrderStatus.SHIPPED}),
    OrderStatus.SHIPPED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.COMPLETED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


def assert_can_transition(
    *,
    order_no: str,
    current: OrderStatus,
    target: OrderStatus,
) -> None:
    """校验订单状态能否从 current 合法转移至 target；否则抛出 409 InvalidOrderStateError。"""
    allowed = ORDER_ALLOWED_TRANSITIONS[current]
    if target not in allowed:
        allowed_text = ", ".join(sorted(s.value for s in allowed)) if allowed else "无（已达终态）"
        raise InvalidOrderStateError(
            f"订单 {order_no} 不允许从 '{current.value}' 流转至 '{target.value}' "
            f"（当前状态仅允许流转至：{allowed_text}）"
        )
