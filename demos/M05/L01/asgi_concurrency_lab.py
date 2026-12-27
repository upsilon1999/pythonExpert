"""M05-L01 核心 Demo 2：ASGI 事件循环并发实测——async def vs def（线程池）vs 阻塞毒药。

核心目的：
    用可复现的真实并发耗时与线程 ID，一次彻底搞懂 FastAPI 在 ASGI 架构下对三种路由写法的调度机制：
    1. `async def` + `await asyncio.sleep()`   -> 主事件循环单线程高并发（最优，~0.4s）
    2. `def` + `time.sleep()`                  -> 自动丢进 AnyIO 线程池并发执行（安全兜底，~0.4s）
    3. `async def` + `time.sleep()`（毒药！）  -> 卡死整个主事件循环，5 并发退化成串行（灾难，~2.0s）

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L01\\asgi_concurrency_lab.py
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Annotated

import httpx
from fastapi import FastAPI, Query

app = FastAPI(title="M05-L01 ASGI 并发调度实验室", version="1.0.0")


# ==============================================================================
# 1. 三种典型路由写法对照
# ==============================================================================
@app.get("/lab/async-ok")
async def route_async_ok(
    req_id: Annotated[int, Query(ge=1)] = 1,
    delay: Annotated[float, Query(gt=0, le=5.0)] = 0.4,
) -> dict[str, object]:
    """【最佳实践】异步路由 + 异步非阻塞 I/O（例如 asyncpg / httpx / redis.asyncio）。"""
    t0 = time.perf_counter()
    await asyncio.sleep(delay)
    thread = threading.current_thread()
    return {
        "mode": "async def + await asyncio.sleep",
        "req_id": req_id,
        "thread_name": thread.name,
        "thread_id": thread.ident,
        "handler_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


@app.get("/lab/sync-threadpool")
def route_sync_threadpool(
    req_id: Annotated[int, Query(ge=1)] = 1,
    delay: Annotated[float, Query(gt=0, le=5.0)] = 0.4,
) -> dict[str, object]:
    """【安全兜底】普通同步路由 + 同步阻塞 I/O（例如老式 requests / 同步数据库驱动）。

    FastAPI（底层 Starlette + AnyIO）看到普通 `def` 路由后，会自动调用线程池执行它，
    防止同步阻塞代码卡死主事件循环！
    """
    t0 = time.perf_counter()
    time.sleep(delay)
    thread = threading.current_thread()
    return {
        "mode": "def + time.sleep (AnyIO ThreadPool)",
        "req_id": req_id,
        "thread_name": thread.name,
        "thread_id": thread.ident,
        "handler_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


@app.get("/lab/async-blocking-disaster")
async def route_async_blocking_disaster(
    req_id: Annotated[int, Query(ge=1)] = 1,
    delay: Annotated[float, Query(gt=0, le=5.0)] = 0.4,
) -> dict[str, object]:
    """【线上头号毒药】在 `async def` 里误写同步阻塞调用 `time.sleep()`！

    因为声明了 `async def`，FastAPI 信任你会自己 `await`，所以直接在主事件循环线程上跑它；
    结果 `time.sleep()` 把主线程彻底冻结，所有并发请求全部被迫排队串行！
    """
    t0 = time.perf_counter()
    time.sleep(delay)  # 致命错误：阻塞了整个 ASGI 事件循环！
    thread = threading.current_thread()
    return {
        "mode": "async def + time.sleep (BLOCKING DISASTER)",
        "req_id": req_id,
        "thread_name": thread.name,
        "thread_id": thread.ident,
        "handler_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


# ==============================================================================
# 2. 使用 httpx.AsyncClient + ASGITransport 发起真实并发对比实验
# ==============================================================================
async def run_concurrent_batch(
    client: httpx.AsyncClient,
    label: str,
    path: str,
    concurrency: int,
    delay: float,
) -> tuple[str, float, int]:
    print(f"\n>>> 实验：{label}")
    print(f"    目标接口：{path} | 并发数 = {concurrency} | 单请求模拟 I/O = {delay:.1f}s")

    t_start = time.perf_counter()
    tasks = [
        client.get(path, params={"req_id": i, "delay": delay})
        for i in range(1, concurrency + 1)
    ]
    responses = await asyncio.gather(*tasks)
    total_elapsed = time.perf_counter() - t_start

    thread_ids: set[int] = set()
    for resp in responses:
        assert resp.status_code == 200, f"预期 200，实际 {resp.status_code}"
        data = resp.json()
        thread_ids.add(int(data["thread_id"]))
        print(
            f"    - req_id={data['req_id']} | "
            f"thread_id={data['thread_id']:<6} ({data['thread_name']}) | "
            f"单次耗时={data['handler_ms']} ms"
        )

    print(
        f"    [汇总] {concurrency} 个并发请求墙上总耗时 = {total_elapsed:.2f} s | "
        f"参与执行线程数 = {len(thread_ids)}"
    )
    return label, total_elapsed, len(thread_ids)


async def main() -> None:
    concurrency = 5
    delay = 0.4
    main_tid = threading.current_thread().ident

    print("=" * 78)
    print(" M05-L01 ASGI 并发调度实测：async def vs def（线程池）vs async 阻塞毒药")
    print("=" * 78)
    print(f"主事件循环线程（MainThread）ID = {main_tid}")
    print(f"测试规格：同时发起 {concurrency} 个并发请求，每个请求模拟 {delay:.1f} 秒外部 I/O")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        results = [
            await run_concurrent_batch(
                client,
                "1) async def + await asyncio.sleep（纯异步事件循环）",
                "/lab/async-ok",
                concurrency,
                delay,
            ),
            await run_concurrent_batch(
                client,
                "2) def + time.sleep（FastAPI 自动丢入 AnyIO 线程池）",
                "/lab/sync-threadpool",
                concurrency,
                delay,
            ),
            await run_concurrent_batch(
                client,
                "3) async def + time.sleep（致命毒药：卡死主事件循环！）",
                "/lab/async-blocking-disaster",
                concurrency,
                delay,
            ),
        ]

    print("\n" + "=" * 78)
    print(" 最终对比结论（盯紧“总耗时”与“参与线程数”两项指标！）")
    print("=" * 78)
    for label, elapsed, n_threads in results:
        print(f"  • {label}")
        print(f"    -> 5 并发墙上总耗时 = {elapsed:.2f} s | 参与执行线程数 = {n_threads}")
    print("-" * 78)
    print(
        "工程铁律：\n"
        "  • 使用异步驱动（asyncpg / httpx / redis.asyncio）-> 用 `async def` + `await`（1 线程扛千级并发）；\n"
        "  • 必须调用同步阻塞库（requests / 老驱动 / 重型同步 SDK）-> 用普通 `def`（交由线程池，绝不阻塞主循环）；\n"
        "  • 绝对禁止在 `async def` 中裸调同步阻塞函数（time.sleep / requests.get 等）！"
    )


if __name__ == "__main__":
    asyncio.run(main())
