"""
M02-L05 Demo 2（核心 L2）：魔术方法（__repr__/__eq__/__hash__）与现代 @dataclass

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\dataclass_magic.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：不写魔术方法的普通类，到底有多“难用”？
# ---------------------------------------------------------------------------
class RawProduct:
    def __init__(self, sku: str, name: str, price: Decimal) -> None:
        self.sku = sku
        self.name = name
        self.price = price


def demo_raw_class_pain() -> None:
    section("实验 1：普通类不写魔术方法的两大痛点（难读 + 判等失效）")

    p1 = RawProduct("SKU-001", "机械键盘", Decimal("299.00"))
    p2 = RawProduct("SKU-001", "机械键盘", Decimal("299.00"))

    # 痛点 1：print 出来是天书般的内存地址，排查日志极其痛苦
    print("直接打印普通对象:", p1)
    # 痛点 2：默认 == 比较的是内存地址（is），字段一模一样也返回 False！
    print("字段完全相同的 p1 == p2:", p1 == p2)
    assert p1 != p2


# ---------------------------------------------------------------------------
# 实验 2：手写 __repr__ / __eq__ / __hash__ 揭开魔术方法底层真相
# ---------------------------------------------------------------------------
class MoneyManual:
    """手写三个核心魔术方法，演示对象如何支持清晰打印、值判等与集合去重。"""

    def __init__(self, amount: Decimal, currency: str = "CNY") -> None:
        self.amount = amount
        self.currency = currency

    def __repr__(self) -> str:
        return f"MoneyManual(amount={self.amount!r}, currency={self.currency!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MoneyManual):
            return NotImplemented
        return self.amount == other.amount and self.currency == other.currency

    def __hash__(self) -> int:
        # 哈希契约：如果 a == b，那么 hash(a) 必须等于 hash(b)！
        return hash((self.amount, self.currency))


def demo_manual_magic_methods() -> None:
    section("实验 2：手写 __repr__ / __eq__ / __hash__ 后的质变")

    m1 = MoneyManual(Decimal("99.00"), "CNY")
    m2 = MoneyManual(Decimal("99.00"), "CNY")
    m3 = MoneyManual(Decimal("99.00"), "USD")

    print("清晰可读的 __repr__:", m1)
    print("按值判等 m1 == m2:", m1 == m2, "| m1 == m3:", m1 == m3)
    print("可放进 set 自动去重:", {m1, m2, m3})

    assert m1 == m2
    assert m1 != m3
    assert len({m1, m2, m3}) == 2


# ---------------------------------------------------------------------------
# 实验 3：现代 Python 利器 @dataclass（告别样板代码 + frozen/slots/default_factory）
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProductKey:
    """
    不可变值对象（Value Object）：
    - frozen=True ：创建后禁止修改字段，且自动生成安全的 __hash__（可当 dict 键 / set 元素）
    - slots=True  ：取消实例动态 __dict__，显著降低内存占用并防拼错属性名
    """

    sku: str
    warehouse: str


@dataclass
class OrderDraft:
    """
    可变业务实体：
    - default_factory=list ：等价于每次实例化调用 list()，彻底规避可变默认值陷阱！
    """

    order_id: str
    user_id: str
    items: list[str] = field(default_factory=list)
    total: Decimal = Decimal("0.00")

    def add_item(self, name: str, price: Decimal) -> None:
        self.items.append(name)
        self.total += price


def demo_modern_dataclass() -> None:
    section("实验 3：现代 @dataclass（frozen 值对象 + default_factory 防坑）")

    # 1) 不可变值对象：自带 __repr__、__eq__、__hash__
    k1 = ProductKey(sku="SKU-001", warehouse="SH-01")
    k2 = ProductKey(sku="SKU-001", warehouse="SH-01")
    inventory = {k1: 120}
    print("ProductKey 打印:", k1)
    print("用等价 k2 查库存字典:", inventory[k2])
    assert k1 == k2 and inventory[k2] == 120

    # 尝试篡改 frozen 对象 -> 立即抛 FrozenInstanceError
    try:
        k1.sku = "SKU-999"  # type: ignore[misc]
    except Exception as err:
        print("篡改 frozen 对象被拦截:", type(err).__name__, "->", err)

    # 2) default_factory=list：每个订单草稿拥有独立列表，互不污染
    draft1 = OrderDraft(order_id="ORD-1", user_id="u1")
    draft2 = OrderDraft(order_id="ORD-2", user_id="u2")
    draft1.add_item("机械键盘", Decimal("299.00"))
    draft2.add_item("人体工学椅", Decimal("1299.00"))

    print("订单草稿 1:", draft1)
    print("订单草稿 2:", draft2)
    assert draft1.items == ["机械键盘"]
    assert draft2.items == ["人体工学椅"]
    assert draft1.items is not draft2.items


if __name__ == "__main__":
    demo_raw_class_pain()
    demo_manual_magic_methods()
    demo_modern_dataclass()
    print("\n[OK] Demo 2 全部实验与断言通过！")
