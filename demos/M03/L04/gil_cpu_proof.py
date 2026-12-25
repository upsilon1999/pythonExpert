"""
M03-L04 核心 L3 Demo 3：GIL（全局解释器锁）实证 —— CPU 密集多线程不升反降 vs I/O 密集近 4 倍提速

实验设计：
  1. 实验 1（纯 Python CPU 密集任务）：执行 4 份独立的纯字节码计算任务：
     - 单线程顺序跑 4 份任务；
     - 4 个线程并发跑 4 份任务。
     预期现象：受 GIL 限制，同一时刻只有 1 个线程能执行 Python 字节码，4 线程不仅无法利用多核加速，
     反而因抢锁与上下文切换开销，耗时与单线程持平甚至更慢！
  2. 实验 2（I/O 阻塞密集任务）：执行 4 份模拟网络等待任务（time.sleep(0.25)）：
     - 单线程顺序跑 4 份 ≈ 1.00 s；
     - 4 个线程并发跑 4 份 ≈ 0.25 s（提速近 4 倍！）。
     预期原理：线程进入系统级 I/O 等待或 sleep 时，CPython 会主动释放 GIL，让其他线程立刻接棒运行！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\gil_cpu_proof.py
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


def cpu_burn(iterations: int) -> int:
    """纯 Python 字节码 CPU 密集循环（全程持有 GIL，不会释放）。"""
    total = 0
    for i in range(iterations):
        # & 0xFF 取低 8 位（结果恒在 0~255），防止 total 变成超大整数干扰纯循环计时
        total += (i * i) & 0xFF
    return total


def simulated_network_io(delay_seconds: float) -> None:
    """模拟阻塞型网络/磁盘 I/O（C 层睡眠等待期间会主动释放 GIL）。"""
    time.sleep(delay_seconds)


def run_in_threads(worker_count: int, target_fn: Callable[[Any], Any], arg: int | float) -> float:
    threads = [threading.Thread(target=target_fn, args=(arg,)) for _ in range(worker_count)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return time.perf_counter() - t0


def demo_gil_cpu_bottleneck() -> None:
    section("实验 1（实证 GIL 存在）：纯 Python CPU 密集任务 —— 单线程 vs 4 线程")

    workers = 4
    iterations_per_task = 6_000_000

    t0 = time.perf_counter()
    for _ in range(workers):
        cpu_burn(iterations_per_task)
    single_sec = time.perf_counter() - t0

    multi_sec = run_in_threads(workers, cpu_burn, iterations_per_task)
    speedup = single_sec / multi_sec

    print(f"  本机逻辑 CPU 核心数: {os.cpu_count()} 核 | 线程数: {workers}")
    print(f"  单线程顺序执行 4 份计算耗时: {single_sec:.3f} s")
    print(f"  4 线程并发执行 4 份计算耗时: {multi_sec:.3f} s")
    print(f"  加速比 (单线程 / 4 线程):    {speedup:.2f}x  <-- 远达不到 4.00x，甚至 <= 1.00x！")


def demo_gil_released_on_io() -> None:
    section("实验 2（实证 GIL 没限制什么）：I/O 密集等待任务 —— 单线程 vs 4 线程")

    workers = 4
    io_delay = 0.25

    t0 = time.perf_counter()
    for _ in range(workers):
        simulated_network_io(io_delay)
    single_sec = time.perf_counter() - t0

    multi_sec = run_in_threads(workers, simulated_network_io, io_delay)
    speedup = single_sec / multi_sec

    print(f"  单线程顺序等待 4 次 (各 {io_delay}s): {single_sec:.3f} s")
    print(f"  4 线程并发等待 4 次 (各 {io_delay}s): {multi_sec:.3f} s")
    print(f"  加速比 (单线程 / 4 线程):        {speedup:.2f}x  <-- 等待期间释放 GIL，近 4 倍提速！")
    assert speedup > 2.5


def main() -> None:
    gil_checker = getattr(sys, "_is_gil_enabled", None)
    gil_status = gil_checker() if callable(gil_checker) else True
    print(
        f"当前 Python 版本: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} "
        f"| GIL 启用状态: {gil_status}"
    )

    demo_gil_cpu_bottleneck()
    demo_gil_released_on_io()
    print("\n[OK] Demo 3 全部 GIL 对比实验通过！")


if __name__ == "__main__":
    main()
