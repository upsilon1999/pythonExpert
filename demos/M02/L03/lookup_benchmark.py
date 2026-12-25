"""
M02-L03 L2 Demo 2: 10 万元素查找速度实测与哈希表直觉（O(n) vs O(1)）

运行方式（在工作区根目录执行）:
    python demos/M02/L03/lookup_benchmark.py

学习目标:
1. 用真实耗时数据感受 list 的 O(n) 线性扫描与 set/dict 的 O(1) 哈希查找之间的百倍~千倍差距。
2. 观察数据规模放大 10 倍（10,000 -> 100,000）时，O(n) 与 O(1) 耗时的截然不同走势。
3. 亲眼验证为什么 list 不能作为 dict 的 Key 或 set 的元素（可哈希性原则）。
"""

from __future__ import annotations

import time


def benchmark_membership(data_size: int, query_count: int = 1_000) -> tuple[float, float, float]:
    """在指定数据规模下，对比 list / set / dict 执行成员查找的总耗时（毫秒）。"""
    # 1. 构造模拟黑名单用户 ID（例如 "user_000000" ~ "user_099999"）
    blacklist_list: list[str] = [f"user_{i:06d}" for i in range(data_size)]
    blacklist_set: set[str] = set(blacklist_list)
    blacklist_dict: dict[str, str] = {uid: "blocked" for uid in blacklist_list}

    # 2. 构造查询样本：一半命中（分布在靠后位置），一半未命中（最坏情况：list 必须扫完整个列表）
    half = query_count // 2
    hit_queries = [f"user_{data_size - 1 - i:06d}" for i in range(half)]
    miss_queries = [f"ghost_{i:06d}" for i in range(query_count - half)]
    queries = hit_queries + miss_queries

    # 3. 测量 list 查找耗时（O(n) 逐个比对）
    start = time.perf_counter()
    list_hits = sum(1 for uid in queries if uid in blacklist_list)
    list_ms = (time.perf_counter() - start) * 1_000

    # 4. 测量 set 查找耗时（O(1) 哈希直接寻址）
    start = time.perf_counter()
    set_hits = sum(1 for uid in queries if uid in blacklist_set)
    set_ms = (time.perf_counter() - start) * 1_000

    # 5. 测量 dict 键查找耗时（O(1) 哈希直接寻址）
    start = time.perf_counter()
    dict_hits = sum(1 for uid in queries if uid in blacklist_dict)
    dict_ms = (time.perf_counter() - start) * 1_000

    # 确保三种容器查出的命中数量完全一致
    assert list_hits == set_hits == dict_hits == half
    return list_ms, set_ms, dict_ms


def demo_complexity_scaling() -> None:
    """实验 1：对比 1 万条与 10 万条数据下，list vs set/dict 的查找耗时与增长倍率。"""
    print("=" * 68)
    print("【实验 1】黑名单查找性能实测：list (O(n)) vs set / dict (O(1))")
    print("=" * 68)

    query_count = 1_000
    sizes = [10_000, 100_000]
    results: dict[int, tuple[float, float, float]] = {}

    for size in sizes:
        list_ms, set_ms, dict_ms = benchmark_membership(size, query_count)
        results[size] = (list_ms, set_ms, dict_ms)
        speedup = list_ms / set_ms if set_ms > 0 else float("inf")

        print(f"\n数据规模 N = {size:>7,} 条 | 连续查找 {query_count:,} 次：")
        print(f"  - list 查找耗时：{list_ms:>9.3f} ms  (平均每次 {list_ms / query_count * 1000:>7.2f} us)")
        print(f"  - set  查找耗时：{set_ms:>9.3f} ms  (平均每次 {set_ms / query_count * 1000:>7.2f} us)")
        print(f"  - dict 查找耗时：{dict_ms:>9.3f} ms  (平均每次 {dict_ms / query_count * 1000:>7.2f} us)")
        print(f"  >>> set 相对 list 提速约：{speedup:,.1f} 倍！")

    # 观察数据规模放大 10 倍后，两种复杂度的耗时增长倍数
    list_10k, set_10k, _ = results[10_000]
    list_100k, set_100k, _ = results[100_000]
    print("\n【规模放大 10 倍（1 万 -> 10 万）的耗时变化趋势】")
    print(f"  - list 耗时增长倍数：{list_100k / list_10k:.1f} 倍  <-- 近似 10 倍，典型的 O(n) 线性增长！")
    print(f"  - set  耗时增长倍数：{set_100k / set_10k:.1f} 倍  <-- 几乎不变，典型的 O(1) 常数级查找！")


def demo_hashability() -> None:
    """实验 2：为什么 dict 的 Key 和 set 的元素必须是不可变（可哈希）对象？"""
    print("\n" + "=" * 68)
    print("【实验 2】可哈希性（Hashable）揭秘：哪些对象能当 dict 的 Key？")
    print("=" * 68)

    # 不可变对象拥有稳定的哈希值（就像对象的“数字指纹”）
    for obj in (42, "order_1001", (39.9, 116.4)):
        print(f"  hash({obj!r:<16}) = {hash(obj)}")

    # 用 tuple（不可变坐标）作为字典的键：完全合法
    warehouse_map: dict[tuple[float, float], str] = {
        (39.9, 116.4): "北京一号仓",
        (31.2, 121.5): "上海二号仓",
    }
    print(f"\n  用 tuple 当 Key 查询结果：{warehouse_map[(39.9, 116.4)]}")

    # 尝试用 list（可变对象）作为字典的键：必然抛出 TypeError
    bad_key = [39.9, 116.4]
    try:
        _ = {bad_key: "北京一号仓"}  # type: ignore[unhashable-type]
    except TypeError as exc:
        print(f"  用 list  当 Key 报错：{type(exc).__name__}: {exc}")
        print("  原理：list 放进字典后若被 append 修改，其指纹会变化，哈希表将永远找不到它！")


def demo_list_head_vs_tail() -> None:
    """实验 3：顺手验证 list 尾部追加 O(1) vs 头部插入 O(n) 的耗时差距。"""
    print("\n" + "=" * 68)
    print("【实验 3】list 尾部 append (O(1)) vs 头部 insert(0) (O(n)) 对比")
    print("=" * 68)

    count = 30_000

    # 尾部追加：直接在末尾放，不用挪动前面的元素
    tail_list: list[int] = []
    start = time.perf_counter()
    for i in range(count):
        tail_list.append(i)
    tail_ms = (time.perf_counter() - start) * 1_000

    # 头部插入：每插一次，后面所有元素都要整体右移一格
    head_list: list[int] = []
    start = time.perf_counter()
    for i in range(count):
        head_list.insert(0, i)
    head_ms = (time.perf_counter() - start) * 1_000

    print(f"  连续插入 {count:,} 次：")
    print(f"  - 尾部 append()    耗时：{tail_ms:>8.3f} ms  (均摊 O(1))")
    print(f"  - 头部 insert(0)   耗时：{head_ms:>8.3f} ms  (每次 O(n)，总计 O(n^2))")
    print(f"  >>> 头部插入慢了约：{head_ms / tail_ms:,.1f} 倍！（需要两端高效进出请用 collections.deque）")


def main() -> None:
    demo_complexity_scaling()
    demo_hashability()
    demo_list_head_vs_tail()


if __name__ == "__main__":
    main()
