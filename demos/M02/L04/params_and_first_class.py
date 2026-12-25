"""
M02-L04 Demo 1：参数传递全景、解包与一等函数 / lambda 边界

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\params_and_first_class.py
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：位置参数、关键字参数、默认值与仅限关键字参数（*）
# ---------------------------------------------------------------------------
def transfer_money(
    from_user: str,
    to_user: str,
    *,
    amount: Decimal,
    currency: str = "CNY",
    remark: str = "",
) -> dict[str, str]:
    """
    演示“*”之后的仅限关键字参数（Keyword-Only Arguments）：
    调用方必须显式写出 amount=...，彻底杜绝把金额、币种、备注传反的线上事故。
    """
    return {
        "from": from_user,
        "to": to_user,
        "amount": f"{amount:.2f} {currency}",
        "remark": remark or "(无备注)",
    }


def demo_parameters_and_keyword_only() -> None:
    section("实验 1：位置/关键字参数与 '*' 强制关键字防传反")

    # 正确调用：前两个按位置传，'*' 之后必须按关键字传
    receipt = transfer_money(
        "alice",
        "bob",
        amount=Decimal("199.50"),
        remark="聚餐AA",
    )
    print("正常转账回执:", receipt)

    # 故意把 amount 当成位置参数传入，验证 Python 会直接拦截
    try:
        transfer_money("alice", "bob", Decimal("199.50"))  # type: ignore[misc]
    except TypeError as err:
        print("违规按位置传 amount 被拦截:", repr(err))


# ---------------------------------------------------------------------------
# 实验 2：*args / **kwargs 打包收集 与 调用时解包
# ---------------------------------------------------------------------------
def build_audit_log(action: str, *targets: str, **metadata: object) -> dict[str, object]:
    """
    *targets 把多余的位置参数打包成一个 tuple（元组）；
    **metadata 把多余的关键字参数打包成一个 dict（字典）。
    """
    return {
        "action": action,
        "targets": targets,
        "targets_type": type(targets).__name__,
        "metadata": metadata,
        "metadata_type": type(metadata).__name__,
    }


def demo_args_kwargs_and_unpacking() -> None:
    section("实验 2：*args / **kwargs 收集与解包转发")

    # 1) 直接传入不定数量参数
    log1 = build_audit_log(
        "DELETE_ORDERS",
        "ORD-1001",
        "ORD-1002",
        "ORD-1003",
        operator="admin_01",
        ip="10.0.0.12",
    )
    print("打包收集结果:", log1)
    assert log1["targets"] == ("ORD-1001", "ORD-1002", "ORD-1003")
    assert log1["targets_type"] == "tuple"
    assert log1["metadata_type"] == "dict"

    # 2) 调用时使用 * 与 ** 把现有容器解包展开传给函数
    order_ids = ["ORD-2001", "ORD-2002"]
    extra_context: dict[str, object] = {"operator": "ops_02", "reason": "timeout"}
    log2 = build_audit_log("CANCEL_ORDERS", *order_ids, **extra_context)
    print("容器解包传入:", log2)
    assert log2["targets"] == ("ORD-2001", "ORD-2002")
    assert log2["metadata"] == {"operator": "ops_02", "reason": "timeout"}


# ---------------------------------------------------------------------------
# 实验 3：一等函数（First-Class Function）与策略路由表
# ---------------------------------------------------------------------------
def discount_normal(price: Decimal) -> Decimal:
    return price


def discount_vip(price: Decimal) -> Decimal:
    return (price * Decimal("0.85")).quantize(Decimal("0.01"))


def discount_flash(price: Decimal) -> Decimal:
    return max(price - Decimal("30.00"), Decimal("0.00"))


# 函数本身就是普通对象：不加括号时是“函数对象引用”，可以直接存进字典！
DISCOUNT_STRATEGIES: dict[str, Callable[[Decimal], Decimal]] = {
    "normal": discount_normal,
    "vip": discount_vip,
    "flash": discount_flash,
}


def apply_pricing(
    price: Decimal,
    strategy_fn: Callable[[Decimal], Decimal],
) -> Decimal:
    """高阶函数：接收另一个函数作为参数并调用它。"""
    return strategy_fn(price)


def demo_first_class_functions() -> None:
    section("实验 3：一等函数——函数也是对象（策略路由表）")

    # 关键区别：discount_vip 是函数对象本身；discount_vip(Decimal("100")) 是调用后的返回值
    fn_ref = discount_vip
    print("函数对象本身:", fn_ref, "| 名称:", fn_ref.__name__, "| 类型:", type(fn_ref).__name__)
    print("调用函数对象:", fn_ref(Decimal("100.00")))

    raw_price = Decimal("200.00")
    for level in ("normal", "vip", "flash"):
        strategy = DISCOUNT_STRATEGIES[level]
        final_price = apply_pricing(raw_price, strategy)
        print(f"  策略={level:<6} -> 原价 {raw_price} -> 折后 {final_price}")

    assert apply_pricing(Decimal("200.00"), DISCOUNT_STRATEGIES["vip"]) == Decimal("170.00")
    assert apply_pricing(Decimal("200.00"), DISCOUNT_STRATEGIES["flash"]) == Decimal("170.00")


# ---------------------------------------------------------------------------
# 实验 4：lambda 匿名函数的最佳舞台与合理边界
# ---------------------------------------------------------------------------
def demo_lambda_boundary() -> None:
    section("实验 4：lambda 的最佳舞台（排序 key）与合理边界")

    orders = [
        {"order_id": "ORD-01", "amount": Decimal("89.00"), "priority": 2},
        {"order_id": "ORD-02", "amount": Decimal("450.00"), "priority": 1},
        {"order_id": "ORD-03", "amount": Decimal("120.00"), "priority": 1},
    ]

    # 合理用法：简短、一次性、无需复用的排序提取器
    by_amount_desc = sorted(orders, key=lambda o: o["amount"], reverse=True)
    print("按金额降序:", [(o["order_id"], str(o["amount"])) for o in by_amount_desc])

    # 多字段排序：先按 priority 升序，同优先级再按 amount 降序
    by_priority_then_amount = sorted(
        orders,
        key=lambda o: (o["priority"], -o["amount"]),
    )
    print(
        "按优先级升序 + 金额降序:",
        [(o["order_id"], o["priority"], str(o["amount"])) for o in by_priority_then_amount],
    )

    assert [o["order_id"] for o in by_amount_desc] == ["ORD-02", "ORD-03", "ORD-01"]
    assert [o["order_id"] for o in by_priority_then_amount] == ["ORD-02", "ORD-03", "ORD-01"]
    print("\n工程边界提示：超过 1 行或需要复用的逻辑，一律用 def 具名函数，绝不硬塞 lambda！")


if __name__ == "__main__":
    demo_parameters_and_keyword_only()
    demo_args_kwargs_and_unpacking()
    demo_first_class_functions()
    demo_lambda_boundary()
    print("\n[OK] Demo 1 全部实验与断言通过！")
