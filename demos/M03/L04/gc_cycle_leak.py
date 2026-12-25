"""
M03-L04 核心 L3 Demo 2：循环引用内存泄漏实测、分代 GC 瞬间回收与 weakref 弱引用破局

实验设计：
  1. 实验 1（无循环引用）：即使彻底关闭 gc.disable()，离开作用域后 30 MB 大对象依然靠引用计数秒回收；
  2. 实验 2（循环引用内存泄漏）：构造 60 对互相指向对方的 NodeA <-> NodeB（共 ~60 MB 内存）：
     - 关闭 GC 时，外部引用早已销毁，但内存依然死死卡在 ~60 MB 完全无法释放！
     - 调用 gc.collect() 唤醒分代垃圾回收器，瞬间打破循环孤岛，内存暴跌回 ~0 MB！
  3. 实验 3（工程治本方案）：用标准库 weakref.ref 打破父子节点循环引用，不靠 GC 也能零延迟回收。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\gc_cycle_leak.py
"""

from __future__ import annotations

import gc
import tracemalloc
import weakref

BYTES_PER_MB = 1024 * 1024
PAYLOAD_BYTES = 512 * 1024  # 每个节点携带 0.5 MB 数据，一对节点合计 1.0 MB


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


class HeavyNode:
    """携带 0.5 MB 内存负载的图节点，可互相强引用制造“循环引用孤岛”。"""

    def __init__(self, label: str) -> None:
        self.label = label
        self.payload = bytearray(PAYLOAD_BYTES)
        self.partner: HeavyNode | None = None


class WeakChildNode:
    """子节点的 parent 使用弱引用（weakref.ref），不增加父节点引用计数，天然消灭循环引用！"""

    def __init__(self, label: str, parent: HeavyNode) -> None:
        self.label = label
        self.payload = bytearray(PAYLOAD_BYTES)
        self.parent_ref = weakref.ref(parent)


def current_traced_mb() -> float:
    current_bytes, _ = tracemalloc.get_traced_memory()
    return current_bytes / BYTES_PER_MB


def demo_non_cyclic_immediate_free() -> None:
    section("实验 1：无循环引用 —— 关闭 GC，引用计数照样 0 延迟秒释放 30 MB")

    gc.collect()
    gc.disable()
    tracemalloc.start()
    try:
        before_mb = current_traced_mb()

        def allocate_linear_nodes() -> float:
            nodes = [HeavyNode(f"linear-{i}") for i in range(60)]  # 60 * 0.5 MB = 30 MB
            mem = current_traced_mb()
            assert len(nodes) == 60
            return mem

        during_mb = allocate_linear_nodes()
        after_mb = current_traced_mb()

        print(f"  分配前内存: {before_mb:>6.2f} MB")
        print(f"  函数内内存: {during_mb:>6.2f} MB (持有 60 个独立节点)")
        print(f"  返回后内存: {after_mb:>6.2f} MB <-- GC 处于关闭态，但引用计数归零已瞬间释放！")
        assert during_mb > 25.0
        assert after_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def demo_cycle_leak_and_gc_rescue() -> None:
    section("实验 2（核心 L3）：循环引用孤岛 —— 关闭 GC 泄漏 60 MB，开启 GC 瞬间回收！")

    gc.collect()
    gc.disable()  # 故意关闭循环垃圾回收器，仅留引用计数工作
    tracemalloc.start()
    try:
        before_mb = current_traced_mb()

        def create_cyclic_islands(pair_count: int) -> None:
            for i in range(pair_count):
                node_a = HeavyNode(f"A-{i}")
                node_b = HeavyNode(f"B-{i}")
                # 制造死循环强引用：A 抓着 B，B 抓着 A！
                node_a.partner = node_b
                node_b.partner = node_a
                # 每次循环结束，局部变量 node_a / node_b 重新绑定新对象，
                # 但旧的 A 和 B 互相指着对方，两者引用计数永远卡在 1，引用计数机制彻底束手无策！

        create_cyclic_islands(60)  # 60 对 * 1 MB = 60 MB
        leaked_mb = current_traced_mb()
        print(f"  创建前内存:              {before_mb:>6.2f} MB")
        print(f"  函数返回后（GC 关闭中）: {leaked_mb:>6.2f} MB <-- 灾难！60 MB 孤岛全泄漏，引用计数收不掉！")
        assert leaked_mb > 50.0

        # 唤醒分代垃圾回收器（标记-清除算法识别孤岛环并释放）
        collected_objects = gc.collect()
        rescued_mb = current_traced_mb()
        print(f"  执行 gc.collect() 回收对象数: {collected_objects}")
        print(f"  执行 gc.collect() 后内存: {rescued_mb:>6.2f} MB <-- 分代 GC 瞬间将 60 MB 孤岛连根拔起！")
        assert rescued_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def demo_weakref_and_gc_generations() -> None:
    section("实验 3：用 weakref 弱引用从根源消灭循环引用 + 观察分代 GC 阈值")

    print(f"  当前 CPython 分代 GC 阈值 gc.get_threshold(): {gc.get_threshold()}")

    gc.collect()
    gc.disable()
    tracemalloc.start()
    try:
        def create_weak_pairs(pair_count: int) -> None:
            for i in range(pair_count):
                parent = HeavyNode(f"P-{i}")
                child = WeakChildNode(f"C-{i}", parent)
                # 父强引用子，子仅弱引用父（不增加 parent 引用计数）
                parent.partner = child  # type: ignore[assignment]

        create_weak_pairs(60)
        after_weak_mb = current_traced_mb()
        print(f"  使用 weakref 创建 60 对父子节点（GC 关闭中），返回后内存: {after_weak_mb:>6.2f} MB <-- 0 泄漏！")
        assert after_weak_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def main() -> None:
    demo_non_cyclic_immediate_free()
    demo_cycle_leak_and_gc_rescue()
    demo_weakref_and_gc_generations()
    print("\n[OK] Demo 2 全部内存泄漏复现、分代 GC 回收与弱引用实验通过！")


if __name__ == "__main__":
    main()
