"""
M03-L02 Demo 1：闭包（Closure）底层透视、循环“晚绑定”陷阱与工业级修复

演示内容：
  1. 透视闭包的底层细胞对象（__closure__ 与 co_freevars）：外层函数退出后，自由变量为何还活着？
  2. 复现高频经典大坑：循环创建 lambda/函数时的“晚绑定（Late Binding）”全部打印最后一个值！
  3. 三种工业级修复方案：默认参数冻结值 / 工厂函数 / functools.partial（最推荐）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L02\\closure_late_binding.py
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 透视闭包本质：外层函数早已 return，自由变量却装在 cell 盒子里继续存活
# ==============================================================================
def make_rate_quota(service_name: str, initial_quota: int) -> Callable[[], str]:
    """
    外层函数创建一个带独立私有状态的“配额发放器”。
    - service_name 和 remaining 属于外层函数作用域（Enclosing）；
    - 内层函数 consume 引用了它们，成为它们的“自由变量（Free Variables）”；
    - 当 make_rate_quota 返回 consume 时，Python 会把这两个变量打包进 cell 对象随身携带！
    """
    remaining = initial_quota

    def consume() -> str:
        nonlocal remaining  # 修改外层自由变量必须声明 nonlocal
        if remaining <= 0:
            return f"[{service_name}] 配额已耗尽 (剩余 0)"
        remaining -= 1
        return f"[{service_name}] 放行成功 (剩余 {remaining})"

    return consume


def demo_closure_internals() -> None:
    section("1. 透视闭包底层：__code__.co_freevars 与 __closure__ 细胞对象")

    sms_quota = make_rate_quota("SMS-Gateway", 2)
    pay_quota = make_rate_quota("Pay-Gateway", 1)

    print("sms_quota 捕获的自由变量名 (co_freevars):", sms_quota.__code__.co_freevars)
    assert sms_quota.__closure__ is not None
    print(
        "调用前 cell 盒子里的内容:                ",
        [cell.cell_contents for cell in sms_quota.__closure__],
    )

    print("调用第 1 次:", sms_quota())
    print("调用第 2 次:", sms_quota())
    print("调用第 3 次:", sms_quota())
    print(
        "调用后 cell 盒子里的内容:                ",
        [cell.cell_contents for cell in sms_quota.__closure__],
    )
    # 两个闭包各自拥有完全独立的 cell 盒子，互不串扰！
    print("独立的 pay_quota 第 1 次:", pay_quota())
    assert pay_quota() == "[Pay-Gateway] 配额已耗尽 (剩余 0)"


# ==============================================================================
# 2. 经典爆雷：循环创建闭包时的“晚绑定（Late Binding）”陷阱
# ==============================================================================
def demo_late_binding_trap() -> None:
    section("2. 经典爆雷：循环创建闭包为何全部算成了最后一个值？")

    buggy_adders: list[Callable[[int], int]] = []
    for offset in range(3):  # offset 依次是 0, 1, 2
        # ❌ 陷阱：lambda 里并没有在循环当下记住 offset 的“值”，
        # 而是记住了“去外层作用域找名叫 offset 的那个 cell 盒子”！
        buggy_adders.append(lambda x: x + offset)

    # 循环结束时，那个唯一的 offset 盒子里最终躺着的是 2！
    buggy_results = [fn(10) for fn in buggy_adders]
    print("期望结果 (10+0, 10+1, 10+2): [10, 11, 12]")
    print(f"实际结果 (晚绑定全中招！):    {buggy_results}")

    # 拿出铁证：查看 3 个函数各自 __closure__ 里 cell 对象的内存地址 id()
    cell_ids = [id(fn.__closure__[0]) for fn in buggy_adders if fn.__closure__ is not None]
    cell_values = [fn.__closure__[0].cell_contents for fn in buggy_adders if fn.__closure__ is not None]
    print(f"铁证：3 个函数的 cell 对象 id 完全相同 -> {cell_ids}")
    print(f"铁证：这个共享 cell 里的当前值全都是 -> {cell_values}")
    assert buggy_results == [12, 12, 12]
    assert len(set(cell_ids)) == 1


# ==============================================================================
# 3. 三种工业级修复方案：默认参数冻结 / 工厂函数 / functools.partial
# ==============================================================================
def make_adder(fixed_offset: int) -> Callable[[int], int]:
    """工厂函数：每次调用都会创建一个全新的局部作用域与独立的 cell 盒子。"""

    def add(x: int) -> int:
        return x + fixed_offset

    return add


def add_two_numbers(base: int, offset: int) -> int:
    return base + offset


def demo_late_binding_fixes() -> None:
    section("3. 工业级修复方案：默认参数冻结 / 工厂函数 / functools.partial")

    # 解法 A：利用“函数默认参数在定义瞬间立刻求值”的特性冻结当前值
    fixed_by_default = [lambda x, fixed_offset=i: x + fixed_offset for i in range(3)]
    res_a = [fn(10) for fn in fixed_by_default]
    print(f"[解法 A - 默认参数冻结]    {res_a}")

    # 解法 B：通过外层工厂函数为每次迭代制造独立作用域（最易读，推荐用于复杂逻辑）
    fixed_by_factory = [make_adder(i) for i in range(3)]
    res_b = [fn(10) for fn in fixed_by_factory]
    factory_cell_ids = [
        id(fn.__closure__[0]) for fn in fixed_by_factory if fn.__closure__ is not None
    ]
    print(f"[解法 B - 工厂函数隔离]    {res_b} | 3 个 cell 的 id 互不相同: {len(set(factory_cell_ids)) == 3}")

    # 解法 C：使用标准库 functools.partial 提前固定部分参数（零闭包陷阱，最简洁！）
    fixed_by_partial = [partial(add_two_numbers, offset=i) for i in range(3)]
    res_c = [fn(10) for fn in fixed_by_partial]
    print(f"[解法 C - functools.partial] {res_c}")

    assert res_a == res_b == res_c == [10, 11, 12]


def main() -> None:
    demo_closure_internals()
    demo_late_binding_trap()
    demo_late_binding_fixes()
    print("\n[OK] Demo 1 全部演示与断言通过！")


if __name__ == "__main__":
    main()
