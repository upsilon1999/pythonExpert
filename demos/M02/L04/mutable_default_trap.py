"""
M02-L04 Demo 2（核心 L2）：可变默认参数陷阱（def f(x=[]) 幽灵数据污染）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\mutable_default_trap.py
"""

from __future__ import annotations

import time
from datetime import datetime


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1（反面教材）：在默认参数里直接写可变容器 []
# ---------------------------------------------------------------------------
def add_to_cart_buggy(item: str, cart: list[str] = []) -> list[str]:  # noqa: B006
    """危险写法：默认参数 [] 在 def 定义时只创建一次，所有不传 cart 的调用共享它！"""
    cart.append(item)
    return cart


def demo_mutable_default_disaster() -> None:
    section("实验 1（事故复现）：三个独立用户竟然共用同一辆购物车")

    print("调用前 __defaults__:", add_to_cart_buggy.__defaults__)

    alice_cart = add_to_cart_buggy("机械键盘")
    print(
        f"第 1 次调用（Alice）: 返回={alice_cart}, "
        f"id={id(alice_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    bob_cart = add_to_cart_buggy("降噪耳机")
    print(
        f"第 2 次调用（Bob）  : 返回={bob_cart}, "
        f"id={id(bob_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    charlie_cart = add_to_cart_buggy("人体工学椅")
    print(
        f"第 3 次调用（Charlie）: 返回={charlie_cart}, "
        f"id={id(charlie_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    # 铁证：三位用户的购物车引用的是内存里同一个 list 对象！
    assert alice_cart is bob_cart is charlie_cart
    assert len(alice_cart) == 3
    print("事故结论：alice_cart is bob_cart is charlie_cart =", alice_cart is bob_cart is charlie_cart)


# ---------------------------------------------------------------------------
# 实验 2（更隐蔽的同类坑）：默认参数写函数调用，时间永远“冻结”在定义那一刻
# ---------------------------------------------------------------------------
def create_event_buggy(
    name: str,
    created_at: str = datetime.now().strftime("%H:%M:%S.%f"),
) -> dict[str, str]:
    """危险写法：datetime.now() 只在模块加载执行 def 时算了一次，后续永远不变！"""
    return {"name": name, "created_at": created_at}


def demo_frozen_timestamp_trap() -> None:
    section("实验 2（隐蔽同类坑）：默认时间戳被永远冻结在 def 执行瞬间")

    e1 = create_event_buggy("user_login")
    time.sleep(0.05)  # 故意等待 50 毫秒
    e2 = create_event_buggy("user_logout")

    print("事件 1:", e1)
    print("事件 2:", e2)
    print("两次间隔 50ms，时间戳居然完全相同:", e1["created_at"] == e2["created_at"])
    assert e1["created_at"] == e2["created_at"]


# ---------------------------------------------------------------------------
# 实验 3（工业标准解法）：None 哨兵模式（Sentinel Pattern）
# ---------------------------------------------------------------------------
def add_to_cart_safe(item: str, cart: list[str] | None = None) -> list[str]:
    """正确写法：默认值用不可变的 None，每次调用时按需创建全新列表。"""
    if cart is None:
        cart = []
    cart.append(item)
    return cart


def create_event_safe(name: str, created_at: str | None = None) -> dict[str, str]:
    """正确写法：未传入时间时，在函数体内部（每次调用期）实时获取当前时间。"""
    if created_at is None:
        created_at = datetime.now().strftime("%H:%M:%S.%f")
    return {"name": name, "created_at": created_at}


def demo_none_sentinel_fix() -> None:
    section("实验 3（标准修复）：None 哨兵模式彻底隔离每次调用")

    alice_cart = add_to_cart_safe("机械键盘")
    bob_cart = add_to_cart_safe("降噪耳机")
    charlie_cart = add_to_cart_safe("人体工学椅")

    print(f"Alice   : {alice_cart}, id={id(alice_cart)}")
    print(f"Bob     : {bob_cart}, id={id(bob_cart)}")
    print(f"Charlie : {charlie_cart}, id={id(charlie_cart)}")
    print("调用后 __defaults__ 始终干净:", add_to_cart_safe.__defaults__)

    assert alice_cart == ["机械键盘"]
    assert bob_cart == ["降噪耳机"]
    assert charlie_cart == ["人体工学椅"]
    assert alice_cart is not bob_cart and bob_cart is not charlie_cart
    assert add_to_cart_safe.__defaults__ == (None,)

    # 同时验证时间戳修复版
    e1 = create_event_safe("user_login")
    time.sleep(0.05)
    e2 = create_event_safe("user_logout")
    print("修复后事件 1:", e1)
    print("修复后事件 2:", e2)
    assert e1["created_at"] != e2["created_at"]


if __name__ == "__main__":
    demo_mutable_default_disaster()
    demo_frozen_timestamp_trap()
    demo_none_sentinel_fix()
    print("\n[OK] Demo 2 全部实验与断言通过！")
