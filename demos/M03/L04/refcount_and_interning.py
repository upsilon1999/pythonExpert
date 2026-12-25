"""
M03-L04 Demo 1：CPython 引用计数实时回收、永生对象（PEP 683）与对象池/字符串驻留

演示内容：
  1. 用 sys.getrefcount() 实时观察“每多一张便利贴引用 +1，撕掉最后一张瞬间触发 __del__ 回收”；
  2. 探秘 CPython 小整数缓存池（[-5, 256]）与 Python 3.12+ 永生对象（Immortal Objects）现象；
  3. 探秘字符串驻留（String Interning）与 sys.intern() 的工作原理及比较红线（永远用 == 而不是 is）。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\refcount_and_interning.py
"""

from __future__ import annotations

import sys


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


class TrackedPayload:
    """带析构打印的追踪对象：当引用计数跌至 0 的那一微秒，__del__ 会立刻被 CPython 触发。"""

    def __init__(self, name: str) -> None:
        self.name = name
        print(f"  [创建] TrackedPayload({self.name!r}) 已分配堆内存")

    def __del__(self) -> None:
        print(f"  [销毁] TrackedPayload({self.name!r}) 引用计数归零 -> 瞬间释放内存！")


def demo_reference_counting() -> None:
    section("1. 引用计数（Reference Counting）：归零瞬间零延迟回收")

    obj = TrackedPayload("order_cache")
    # 注意：不同 Python 版本的 sys.getrefcount(obj) 基准值略有差异：
    # - Python 3.12 / 3.13：传参本身临时 +1，单变量持有时通常显示 2；
    # - Python 3.14+：解释器栈借用引用优化不再临时 +1，单变量持有时显示 1。
    # 因此我们以初始基准 base_rc 为参照，观察每次“贴/撕便利贴”带来的精确增量（+1 / -1）！
    base_rc = sys.getrefcount(obj)
    print(f"刚创建 obj -> sys.getrefcount(obj) = {base_rc}（基准值，外部持有 1 份引用）")

    alias = obj
    container = [obj]
    rc_three = sys.getrefcount(obj)
    print(f"新增 alias 和 list 引用后 -> getrefcount = {rc_three}（较基准 +{rc_three - base_rc}）")
    assert rc_three - base_rc == 2

    del alias
    rc_two = sys.getrefcount(obj)
    print(f"执行 del alias 后         -> getrefcount = {rc_two}（较基准 +{rc_two - base_rc}）")
    assert rc_two - base_rc == 1

    container.clear()
    rc_one = sys.getrefcount(obj)
    print(f"执行 container.clear() 后 -> getrefcount = {rc_one}（回到基准，仅剩 obj 自己）")
    assert rc_one == base_rc

    print("即将执行 del obj（撕掉最后一张便利贴）...")
    del obj
    print("（注意看上一行：del obj 刚执行完，[销毁] 日志就立刻触发，不等任何 GC 扫描！）")


def demo_object_pool_and_immortals() -> None:
    section("2. 小整数缓存池 [-5, 256] 与 Python 3.12+ 永生对象（PEP 683）")

    # 动态构造避免编译器常量折叠干扰
    small_a = int("42")
    small_b = int("42")
    big_a = int("100000")
    big_b = int("100000")

    print(f"小整数 42:     small_a is small_b -> {small_a is small_b} (命中 [-5, 256] 全局对象池)")
    print(f"大整数 100000: big_a is big_b     -> {big_a is big_b} (动态新建两个独立对象)")
    print(f"大整数值比较:  big_a == big_b     -> {big_a == big_b} (业务比值请永远用 ==)")
    assert small_a is small_b
    assert big_a is not big_b
    assert big_a == big_b

    # Python 3.12+ 引入 PEP 683 永生对象：None / True / False / 小整数的引用计数是一个极大哨兵值
    none_rc = sys.getrefcount(None)
    small_rc = sys.getrefcount(small_a)
    print(f"\nPython {sys.version_info.major}.{sys.version_info.minor} 永生对象观测：")
    print(f"  sys.getrefcount(None) = {none_rc:,}（超大固定值，运行时不再频繁加减引用计数，减少缓存抖动）")
    print(f"  sys.getrefcount(42)   = {small_rc:,}")


def demo_string_interning() -> None:
    section("3. 字符串驻留（String Interning）与 sys.intern()")

    # 仅含字母/数字/下划线的字面量标识符通常会被自动驻留
    s1 = "user_profile"
    s2 = "user_profile"
    print(f"标识符字面量 'user_profile': s1 is s2 -> {s1 is s2}")

    # 运行期动态拼接的长字符串默认不会自动驻留
    dyn1 = "".join(["order", "-", "2026", "-", "9527"])
    dyn2 = "".join(["order", "-", "2026", "-", "9527"])
    print(f"动态拼接字符串 'order-2026-9527': dyn1 is dyn2 -> {dyn1 is dyn2}, dyn1 == dyn2 -> {dyn1 == dyn2}")
    assert dyn1 is not dyn2 and dyn1 == dyn2

    # 使用 sys.intern() 手动驻留：适合需要存百万条重复枚举字符串（如海量 URL/城市名）省内存的场景
    interned1 = sys.intern(dyn1)
    interned2 = sys.intern(dyn2)
    print(f"手动 sys.intern() 之后: interned1 is interned2 -> {interned1 is interned2} (共享同一份内存！)")
    assert interned1 is interned2


def main() -> None:
    demo_reference_counting()
    demo_object_pool_and_immortals()
    demo_string_interning()
    print("\n[OK] Demo 1 全部引用计数与对象池实验通过！")


if __name__ == "__main__":
    main()
