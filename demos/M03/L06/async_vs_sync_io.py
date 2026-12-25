"""
M03-L06 核心 L3 Demo 1：asyncio 单线程高并发实证、假异步陷阱、TaskGroup 与 Semaphore 限流

实验设计：
  1. 实验 1（100 个 0.5s 慢 I/O 请求 0.5 秒完成！）：
     - 同步串行跑 100 次 0.5s 请求需要整整 50.0 秒（本脚本实测前 4 条 = 2.0s 并推算 100 条）；
     - asyncio 单线程用 asyncio.gather 并发调度 100 个协程，仅需 ~0.51 秒（提速近 100 倍！），
       且全部运行在同一个 OS 线程内（threading.get_ident() 完全相同）！
  2. 实验 2（新手头号误区：顺序 await 写出“假异步” vs TaskGroup 结构化并发）：
     - 演示循环里直接 await 是伪异步（5 × 0.15s = 0.75s）；
     - 演示 Python 3.11+ asyncio.TaskGroup 真正并发（~0.15s），并观察异常自动取消机制。
  3. 实验 3（生产必备防打爆护栏：asyncio.Semaphore 限制最大并发度 + asyncio.timeout 超时控制）：
     - 20 个任务通过 Semaphore(5) 限流，实测同时在飞任务数严格 <= 5，绝不把下游压垮！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L06\\async_vs_sync_io.py
"""

from __future__ import annotations

import asyncio
import threading
import time


def section(title: str) -> None:
    print(f"\n{'=' * 72}")
    print(f" {title}")
    print("=" * 72)


def sync_fetch(req_id: int, delay: float) -> str:
    """传统同步阻塞 I/O：等待期间整个线程干等不动。"""
    time.sleep(delay)
    return f"sync-ok-{req_id}"


async def async_fetch(req_id: int, delay: float) -> tuple[str, int]:
    """原生异步非阻塞协程：遇到 await asyncio.sleep 立刻把 CPU 控制权让回事件循环！"""
    await asyncio.sleep(delay)
    return f"async-ok-{req_id}", threading.get_ident()


async def demo_100_requests_battle() -> None:
    section("实验 1（震撼对比）：100 个 0.5s 慢 I/O 请求 —— 同步 50s vs asyncio ~0.5s！")

    # 1. 同步实测前 4 条（避免让你苦等 50 秒）
    sample_n = 4
    delay = 0.5
    t0 = time.perf_counter()
    for i in range(sample_n):
        sync_fetch(i, delay)
    sync_sample_sec = time.perf_counter() - t0
    estimated_sync_100 = sync_sample_sec * (100 / sample_n)
    print(f"  [同步串行] 实测 {sample_n} 个请求耗时 {sync_sample_sec:.2f} s -> 100 个请求预计需 {estimated_sync_100:.1f} s！")

    # 2. asyncio 真正实测 100 个 0.5s 请求全量并发！
    t0 = time.perf_counter()
    results = await asyncio.gather(*(async_fetch(i, delay) for i in range(100)))
    async_sec = time.perf_counter() - t0

    thread_ids = {tid for _, tid in results}
    speedup = estimated_sync_100 / async_sec
    print(f"  [asyncio]  实测 100 个请求全部完成仅耗时: {async_sec:.3f} s（加速约 {speedup:.0f} 倍！）")
    print(f"  [核心真相] 100 个并发协程使用的 OS 线程数: {len(thread_ids)} 个（单线程事件循环调度！）")
    assert len(results) == 100
    assert len(thread_ids) == 1
    assert async_sec < 1.2


async def demo_fake_async_vs_taskgroup() -> None:
    section("实验 2：避开“假异步”陷阱 + Python 3.11+ TaskGroup 结构化并发")

    delay = 0.15
    # ❌ 假异步：在 for 循环里直接 await，必须等第 1 个结束才启动第 2 个，退化成串行！
    t0 = time.perf_counter()
    fake_results = []
    for i in range(5):
        res, _ = await async_fetch(i, delay)
        fake_results.append(res)
    fake_sec = time.perf_counter() - t0
    print(f"  [假异步 - 顺序 await] 5 个 0.15s 请求耗时: {fake_sec:.3f} s（完全没并发！）")

    # ✅ 真并发：使用 Python 3.11+ 推荐的 asyncio.TaskGroup（结构化并发）
    t0 = time.perf_counter()
    tasks: list[asyncio.Task[tuple[str, int]]] = []
    async with asyncio.TaskGroup() as tg:
        for i in range(5):
            tasks.append(tg.create_task(async_fetch(i, delay)))
    # 离开 async with TaskGroup 后，保证全部子任务都已完成且无孤儿任务残留！
    tg_sec = time.perf_counter() - t0
    real_results = [t.result()[0] for t in tasks]
    print(f"  [真并发 - TaskGroup]  5 个 0.15s 请求耗时: {tg_sec:.3f} s（5 倍提速！）")

    assert fake_results == real_results
    assert fake_sec > 0.65
    assert tg_sec < 0.35


async def demo_semaphore_and_timeout() -> None:
    section("实验 3：工业级护栏 —— Semaphore 限制最大并发度 + asyncio.timeout 超时熔断")

    max_concurrency = 5
    sem = asyncio.Semaphore(max_concurrency)
    in_flight = 0
    peak_in_flight = 0

    async def limited_call(req_id: int) -> int:
        nonlocal in_flight, peak_in_flight
        # 必须先拿到信号量通行证才能发请求，最多同时放行 5 个！
        async with sem:
            in_flight += 1
            if in_flight > peak_in_flight:
                peak_in_flight = in_flight
            await asyncio.sleep(0.08)
            in_flight -= 1
            return req_id

    t0 = time.perf_counter()
    completed = await asyncio.gather(*(limited_call(i) for i in range(20)))
    elapsed = time.perf_counter() - t0
    print(
        f"  [Semaphore(5)] 20 个 0.08s 任务分 4 批平滑完成，总耗时 {elapsed:.3f} s | "
        f"实测峰值同时在飞数: {peak_in_flight}（严格 <= {max_concurrency}！）"
    )
    assert len(completed) == 20
    assert peak_in_flight == max_concurrency

    # 超时护栏（Python 3.11+ asyncio.timeout）：绝不允许慢接口无限期挂死
    try:
        async with asyncio.timeout(0.1):
            await asyncio.sleep(2.0)
    except TimeoutError:
        print("  [asyncio.timeout] 成功在 0.1s 精准熔断一个 2.0s 慢请求，抛出 TimeoutError！")
    else:
        raise AssertionError("预期应触发 TimeoutError")


async def main() -> None:
    await demo_100_requests_battle()
    await demo_fake_async_vs_taskgroup()
    await demo_semaphore_and_timeout()
    print("\n[OK] Demo 1 全部 asyncio 高并发、TaskGroup 与限流超时实验通过！")


if __name__ == "__main__":
    asyncio.run(main())
