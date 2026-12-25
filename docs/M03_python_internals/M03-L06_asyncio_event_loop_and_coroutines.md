# M03-L06｜现代 Python 并发核心：`asyncio` 事件循环与协程（M03 阶段收官）

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 6 / 6 单元｜**`L3 困难` & M03 阶段毕业里程碑**）  
> **前置依赖**：`M03-L01`（`yield` 挂起与恢复）、`M03-L03`（`with` 上下文管理器）、`M03-L05`（多线程/多进程并发实战）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L06/async_vs_sync_io.py`（L3 核心 Demo 1：100 个 0.5s 慢 I/O 请求单线程 **0.515 s** 完成 vs 同步 50s、假异步 vs `TaskGroup`、`Semaphore` 限流与 `asyncio.timeout` 超时熔断）
> - `demos/M03/L06/blocking_loop_disaster.py`（L3 核心 Demo 2：异步世界的头号毒药——误用同步 `time.sleep` 冻僵事件循环导致全站心跳卡死 **816 ms**，对比原生 `asyncio.sleep` 与 `asyncio.to_thread` 急救）

---

## 0. 本节学习导航与知识点难度分析

恭喜你抵达 **M03 阶段的压轴终章**！

在 `M03-L05` 我们学了多线程与多进程，现在请思考一个决定现代高并发 Web 架构命运的问题：

> 你的 FastAPI 后端接口收到 **10,000 个用户同时在线发起请求**，每个请求都要查一次数据库、查一次 Redis、调一次第三方支付（99% 的时间都在“等网络回包”）。  
> 如果用 `M03-L05` 的多线程：每个 OS 线程默认要吃掉 **1 MB ~ 8 MB 栈内存（Stack，操作系统专门分配给每个线程用于存放函数调用层级与局部变量的私密内存区）**，开 10,000 个线程光栈内存就爆掉 **10 GB+**，操作系统光是在 10,000 个线程间疯狂做上下文切换就能把 CPU 拖死！

怎么办？现代 Python（以及 Node.js、Go、FastAPI、Uvicorn）的终极答案正是——**`asyncio` 异步非阻塞 I/O 与协程（Coroutine）**！它只需要 **1 个操作系统线程**，就能轻松同时托起**成千上万个并发网络请求**，每个协程仅占几 KB 内存，几乎零切换开销！学透本节，你就真正拿到了打开 `M05` FastAPI 与 SQLAlchemy 2.0 Async 现代异步工程大门的钥匙！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 同步阻塞 vs 异步非阻塞 I/O | `L2` | 把“异步”误以为是“多线程自动在后台跑”（错！`asyncio` 默认全程只有 **1 个线程**，靠的是“等 I/O 时主动让出 CPU 去干别的活”的**协作式多任务**）。 |
| **`async/await`、Task 与事件循环（Event Loop）调度** | `L3` | ① 以为调用 `async def fetch():` 就会立刻执行函数（错！它和 `M03-L01` 的 `yield` 生成器一样，直接调用只会返回一个未运行的**协程对象**，不 `await` 或 `create_task` 还会触发 `RuntimeWarning: coroutine was never awaited`！）；② **写出“假异步”**：在 `for` 循环里一个接一个写 `await fetch(i)`，虽然满篇都是 `async/await`，实际却完全退化成串行执行！ |
| `asyncio.gather` / `TaskGroup` / `Semaphore` 并发控制 | `L2` | ① 一股脑把 5,000 个 URL 扔进 `asyncio.gather()` 同时发请求，瞬间把对方服务器或自家数据库连接池打爆（忘了用 **`asyncio.Semaphore` 信号量限流**！）；② 不了解 Python 3.11+ 推荐的 **`asyncio.TaskGroup`（结构化并发）**相比老式 `gather` 在自动取消防孤儿任务上的优势。 |
| **L3 致命误区：在协程中调用同步阻塞代码** | `L3` | **FastAPI 线上事故第一大元凶！** 写着 `async def get_order():`，顺手在里面调了一句同步 `requests.get(...)` 或 `time.sleep(2)` —— 瞬间把整个单线程事件循环冻僵 2 秒，**导致同一台机器上其他 999 个无辜用户的请求全部一起卡死！** |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L3）：100 并发 0.5 秒完成 + 假异步 + 限流** | **1 位顶级国际象棋大师同时下 100 盘车轮战（事件循环）**：大师走到第 1 桌落下一子（发起网络请求），**绝不站在原地死等对手思考 0.5 秒（`await` 主动交权）**，立刻转身去下第 2 桌、第 3 桌……绕完 100 桌回来时第 1 桌对手刚好思考完！1 位大师（1 个线程）0.5 秒搞定 100 盘！而如果同时只给 5 张棋盘桌（`Semaphore(5)`），大师就精准控制最多 5 盘同时进行！ | `demos/M03/L06/async_vs_sync_io.py` | 100 个 0.5s 慢请求：同步预计 `50.0 s` vs `asyncio` 仅 **`0.515 s`（97 倍提速，且仅用 1 个 OS 线程！）**；顺序 `await` 假异步耗 `0.786 s` vs `TaskGroup` 仅 `0.160 s`；`Semaphore(5)` 将 20 个并发任务峰值死死压在 `5`；`asyncio.timeout(0.1)` 精准熔断。 | 单线程事件循环 + I/O 多路复用；协程挂起与 `Task` 并发调度；信号量限流与超时护栏。 |
| **Demo 2（核心 L3）：阻塞事件循环事故复现与 `to_thread` 修复** | **下车轮战的大师突然在 3 号桌原地发呆玩手机 0.8 秒**：因为整个棋馆只有这 1 位大师（单线程事件循环），只要他在 3 号桌干等不动（调用同步 `time.sleep` / `requests.get`），其余 99 桌（包括 `/healthz` 心跳）全都得陪着他一起干瞪眼！正解是换成异步等待，或者把这桌交给旁边助教去盯（`asyncio.to_thread`）！ | `demos/M03/L06/blocking_loop_disaster.py` | 毒药代码 `time.sleep(0.8)` 让 100ms 心跳间隔瞬间卡死飙到 **`816.0 ms`**；改用 `await asyncio.sleep(0.8)` 或 `await asyncio.to_thread(legacy_sdk, 0.8)` 后，10 次心跳全程丝滑维持在 **`~100-114 ms`**！ | 协作式多任务没有强制 5ms 抢占；**事件循环绝不能被同步阻塞代码霸占**；`asyncio.to_thread` 是兼容同步老库的救命桥。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **画图讲透事件循环调度**：能清晰说明单线程事件循环如何配合操作系统 I/O 多路复用（`epoll` / `IOCP`）在成千上万个协程之间无阻塞切换。
2. **写出地道现代 `asyncio` 代码**：熟练使用 `asyncio.run`、`TaskGroup`、`gather`、`Semaphore`、`asyncio.timeout`，彻底杜绝“顺序 `await` 假异步”和“无上限并发打爆下游”。
3. **敏锐揪出异步代码里的同步毒药**：一眼识别 `async def` 里的阻塞隐患（`time.sleep`/`requests`/同步驱动），知道何时替换为原生异步库、何时用 `asyncio.to_thread()` 隔离。

---

## 1. 环境准备：进入工作区并激活环境

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
```

**预期终端输出**：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
```

---

## 2. 事件循环、协程与现代并发控制（L3 / L2）

### 2.1 从 `yield` 到 `async/await`：单线程凭什么能并发 10,000 个请求？

先用 5 句大白话打通 `asyncio` 的全部核心术语：
1. **同步阻塞 I/O（Synchronous Blocking I/O）**：发一个网络请求后，整个线程原地傻等服务器回包，啥也不干。
2. **异步非阻塞 I/O（Asynchronous Non-blocking I/O）**：把网络请求交给操作系统底层网卡去盯，当前线程立刻转身去处理其他用户的请求；等数据回来，操作系统再拍拍肩膀通知你继续处理！
3. **协程（Coroutine，用 `async def` 定义的特殊函数）**：本质上正是 `M03-L01` `yield` 生成器的超级进化版！执行到 **`await`（交权挂起点）**时，协程像生成器遇到 `yield` 一样把自己的局部变量原地冻结，并把 CPU 控制权**主动交还给事件循环**——这就是**协作式多任务（Cooperative Multitasking，大家自觉在等待时让位，不像 OS 线程那样靠内核暴力打断抢占）**！
4. **事件循环（Event Loop）**：整个 `asyncio` 程序的“单线程总调度官”（由 `asyncio.run(main())` 创建并启动）。它内部维护一个待运行任务队列，并借助操作系统的 **I/O 多路复用（I/O Multiplexing，在 Linux 上叫 `epoll`，在 Windows 上叫 `IOCP / ProactorEventLoop`，就像一位能同时盯紧 10,000 张快递单号的超级前台）**——谁的网络数据到了，事件循环就立刻把对应暂停的协程唤醒接着往下跑！
5. **任务（`asyncio.Task`）**：直接 `await coro()` 只是同步按顺序等它跑完；只有把协程包装成 **`Task`**（通过 `asyncio.create_task()`、`asyncio.gather()` 或 `asyncio.TaskGroup()`），事件循环才会真正把多个协程**同时排期并发跑起来**！

```mermaid
flowchart TD
    Loop["事件循环 Event Loop（仅 1 个 OS 线程）"] -->|"① 启动并推进"| T1["Task 1: 查用户 DB"]
    T1 -->|"② 遇到 await db.fetch()\n把 Socket 托管给 OS，主动挂起让权"| OS["操作系统 I/O 多路复用\n(Windows IOCP / Linux epoll)\n同时监听成千上万个连接"]
    Loop -->|"③ 零空闲！立刻切去跑"| T2["Task 2: 调支付 HTTP"]
    T2 -->|"④ 遇到 await http.get()\n托管给 OS，挂起让权"| OS
    OS -->|"⑤ Task 1 数据到达，触发就绪事件！"| Loop
    Loop -->|"⑥ 唤醒 Task 1 从 await 下一行无缝继续！"| T1
```

### 2.2 现代 `asyncio` 四大核心原语怎么选？

| 工具 | 适用场景 | 工程亮点 |
| :--- | :--- | :--- |
| **`asyncio.TaskGroup()`**（Python 3.11+ 首推） | **结构化并发（Structured Concurrency）**：一组紧密关联的并发子任务，要求全部成功或一损俱损 | 离开 `async with` 时保证所有子任务要么全完成、要么在任意一个报错时**自动取消其余未完成任务**，彻底消灭失控的后台“孤儿任务”！ |
| **`asyncio.gather(*coros, return_exceptions=...)`** | 需要按输入顺序一次性收集全部结果列表，或允许部分失败（`return_exceptions=True`） | 写法简洁经典，适合批量并发采集并汇总结果。 |
| **`asyncio.Semaphore(n)`** | **信号量（并发通行证限流器）** | 像停车场只有 `n` 个车位一样，强行把同时在飞的请求数锁死在 `n` 以内，保护下游数据库/API 不被瞬间打瘫！ |
| **`asyncio.timeout(sec)`**（Python 3.11+） | **超时熔断上下文管理器** | 超过 `sec` 秒未完成自动取消内部协程并抛出标准 `TimeoutError`（记住：**永远不要发一个没有超时的网络请求！**）。 |

### 2.3 Demo 1 实战：100 个慢请求 0.5 秒跑完、假异步对比与限流超时

完整阅读 `demos/M03/L06/async_vs_sync_io.py`：

```python
# 文件路径：demos/M03/L06/async_vs_sync_io.py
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
```

> **代码细节顺手科普**：
> - `asyncio.gather(*(async_fetch(i, delay) for i in range(100)))` 里的星号 `*`（复习 `M02-L04` 参数解包）会把 100 个协程逐个拆成 100 个位置参数传给 `gather`；
> - `threading.get_ident()` 返回当前操作系统线程的唯一数字 ID——我们把 100 个并发协程返回的线程 ID 放进 `set` 去重后长度严格为 `1`，铁证 100 路并发全都在同 1 个线程内丝滑跑完！

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L06\async_vs_sync_io.py
```

**实测预期终端输出**：

```text
========================================================================
 实验 1（震撼对比）：100 个 0.5s 慢 I/O 请求 —— 同步 50s vs asyncio ~0.5s！
========================================================================
  [同步串行] 实测 4 个请求耗时 2.00 s -> 100 个请求预计需 50.0 s！
  [asyncio]  实测 100 个请求全部完成仅耗时: 0.515 s（加速约 97 倍！）
  [核心真相] 100 个并发协程使用的 OS 线程数: 1 个（单线程事件循环调度！）

========================================================================
 实验 2：避开“假异步”陷阱 + Python 3.11+ TaskGroup 结构化并发
========================================================================
  [假异步 - 顺序 await] 5 个 0.15s 请求耗时: 0.786 s（完全没并发！）
  [真并发 - TaskGroup]  5 个 0.15s 请求耗时: 0.160 s（5 倍提速！）

========================================================================
 实验 3：工业级护栏 —— Semaphore 限制最大并发度 + asyncio.timeout 超时熔断
========================================================================
  [Semaphore(5)] 20 个 0.08s 任务分 4 批平滑完成，总耗时 0.367 s | 实测峰值同时在飞数: 5（严格 <= 5！）
  [asyncio.timeout] 成功在 0.1s 精准熔断一个 2.0s 慢请求，抛出 TimeoutError！

[OK] Demo 1 全部 asyncio 高并发、TaskGroup 与限流超时实验通过！
```

---

## 3. 致命误区：在协程中调用同步阻塞代码的线上灾难（L3）

### 3.1 为什么一句 `requests.get()` 能让整台 FastAPI 服务器瞬间假死？

请牢记 `asyncio` 最底层的铁律：**事件循环是单线程、协作式调度的——只有当你执行到 `await` 时，它才有机会切去服务下一个用户！**

如果你在 `async def` 协程里调用了任何**同步阻塞“毒药”**（例如 `time.sleep()`、`requests.get()`、同步数据库查询、重度纯 CPU 循环），因为没有遇到 `await`，当前协程就会像赖着不走的钉子户一样**霸占住唯一的事件循环线程**，导致所有其他用户的请求、健康检查心跳、WebSocket 长连接（如实时聊天室推送）全部原地冻结！

### 3.2 生产级“毒药替换对照表”（背下来，M05 写 FastAPI 直接用！）

| 场景 | ❌ 同步阻塞毒药（严禁直调进 `async def`！） | ✅ 原生异步替代品（首选） | ✅ 万不得已的急救桥 |
| :--- | :--- | :--- | :--- |
| 延时等待 | `time.sleep(n)` | `await asyncio.sleep(n)` | — |
| HTTP 请求 | `requests.get(...)` / `urllib` | `httpx.AsyncClient` / `aiohttp` | `await asyncio.to_thread(requests.get, ...)` |
| PostgreSQL 数据库 | `psycopg2` / 同步 SQLAlchemy | `asyncpg` + `SQLAlchemy 2.0 Async` | `await asyncio.to_thread(...)` |
| Redis 缓存 | 同步 `redis.Redis` | `redis.asyncio.Redis` | `await asyncio.to_thread(...)` |
| 大文件压缩 / 重 CPU 运算 | 直接在 `async def` 里同步计算 | `await asyncio.get_running_loop().run_in_executor(process_pool, cpu_fn, arg)` | `await asyncio.to_thread(...)`（若底层 C 释放 GIL） |

### 3.3 Demo 2 实战：心跳卡死 816 ms 事故现场与 `to_thread` 急救

完整阅读 `demos/M03/L06/blocking_loop_disaster.py`：

```python
# 文件路径：demos/M03/L06/blocking_loop_disaster.py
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
```

> **代码细节顺手科普**：
> - **`asyncio.Event()`（异步状态旗帜）**：初始为未举旗（`is_set() == False`）；主协程跑完慢接口后调用 `done.set()` 举起停表旗帜，后台 `heartbeat_probe()` 看到旗帜就优雅退出循环。
> - **`Callable[[], Awaitable[str]]`**：类型注解里的 **`Awaitable[T]`（可等待对象）**代表所有能放在 `await` 后面的东西（协程、`Task`、`Future`）。

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L06\blocking_loop_disaster.py
```

**实测预期终端输出**：

```text
========================================================================
 实验 1（事故现场）：在 async def 里误用同步 time.sleep(0.8) 冻僵事件循环！
========================================================================
  [毒药-同步阻塞] 慢接口返回: sdk-done   (耗时  800.4 ms)
    心跳各次间隔 (ms): [100.5, 111.0, 816.0]
    最大心跳卡顿间隔:  816.0 ms
  结论：原本 100ms 一次的健康心跳被活生生卡死超过 800ms，全站所有并发请求一起瘫痪！

========================================================================
 实验 2（正解 A）：改用原生异步非阻塞 await asyncio.sleep(0.8)
========================================================================
  [正解A-原生异步] 慢接口返回: async-done (耗时  811.4 ms)
    心跳各次间隔 (ms): [102.4, 114.5, 110.7, 108.7, 112.0, 100.6, 102.5, 111.6, 105.9, 101.6]
    最大心跳卡顿间隔:  114.5 ms
  结论：慢接口等待 800ms 期间，心跳始终丝滑维持在 ~100ms，零卡顿！

========================================================================
 实验 3（正解 B）：旧同步阻塞库用 await asyncio.to_thread() 扔进后台线程池
========================================================================
  [正解B-to_thread] 慢接口返回: sdk-done   (耗时  806.1 ms)
    心跳各次间隔 (ms): [111.0, 113.4, 104.8, 102.0, 102.5, 111.0, 103.8, 100.1, 104.0, 100.9]
    最大心跳卡顿间隔:  113.4 ms
  结论：即使底层是同步阻塞 SDK，经 to_thread 隔离后事件循环依然丝滑不卡死！

[OK] Demo 2 全部事件循环阻塞复现与修复实验通过！
```

---

## 4. M03 并发模型终极选型决策表（横扫一切并发面试！）

学完 `M03-L04`（GIL）、`M03-L05`（多线程/多进程）与 `M03-L06`（`asyncio`），把这张终极决策表印在脑海里：

| 业务特征 | 推荐并发武器 | 典型后端案例 | 内存与切换开销 |
| :--- | :--- | :--- | :--- |
| **高并发 I/O 密集（成百上千连接）** | **`asyncio` 协程**（首选！） | FastAPI Web 接口、异步查 PG/Redis、高并发网关/爬虫 | **极低**（单线程 + 每协程几 KB） |
| **中低并发 I/O 密集 + 只能用同步老库** | **`ThreadPoolExecutor`** 或 **`asyncio.to_thread`** | 调用老旧同步第三方 SDK、少量并发读写本地磁盘 | 中等（每线程 1~8 MB 栈） |
| **纯 Python 重度 CPU 密集计算** | **`ProcessPoolExecutor`**（多进程绕过 GIL） | GB 级日志分片解析（项目 1）、图像处理、加解密、科学计算 | 较高（每进程独立解释器） |
| **生产 Web 服务的终极黄金组合** | **多进程 Worker × 每进程内 `asyncio` 事件循环** | `M06-L05` 将学习的生产级 ASGI 服务器组合（Gunicorn + 4 × Uvicorn Async Worker） | 既打满多核 CPU，又单核扛住数千并发 I/O！ |

---

## 5. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **`RuntimeWarning: coroutine 'fetch' was never awaited`** | 直接写了 `fetch()` 而忘了加 `await` 或 `asyncio.create_task()`，协程对象只被创建出来却从未启动！ | 在 `async def` 内部永远用 `await fetch()` 或交给 `TaskGroup` / `gather` 调度。 |
| **坑 2** | **`RuntimeError: asyncio.run() cannot be called from a running event loop`** | 在已经处于事件循环内部的代码（如 FastAPI 路由函数、Jupyter Notebook 单元格、`pytest-asyncio` 测试里）又调用了一次 `asyncio.run(...)`！ | 在事件循环内部**直接 `await`** 即可，绝不再套 `asyncio.run()`（只有程序最顶层同步入口 `if __name__ == "__main__":` 才调 `asyncio.run()`）。 |
| **坑 3** | **“火后即忘”的后台任务突然莫名其妙消失不执行** | 写了 `asyncio.create_task(bg_job())` 却**没把返回的 `Task` 对象存进变量或集合**！Python 事件循环对任务只持有**弱引用（复习 `M03-L04`！）**，任务跑一半可能直接被垃圾回收器销毁！ | 优先用 `async with asyncio.TaskGroup()`；如果确需后台任务，必须把 `task` 放进一个强引用 `background_tasks: set[asyncio.Task[object]]` 并在完成回调 `task.add_done_callback(background_tasks.discard)` 里移除！ |
| **坑 4** | **`TaskGroup` 里有子任务抛异常，用普通 `except ValueError:` 居然没抓到！** | Python 3.11+ 的 `TaskGroup` 可能同时收集多个子任务的异常，因此会统一打包成 **`ExceptionGroup`（异常组）**抛出！ | 捕获 `TaskGroup` 内部异常请使用 Python 3.11+ 新增的 **`except* ValueError as eg:`** 语法（星号异常组捕获），精准拆包处理！ |
| **坑 5** | **Windows 11 下某些异步网络库退出时偶发 `RuntimeError: Event loop is closed`** | Windows 默认使用 `ProactorEventLoop`（基于 Windows IOCP），在旧版第三方库未彻底关闭连接池就退出进程时容易触发清理顺序告警。 | 永远用 **`async with`**（异步上下文管理器，如 `async with httpx.AsyncClient() as client:`）规范关闭所有异步客户端与连接池！ |

---

## 6. 分层练习与 M03 阶段毕业总验收

### 6.1 基础巩固题（3 题）

**题 1（揪出假异步并改造）**：  
下面这段代码想同时查询 3 个微服务（用户信息 200ms、订单列表 300ms、积分余额 150ms），但实测居然耗时 `650ms`！请指出问题，并用 `asyncio.TaskGroup` 改造成只需 `300ms` 的真并发版本：
```python
async def load_dashboard(user_id: int) -> dict[str, str]:
    profile = await fetch_profile(user_id)   # 200ms
    orders = await fetch_orders(user_id)     # 300ms
    points = await fetch_points(user_id)     # 150ms
    return {"profile": profile, "orders": orders, "points": points}
```

**题 2（识别同步阻塞“毒药”）**：  
你的同事在 FastAPI 的 `async def export_report():` 接口里写了下面 3 行代码，请逐行指出哪些是**事件循环毒药**，并给出对应修复方案：
```python
async def export_report() -> dict[str, str]:
    time.sleep(1.5)                          # 行 A
    resp = requests.get("https://api.x.com") # 行 B
    await asyncio.sleep(0.1)                 # 行 C
    return {"status": str(resp.status_code)}
```

**题 3（理解 `asyncio.Semaphore` 并发计算）**：  
有 12 个每个耗时 `0.5s` 的异步请求，经过 `asyncio.Semaphore(4)` 限流并发执行，理论上全部完成大约需要几秒？如果把信号量改成 `Semaphore(1)`，行为等价于什么？

---

### 6.2 进阶实战题（2 题｜直通现代异步后端实战）

**题 4（手写带限流 + 单任务超时的异步批量抓取器）**：  
编写一个异步函数 `batch_fetch(ids: list[int], *, max_concurrency: int = 3, per_item_timeout: float = 0.2) -> dict[int, str]`：
- 模拟 `mock_api(item_id)`：若 `item_id % 4 == 0` 则耗时 `0.5s`（必然超时），否则耗时 `0.08s` 返回 `f"ok-{item_id}"`；
- 使用 `asyncio.Semaphore(max_concurrency)` 控制并发上限；
- 对单个请求使用 `async with asyncio.timeout(per_item_timeout):`——单个超时捕获 `TimeoutError` 并把结果记为 `"TIMEOUT"`，**绝不能因为第 4 号超时而拖垮其余 7 个正常请求**！

**题 5（体验 `TaskGroup` 遇错自动取消与 `except*` 异常组捕获）**：  
用 `async with asyncio.TaskGroup() as tg:` 同时启动 2 个任务：
- `fast_fail()`：等待 `0.05s` 后抛出 `ValueError("配置损坏")`；
- `slow_worker()`：等待 `5.0s`（并在 `except asyncio.CancelledError:` 中打印 `"收到自动取消信号，立刻释放资源！"` 再 `raise`）；
运行并观察：`TaskGroup` 如何在 `0.05s` 瞬间自动取消掉 `slow_worker()`（绝不白白死等 5 秒！），并用 `except* ValueError as eg:` 精准捕获异常组！

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
**问题**：3 个无依赖关系的 `await` 顺序书写，变成串行累加 `200 + 300 + 150 = 650ms`！  
**修复（`TaskGroup` 并行拉取，总耗时由最慢的 300ms 决定）**：
```python
async def load_dashboard(user_id: int) -> dict[str, str]:
    async with asyncio.TaskGroup() as tg:
        t_profile = tg.create_task(fetch_profile(user_id))
        t_orders = tg.create_task(fetch_orders(user_id))
        t_points = tg.create_task(fetch_points(user_id))
    return {
        "profile": t_profile.result(),
        "orders": t_orders.result(),
        "points": t_points.result(),
    }
```

#### 题 2 参考答案
- **行 A（毒药！）**：`time.sleep(1.5)` 冻僵事件循环 1.5 秒 → 修复为 `await asyncio.sleep(1.5)`；
- **行 B（毒药！）**：同步 `requests.get` 阻塞事件循环 → 首选替换为 `async with httpx.AsyncClient() as client: resp = await client.get(...)`，或应急用 `await asyncio.to_thread(requests.get, "https://api.x.com")`；
- **行 C（健康）**：`await asyncio.sleep(0.1)` 是原生异步非阻塞调用。

#### 题 3 参考答案
- `Semaphore(4)`：12 个任务分 $12 / 4 = 3$ 批并发，约需 **$3 \times 0.5 = 1.5\text{ s}$**；
- `Semaphore(1)`：同一时刻只允许 1 个协程进入，行为等价于**串行执行**（也常当作异步互斥锁，等同于 `asyncio.Lock`）。

#### 题 4 参考答案
```python
import asyncio


async def mock_api(item_id: int) -> str:
    delay = 0.5 if item_id % 4 == 0 else 0.08
    await asyncio.sleep(delay)
    return f"ok-{item_id}"


async def batch_fetch(
    ids: list[int],
    *,
    max_concurrency: int = 3,
    per_item_timeout: float = 0.2,
) -> dict[int, str]:
    sem = asyncio.Semaphore(max_concurrency)

    async def fetch_one(item_id: int) -> tuple[int, str]:
        async with sem:
            try:
                async with asyncio.timeout(per_item_timeout):
                    return item_id, await mock_api(item_id)
            except TimeoutError:
                return item_id, "TIMEOUT"

    pairs = await asyncio.gather(*(fetch_one(i) for i in ids))
    return dict(pairs)


res = asyncio.run(batch_fetch(list(range(1, 9))))
assert res[1] == "ok-1" and res[4] == "TIMEOUT" and res[8] == "TIMEOUT"
```
> **架构细节品味**：注意这里 `async with sem:` 在外、`async with asyncio.timeout(...):` 在内——这意味着超时计时器**只计算真正发出请求后的执行时间**，不把在信号量外排队的时间算作超时；如果业务要求“包含排队在内的端到端总等待时间都不能超过 0.2s”，则应把 `timeout` 放在 `sem` 外面！

#### 题 5 参考答案
```python
import asyncio


async def fast_fail() -> None:
    await asyncio.sleep(0.05)
    raise ValueError("配置损坏")


async def slow_worker() -> None:
    try:
        await asyncio.sleep(5.0)
    except asyncio.CancelledError:
        print("slow_worker: 收到自动取消信号，立刻清理并退出！")
        raise  # 铁律：捕获 CancelledError 做完清理后必须重新 raise！


async def main() -> None:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(fast_fail())
            tg.create_task(slow_worker())
    except* ValueError as eg:
        print(f"主程序精准捕获异常组中的 {len(eg.exceptions)} 个 ValueError: {eg.exceptions[0]}")


asyncio.run(main())
```

</details>

---

### 6.4 M03 阶段毕业总验收清单（Milestone Gate）

对照 `MASTER_PLAN.md` 的 **M03 阶段验收标准**，完成以下全部 5 项打勾，即宣告 **M03 Python 进阶特性与运行时底层原理（6 / 6）圆满毕业**，你已经彻底跨越“会写脚本”到“懂 Python 语言机制与并发底层”的分水岭！

- [ ] **流式与进阶特性（L01~L03）**：能不查资料手写生成器流式管道、带参三层装饰器（含 `@wraps` 与指数退避 `@retry`），以及类与 `@contextmanager` 两种零泄漏上下文管理器。
- [ ] **CPython 底层真相（L04）**：能清晰复述“引用计数为主 + 标记清除/分代 GC 为辅”的协作原理，以及 GIL 限制了什么、没限制什么。
- [ ] **并发模型实战与选型（L05~L06）**：能用本机实测数据说清 CPU 密集（`ProcessPoolExecutor`）、中低并发同步 I/O（`ThreadPoolExecutor` / `to_thread`）与高并发 I/O（`asyncio`）的适用边界，并敏锐避开同步阻塞事件循环毒药与 Windows `spawn` 陷阱。
- [ ] **项目 1（`P1-log-inspector` v1.0.0）完整达标**：
  - [ ] 运行 `python .\projects\p1_log_inspector\benchmark.py --size-mb 100 --workers 4` 验证流式恒定内存 **< 50 MB**（实测 ~3.4 MB）且多核显著提速（~3.3x）；
  - [ ] `ruff check .` 零警告、`mypy src tests` 零报错、`pytest -v` 全部 30 条测试全绿！

> **下一阶段预告（`M04 后端基石` · `M04-L01`）**：手握扎实 Python 内功，下一课我们将正式踏入真正的后端基础设施世界——用原生 `socket` 亲手写出一个极简 HTTP 服务器，彻底打通 **DNS → TCP 三次握手 → HTTP/HTTPS 协议全景**！
