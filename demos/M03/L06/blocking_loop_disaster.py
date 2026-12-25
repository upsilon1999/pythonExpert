"""
M03-L06 核心 L3 Demo 2：异步世界的头号毒药 —— 阻塞事件循环事故复现与 asyncio.to_thread 急救

业务场景：
  假设你写了一个 FastAPI 异步服务，事件循环（单线程）同时服务着：
  - 一个每 100ms 响应一次的高频健康检查/用户心跳接口（heartbeat）；
  - 一个业务接口（slow_endpoint）。

实验设计：
  1. 事故现场（毒药代码）：在 async def 里误调同步阻塞函数 `time.sleep(0.8)`！
     结果：整个单线程事件循环被彻底冻僵 800ms，心跳接口的响应延迟直接从 100ms 飙升到 800+ ms，
     所有其他在线用户全部卡死！
  2. 正解 A（原生异步 I/O）：改用 `await asyncio.sleep(0.8)`（生产中对应 httpx / asyncpg / redis.asyncio），
     心跳间隔稳如泰山保持在 ~100ms！
  3. 正解 B（老同步库急救）：遇到没有异步版的同步库（如老旧 SDK / 同步文件压缩），用
     `await asyncio.to_thread(legacy_blocking_sdk, 0.8)` 扔进后台线程池，事件循环瞬间恢复丝滑！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L06\\blocking_loop_disaster.py
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable


def section(title: str) -> None:
    print(f"\n{'=' * 72}")
    print(f" {title}")
    print("=" * 72)


def legacy_blocking_sdk(seconds: float) -> str:
    """模拟第三方同步阻塞库（如 requests.get / 同步数据库驱动 / 重计算压缩）。"""
    time.sleep(seconds)
    return "sdk-done"


async def bad_blocking_handler() -> str:
    """❌ 异步世界头号毒药：在 async def 里直接调用同步阻塞代码！"""
    return legacy_blocking_sdk(0.8)


async def good_native_async_handler() -> str:
    """✅ 正解 A：全程使用原生异步非阻塞 I/O（遇到 await 立即让出事件循环）。"""
    await asyncio.sleep(0.8)
    return "async-done"


async def good_to_thread_handler() -> str:
    """✅ 正解 B：实在绕不开同步阻塞库时，用 asyncio.to_thread() 丢给后台线程池执行！"""
    return await asyncio.to_thread(legacy_blocking_sdk, 0.8)


async def measure_heartbeat_jitter(
    label: str,
    slow_coro_factory: Callable[[], Awaitable[str]],
) -> float:
    """
    同时跑一个 100ms 周期的心跳探针和待测慢接口，记录心跳最大卡顿间隔（ms）。
    健康异步服务的心跳间隔应接近 100ms；如果飙到 800ms+，说明事件循环被彻底卡死了！
    """
    done = asyncio.Event()
    gaps_ms: list[float] = []

    async def heartbeat_probe() -> None:
        last = time.perf_counter()
        while not done.is_set():
            await asyncio.sleep(0.1)
            now = time.perf_counter()
            gaps_ms.append((now - last) * 1000)
            last = now

    probe_task = asyncio.create_task(heartbeat_probe())
    # 先让心跳正常跳 2 下，再触发慢接口
    await asyncio.sleep(0.22)

    t0 = time.perf_counter()
    res = await slow_coro_factory()
    slow_ms = (time.perf_counter() - t0) * 1000

    done.set()
    await probe_task

    max_gap_ms = max(gaps_ms)
    print(f"  [{label}] 慢接口返回: {res:<10} (耗时 {slow_ms:6.1f} ms)")
    print(f"    心跳各次间隔 (ms): {[round(g, 1) for g in gaps_ms]}")
    print(f"    最大心跳卡顿间隔:  {max_gap_ms:.1f} ms")
    return max_gap_ms


async def main() -> None:
    section("实验 1（事故现场）：在 async def 里误用同步 time.sleep(0.8) 冻僵事件循环！")
    bad_max_gap = await measure_heartbeat_jitter("毒药-同步阻塞", bad_blocking_handler)
    print("  结论：原本 100ms 一次的健康心跳被活生生卡死超过 800ms，全站所有并发请求一起瘫痪！")
    assert bad_max_gap > 700.0

    section("实验 2（正解 A）：改用原生异步非阻塞 await asyncio.sleep(0.8)")
    native_max_gap = await measure_heartbeat_jitter("正解A-原生异步", good_native_async_handler)
    print("  结论：慢接口等待 800ms 期间，心跳始终丝滑维持在 ~100ms，零卡顿！")
    assert native_max_gap < 220.0

    section("实验 3（正解 B）：旧同步阻塞库用 await asyncio.to_thread() 扔进后台线程池")
    thread_max_gap = await measure_heartbeat_jitter("正解B-to_thread", good_to_thread_handler)
    print("  结论：即使底层是同步阻塞 SDK，经 to_thread 隔离后事件循环依然丝滑不卡死！")
    assert thread_max_gap < 220.0

    print("\n[OK] Demo 2 全部事件循环阻塞复现与修复实验通过！")


if __name__ == "__main__":
    asyncio.run(main())
