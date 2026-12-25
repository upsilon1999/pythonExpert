"""
M02-L05 Demo 1：类与实例、self 本质、类属性串改陷阱与 @property 封装

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\oop_basics_and_class_attr_trap.py
"""

from __future__ import annotations

from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：类（蓝图）vs 实例（房子）与 @property 封装保护
# ---------------------------------------------------------------------------
class BankAccount:
    """银行账户类：演示构造初始化、封装保护（_balance）与只读属性（@property）。"""

    # 类属性（所有账户共享的常量，不可变类型放在类上很安全）
    CURRENCY: str = "CNY"

    def __init__(self, owner: str, initial_balance: Decimal = Decimal("0.00")) -> None:
        if initial_balance < Decimal("0.00"):
            raise ValueError("初始余额不能为负数")
        self.owner = owner
        # 单下划线前缀是 Python 社区约定：内部受保护属性，外部请勿直接篡改
        self._balance = initial_balance

    @property
    def balance(self) -> Decimal:
        """只读属性：外部可以像读普通属性一样写 account.balance，但不能直接赋值覆盖。"""
        return self._balance

    def deposit(self, amount: Decimal) -> None:
        if amount <= Decimal("0.00"):
            raise ValueError("存款金额必须大于 0")
        self._balance += amount

    def withdraw(self, amount: Decimal) -> None:
        if amount <= Decimal("0.00"):
            raise ValueError("取款金额必须大于 0")
        if amount > self._balance:
            raise ValueError(f"余额不足：当前 {self._balance}，尝试取款 {amount}")
        self._balance -= amount


def demo_class_instance_and_encapsulation() -> None:
    section("实验 1：类与实例、self 真相与 @property 封装防乱改")

    alice = BankAccount("Alice", Decimal("100.00"))
    bob = BankAccount("Bob", Decimal("50.00"))

    # self 的真相：alice.deposit(30) 等价于 BankAccount.deposit(alice, 30)
    alice.deposit(Decimal("30.00"))
    BankAccount.withdraw(bob, Decimal("20.00"))

    print(f"Alice 余额: {alice.balance} {alice.CURRENCY}")
    print(f"Bob   余额: {bob.balance} {bob.CURRENCY}")
    assert alice.balance == Decimal("130.00")
    assert bob.balance == Decimal("30.00")

    # 尝试绕过业务逻辑直接修改只读属性 -> 触发 AttributeError
    try:
        alice.balance = Decimal("999999.00")  # type: ignore[misc]
    except AttributeError as err:
        print("直接篡改只读 balance 被拦截:", repr(err))

    # 尝试超额取款 -> 被业务方法拦截
    try:
        bob.withdraw(Decimal("100.00"))
    except ValueError as err:
        print("超额取款被业务规则拦截:", repr(err))


# ---------------------------------------------------------------------------
# 实验 2（高危陷阱）：可变类属性导致“跨实例数据串改”
# ---------------------------------------------------------------------------
class ShoppingCartBuggy:
    """反面教材：把可变列表 [] 写成类属性，所有顾客的购物车竟共用同一个列表！"""

    items: list[str] = []  # 危险！定义在类体上，全类共享一份！

    def __init__(self, owner: str) -> None:
        self.owner = owner

    def add(self, sku: str) -> None:
        self.items.append(sku)


class ShoppingCartSafe:
    """正确写法：每个实例独享的可变状态，必须在 __init__ 里挂到 self 上！"""

    def __init__(self, owner: str) -> None:
        self.owner = owner
        self.items: list[str] = []  # 每次实例化都会新建独立列表


def demo_class_attribute_trap() -> None:
    section("实验 2（高危陷阱）：可变类属性引发跨实例串改 vs __init__ 正解")

    cart_a = ShoppingCartBuggy("Alice")
    cart_b = ShoppingCartBuggy("Bob")
    cart_a.add("机械键盘")
    cart_b.add("降噪耳机")

    print(f"[Buggy] Alice 购物车: {cart_a.items} (id={id(cart_a.items)})")
    print(f"[Buggy] Bob   购物车: {cart_b.items} (id={id(cart_b.items)})")
    print("[Buggy] 两人竟共享同一个列表:", cart_a.items is cart_b.items)
    assert cart_a.items is cart_b.items

    safe_a = ShoppingCartSafe("Alice")
    safe_b = ShoppingCartSafe("Bob")
    safe_a.items.append("机械键盘")
    safe_b.items.append("降噪耳机")

    print(f"[Safe ] Alice 购物车: {safe_a.items} (id={id(safe_a.items)})")
    print(f"[Safe ] Bob   购物车: {safe_b.items} (id={id(safe_b.items)})")
    assert safe_a.items == ["机械键盘"]
    assert safe_b.items == ["降噪耳机"]
    assert safe_a.items is not safe_b.items


if __name__ == "__main__":
    demo_class_instance_and_encapsulation()
    demo_class_attribute_trap()
    print("\n[OK] Demo 1 全部实验与断言通过！")
