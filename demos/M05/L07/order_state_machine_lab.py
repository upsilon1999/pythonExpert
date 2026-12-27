"""M05-L07 L2 最小化实验：订单有限状态机（FSM）——为什么绝不能靠散落的 if/else 直接改状态？

运行命令（Windows 11 PowerShell，零外部依赖秒跑）：
    python .\demos\M05\L07\order_state_machine_lab.py

实验内容：
    1. 反面教材（无状态机保护）：买家刚取消待支付订单（库存已回补），迟到的支付回调直接
       `order.status = "paid"`，强行把已取消订单“复活”成已支付，酿成资损事故！
    2. 工业标准（声明式状态转移表 FSM）：通过 `ALLOWED_TRANSITIONS` 有向图严格限定每一条
       合法边，任何非法跳变（CANCELLED -> PAID、PENDING -> SHIPPED 等）在领域层被瞬间拦截！
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class OrderStatus(StrEnum):
    """电商核心订单生命周期 5 大状态。"""

    PENDING = "pending"      # 待支付（下单刚锁库存）
    PAID = "paid"            # 已支付（等待仓库发货）
    SHIPPED = "shipped"      # 已发货（物流运输中）
    COMPLETED = "completed"  # 已完成（买家确认收货，终态）
    CANCELLED = "cancelled"  # 已取消（库存已回补，终态）


# 声明式有向图：Key = 当前状态，Value = 允许流转到的目标状态集合
ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.PAID, OrderStatus.CANCELLED}),
    OrderStatus.PAID: frozenset({OrderStatus.SHIPPED}),
    OrderStatus.SHIPPED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.COMPLETED: frozenset(),  # 终态：不允许再流转到任何状态
    OrderStatus.CANCELLED: frozenset(),  # 终态：绝对禁止被迟到回调“起死回生”！
}


class InvalidOrderStateError(Exception):
    """订单非法状态转移异常。"""


@dataclass
class NaiveOrder:
    """反面教材：没有任何状态机守卫，谁都可以随意覆写 status 字符串。"""

    order_no: str
    status: str = "pending"
    stock_restored: bool = False


@dataclass
class SafeOrder:
    """工业标准：所有状态修改必须经过统一的 transition_to() 状态机守卫。"""

    order_no: str
    status: OrderStatus = OrderStatus.PENDING

    def transition_to(self, target: OrderStatus) -> None:
        allowed = ALLOWED_TRANSITIONS[self.status]
        if target not in allowed:
            allowed_names = sorted(s.value for s in allowed)
            raise InvalidOrderStateError(
                f"订单 {self.order_no} 非法状态转移：{self.status.value} -> {target.value} "
                f"（当前状态仅允许流转至：{allowed_names or '无，已达终态'}）"
            )
        old = self.status
        self.status = target
        print(f"  [FSM 放行] 订单 {self.order_no}: {old.value} -> {target.value}")


def demo_naive_disaster() -> None:
    print("=" * 72)
    print("实验一（反面教材）：无状态机守卫导致的“已取消订单被支付复活”资损事故")
    print("=" * 72)
    order = NaiveOrder(order_no="ORD-BAD-001")
    # 1. 买家在 14:59 点击取消订单，系统把库存退回商品池
    order.status = "cancelled"
    order.stock_restored = True
    print(f"  [14:59] 买家取消订单 -> status={order.status}, stock_restored={order.stock_restored}")

    # 2. 15:00 第三方支付网关迟到 2 秒发来支付成功回调，天真代码直接赋值
    order.status = "paid"
    print(
        f"  [15:00] 迟到支付回调覆盖状态 -> status={order.status}, "
        f"stock_restored={order.stock_restored}  <-- 严重事故：库存已退回，订单却变成已支付！"
    )
    print()


def demo_fsm_protection() -> None:
    print("=" * 72)
    print("实验二（工业标准）：有限状态机（FSM）精准放行合法路径 & 拦截一切非法跳变")
    print("=" * 72)

    # 场景 A：正常履约主链路
    print("[场景 A] 正常电商履约全链路：")
    o1 = SafeOrder(order_no="ORD-OK-001")
    o1.transition_to(OrderStatus.PAID)
    o1.transition_to(OrderStatus.SHIPPED)
    o1.transition_to(OrderStatus.COMPLETED)

    # 场景 B：拦截三大高频非法跳变
    print("\n[场景 B] 高危非法跳变拦截演练：")
    o2 = SafeOrder(order_no="ORD-CANCEL-002")
    o2.transition_to(OrderStatus.CANCELLED)

    illegal_cases: list[tuple[SafeOrder, OrderStatus, str]] = [
        (o2, OrderStatus.PAID, "已取消订单收到迟到支付回调"),
        (SafeOrder(order_no="ORD-SKIP-003"), OrderStatus.SHIPPED, "未支付订单跳过支付直接发货"),
        (o1, OrderStatus.CANCELLED, "已完成订单试图直接取消"),
    ]
    for target_order, next_status, desc in illegal_cases:
        try:
            target_order.transition_to(next_status)
        except InvalidOrderStateError as exc:
            print(f"  [FSM 拦截成功] ({desc}) -> {exc}")


if __name__ == "__main__":
    demo_naive_disaster()
    demo_fsm_protection()
