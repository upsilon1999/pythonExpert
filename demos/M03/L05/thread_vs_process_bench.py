"""
M03-L05 核心 L3 Demo 2：CPU 密集 vs I/O 密集 —— 串行 / 线程池 / 进程池 三维选型基准测试

实验设计：
  使用标准库 concurrent.futures（ThreadPoolExecutor 与 ProcessPoolExecutor）：
  1. 场景 A（CPU 密集型：纯 Python 素数区间统计）：
     - 串行（单核）
     - 线程池 ThreadPoolExecutor(4) -> 受 GIL 限制，加速比 ~1.0x
     - 进程池 ProcessPoolExecutor(4) -> 4 个独立 OS 进程绕过 GIL，实现真正多核并行（实测明显提速 ~2.5x+！）
  2. 场景 B（I/O 密集型：16 次模拟网络等待 0.15s）：
     - 串行 -> ~2.40s
     - 线程池 ThreadPoolExecutor(4) -> 等待释放 GIL + 线程启动极轻量 -> ~0.60s（~4x 提速，最优！）
     - 进程池 ProcessPoolExecutor(4) -> Windows spawn 启动 4 个 Python 解释器有冷启动开销，反而略慢于线程池！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L05\\thread_vs_process_bench.py
"""

from __future__ import annotations

import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor


def section(title: str) -> None:
    print(f"\n{'=' * 72}")
    print(f" {title}")
    print("=" * 72)


# ==============================================================================
# 任务函数必须定义在模块顶层（不能是 lambda 或嵌套函数），否则 Windows spawn 无法 pickle 序列化！
# ==============================================================================
def count_primes_in_range(bounds: tuple[int, int]) -> int:
    """纯 Python CPU 密集任务：统计 [start, end) 区间内的素数个数。"""
    start, end = bounds
    count = 0
    for n in range(max(2, start), end):
        limit = math.isqrt(n)  # 整数平方根（试除法只需查到 sqrt(n) 即可）
        is_prime = True
        for d in range(2, limit + 1):
            if n % d == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
    return count


def simulated_io_request(task_id: int) -> int:
    """模拟阻塞型网络/数据库 I/O 请求（耗时 150 ms）。"""
    time.sleep(0.15)
    return task_id


def benchmark_cpu_bound(workers: int) -> tuple[float, float, float]:
    # 拆成 8 份区间任务（总计统计 2 ~ 640,000 内的所有素数）
    total_upper = 640_000
    chunk_size = total_upper // 8
    tasks = [(i * chunk_size, (i + 1) * chunk_size) for i in range(8)]

    t0 = time.perf_counter()
    serial_total = sum(count_primes_in_range(bounds) for bounds in tasks)
    serial_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        thread_total = sum(pool.map(count_primes_in_range, tasks))
    thread_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        process_total = sum(pool.map(count_primes_in_range, tasks))
    process_sec = time.perf_counter() - t0

    assert serial_total == thread_total == process_total
    print(f"  校验一致：2 ~ {total_upper:,} 区间内共有素数 {serial_total:,} 个")
    return serial_sec, thread_sec, process_sec


def benchmark_io_bound(workers: int) -> tuple[float, float, float]:
    tasks = list(range(16))  # 16 次 0.15s I/O 等待，串行约 2.40s

    t0 = time.perf_counter()
    serial_res = [simulated_io_request(x) for x in tasks]
    serial_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        thread_res = list(pool.map(simulated_io_request, tasks))
    thread_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        process_res = list(pool.map(simulated_io_request, tasks))
    process_sec = time.perf_counter() - t0

    assert serial_res == thread_res == process_res
    return serial_sec, thread_sec, process_sec


def print_row(label: str, serial_s: float, thread_s: float, process_s: float) -> None:
    print(
        f"{label:<16} | {serial_s:>8.3f} s (1.00x) | "
        f"{thread_s:>8.3f} s ({serial_s / thread_s:>4.2f}x) | "
        f"{process_s:>8.3f} s ({serial_s / process_s:>4.2f}x)"
    )


def main() -> None:
    workers = min(4, os.cpu_count() or 2)
    print(f"本机逻辑 CPU 核心数: {os.cpu_count()} | 本次并发池大小: {workers} workers")

    section("基准测试 A：CPU 密集型任务（纯 Python 素数计算）")
    cpu_s, cpu_t, cpu_p = benchmark_cpu_bound(workers)

    section("基准测试 B：I/O 密集型任务（16 次 150ms 网络等待）")
    io_s, io_t, io_p = benchmark_io_bound(workers)

    section("并发模型选型实测总览（越快越好）")
    print(f"{'任务类型':<16} | {'串行 (Serial)':^17} | {'线程池 (Thread)':^17} | {'进程池 (Process)':^17}")
    print("-" * 76)
    print_row("CPU 密集计算", cpu_s, cpu_t, cpu_p)
    print_row("I/O 密集等待", io_s, io_t, io_p)
    print("-" * 76)
    print("选型结论：")
    print("  1. CPU 密集计算 -> 首选 ProcessPoolExecutor（多进程绕过 GIL，真正吃满多核！）")
    print("  2. I/O 密集等待 -> 首选 ThreadPoolExecutor 或 asyncio（免去 Windows spawn 进程冷启动开销！）")

    assert cpu_p < cpu_s * 0.75, "预期多进程在 CPU 密集任务上明显快于单核串行"
    assert io_t < io_s * 0.40, "预期多线程在 I/O 密集任务上大幅快于串行"
    print("\n[OK] Demo 2 全部基准测试与断言通过！")


if __name__ == "__main__":
    main()
