"""
M03-L01 Demo 2：yield 生成器状态机、生成器表达式与 itertools 工程四件套

演示内容：
  1. 透视 yield 的“按需暂停/恢复”机制（使用 inspect.getgeneratorstate 观测状态流转）
  2. 列表推导式 [...] vs 生成器表达式 (...) 的内存体积实测（sys.getsizeof）
  3. itertools 四大后端高频武器：islice、chain、batched（Python 3.12+）、groupby（含未排序踩坑）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\yield_state_and_itertools.py
"""

from __future__ import annotations

import inspect
import itertools
import sys
from collections.abc import Iterator


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. yield 执行帧挂起与恢复（状态机可视化）
# ==============================================================================
def ticket_dispenser(prefix: str, limit: int) -> Iterator[str]:
    """一个极简的取号机生成器：每次调用 next() 才往前算一个号，其余时间完全冻结。"""
    print(f"  [生成器内部] >>> 首次唤醒！初始化 prefix={prefix!r}, limit={limit}")
    seq = 1
    while seq <= limit:
        ticket = f"{prefix}-{seq:03d}"
        print(f"  [生成器内部] 准备 yield {ticket!r}（马上冻结当前所有局部变量）")
        yield ticket
        print(f"  [生成器内部] 从上次 yield 下一行恢复！seq 依然记住是 {seq}")
        seq += 1
    print("  [生成器内部] <<< 循环结束，即将自动抛出 StopIteration")


def demo_yield_state_machine() -> None:
    section("1. 透视 yield：调用函数并不会执行函数体，而是返回“挂起的生成器”")

    gen = ticket_dispenser("VIP", 2)
    print(f"刚调用 ticket_dispenser() 后状态: {inspect.getgeneratorstate(gen)}")
    print("（注意：上面还没有打印任何 '[生成器内部]' 字样！）")

    first = next(gen)
    print(f"主程序收到第 1 个值: {first} | 生成器当前状态: {inspect.getgeneratorstate(gen)}")

    second = next(gen)
    print(f"主程序收到第 2 个值: {second} | 生成器当前状态: {inspect.getgeneratorstate(gen)}")

    try:
        next(gen)
    except StopIteration:
        print(f"主程序捕获 StopIteration | 生成器最终状态: {inspect.getgeneratorstate(gen)}")

    assert inspect.getgeneratorstate(gen) == inspect.GEN_CLOSED


# ==============================================================================
# 2. 列表推导式 vs 生成器表达式：内存占用悬殊对比
# ==============================================================================
def demo_list_comp_vs_gen_expr() -> None:
    section("2. 列表推导式 [...] vs 生成器表达式 (...)：100 万元素内存对比")

    n = 1_000_000
    eager_list = [i * i for i in range(n)]  # 立刻算完 100 万个平方数并全部塞进内存
    lazy_gen = (i * i for i in range(n))  # 只保存“如何算下一个”的公式与进度

    list_bytes = sys.getsizeof(eager_list)
    gen_bytes = sys.getsizeof(lazy_gen)

    print(f"列表推导式对象本身占用: {list_bytes:>10,} 字节（约 {list_bytes / (1024 * 1024):.2f} MB，尚未计入内部 100 万个 int 对象）")
    print(f"生成器表达式对象占用:   {gen_bytes:>10,} 字节（约 {gen_bytes / 1024:.2f} KB，恒定不变！）")
    print(f"仅容器壳子体积相差:     {list_bytes / gen_bytes:,.0f} 倍！")

    # 当你只需要找“第一个满足条件的元素”时，生成器还能短路秒返回：
    first_over_million = next(x for x in lazy_gen if x > 1_000_000)
    print(f"流式短路查找第一个 > 1,000,000 的平方数: {first_over_million}（无需算完剩余 99.9%！）")
    assert first_over_million == 1_002_001  # 1001 ** 2


# ==============================================================================
# 3. itertools 工程四件套：islice / chain / batched / groupby
# ==============================================================================
def infinite_request_ids() -> Iterator[str]:
    """模拟无限增长的请求流水号流（绝不能对它调用 list()！）。"""
    num = 1
    while True:
        yield f"REQ-{num:05d}"
        num += 1


def demo_itertools_toolkit() -> None:
    section("3. itertools 工业级四件套：islice / chain / batched / groupby")

    # (1) islice：像切片一样安全截取无限流或超大流的第 3~6 条（0-based: [2:6]）
    preview = list(itertools.islice(infinite_request_ids(), 2, 6))
    print(f"[islice]  安全截取无限流第 3~6 条: {preview}")
    assert preview == ["REQ-00003", "REQ-00004", "REQ-00005", "REQ-00006"]

    # (2) chain：零拷贝无缝拼接多个分片日志流（无需 log1 + log2 + log3 复制大列表）
    shard_a = ("200 /health", "500 /pay")
    shard_b = ("200 /items", "404 /ghost")
    merged = list(itertools.chain(shard_a, shard_b))
    print(f"[chain]   零拷贝串联两段日志流:    {merged}")
    assert len(merged) == 4

    # (3) batched（Python 3.12 新增！）：流式分批，批量写库/批量发 MQ 神器
    pending_order_ids = (f"ORD-{i}" for i in range(1, 8))
    batches = list(itertools.batched(pending_order_ids, 3))
    print(f"[batched] 每 3 条打包一批写数据库:  {batches}")
    assert batches == [
        ("ORD-1", "ORD-2", "ORD-3"),
        ("ORD-4", "ORD-5", "ORD-6"),
        ("ORD-7",),
    ]

    # (4) groupby：按相邻相同 Key 懒惰分组 —— 经典踩坑警告！
    logs = [
        ("ERROR", "timeout"),
        ("INFO", "ok"),
        ("ERROR", "db_down"),
    ]
    naive_groups = [(k, [msg for _, msg in g]) for k, g in itertools.groupby(logs, key=lambda x: x[0])]
    print(f"[groupby 踩坑] 未排序直接分组 -> {naive_groups}  <-- ERROR 被拆成了两组！")

    sorted_logs = sorted(logs, key=lambda x: x[0])
    proper_groups = [
        (k, [msg for _, msg in g]) for k, g in itertools.groupby(sorted_logs, key=lambda x: x[0])
    ]
    print(f"[groupby 正确] 先按 Key 排序再分组 -> {proper_groups}")
    assert len(naive_groups) == 3
    assert proper_groups == [("ERROR", ["timeout", "db_down"]), ("INFO", ["ok"])]


def main() -> None:
    demo_yield_state_machine()
    demo_list_comp_vs_gen_expr()
    demo_itertools_toolkit()
    print("\n[OK] Demo 2 全部演示与断言通过！")


if __name__ == "__main__":
    main()
