"""
M02-L04 Demo 3（核心 L2）：LEGB 作用域规则、UnboundLocalError 破案与纯函数思维

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\legb_scope_lab.py
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# 模块级全局变量（Global 作用域）
ENV_LABEL = "GLOBAL: production"
global_request_count = 0


# ---------------------------------------------------------------------------
# 实验 1：LEGB 四层查找顺序可视化（Local -> Enclosing -> Global -> Built-in）
# ---------------------------------------------------------------------------
def demo_legb_lookup() -> None:
    section("实验 1：LEGB 四层作用域查找顺序与就近遮蔽")

    enclosing_tag = "ENCLOSING: outer_function"

    def inner_worker() -> None:
        local_msg = "LOCAL: inner_worker"
        # 1. Local：直接命中本函数内部定义的变量
        print("命中 L (Local)    ->", local_msg)
        # 2. Enclosing：本层没有，向外层嵌套函数找
        print("命中 E (Enclosing)->", enclosing_tag)
        # 3. Global：外层函数也没有，向当前 .py 模块顶层找
        print("命中 G (Global)   ->", ENV_LABEL)
        # 4. Built-in：模块顶层也没有，最后向 Python 内置命名空间找（如 len）
        print("命中 B (Built-in) -> len('Python') =", len("Python"))

    inner_worker()

    # 演示“遮蔽（Shadowing）”：内层同名变量只遮住自己，不会改掉外层全局变量
    def shadow_demo() -> None:
        ENV_LABEL = "LOCAL: shadowed_staging"  # 这是全新的局部变量！
        print("函数内同名遮蔽    ->", ENV_LABEL)

    shadow_demo()
    print("函数外全局变量不变->", ENV_LABEL)
    assert ENV_LABEL == "GLOBAL: production"


# ---------------------------------------------------------------------------
# 实验 2（经典爆雷）：UnboundLocalError 破案现场
# ---------------------------------------------------------------------------
def buggy_increment() -> int:
    """
    看似“先读全局变量，再给它加 1”，实际会直接炸掉！
    原因：Python 在编译函数时，看到函数体里存在 `global_request_count = ...` 赋值语句，
    就会提前把 global_request_count 整函数定性为局部变量（Local）。
    于是执行到第一行读取时，这个局部变量还没被赋值，触发 UnboundLocalError！
    """
    current = global_request_count  # 这一行就会立刻报错！
    global_request_count = current + 1  # noqa: F841
    return global_request_count


def demo_unbound_local_error() -> None:
    section("实验 2（经典爆雷）：UnboundLocalError 破案现场")

    try:
        buggy_increment()
    except UnboundLocalError as err:
        print("成功复现经典报错:", repr(err))
        print("破案真相：只要函数体任何位置对某名字做了赋值，Python 在编译期就认定它是局部变量！")


# ---------------------------------------------------------------------------
# 实验 3：global 与 nonlocal 的作用差异
# ---------------------------------------------------------------------------
def increment_with_global() -> int:
    """使用 global 显式声明：我要修改模块顶层的全局变量（工程上应尽量克制）。"""
    global global_request_count
    global_request_count += 1
    return global_request_count


def make_nonlocal_counter(start: int = 0) -> Callable[[], int]:
    """使用 nonlocal 显式声明：我要修改外层嵌套函数（Enclosing）里的变量。"""
    count = start

    def next_id() -> int:
        nonlocal count
        count += 1
        return count

    return next_id


def demo_global_and_nonlocal() -> None:
    section("实验 3：global 改全局变量 vs nonlocal 改外层函数变量")

    print("调用前 global_request_count =", global_request_count)
    print("调用 global 修改第 1 次 ->", increment_with_global())
    print("调用 global 修改第 2 次 ->", increment_with_global())
    assert global_request_count == 2

    # 每个计数器实例拥有彼此隔离的 Enclosing 状态，比 global 干净得多
    order_seq = make_nonlocal_counter(100)
    user_seq = make_nonlocal_counter(0)
    print("order_seq 连续生成:", order_seq(), order_seq())
    print("user_seq  独立生成:", user_seq(), user_seq())
    assert order_seq() == 103
    assert user_seq() == 3


# ---------------------------------------------------------------------------
# 实验 4（工业最佳实践）：用纯函数替代隐蔽的全局状态修改
# ---------------------------------------------------------------------------
def calc_order_total(
    subtotal: Decimal,
    tax_rate: Decimal,
    shipping_fee: Decimal = Decimal("0.00"),
) -> Decimal:
    """
    纯函数（Pure Function）：
    1. 只依赖显式传入的参数（不偷看外部会变的全局变量）；
    2. 不修改任何外部状态（无副作用）；
    3. 相同输入永远得到完全相同的输出（极易做单元测试与并发执行）。
    """
    tax = (subtotal * tax_rate).quantize(Decimal("0.01"))
    return subtotal + tax + shipping_fee


def demo_pure_function() -> None:
    section("实验 4（工业正解）：纯函数——相同输入永远得到相同输出")

    total_a = calc_order_total(Decimal("100.00"), Decimal("0.06"), Decimal("10.00"))
    total_b = calc_order_total(Decimal("100.00"), Decimal("0.06"), Decimal("10.00"))
    print("第 1 次计算结果:", total_a)
    print("第 2 次计算结果:", total_b)
    assert total_a == total_b == Decimal("116.00")
    print("结论：尽量通过“参数输入 + return 输出”传递数据，把 global 留在万不得已的场景。")


if __name__ == "__main__":
    demo_legb_lookup()
    demo_unbound_local_error()
    demo_global_and_nonlocal()
    demo_pure_function()
    print("\n[OK] Demo 3 全部实验与断言通过！")
