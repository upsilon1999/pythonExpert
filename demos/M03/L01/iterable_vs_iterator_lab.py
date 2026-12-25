"""
M03-L01 Demo 1：可迭代对象（Iterable）vs 迭代器（Iterator）底层协议拆解

演示内容：
  1. 揭秘 for 循环底层真相：iter() + while True + next() + StopIteration
  2. Iterable（书架：可反复翻阅）vs Iterator（书签：一次性往前翻）的本质差异
  3. 手写自定义一次性迭代器类（CountdownIterator）与可重复遍历容器类（PageRange）
  4. 复现高频线上事故：迭代器“一次性耗尽”导致第二次统计凭空归零

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\iterable_vs_iterator_lab.py
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 揭秘 for 循环底层到底做了什么
# ==============================================================================
def demo_for_loop_under_the_hood() -> None:
    section("1. for 循环底层拆解：iter() + next() + StopIteration")

    endpoints = ["/api/login", "/api/orders", "/api/pay"]

    # Python 遇到 `for item in endpoints:` 时，底层等价于以下 7 行逻辑：
    iterator = iter(endpoints)  # ① 调用 endpoints.__iter__()，拿到一个全新迭代器（书签）
    print(f"原始列表类型: {type(endpoints).__name__} -> 是否 Iterable? {isinstance(endpoints, Iterable)}")
    print(f"原始列表是否 Iterator? {isinstance(endpoints, Iterator)}")
    print(f"iter() 返回类型: {type(iterator).__name__} -> 是否 Iterator? {isinstance(iterator, Iterator)}")
    print(f"iter(iterator) is iterator? {iter(iterator) is iterator}  # 迭代器的 __iter__ 返回自己")

    print("\n手动模拟 for 循环一步步推进：")
    while True:
        try:
            current = next(iterator)  # ② 反复调用 iterator.__next__()
            print(f"  next() 吐出 -> {current}")
        except StopIteration:  # ③ 没有下一项时抛出 StopIteration，循环优雅结束
            print("  捕获到 StopIteration -> 循环正常终止！")
            break


# ==============================================================================
# 2. 手写自定义迭代器（Iterator）与可重复遍历容器（Iterable）
# ==============================================================================
class CountdownIterator:
    """
    手写标准迭代器协议（同时实现 __iter__ 和 __next__）。
    注意：它是“一次性消耗品”，走到 0 后再次遍历不会吐出任何元素。
    """

    def __init__(self, start: int) -> None:
        self._current = start

    def __iter__(self) -> CountdownIterator:
        return self

    def __next__(self) -> int:
        if self._current <= 0:
            raise StopIteration
        value = self._current
        self._current -= 1
        return value


class PageRange:
    """
    手写标准可迭代容器（只实现 __iter__，每次被遍历都创建一个全新迭代器）。
    类似于内置的 range()：对象本身轻量不存全量数据，但可以反复被 for 循环遍历。
    """

    def __init__(self, start_page: int, end_page: int) -> None:
        self.start_page = start_page
        self.end_page = end_page

    def __iter__(self) -> _PageRangeIterator:
        return _PageRangeIterator(self.start_page, self.end_page)


class _PageRangeIterator:
    def __init__(self, current: int, end: int) -> None:
        self._current = current
        self._end = end

    def __iter__(self) -> _PageRangeIterator:
        return self

    def __next__(self) -> int:
        if self._current > self._end:
            raise StopIteration
        page = self._current
        self._current += 1
        return page


def demo_custom_protocols() -> None:
    section("2. 手写 Iterator（一次性）vs Iterable（可重复遍历）")

    cd = CountdownIterator(3)
    print(f"CountdownIterator 是 Iterator 吗? {isinstance(cd, Iterator)}")
    print(f"第 1 次遍历 CountdownIterator: {list(cd)}")
    print(f"第 2 次遍历 CountdownIterator: {list(cd)}  <-- 已经耗尽，变成空列表！")

    pages = PageRange(1, 4)
    print(f"\nPageRange 是 Iterable 吗? {isinstance(pages, Iterable)}")
    print(f"PageRange 是 Iterator 吗? {isinstance(pages, Iterator)}")
    print(f"第 1 次遍历 PageRange: {list(pages)}")
    print(f"第 2 次遍历 PageRange: {list(pages)}  <-- 每次 __iter__ 返回新书签，完好如初！")


# ==============================================================================
# 3. 真实业务踩坑复现：迭代器二次遍历静默归零
# ==============================================================================
def bad_summarize_latencies(latencies: Iterable[float]) -> tuple[int, float]:
    """
    【错误示范】对传入的 Iterable 遍历了两次！
    如果调用方传入 list 看似正常，一旦上游改成生成器/迭代器，第二次 sum() 直接变 0！
    """
    count = sum(1 for _ in latencies)  # 第 1 次遍历：若 latencies 是迭代器，这里已被彻底抽干！
    total = sum(latencies)  # 第 2 次遍历：拿到 0.0，平均耗时直接算错成 0.0！
    avg = total / count if count else 0.0
    return count, avg


def good_summarize_latencies(latencies: Iterable[float]) -> tuple[int, float]:
    """
    【工业级正确写法】单趟遍历（Single-Pass）完成所有统计，兼容 list、生成器与任何迭代器！
    """
    count = 0
    total = 0.0
    for ms in latencies:
        count += 1
        total += ms
    avg = total / count if count else 0.0
    return count, avg


def demo_exhaustion_trap() -> None:
    section("3. 线上经典暗坑：迭代器耗尽导致二次统计静默算错")

    raw_list = [12.0, 28.0, 50.0]

    # 传 list 时，bad 函数居然能蒙混过关（最隐蔽的定时炸弹！）
    cnt_list, avg_list = bad_summarize_latencies(raw_list)
    print(f"[传 list 给错误函数]     count={cnt_list}, avg={avg_list:.2f} ms (看似正常)")

    # 一旦换成迭代器（如 iter(raw_list) 或生成器），立刻静默出错且不报错！
    cnt_bad, avg_bad = bad_summarize_latencies(iter(raw_list))
    print(f"[传 Iterator 给错误函数] count={cnt_bad}, avg={avg_bad:.2f} ms <-- 灾难！均值被算成 0.00！")

    # 单趟遍历函数同时兼容 list 和 Iterator
    cnt_good, avg_good = good_summarize_latencies(iter(raw_list))
    print(f"[传 Iterator 给正确函数] count={cnt_good}, avg={avg_good:.2f} ms <-- 单趟遍历精准无误！")

    assert avg_bad == 0.0
    assert cnt_good == 3 and avg_good == 30.0


def main() -> None:
    demo_for_loop_under_the_hood()
    demo_custom_protocols()
    demo_exhaustion_trap()
    print("\n[OK] Demo 1 全部演示与断言通过！")


if __name__ == "__main__":
    main()
