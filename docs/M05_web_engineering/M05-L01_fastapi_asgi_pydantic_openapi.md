# M05-L01｜FastAPI 核心：ASGI、路由、Pydantic v2 校验与 OpenAPI

> **所属阶段**：M05 现代 Python Web 工程化实战（第 1 / 7 单元｜**`L2 中等` · 现代 Web 开发总入口**）  
> **前置依赖**：`M03-L06`（`asyncio` 事件循环与协程）、`M04-L01`（HTTP 报文结构与原生 Socket 服务器）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M05/L01/fastapi_basics_app.py`（L2 核心 Demo 1：完整 RESTful 用户管理 API + Pydantic v2 强校验 + 未配 `response_model` 泄露 `password_hash` 事故 vs `UserPublic` 白名单脱敏对比）
> - `demos/M05/L01/verify_api.py`（自动化验收脚本：通过 `httpx.AsyncClient` + `ASGITransport` 一键实证全部 6 项安全与 CRUD 断言）
> - `demos/M05/L01/asgi_concurrency_lab.py`（L2 核心 Demo 2：`async def + await` vs `def + AnyIO 线程池` vs `async def + time.sleep 阻塞毒药` 5 并发实测耗时与线程 ID 对比）

---

## 0. 本节学习导航与知识点难度分析

欢迎跨入 **M05 现代 Python Web 工程化实战**！

在 M04 阶段，我们已经打牢了四大后端基石：网络协议（HTTP）、关系型数据库（PostgreSQL）、内存缓存（Redis）与消息队列（RabbitMQ）。还记得我们在 `M04-L01` 用原生 `socket` 手写 HTTP 服务器时的切肤之痛吗？仅仅为了返回一个 `200 OK`，我们就得自己拆 TCP 字节流、手动解析 URL 路径与查询参数、自己拼 HTTP 响应头、还要绞尽脑汁处理并发连接和 JSON 格式校验。

真实企业开发绝不会每次都从裸 `socket` 造轮子——我们需要 **Web 框架（Web Framework，一套帮你把 HTTP 路由分发、参数校验、异常处理与响应序列化全部封装好的骨架工具）**。本课程主线选定的现代 Python Web 框架，就是当今性能、开发体验与类型安全均处第一梯队的 **FastAPI**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **WSGI vs ASGI（Uvicorn）并发本质差异** | `L2` | ① 把 **Web 服务器（如 Uvicorn）** 和 **Web 框架（如 FastAPI）** 混为一谈，误以为 FastAPI 自己直接监听网卡端口；② 只背过“ASGI 支持异步”，却说不清为什么遇到 500 个慢数据库请求时，同步 WSGI 会把线程池塞爆排队，而 ASGI 单线程事件循环能轻松挂起数千连接。 |
| **`def` vs `async def` 路由在 FastAPI 中的调度差异** | `L2` | **新手头号灾难误区！** 以为“给所有路由都随手加上 `async def` 就自动高并发”——结果在 `async def` 里调用了 `time.sleep()` 或同步 `requests.get()`，直接把整个 Uvicorn 主事件循环卡死，全站并发能力暴跌成单线程串行！反过来却不知道普通 `def` 路由会被 FastAPI 自动放进后台线程池兜底。 |
| 路径/查询/请求体参数与 Pydantic v2 强校验 | `L1~L2` | ① 搞不清一个参数该放路径（Path）、查询串（Query）还是请求体（Body）；② 误以为 Python 语法本身会自动把 URL 里的 `"42"` 强转成 `int`（其实全是 **Pydantic v2** 在运行时读取类型注解干的活！）；③ 把动态路径 `/users/{user_id}` 写在静态路径 `/users/me` 前面导致 `/users/me` 诡异报 `422`。 |
| **响应模型（`response_model`）与 Schema 隔离防敏感字段泄露** | `L2` | 觉得“建用户、存库、返回给前端不都是同一个 `User` 吗？干嘛拆成 `UserCreate`、`UserInDB`、`UserPublic` 三个类？”——偷懒直接 `return` 数据库对象，结果把 `password_hash`、`internal_risk_score` 直接裸奔暴露在公网 JSON 里！ |
| 自动交互文档（Swagger UI，浏览器自动生成的交互式接口调试网页 / OpenAPI 3.1，国际通用的 HTTP 接口描述规范）与 RESTful API（按资源名词与 HTTP 动词设计接口的工业风格） | `L1` | ① 习惯写 `POST /getUserById`、`GET /deleteUser?id=1` 这种“动词 URL”，没建立“URL 表资源、HTTP 方法表动作”的 RESTful 思维；② 不知道 `/docs` 界面并非黑魔法，而是由 FastAPI 自动编译的 `/openapi.json` 契约文件渲染出来的。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（Windows 11 本地实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：敏感字段泄露事故 vs `response_model` 白名单脱敏 + Pydantic v2 强校验** | **银行柜台三联单机制**：<br>• **开户申请表（`UserCreate`）**：客户填写明文密码与确认密码；<br>• **银行内部密档（`UserInDB`）**：存加盐密码哈希与内部风控分；<br>• **客户回执单（`UserPublic`）**：通过“防泄密镂空模板”只印出公开字段，哪怕密档就在手边也绝不可能把风控分和哈希印给客户！ | `demos/M05/L01/fastapi_basics_app.py`<br>`demos/M05/L01/verify_api.py` | ① 请求 `/unsafe-leak`：响应 JSON 赫然泄露 `password_hash` 与 `internal_risk_score: 88`；<br>② 请求安全版 `/api/v1/users/1`（函数返回**同一份**内部对象，仅加 `response_model=UserPublic`）：敏感字段彻底消失；<br>③ 发送弱密码 / 密码不一致 / 伪造 `"is_admin": true`：全部在进入业务逻辑前被拦截并返回结构化 `422`！ | FastAPI 的响应序列化白名单过滤管线 + Pydantic v2（Rust 内核）运行时校验与 `extra="forbid"` 防御 **批量赋值攻击（Mass Assignment）**。 |
| **Demo 2（核心 L2）：`async def` vs `def`（线程池）vs `async` 阻塞毒药并发实测** | **咖啡店点单台（主事件循环）**：<br>• **`async def` + `await`**：点完单交给自动咖啡机（`await`），1 名柜员同时服务 5 位顾客；<br>• **`def` + 阻塞操作**：耗时手冲立刻派给后台 40 名手冲师傅（AnyIO 线程池）并行做；<br>• **`async def` + 阻塞操作**：柜员占着收银台亲自死等手冲，后面 4 位顾客全被堵死排队！ | `demos/M05/L01/asgi_concurrency_lab.py` | 5 并发 × 0.4s 模拟 I/O：<br>① `/lab/async-ok`：总耗时 **`0.41 s`**，仅用 **`1` 个主线程**；<br>② `/lab/sync-threadpool`：总耗时 **`0.42 s`**，自动调度 **`5` 个 `AnyIO worker thread`** 并行；<br>③ `/lab/async-blocking-disaster`：总耗时暴涨至 **`2.01 s`**（5 倍恶化！），全部卡死在同一主线程串行！ | ASGI 单线程协作式事件循环调度原理 + Starlette/AnyIO 对 `def` 路由的线程池自动卸压机制与上限边界。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **独立交付规范 RESTful CRUD 接口**：熟练运用 Path / Query / Body、Pydantic v2 自定义校验器与 `response_model` 白名单脱敏，启动 Uvicorn 并在 Swagger UI（`/docs`）完成全链路调试。
2. **讲透 ASGI 与 `def` / `async def` 调度本质**：能结合实测数据向面试官或同事说清 WSGI 与 ASGI 的并发差异，以及为什么绝不能在 `async def` 路由中调用同步阻塞 I/O。

---

## 1. 环境准备：安装 FastAPI 与 Uvicorn

如果你在 `M04-L06` 已经创建了项目 2 专属环境 `p2-url-shortener`（`projects/p2_url_shortener/environment.yml`），那么里面**已经自带**了 `fastapi`、`uvicorn[standard]` 和 `httpx`，直接激活即可；如果你当前在通用基础环境 `pyexpert` 中，只需补装 `fastapi` 和 `uvicorn[standard]` 即可！

打开 Windows 11 PowerShell，进入工作区根目录并安装：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "fastapi>=0.115,<1.0" "uvicorn[standard]>=0.32,<1.0"
```

验证安装版本（确保 FastAPI `>= 0.115`、Pydantic `>= 2.0`、Uvicorn `>= 0.32`、httpx `>= 0.28`）：

```powershell
python -c "import fastapi, pydantic, uvicorn, httpx; print('fastapi:', fastapi.__version__, '| pydantic:', pydantic.__version__, '| uvicorn:', uvicorn.__version__, '| httpx:', httpx.__version__)"
```

**预期终端输出（版本号末尾小版本可能略高，主版本一致即可）**：

```text
fastapi: 0.115.14 | pydantic: 2.13.4 | uvicorn: 0.34.3 | httpx: 0.28.1
```

> **为什么写 `uvicorn[standard]` 而不是光秃秃的 `uvicorn`？**  
> `[standard]` 是 Python 包的“可选扩展依赖语法”，它会自动帮你补齐生产/开发常用的高性能 HTTP 解析器（`httptools`）、WebSocket 支持（`websockets`）以及文件改动监听引擎（`watchfiles`，让 `--reload` 热重载更省 CPU）。

---

## 2. 彻底破除黑盒：WSGI vs ASGI 与 FastAPI 的真实架构（L2）

很多初学者第一次运行 `uvicorn main:app` 时，心里都会冒出一个大问号：**“我都写了 FastAPI 代码了，为什么还要再用一个叫 Uvicorn 的东西来启动它？”**

### 2.1 Web 服务器 vs Web 框架：清晰的分工边界

回顾 `M04-L01`，一次浏览器请求到达你的电脑，实际上要经过两道完全不同的工序：
1. **底层通信接警员——Web 服务器（Web Server，本节主角：Uvicorn）**：负责直接向 Windows/Linux 操作系统申请监听 TCP 端口（如 `8000`）、接受成百上千个客户端 TCP 连接、把原始二进制字节流解析成结构化的 HTTP 信息，最后把你返回的字典重新打包成合法的 HTTP 字节流发回网络。
2. **上层业务处理器——Web 框架（Web Framework，本节主角：FastAPI）**：完全不碰底层 `socket`，只专注干业务——根据 URL 路径匹配路由函数、校验输入 JSON、调用数据库/缓存、返回响应数据。

而连接“Web 服务器”和“Web 框架”之间的**统一插头标准（协议规范）**，Python 历史上经历了两代演进：

- **第一代标准：WSGI（Web Server Gateway Interface，Web 服务器网关接口，2003 年诞生）**  
  - **代表组合**：**Gunicorn（Linux 上经典的 Python 多进程 Web 服务器管理者）** + Flask / Django（传统同步模式）。
  - **核心机制**：**同步阻塞，一请求占一线程（或一进程）**。函数签名类似 `def app(environ, start_response):`。一旦某个请求在等 PostgreSQL 慢查询（比如 200 ms），负责它的那个操作系统线程就只能原地傻等，啥也干不了！想同时扛 1,000 个并发慢请求，就得开 1,000 个线程——内存暴涨且 CPU 上下文切换开销极大。而且 WSGI 天生不支持 **WebSocket（全双工长连接，用于聊天室/实时行情）** 等异步双向协议。
- **第二代标准：ASGI（Asynchronous Server Gateway Interface，异步服务器网关接口，现代标准）**  
  - **代表组合**：**Uvicorn + FastAPI**（FastAPI 底层站在 **Starlette（高性能轻量级异步微框架）** 与 **Pydantic v2（Rust 驱动的极速数据校验引擎）** 两位巨人的肩膀上）。
  - **核心机制**：**原生基于 `asyncio` 事件循环**！函数签名升级为 `async def app(scope, receive, send):`。当请求 A 发出 `await db.execute(...)` 等待数据库返回时，事件循环立刻把 CPU 控制权切给请求 B、请求 C……**仅仅 1 个主线程就能轻松同时挂起数千个等待 I/O 的网络连接**，还原生支持 HTTP/1.1、HTTP/2、WebSocket 与 **SSE（Server-Sent Events，服务端单向流式推送，大语言模型逐字打字机输出就是靠它！）**。

```mermaid
flowchart LR
    Client["浏览器 / App / curl<br/>(发送原始 HTTP 报文)"] -->|"TCP 8000 端口"| Uvicorn["Uvicorn<br/>(ASGI Web 服务器)"]
    Uvicorn -->|"ASGI 协议<br/>scope / receive / send"| Starlette["Starlette 内核<br/>(路由匹配 / 中间件 / AnyIO 线程池)"]
    Starlette -->|"路径/查询/请求体校验"| Pydantic["Pydantic v2<br/>(Rust 内核 pydantic-core)"]
    Pydantic -->|"强类型安全参数"| Route["你的 FastAPI 路由函数<br/>(async def 或 def)"]
    Route -->|"返回对象/字典"| RespFilter["response_model 过滤<br/>(白名单脱敏 + JSON 序列化)"]
    RespFilter -->|"HTTP 200/201/422 响应"| Uvicorn
    Uvicorn --> Client
```

### 2.2 线上头号深坑：`def` 与 `async def` 路由的真实调度机制（L2 Demo 2 实证！）

理解了 ASGI 事件循环后，立刻会碰到一个连很多工作两年的工程师都会写错的问题：

> **灵魂拷问**：我在 FastAPI 里写接口，到底该写 `async def` 还是普通 `def`？是不是无脑全写 `async def` 性能最好？

**大错特错！无脑全写 `async def` 是 FastAPI 生产事故排行榜第一名！**

FastAPI（通过底层 Starlette 与 **AnyIO（统一管理异步事件循环与后台线程池的底层库）**）针对这两种写法采取了截然不同的调度策略：

| 你的路由写法 | FastAPI 底层运行位置 | 适用场景 | 如果里面写了 `time.sleep(2)` 会发生什么？ |
| :--- | :--- | :--- | :--- |
| **`async def`** | 直接运行在 **Uvicorn 唯一的主事件循环线程（`MainThread`）** 上 | 内部全部使用**异步非阻塞 I/O**（如 `await asyncio.sleep`、`asyncpg`、`httpx.AsyncClient`、`redis.asyncio`）或极轻的内存计算 | **全站雪崩灾难！** 主事件循环被直接冻结 2 秒，期间所有其他用户的健康检查、接口请求全部卡死排队！ |
| **普通 `def`** | FastAPI 自动将其抛进 **AnyIO 后台工作线程池**（默认上限 `40` 个线程）中并行执行，绝不阻塞主事件循环！ | 必须调用**传统同步阻塞库**（如老式 `requests.get()`、同步 `psycopg`、同步 **SDK（Software Development Kit，软件开发工具包/现成客户端封装库）**、读取本地大文件） | **安全兜底！** 5 个并发请求会被分发给 5 个不同的后台线程同时睡，总耗时仍约 2 秒，主事件循环依旧丝滑！ |

光说不练假把式——下面我们直接用 `demos/M05/L01/asgi_concurrency_lab.py` 用真实数据把三种写法拉出来同台实测！

#### 完整代码：`demos/M05/L01/asgi_concurrency_lab.py`

```python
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
```

> **代码小科普：`httpx.ASGITransport(app=app)` 是什么？**  
> 它是 **内存级 ASGI 传输适配器**，不需要真的占用本机 `8000` 端口起网络服务器，就能让 `httpx.AsyncClient` 直接按真实 ASGI 协议驱动 FastAPI 应用！这也是 `M05-L06` 编写毫秒级高速异步集成测试的核心神器！

#### 运行实测命令

```powershell
python .\demos\M05\L01\asgi_concurrency_lab.py
```

**预期终端输出（Windows 11 本地真实运行结果，线程 ID 每次运行会变化）**：

```text
==============================================================================
 M05-L01 ASGI 并发调度实测：async def vs def（线程池）vs async 阻塞毒药
==============================================================================
主事件循环线程（MainThread）ID = 22984
测试规格：同时发起 5 个并发请求，每个请求模拟 0.4 秒外部 I/O

>>> 实验：1) async def + await asyncio.sleep（纯异步事件循环）
    目标接口：/lab/async-ok | 并发数 = 5 | 单请求模拟 I/O = 0.4s
    - req_id=1 | thread_id=22984  (MainThread) | 单次耗时=405.7 ms
    - req_id=2 | thread_id=22984  (MainThread) | 单次耗时=406.5 ms
    - req_id=3 | thread_id=22984  (MainThread) | 单次耗时=405.7 ms
    - req_id=4 | thread_id=22984  (MainThread) | 单次耗时=405.8 ms
    - req_id=5 | thread_id=22984  (MainThread) | 单次耗时=405.0 ms
    [汇总] 5 个并发请求墙上总耗时 = 0.41 s | 参与执行线程数 = 1

>>> 实验：2) def + time.sleep（FastAPI 自动丢入 AnyIO 线程池）
    目标接口：/lab/sync-threadpool | 并发数 = 5 | 单请求模拟 I/O = 0.4s
    - req_id=1 | thread_id=11716  (AnyIO worker thread) | 单次耗时=400.4 ms
    - req_id=2 | thread_id=30708  (AnyIO worker thread) | 单次耗时=400.6 ms
    - req_id=3 | thread_id=14924  (AnyIO worker thread) | 单次耗时=400.4 ms
    - req_id=4 | thread_id=35584  (AnyIO worker thread) | 单次耗时=400.6 ms
    - req_id=5 | thread_id=21640  (AnyIO worker thread) | 单次耗时=400.5 ms
    [汇总] 5 个并发请求墙上总耗时 = 0.42 s | 参与执行线程数 = 5

>>> 实验：3) async def + time.sleep（致命毒药：卡死主事件循环！）
    目标接口：/lab/async-blocking-disaster | 并发数 = 5 | 单请求模拟 I/O = 0.4s
    - req_id=1 | thread_id=22984  (MainThread) | 单次耗时=400.4 ms
    - req_id=2 | thread_id=22984  (MainThread) | 单次耗时=400.4 ms
    - req_id=3 | thread_id=22984  (MainThread) | 单次耗时=400.4 ms
    - req_id=4 | thread_id=22984  (MainThread) | 单次耗时=400.2 ms
    - req_id=5 | thread_id=22984  (MainThread) | 单次耗时=400.4 ms
    [汇总] 5 个并发请求墙上总耗时 = 2.01 s | 参与执行线程数 = 1

==============================================================================
 最终对比结论（盯紧“总耗时”与“参与线程数”两项指标！）
==============================================================================
  • 1) async def + await asyncio.sleep（纯异步事件循环）
    -> 5 并发墙上总耗时 = 0.41 s | 参与执行线程数 = 1
  • 2) def + time.sleep（FastAPI 自动丢入 AnyIO 线程池）
    -> 5 并发墙上总耗时 = 0.42 s | 参与执行线程数 = 5
  • 3) async def + time.sleep（致命毒药：卡死主事件循环！）
    -> 5 并发墙上总耗时 = 2.01 s | 参与执行线程数 = 1
------------------------------------------------------------------------------
工程铁律：
  • 使用异步驱动（asyncpg / httpx / redis.asyncio）-> 用 `async def` + `await`（1 线程扛千级并发）；
  • 必须调用同步阻塞库（requests / 老驱动 / 重型同步 SDK）-> 用普通 `def`（交由线程池，绝不阻塞主循环）；
  • 绝对禁止在 `async def` 中裸调同步阻塞函数（time.sleep / requests.get 等）！
```

盯住上面那 3 组数字，这比背 10 遍八股文都管用：
- **实验 1**：5 个请求全在同一个 `MainThread`（ID `22984`）里丝滑切换，总共只花了 `0.41 s`！哪怕并发拉到 500 个，依然只需这 1 条线程、耗时约 `0.42 s`！
- **实验 2**：FastAPI 识破你写了同步 `def`，自动调度了 5 条不同的 `AnyIO worker thread`（ID `11716`、`30708`…）并行扛活，总共只花 `0.42 s`！
- **实验 3**：你在 `async def` 里手滑调了 `time.sleep`，5 个请求硬生生在 `MainThread` 排成一条纵队串行执行，`0.4 × 5 = 2.01 s`！如果线上同时来 100 个用户，最后一个用户要干等 **40 秒** 直接超时报 `504 Gateway Timeout`（网关超时）！

---

## 3. RESTful API 设计规范与 FastAPI 路由参数全景（L1 / L2）

在动手写一套完整的用户管理 API 之前，我们先花 3 分钟建立工业界通用的 **RESTful API（Representational State Transfer，表述性状态转移架构风格）** 直觉——它其实就一句话：**URL 里只写“名词复数（代表操作什么资源）”，用 HTTP 方法表达“动词（要对这个资源干什么）”，用 HTTP 状态码准确汇报结果！**

### 3.1 天真“动词 URL” vs 工业级 RESTful 规范对照

| 业务操作 | ❌ 天真/土味写法（反面教材） | ✅ 工业级 RESTful 标准写法 | 正确 HTTP 状态码 | 是否具备 **幂等性（Idempotency，执行 1 次和重复执行 N 次结果一致）** |
| :--- | :--- | :--- | :---: | :---: |
| 创建用户 | `POST /createUser` | `POST /api/v1/users` | **`201 Created`** | ❌ 否（连发两次可能尝试创建两条记录或触发 `409`） |
| 分页查列表 | `POST /getUserList` | `GET /api/v1/users?limit=10&offset=0` | **`200 OK`** | ✅ 是（只读不改数据） |
| 查单个用户 | `GET /getUserById?id=1` | `GET /api/v1/users/1` | **`200 OK`** / **`404 Not Found`** | ✅ 是 |
| **全量替换** | `POST /updateUser` | `PUT /api/v1/users/1` | **`200 OK`** | ✅ 是（整条记录按请求体覆写） |
| **局部修改** | `POST /editNickname` | `PATCH /api/v1/users/1` | **`200 OK`** | 视实现而定（仅改传过来的字段，如只改昵称） |
| 删除用户 | `GET /deleteUser?id=1` | `DELETE /api/v1/users/1` | **`204 No Content`**（无响应体） | ✅ 是（删掉后目标状态就是“不存在”） |

> **关键业务状态码区分（别再全返回 `200` 了！）**：
> - **`400 Bad Request`**：请求格式没毛病，但违反业务前置条件（如 PATCH 传了个空对象 `{}` 什么都不改）；
> - **`404 Not Found`**：目标资源不存在（如查 `user_id=999`）；
> - **`409 Conflict`**：唯一性资源冲突（如注册的用户名或邮箱已被别人抢注）；
> - **`422 Unprocessable Entity`**：FastAPI + Pydantic 自动返回的标准校验失败码（类型错、缺必填项、正则不匹配、自定义校验器报错）！

### 3.2 HTTP 请求数据的三大入口：Path / Query / Body

在 FastAPI 里，函数参数写在哪、注解成什么类型，直接决定了 FastAPI 从 HTTP 报文的哪个角落提取它：

1. **路径参数（Path Parameter）**：嵌在 URL 路径里的资源唯一标识，如 `/api/v1/users/{user_id}`。
   - 现代官方推荐写法：`user_id: Annotated[int, Path(ge=1, description="用户 ID")]`。
   - **什么是 `Annotated`（Python 3.9+ 标准库 `typing.Annotated`）？** 它是给类型注解挂载“额外说明书”的标准语法——`Annotated[int, Path(ge=1)]` 既告诉 `mypy` 和 IDE “这变量是个 `int`”，又告诉 FastAPI “请从 URL 路径取值并强制校验 `>= 1`”，一举两得！
2. **查询参数（Query Parameter）**：挂在 URL 问号 `?` 后面的筛选/分页/排序条件，如 `/api/v1/users?keyword=alice&limit=10&offset=0`。
   - 只要函数参数名**没有**出现在路径 `{...}` 中，且类型是基础单值类型（如 `int` / `str` / `bool` / `float`），FastAPI 自动认它为查询参数！配合 `Query(ge=1, le=50)` 还能一举防住前端恶意传 `limit=9999999` 把数据库拖垮！
3. **请求体（Request Body）**：放在 HTTP Body 中的 JSON 数据（常用于 `POST`/`PUT`/`PATCH`）。
   - 只要参数类型继承自 **Pydantic `BaseModel`**，FastAPI 自动读取 HTTP 请求体 JSON，并在进入你的路由函数**之前**完成 **反序列化（Deserialization，把网络传来的 JSON 文本解析还原成 Python 对象）** 与全量强校验！

> **致命避坑：静态路由必须写在动态路径参数路由之前！**  
> FastAPI 按代码从上到下的注册顺序匹配路由：
> - 如果你把 `@app.get("/api/v1/users/{user_id}")` 写在 `@app.get("/api/v1/users/me")` **前面**，当浏览器请求 `/api/v1/users/me` 时，FastAPI 会先撞上 `{user_id}`，尝试把字符串 `"me"` 强转成 `int`，直接抛出 `422` 报错，后面的 `/users/me` 永远没机会执行！
> - **铁律**：固定路径（`/users/me`）永远排在通配参数路径（`/users/{user_id}`）前面！

---

## 4. Pydantic v2 强校验与 `response_model` 防泄密实战（L2 核心 Demo 1）

### 4.1 为什么必须拆分 3 个 Schema（数据契约模型）？

**Schema（数据契约 / 模式模型）** 是指用代码精确定义“一条数据应该有哪些字段、各自什么类型、允许什么范围”。

新手最爱偷懒：“我只写一个 `class User(BaseModel)`，注册接收用它、存数据库用它、接口返回还用它，多省事！”——**这正是无数公司爆出“拖库级用户密码哈希泄露”的罪魁祸首！**

工业界铁律是把同一业务实体的 Schema 严格按**流向职责**拆成三层：
1. **输入契约（`UserCreate` / `UserUpdate`）**：
   - 包含明文 `password` 和 `confirm_password`；
   - 开启 `model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")`：
     - `str_strip_whitespace=True`：自动剔除用户手机输入法顺手多敲的首尾空格；
     - **`extra="forbid"`**：如果黑客在注册 JSON 里偷偷塞入一个未声明字段 `"is_admin": true` 试图提权（业界经典高危漏洞——**批量赋值攻击（Mass Assignment）**），Pydantic v2 直接当场拒绝并抛出 `422 extra_forbidden`！
   - 配合 **`@field_validator`**（校验单字段，如邮箱格式、密码必须含字母+数字、禁用 `admin/root` 保留用户名）与 **`@model_validator(mode="after")`**（跨字段联合校验，如验证 `password == confirm_password`）。
2. **内部存储模型（`UserInDB`）**：
   - 严禁保存明文密码！只存加盐慢哈希 `password_hash`，还可能存内部风控分 `internal_risk_score`、管理员标记 `is_admin` 等机密字段。
3. **对外输出契约（`UserPublic` + 路由装饰器 `response_model=UserPublic`）**：
   - 只列出允许公网看见的**白名单字段（Allowlist）**：`id`、`username`、`email`、`nickname`、`created_at`。
   - **为什么白名单远比黑名单安全？** 假如半年后同事往数据库表里新加了一个敏感字段 `id_card_encrypted`（身份证号密文）——如果你用黑名单手动 `del data["password_hash"]`，极易漏删新字段导致泄密；而用 `response_model=UserPublic` **白名单过滤**，FastAPI 在 **序列化（Serialization，把 Python 对象转成 JSON 文本发送给客户端的过程）** 前会自动剔除任何不在 `UserPublic` 里的字段，天然免疫漏删风险！

> **关于邮箱校验的小提示**：  
> 本节为了让你 `pip install fastapi uvicorn` 后零额外依赖开箱即跑，在 `UserBase` 里用正则 `@field_validator` 手写了标准邮箱校验并统一转小写；在真实大项目中，你也可以安装 `pip install email-validator` 后直接使用 Pydantic 内置的 `EmailStr` 类型（底层会做更完整的 **RFC（互联网工程任务组发布的权威技术标准文档）** 邮件规范校验）。

下面用一张数据流转图把三层 Schema 的防线彻底看透：

```mermaid
flowchart LR
    Req["客户端 JSON 请求体<br/>(含 password + 恶意 is_admin)"] -->|"反序列化 + 强校验<br/>extra='forbid'"| In["UserCreate 输入模型<br/>(拦截弱密码/不一致/多余字段)"]
    In -->|"加盐哈希 password_hash<br/>写入内部风控分"| DB["UserInDB 内部存储模型<br/>(含 password_hash / internal_risk_score)"]
    DB -->|"不配 response_model ❌"| Leak["高危事故：机密字段裸奔泄露！"]
    DB -->|"配 response_model=UserPublic ✅"| Out["白名单裁剪 + JSON 序列化<br/>(仅输出 id/username/email/nickname/created_at)"]
```

### 4.2 完整可运行代码：`demos/M05/L01/fastapi_basics_app.py`

> **文件路径**：`demos/M05/L01/fastapi_basics_app.py`（完整代码无任何省略）

```python
"""M05-L01 核心 Demo 1：FastAPI RESTful API、Pydantic v2 强校验与 response_model 防敏感字段泄露。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    1. 启动开发服务器（支持保存自动热重载）：
       uvicorn fastapi_basics_app:app --app-dir .\\demos\\M05\\L01 --reload --port 8000
    2. 浏览器打开自动交互文档（Swagger UI）：
       http://127.0.0.1:8000/docs
    3. 或直接运行自动化验收脚本一键观测全部实验现象：
       python .\\demos\\M05\\L01\\verify_api.py
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timezone
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ==============================================================================
# 1. 创建 FastAPI 应用实例（元数据会自动渲染进 Swagger UI 与 /openapi.json）
# ==============================================================================
app = FastAPI(
    title="M05-L01 用户管理实战 API",
    description=(
        "演示 FastAPI 路由参数、Pydantic v2 强校验（Field / 字段校验器 / 跨字段校验器 / "
        "extra='forbid'）以及 response_model 防止 password_hash 等敏感字段泄露。"
    ),
    version="1.0.0",
)

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
RESERVED_USERNAMES = {"admin", "root", "system", "superuser"}


def hash_password_demo(raw_password: str) -> str:
    """用 Python 标准库 PBKDF2-SHA256 模拟加盐密码哈希（M05-L04 将升级为 Argon2/bcrypt）。"""
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


# ==============================================================================
# 2. 工业级 Schema 隔离设计（严禁把“输入 / 内部存储 / 对外输出”混成一个类！）
# ==============================================================================
class UserBase(BaseModel):
    """公共基础字段：只放输入与输出共用的安全字段。"""

    username: str = Field(
        ...,
        min_length=3,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_]+$",
        description="用户名：3~20 位字母、数字或下划线",
        examples=["bob_dev"],
    )
    email: str = Field(
        ...,
        description="用户邮箱地址",
        examples=["bob@example.com"],
    )
    nickname: str = Field(
        default="新同学",
        min_length=1,
        max_length=30,
        description="对外展示昵称",
        examples=["后端练习生"],
    )

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入类似 user@example.com 的标准邮箱")
        return normalized


class UserCreate(UserBase):
    """【输入模型】创建用户请求体：严格拦截多余非法字段与弱密码。"""

    # str_strip_whitespace=True：自动去除字符串首尾误输入空格
    # extra="forbid"：拒绝任何未声明的多余字段（防御批量赋值攻击，如恶意塞入 is_admin=True）
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    password: str = Field(
        ...,
        min_length=8,
        max_length=64,
        description="明文密码：至少 8 位，且同时包含字母与数字",
        examples=["SecurePass2026"],
    )
    confirm_password: str = Field(
        ...,
        min_length=8,
        max_length=64,
        description="确认密码：必须与 password 完全一致",
        examples=["SecurePass2026"],
    )

    @field_validator("username")
    @classmethod
    def reject_reserved_username(cls, value: str) -> str:
        if value.lower() in RESERVED_USERNAMES:
            raise ValueError(f"用户名 '{value}' 为系统保留词，禁止注册")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        has_alpha = any(ch.isalpha() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_alpha and has_digit):
            raise ValueError("密码安全强度不足：必须同时包含至少 1 个英文字母和 1 个数字")
        return value

    @model_validator(mode="after")
    def verify_passwords_match(self) -> UserCreate:
        """跨字段校验：当所有单字段都合法后，校验两次密码是否一致。"""
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致，请重新确认")
        return self


class UserUpdate(BaseModel):
    """【局部更新输入模型】配合 PATCH 使用：所有字段均为可选。"""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: str | None = Field(default=None, description="新邮箱地址")
    nickname: str | None = Field(default=None, min_length=1, max_length=30, description="新昵称")

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入类似 user@example.com 的标准邮箱")
        return normalized


class UserInDB(UserBase):
    """【内部存储模型】模拟数据库一行记录：包含绝对不能直接返给前端的敏感字段！"""

    id: int
    password_hash: str
    internal_risk_score: int = 0
    is_admin: bool = False
    created_at: datetime


class UserPublic(UserBase):
    """【对外输出模型】白名单脱敏视图：彻底剔除 password_hash / internal_risk_score / is_admin。"""

    id: int = Field(..., description="用户唯一主键 ID")
    created_at: datetime = Field(..., description="账户创建时间（UTC）")


class UserListResponse(BaseModel):
    """分页列表响应模型。"""

    total: int = Field(..., description="满足筛选条件的总记录数")
    limit: int = Field(..., description="本次最多返回条数")
    offset: int = Field(..., description="跳过条数")
    items: list[UserPublic] = Field(..., description="当前页安全用户列表")


# ==============================================================================
# 3. 内存模拟数据库（本节聚焦 FastAPI 与 Pydantic，M05-L03 将接入真实 PostgreSQL）
# ==============================================================================
_FAKE_USERS_DB: dict[int, UserInDB] = {}
_NEXT_USER_ID: int = 1


def reset_demo_db() -> None:
    """初始化并预置 1 条演示数据，便于开箱在 Swagger UI 或测试脚本中直接体验。"""
    global _NEXT_USER_ID
    _FAKE_USERS_DB.clear()
    _FAKE_USERS_DB[1] = UserInDB(
        id=1,
        username="alice",
        email="alice@example.com",
        nickname="架构师小爱",
        password_hash=hash_password_demo("AliceSecret2026"),
        internal_risk_score=88,
        is_admin=False,
        created_at=datetime(2026, 12, 27, 2, 0, 0, tzinfo=timezone.utc),
    )
    _NEXT_USER_ID = 2


reset_demo_db()


# ==============================================================================
# 4. RESTful API 路由定义
# ==============================================================================
@app.get("/health", tags=["系统探针"], summary="服务存活健康检查")
async def health_check() -> dict[str, str]:
    """最轻量的存活探针（供容器平台 / 负载均衡器检测服务是否在线）。"""
    return {"status": "ok", "service": "m05-l01-fastapi-basics"}


@app.post(
    "/api/v1/users",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["用户管理"],
    summary="注册新用户（强校验 + 201 Created + 自动脱敏）",
)
async def create_user(payload: UserCreate) -> UserInDB:
    """创建新用户：

    注意返回值类型是内部模型 `UserInDB`（含 `password_hash`），
    但因为装饰器声明了 `response_model=UserPublic`，FastAPI 会在序列化响应前
    严格按 `UserPublic` 白名单字段过滤，敏感字段绝不会流出网络！
    """
    global _NEXT_USER_ID

    for existing in _FAKE_USERS_DB.values():
        if existing.username.lower() == payload.username.lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"用户名 '{payload.username}' 已被注册",
            )
        if existing.email == payload.email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"邮箱 '{payload.email}' 已被占用",
            )

    new_user = UserInDB(
        id=_NEXT_USER_ID,
        username=payload.username,
        email=payload.email,
        nickname=payload.nickname,
        password_hash=hash_password_demo(payload.password),
        internal_risk_score=15,
        is_admin=False,
        created_at=datetime.now(timezone.utc),
    )
    _FAKE_USERS_DB[_NEXT_USER_ID] = new_user
    _NEXT_USER_ID += 1
    return new_user


@app.get(
    "/api/v1/users",
    response_model=UserListResponse,
    tags=["用户管理"],
    summary="分页查询用户列表（Query 查询参数校验）",
)
async def list_users(
    keyword: Annotated[
        str | None,
        Query(min_length=1, max_length=20, description="按用户名或昵称模糊搜索"),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=50, description="单页返回上限（1~50）"),
    ] = 10,
    offset: Annotated[
        int,
        Query(ge=0, description="分页偏移量（>= 0）"),
    ] = 0,
) -> dict[str, object]:
    users = list(_FAKE_USERS_DB.values())
    if keyword:
        kw = keyword.lower()
        users = [u for u in users if kw in u.username.lower() or kw in u.nickname.lower()]

    total = len(users)
    page_items = users[offset : offset + limit]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": page_items,
    }


# 关键避坑点：静态路径 `/users/me` 必须写在动态路径 `/users/{user_id}` 之前！
# 否则请求 `/api/v1/users/me` 时，FastAPI 会先匹配 `{user_id}` 并尝试把 "me" 转成 int 而报 422！
@app.get(
    "/api/v1/users/me",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="获取当前登录用户（演示静态路由优先级）",
)
async def get_current_user_demo() -> UserInDB:
    """演示静态路由：假定当前登录用户为 1 号演示账号（真实 JWT 鉴权将在 M05-L04 实现）。"""
    user = _FAKE_USERS_DB.get(1)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="当前演示用户不存在")
    return user


# ==============================================================================
# 【反面教材】故意不设置 response_model，演示真实生产中最惨烈的敏感字段泄露事故！
# ==============================================================================
@app.get(
    "/api/v1/users/{user_id}/unsafe-leak",
    tags=["安全事故对比（反面教材）"],
    summary="【反面教材】未配 response_model 导致 password_hash 裸奔泄露",
)
async def get_user_unsafe_leak(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> dict[str, object]:
    """危险写法：直接将内部数据库记录序列化输出，没有任何响应模型过滤！"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    # 灾难发生：password_hash、internal_risk_score、is_admin 全部原样暴露给公网调用方！
    return user.model_dump()


@app.get(
    "/api/v1/users/{user_id}",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="【安全标准版】按 ID 查询用户（response_model 自动过滤敏感字段）",
)
async def get_user_safe(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> UserInDB:
    """工业标准写法：尽管函数返回的是同一份内部记录，response_model=UserPublic 会自动裁剪敏感字段。"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    return user


@app.patch(
    "/api/v1/users/{user_id}",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="局部更新用户信息（PATCH + exclude_unset=True）",
)
async def update_user_partial(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
    payload: UserUpdate,
) -> UserInDB:
    """仅更新客户端真正传了的字段，未传字段原样保留。"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")

    # 核心技巧：exclude_unset=True 只提取 JSON 里实际出现过的字段，避免把未传字段覆盖成 None！
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请至少提供一个需要更新的字段（email 或 nickname）",
        )

    if "email" in updates:
        for uid, existing in _FAKE_USERS_DB.items():
            if uid != user_id and existing.email == updates["email"]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"邮箱 '{updates['email']}' 已被其他用户占用",
                )

    updated_user = user.model_copy(update=updates)
    _FAKE_USERS_DB[user_id] = updated_user
    return updated_user


@app.delete(
    "/api/v1/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["用户管理"],
    summary="删除指定用户（RESTful 204 No Content）",
)
async def delete_user(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> Response:
    if user_id not in _FAKE_USERS_DB:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    del _FAKE_USERS_DB[user_id]
    return Response(status_code=status.HTTP_204_NO_CONTENT)
```

> **代码细节顺手科普（绝不留黑盒！）**：
> 1. **`from __future__ import annotations`**：文件顶部这行标准库开关会让 Python 延迟求值类型注解（比如在 `UserCreate` 类体内写返回类型 `-> UserCreate` 时不用手动加引号 `"UserCreate"`），现代工程项目推荐统一开启。
> 2. **什么是加盐密码哈希（`PBKDF2-SHA256`）？** 密码绝不能明文存库！这里用 Python 标准库把用户明文密码混入一段随机字符串（俗称“盐 Salt”）后做 10 万次不可逆单向散列，即便数据库泄密也很难反推原密码（完整密码学与生产级 Argon2/bcrypt 将在 `M05-L04` 深入学习）。
> 3. **`Field(..., min_length=3)` 里的省略号 `...`**：在 Pydantic 里，`...`（Python 内置 `Ellipsis` 对象）代表**该字段必填、没有默认值**；若写 `default="新同学"` 或 `default=None` 则是可选字段。
> 4. **`payload.model_dump(exclude_unset=True)` 的精妙之处**：假设用户 `bob` 调用 `PATCH /api/v1/users/2` 只传了 `{"nickname": "资深后端候选人"}`（没传 `email`）。如果不加 `exclude_unset=True`，`payload.model_dump()` 会得到 `{"email": None, "nickname": "资深后端候选人"}`，一更新就把人家的邮箱清空成 `None` 了！加上 `exclude_unset=True` 后，结果精准只有 `{"nickname": "资深后端候选人"}`，完美实现局部更新！
> 5. **为什么用 `model_copy(update=updates)` 而不直接改 `user.nickname = ...`？** 生成一份全新不可变风格拷贝再写回字典，能避免中途校验失败时把内存对象改到一半留下“半残脏状态”。
> 6. **验收脚本里的 `# noqa: E402`**：这是给 `ruff` 代码规范检查器的定向说明——意思是“我知道这行 `import` 写在 `sys.path.insert` 后面、没放在文件最顶部（`E402` 规则），这里是有意为之，请放行”。

### 4.3 方式一：启动 Uvicorn 并在浏览器玩转自动交互文档（Swagger UI）

在 PowerShell 执行以下命令启动本地开发服务器（`--reload` 表示**热重载（Hot Reload）**：你一按 `Ctrl+S` 保存 Python 代码，Uvicorn 自动瞬间重启加载最新代码）：

```powershell
uvicorn fastapi_basics_app:app --app-dir .\demos\M05\L01 --reload --host 127.0.0.1 --port 8000
```

**预期终端输出**：

```text
INFO:     Will watch for changes in these directories: ['E:\\workspace\\pythonExpert\\demos\\M05\\L01']
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [18420] using WatchFiles
INFO:     Started server process [29104]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

现在立刻打开浏览器访问以下 **3 个神奇地址**（按 `Ctrl+C` 可随时停止服务器）：
1. **Swagger UI 交互文档**：`http://127.0.0.1:8000/docs`
   - 亲手点开 **`GET /api/v1/users/{user_id}/unsafe-leak`** → 点 **Try it out** → 输入 `1` → 点 **Execute**：亲眼目睹 `password_hash` 和 `internal_risk_score: 88` 惨烈泄露！
   - 再点开 **`GET /api/v1/users/{user_id}`** → 输入 `1` → 点 **Execute**：同一条记录，敏感字段瞬间清零！
   - 再点开 **`POST /api/v1/users`** → 故意把 `confirm_password` 改错，或者多加一行 `"is_admin": true`，观察 FastAPI 返回的 `422` 错误定位有多精准！
2. **ReDoc 极简阅读文档**：`http://127.0.0.1:8000/redoc`（适合发给前端/合作方做正式只读接口手册）。
3. **OpenAPI 3.1 原始契约 JSON**：`http://127.0.0.1:8000/openapi.json`
   - **彻底打破黑盒**：Swagger UI 和 ReDoc 都不是写死在后端里的，而是浏览器拉取这份标准 OpenAPI 3.1 JSON 文件动态渲染出来的！现代企业甚至会直接拿这份 `/openapi.json` 自动生成 TypeScript 前端 SDK 代码，彻底消除“后端改接口、前端对不上字段”的扯皮！

你也可以另开一个 PowerShell 窗口，用 Windows 11 自带的 **`curl.exe`**（注意加 `.exe`！建议逐条敲入回车，因为标准 JSON 响应末尾默认不带换行符；若中文乱码请确认已按 `M01-L01` 配置 UTF-8 终端编码或先执行 `chcp 65001`）直接测试：

```powershell
curl.exe -s http://127.0.0.1:8000/health
curl.exe -s http://127.0.0.1:8000/api/v1/users/1
```

**预期终端输出**：

```text
{"status":"ok","service":"m05-l01-fastapi-basics"}
{"username":"alice","email":"alice@example.com","nickname":"架构师小爱","id":1,"created_at":"2026-12-27T02:00:00Z"}
```

### 4.4 方式二：运行自动化验收脚本一键观测全部 6 项实证

不想手动点 10 次按钮？直接运行 `demos/M05/L01/verify_api.py`，1 秒内自动跑完所有安全对比、422 校验、路由优先级、局部更新、删除与 OpenAPI 契约检查！

#### 完整代码：`demos/M05/L01/verify_api.py`

```python
"""M05-L01 自动化验收脚本：一键实证 fastapi_basics_app.py 全部核心行为。

无需手工敲 10 次 curl，本脚本通过 httpx.AsyncClient + ASGITransport 直接在内存中
向 FastAPI 应用发送标准 HTTP 请求，完整验证：
  1. 未配 response_model 的敏感字段泄露事故 vs 配置 response_model=UserPublic 自动脱敏；
  2. RESTful 201 创建用户 + 自动去除首尾空格（str_strip_whitespace=True）；
  3. Pydantic v2 强校验（弱密码 / 密码不一致 / extra='forbid' 拦截伪造 is_admin 字段）；
  4. 静态路由 `/users/me` 优先于动态路由 `/users/{user_id}`；
  5. PATCH 局部更新（exclude_unset=True）与 DELETE 204 No Content；
  6. `/openapi.json` 自动生成 OpenAPI 3.1 契约且对外 Schema 零敏感字段。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L01\\verify_api.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

# 确保无论从哪个工作目录运行，都能稳稳导入同目录的 fastapi_basics_app.py
CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from fastapi_basics_app import app, reset_demo_db  # noqa: E402


async def main() -> None:
    reset_demo_db()
    transport = httpx.ASGITransport(app=app)

    print("=" * 78)
    print(" M05-L01 自动化实证：Pydantic v2 强校验 + response_model 防泄密 + RESTful CRUD")
    print("=" * 78)

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # ----------------------------------------------------------------------
        # 实验 1：高危泄露事故 vs response_model 白名单脱敏
        # ----------------------------------------------------------------------
        print("\n[实验 1] 对比未配 response_model（泄露事故）vs response_model=UserPublic（安全脱敏）")
        leak_resp = await client.get("/api/v1/users/1/unsafe-leak")
        safe_resp = await client.get("/api/v1/users/1")
        assert leak_resp.status_code == 200
        assert safe_resp.status_code == 200

        leak_body = leak_resp.json()
        safe_body = safe_resp.json()
        print("  -> [反面教材] GET /api/v1/users/1/unsafe-leak 返回字段：", list(leak_body.keys()))
        print("     危险泄露内容：", {k: leak_body[k] for k in ("password_hash", "internal_risk_score", "is_admin")})
        assert "password_hash" in leak_body and "internal_risk_score" in leak_body

        print("  -> [安全标准] GET /api/v1/users/1 返回字段：", list(safe_body.keys()))
        print("     安全脱敏响应：", safe_body)
        assert "password_hash" not in safe_body
        assert "internal_risk_score" not in safe_body
        assert "is_admin" not in safe_body

        # ----------------------------------------------------------------------
        # 实验 2：POST 201 注册用户（自动去首尾空格 + 自动脱敏）
        # ----------------------------------------------------------------------
        print("\n[实验 2] POST /api/v1/users 正常注册（带首尾空格与大写邮箱自动归一化）")
        create_resp = await client.post(
            "/api/v1/users",
            json={
                "username": "  bob_dev  ",
                "email": "  Bob.Dev@Example.COM ",
                "nickname": "  后端练习生  ",
                "password": "StrongPass2026",
                "confirm_password": "StrongPass2026",
            },
        )
        assert create_resp.status_code == 201
        created = create_resp.json()
        print(f"  -> HTTP 状态码：{create_resp.status_code} Created")
        print("  -> 返回 JSON：", created)
        assert created["id"] == 2
        assert created["username"] == "bob_dev"
        assert created["email"] == "bob.dev@example.com"
        assert "password" not in created and "password_hash" not in created

        # ----------------------------------------------------------------------
        # 实验 3：Pydantic v2 三重校验防线（422 Unprocessable Entity）
        # ----------------------------------------------------------------------
        print("\n[实验 3] Pydantic v2 强校验自动拦截 3 类恶意/错误请求体（均返回 422）")
        bad_cases = [
            (
                "3a. 弱密码（缺少数字）",
                {
                    "username": "charlie",
                    "email": "charlie@example.com",
                    "password": "OnlyLettersPassword",
                    "confirm_password": "OnlyLettersPassword",
                },
            ),
            (
                "3b. 两次密码不一致（跨字段 @model_validator）",
                {
                    "username": "charlie",
                    "email": "charlie@example.com",
                    "password": "StrongPass2026",
                    "confirm_password": "DifferentPass2026",
                },
            ),
            (
                "3c. 批量赋值攻击：恶意夹带未声明字段 is_admin=True（extra='forbid'）",
                {
                    "username": "hacker_01",
                    "email": "hacker@example.com",
                    "password": "StrongPass2026",
                    "confirm_password": "StrongPass2026",
                    "is_admin": True,
                },
            ),
        ]
        for case_name, bad_payload in bad_cases:
            resp = await client.post("/api/v1/users", json=bad_payload)
            assert resp.status_code == 422
            first_err = resp.json()["detail"][0]
            print(
                f"  -> {case_name}\n"
                f"     状态码={resp.status_code} | 定位={first_err['loc']} | "
                f"类型={first_err['type']} | 原因={first_err['msg']}"
            )

        # ----------------------------------------------------------------------
        # 实验 4：静态路由 `/users/me` 优先级 vs 动态参数类型校验
        # ----------------------------------------------------------------------
        print("\n[实验 4] 静态路由 `/users/me` 优先匹配 vs 非法路径参数 `/users/abc` 拦截")
        me_resp = await client.get("/api/v1/users/me")
        bad_id_resp = await client.get("/api/v1/users/abc")
        assert me_resp.status_code == 200 and me_resp.json()["username"] == "alice"
        assert bad_id_resp.status_code == 422
        print(f"  -> GET /api/v1/users/me  => {me_resp.status_code}（命中：{me_resp.json()['username']}）")
        print(f"  -> GET /api/v1/users/abc => {bad_id_resp.status_code}（int 类型校验拦截：{bad_id_resp.json()['detail'][0]['msg']}）")

        # ----------------------------------------------------------------------
        # 实验 5：PATCH 局部更新（exclude_unset=True）与 DELETE 204
        # ----------------------------------------------------------------------
        print("\n[实验 5] PATCH 局部更新仅改 nickname（保留原 email）+ DELETE 返回 204")
        patch_resp = await client.patch("/api/v1/users/2", json={"nickname": "资深后端候选人"})
        assert patch_resp.status_code == 200
        patched = patch_resp.json()
        assert patched["nickname"] == "资深后端候选人"
        assert patched["email"] == "bob.dev@example.com"  # 未传 email，原值稳稳保留！
        print("  -> PATCH /api/v1/users/2 => 200 OK，更新后：", patched)

        del_resp = await client.delete("/api/v1/users/2")
        assert del_resp.status_code == 204 and del_resp.text == ""
        after_del_resp = await client.get("/api/v1/users/2")
        assert after_del_resp.status_code == 404
        print(f"  -> DELETE /api/v1/users/2 => {del_resp.status_code} No Content（响应体为空）")
        print(f"  -> 再次 GET /api/v1/users/2 => {after_del_resp.status_code} Not Found（{after_del_resp.json()['detail']}）")

        # ----------------------------------------------------------------------
        # 实验 6：OpenAPI 3.1 契约自动生成检查
        # ----------------------------------------------------------------------
        print("\n[实验 6] 检视自动生成的 OpenAPI 3.1 规范（/openapi.json）")
        openapi_resp = await client.get("/openapi.json")
        assert openapi_resp.status_code == 200
        spec = openapi_resp.json()
        public_props = list(spec["components"]["schemas"]["UserPublic"]["properties"].keys())
        print(f"  -> OpenAPI 版本：{spec['openapi']} | 已自动收录路径数：{len(spec['paths'])}")
        print(f"  -> Swagger UI 展示的 UserPublic 字段：{public_props}")
        assert "password_hash" not in public_props

    print("\n" + "=" * 78)
    print(" 全部 6 项 M05-L01 自动化实证断言 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
```

#### 运行实测命令

```powershell
python .\demos\M05\L01\verify_api.py
```

**预期终端输出（Windows 11 本地真实运行结果，随机盐值与时间戳每次不同）**：

```text
==============================================================================
 M05-L01 自动化实证：Pydantic v2 强校验 + response_model 防泄密 + RESTful CRUD
==============================================================================

[实验 1] 对比未配 response_model（泄露事故）vs response_model=UserPublic（安全脱敏）
  -> [反面教材] GET /api/v1/users/1/unsafe-leak 返回字段： ['username', 'email', 'nickname', 'id', 'password_hash', 'internal_risk_score', 'is_admin', 'created_at']
     危险泄露内容： {'password_hash': 'pbkdf2_sha256$fa71a301873cd319$32240aa23133ab23089639be659f437003ca37235a4448854e09a14bcd247347', 'internal_risk_score': 88, 'is_admin': False}
  -> [安全标准] GET /api/v1/users/1 返回字段： ['username', 'email', 'nickname', 'id', 'created_at']
     安全脱敏响应： {'username': 'alice', 'email': 'alice@example.com', 'nickname': '架构师小爱', 'id': 1, 'created_at': '2026-12-27T02:00:00Z'}

[实验 2] POST /api/v1/users 正常注册（带首尾空格与大写邮箱自动归一化）
  -> HTTP 状态码：201 Created
  -> 返回 JSON： {'username': 'bob_dev', 'email': 'bob.dev@example.com', 'nickname': '后端练习生', 'id': 2, 'created_at': '2026-12-27T02:30:24.242402Z'}

[实验 3] Pydantic v2 强校验自动拦截 3 类恶意/错误请求体（均返回 422）
  -> 3a. 弱密码（缺少数字）
     状态码=422 | 定位=['body', 'password'] | 类型=value_error | 原因=Value error, 密码安全强度不足：必须同时包含至少 1 个英文字母和 1 个数字
  -> 3b. 两次密码不一致（跨字段 @model_validator）
     状态码=422 | 定位=['body'] | 类型=value_error | 原因=Value error, 两次输入的密码不一致，请重新确认
  -> 3c. 批量赋值攻击：恶意夹带未声明字段 is_admin=True（extra='forbid'）
     状态码=422 | 定位=['body', 'is_admin'] | 类型=extra_forbidden | 原因=Extra inputs are not permitted

[实验 4] 静态路由 `/users/me` 优先匹配 vs 非法路径参数 `/users/abc` 拦截
  -> GET /api/v1/users/me  => 200（命中：alice）
  -> GET /api/v1/users/abc => 422（int 类型校验拦截：Input should be a valid integer, unable to parse string as an integer）

[实验 5] PATCH 局部更新仅改 nickname（保留原 email）+ DELETE 返回 204
  -> PATCH /api/v1/users/2 => 200 OK，更新后： {'username': 'bob_dev', 'email': 'bob.dev@example.com', 'nickname': '资深后端候选人', 'id': 2, 'created_at': '2026-12-27T02:30:24.242402Z'}
  -> DELETE /api/v1/users/2 => 204 No Content（响应体为空）
  -> 再次 GET /api/v1/users/2 => 404 Not Found（用户 2 不存在）

[实验 6] 检视自动生成的 OpenAPI 3.1 规范（/openapi.json）
  -> OpenAPI 版本：3.1.0 | 已自动收录路径数：5
  -> Swagger UI 展示的 UserPublic 字段：['username', 'email', 'nickname', 'id', 'created_at']

==============================================================================
 全部 6 项 M05-L01 自动化实证断言 100% 通过！
==============================================================================
```

---

## 5. Windows 11 与 FastAPI 开发常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在 Windows PowerShell 5.1 里用 `Invoke-RestMethod http://127.0.0.1:8000/api/v1/users/1` 调中文 JSON 接口，终端输出变成乱码 `æž¶æž„å¸ˆå° çˆ±`！ | 根据 RFC 8259，JSON 默认就是 UTF-8，FastAPI 返回头为 `Content-Type: application/json`；但老旧的 Windows PowerShell 5.1 `Invoke-RestMethod` 没看到 `; charset=utf-8` 就会按 **ISO-8859-1（仅支持西欧字符、不认识中文的老旧字符编码）** 错解中文！ | 调试 FastAPI 接口首选 **Swagger UI（`/docs`）**、**`curl.exe`** 或 Python **`httpx`**，避开 PowerShell 5.1 的 `Invoke-RestMethod` 中文编码坑！ |
| **坑 2** | 在 PowerShell 里照搬网上教程敲 `curl -X POST http://... -d '{...}'` 报 `找不到与参数名称“X”匹配的参数`！ | PowerShell 5.1 把不带后缀的 `curl` 默认映射成了自带别名 `Invoke-WebRequest`，根本不是真正的 GNU `curl`！ | 务必敲全称 **`curl.exe`**（Windows 10/11 原生内置），或在 PowerShell 中用单引号包外层、双引号转义 JSON；复杂 POST 请求更推荐直接用 Swagger UI 或 `httpx` 脚本！ |
| **坑 3** | 启动 Uvicorn 报错：`ERROR: Error loading ASGI app. Could not import module "fastapi_basics_app".` | 你在仓库根目录运行，但 `fastapi_basics_app.py` 位于子目录 `.\demos\M05\L01\`，Python 搜索路径（`sys.path`）里找不到它。 | 加上 **`--app-dir .\demos\M05\L01`** 参数，或先 `cd .\demos\M05\L01` 再运行 `uvicorn fastapi_basics_app:app --reload`。 |
| **坑 4** | 启动 Uvicorn 报错：`[WinError 10048] 通常每个套接字地址(协议/网络地址/端口)只允许使用一次` | 上一次启动的 Uvicorn 窗口没关（或其他进程占用了 `8000` 端口）。 | ① 查占用进程：`netstat -ano \| Select-String ":8000"` 后 `Stop-Process -Id <PID> -Force`；② 或直接换端口 `--port 8001`。 |
| **坑 5** | 把 Pydantic 模型里邮箱改用 `EmailStr` 后启动报错：`ImportError: email-validator is not installed` | `EmailStr` 依赖可选第三方包 `email-validator`，精简安装 `fastapi` 时默认不装它。 | 执行 `pip install "pydantic[email]"`（或 `pip install email-validator`）即可解锁 `EmailStr`。 |
| **坑 6** | 上线部署到服务器时随手保留了 `--reload` 参数，结果并发一高就丢连接、CPU 飙升 | `--reload` 会额外拉起文件监控子进程并在单 **Worker（实际处理请求的独立后端工作进程）** 模式下运行，**仅限本地开发阶段使用**！ | 生产环境（`M06-L05` 容器部署）**严禁开启 `--reload`**，应使用多 Worker 进程模式（如 `uvicorn ... --workers 4` 或 Gunicorn + UvicornWorker）。 |

---

## 6. 分层练习、参考答案与自测验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（RESTful 规范纠错）**：  
下面是一家小公司后端写的 4 个接口，请把它们全部改写成符合工业界 RESTful 规范的「HTTP 方法 + URL 路径 + 成功状态码」：
1. `POST /getOrderDetail?orderId=10086`（查询订单详情）
2. `POST /addProduct`（新建一件商品）
3. `GET /removeCartItem?itemId=7`（从购物车删除指定商品）
4. `POST /changeUserAvatar`（仅更新用户头像链接，不改其他资料）

**题 2（一眼捉 Bug：路由注册与校验排雷）**：  
一位同学在 FastAPI 里写了如下代码，结果前端请求 `GET /api/v1/articles/latest` 时竟然收到了 `422 Unprocessable Entity` 报错！请问罪魁祸首是什么？该如何修复？
```python
@app.get("/api/v1/articles/{article_id}")
async def get_article(article_id: int) -> dict[str, int]:
    return {"article_id": article_id}

@app.get("/api/v1/articles/latest")
async def get_latest_article() -> dict[str, str]:
    return {"title": "FastAPI 实战指南"}
```

**题 3（`def` vs `async def` 选型判断）**：  
以下 3 个真实业务接口，在 FastAPI 中分别应该用 `async def` 还是普通 `def`？请说明理由：
- 接口 A：使用 `asyncpg` 异步驱动查询 PostgreSQL，并用 `redis.asyncio` 读写缓存；
- 接口 B：需要调用第三方老旧支付 SDK，该 SDK 内部使用同步 `requests.post()` 耗时 800 ms；
- 接口 C：只做简单的内存 JSON 校验后立刻返回静态配置字典（无任何 I/O）。

---

### 6.2 进阶实战题（2 题｜真刀真枪动手 + 架构深挖）

**题 4（动手扩展：商品创建接口的金额精度与进货价防泄密）**：  
请参考 `demos/M05/L01/fastapi_basics_app.py`，自己设计一套商品接口的 3 个 Pydantic v2 Schema：`ProductCreate`、`ProductInDB`、`ProductPublic`，满足以下硬性要求：
1. 商品零售价 `price` 与内部进货成本价 `cost_price` 必须使用 **`Decimal`**（联动 `M02-L01` 浮点精度铁律！），且均必须 `> 0`；
2. 用 `@model_validator(mode="after")` 校验：**零售价 `price` 不允许低于进货成本价 `cost_price`**（防运营手抖配出亏本价事故！）；
3. 通过 `response_model=ProductPublic` 确保对外查询商品接口**绝不泄露 `cost_price`（进货底价是商业机密！）**。

**题 5（资深后端深度思考：线程池兜底的隐形天花板！）**：  
在 `asgi_concurrency_lab.py` 中，5 个并发请求打到 `def` 路由时，总耗时 `0.42 s` 和纯异步 `async def` 的 `0.41 s` 几乎一样快！  
**请问**：既然普通 `def` 路由也能并发，那为什么我们在 `M05-L03` 还要费劲学习异步 SQLAlchemy + `asyncpg`，而不干脆全站写普通 `def` + 同步驱动呢？（提示：思考 AnyIO 默认线程池上限 `40`，如果瞬间涌入 `200` 个各耗时 `0.5 s` 的慢数据库查询，会发生什么数学后果？）

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. `GET /api/v1/orders/10086` → **`200 OK`**（查询操作必须用 `GET`，资源 ID 放路径参数）
2. `POST /api/v1/products` → **`201 Created`**（URL 用名词复数，不写动词 `add`）
3. `DELETE /api/v1/cart/items/7` → **`204 No Content`**（删除绝对不能用 `GET`，否则浏览器预加载或搜索引擎爬虫顺手一爬就把数据删光了！）
4. `PATCH /api/v1/users/me`（或 `PATCH /api/v1/users/{user_id}`，请求体仅含 `{"avatar_url": "..."}`） → **`200 OK`**（局部更新用 `PATCH`）

#### 题 2 参考答案
- **罪魁祸首**：动态路径 `/api/v1/articles/{article_id}` 注册在了静态路径 `/api/v1/articles/latest` **之前**！FastAPI 按从上到下的顺序匹配路由，先把 `"latest"` 当成了 `article_id`，尝试转成 `int` 失败，直接抛出 `422`！
- **修复方案**：把 `@app.get("/api/v1/articles/latest")` 挪到 `@app.get("/api/v1/articles/{article_id}")` **上面**即可。

#### 题 3 参考答案
- **接口 A → 必须用 `async def`**：全程使用真正的异步非阻塞驱动，可直接在单线程事件循环中 `await`，内存开销极低、轻松扛千级并发；
- **接口 B → 用普通 `def`**（或在 `async def` 中用 `await asyncio.to_thread(sdk.pay)` 显式卸载）：绝不能在 `async def` 里直接裸调同步 `requests.post()`，否则那 800 ms 会把整个服务的事件循环彻底冻结！用普通 `def` 让 FastAPI 自动交由 AnyIO 线程池执行最稳妥；
- **接口 C → 推荐 `async def`**：纯内存极速计算（微秒级、无阻塞 I/O），直接在主事件循环执行省去了线程切换调度开销。

#### 题 4 参考答案
```python
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProductBase(BaseModel):
    sku: str = Field(..., min_length=3, max_length=32, description="商品编码")
    name: str = Field(..., min_length=1, max_length=100, description="商品名称")
    price: Decimal = Field(..., gt=Decimal("0"), max_digits=10, decimal_places=2, description="零售价")


class ProductCreate(ProductBase):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    cost_price: Decimal = Field(..., gt=Decimal("0"), max_digits=10, decimal_places=2, description="内部进货成本价")

    @model_validator(mode="after")
    def verify_price_above_cost(self) -> "ProductCreate":
        if self.price < self.cost_price:
            raise ValueError(f"定价风控拦截：零售价 ({self.price}) 不可低于进货成本价 ({self.cost_price})")
        return self


class ProductInDB(ProductBase):
    id: int
    cost_price: Decimal  # 内部商业机密字段，严禁对外暴露！


class ProductPublic(ProductBase):
    id: int
    # 白名单中故意不包含 cost_price，配合 response_model=ProductPublic 自动脱敏！
```

#### 题 5 参考答案
**数学账一算就彻底清醒**：
- AnyIO 默认后台线程池容量为 **`40` 个线程**；
- 如果 200 个各耗时 `0.5 s` 的同步慢查询同时到达普通 `def` 路由：前 40 个立刻占满全部工作线程，剩下 160 个必须在队列里分 **5 批排队**（`200 / 40 = 5` 批），最后一批请求墙上总耗时飙升至 **`5 × 0.5 s = 2.5 s`**！而且就算硬把线程池调大到 500，每个操作系统线程都要吃掉数 MB 栈内存并引发激烈 GIL/上下文切换开销；
- 反观纯异步 `async def` + `asyncpg`：200 个查询在 **1 条主线程事件循环**里几乎同时发出并在等待网络回包时全部挂起，只要数据库顶得住，200 个请求总耗时依然只需约 **`0.5 s`**，内存开销微乎其微！这就是现代高并发后端必须坚持**全链路异步（ASGI + asyncpg + redis.asyncio）**的根本原因！

</details>

---

### 6.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L01` 验收标准，全部打勾即可稳步进入 `M05-L02`：

- [ ] 能用自己的话讲清 **Uvicorn（ASGI 服务器）** 与 **FastAPI（Web 框架）** 的分工，以及 ASGI 相比 WSGI 的并发与协议优势。
- [ ] 在本地成功运行 `python .\demos\M05\L01\asgi_concurrency_lab.py`，亲眼对比 5 并发下的 `0.41 s`（单线程异步）、`0.42 s`（5 线程兜底）与 `2.01 s`（主循环卡死毒药），牢记 `def` vs `async def` 选型铁律。
- [ ] 成功启动 Uvicorn 并在浏览器 `http://127.0.0.1:8000/docs` 实操测试了 RESTful CRUD、`/unsafe-leak` 泄密对比与 `response_model=UserPublic` 自动脱敏。
- [ ] 在本地跑通 `python .\demos\M05\L01\verify_api.py`，6 项自动化实证断言全部通过（含 `extra="forbid"` 拦截批量赋值攻击与 `PATCH` 局部更新 `exclude_unset=True`）。

> **下一单元预告（`M05-L02` · 企业级工程结构：分层架构与依赖注入 DI）**：  
> 今天我们把所有 Schema、假数据库和路由都写在了单个 `fastapi_basics_app.py` 文件里——可一旦真实项目长到 50 个接口、20 张表，全塞在一个文件里就会变成谁都不敢改的“意大利面条代码”！下一课我们将学习工业级 **Router → Service → Repository** 分层架构与 FastAPI 最具魔力的 **`Depends` 依赖注入**！
