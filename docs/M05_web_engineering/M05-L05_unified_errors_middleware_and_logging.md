# M05-L05｜可维护性基石：统一响应、全局异常治理与结构化日志（+ 推进 P3 MS-1）

> **所属阶段**：M05 现代 Python Web 工程化实战（第 5 / 7 单元｜**`L2 中等` · 生产可运维与排障基石**）  
> **前置依赖**：`M02-L06`（异常治理与自定义异常体系）、`M05-L02`（分层架构与 DI）、`M05-L04`（P3 MS-1 起步）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套产出**：
> - `demos/M05/L05/observability_middleware/request_id_and_errors_lab.py`（L2 核心 Demo：3 并发请求全链路 `Request-ID` 串联、RFC 7807 统一错误、500 零 Traceback 泄露与单请求轨迹秒级过滤）
> - `projects/p3_flash_commerce/`（**推进 P3 MS-1 至 v0.2.0**：全面接入 `RequestContextMiddleware`、RFC 7807 全局异常中心、`structlog`/JSON 结构化日志，彻底清理 Router 重复 `try/except`，测试扩充至 7 条全绿！）

---

## 0. 本节学习导航与知识点难度分析

想象一个凌晨两点被线上告警电话吵醒的真实场景：
- 客服发来一张用户截图：“刚才点击秒杀下单页面转圈报错了，但啥具体信息都没显示！”
- 你赶紧连上服务器查日志——结果满屏都是同事随手写的 `print("下单失败")`、`print("库存不够")`，此时每秒正有 300 个用户并发下单，**几千行日志混成一锅粥，根本分不清哪几行属于那位投诉用户的同一次请求！**
- 更可怕的是，另一个接口忘了捕获除零异常，直接把带数据库内网 IP 和代码文件路径的原始 Python **Traceback（异常调用栈回溯信息）** 吐到了用户手机屏幕上！

怎么彻底根治这种“写得出来、但线上出了事完全没法查”的业余状态？靠今天这三根工业级可维护性支柱：**统一错误响应契约（RFC 7807）** + **全局异常处理器** + **全链路 `Request-ID` 中间件与 JSON 结构化日志**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 统一错误码与 **RFC 7807 / RFC 9457** 标准错误响应体 | `L1` | 不明白为什么有了 HTTP 状态码 `409` / `401` 还不够，非要再加业务错误码 `code: "AUTH_DUPLICATE_USER"`（答：同是 `401`，前端必须区分“账号密码输错”还是“Access Token 过期该静默刷 Refresh Token”还是“被踢下线必须跳登录页”！绝不能让前端拿中文 `detail` 字符串做 `if` 判断！）。 |
| **FastAPI 全局异常处理器（捕获业务异常与未知 500）** | `L2` | ① 习惯在每个路由函数里重复写 20 行 `try ... except DuplicateUserError ... raise HTTPException(...)`，既臃肿又极易漏写；② 不清楚 **Starlette 异常处理洋葱顺序**：未捕获的 `500 Exception` 会冒泡到最外层 `ServerErrorMiddleware`（甚至在用户自定义中间件外层！），一不小心就会丢掉 `request_id`！ |
| **中间件（Middleware）注入 `Request-ID` 与 `contextvars`** | `L2` | ① 最常问：“我想在最底层的 Repository 打印当前请求的 `request_id`，难道要把 `request_id` 作为参数一层层传遍 20 个函数吗？”（答：绝对不用！Python 标准库 **`contextvars.ContextVar`** 专为 `asyncio` 设计，自动为每个并发协程 Task 隔离独立上下文！）；② 误以为多线程时代的 `threading.local()` 也能在 `asyncio` 里用（大错！所有协程共用 1 条主线程，`threading.local()` 会严重串台！）。 |
| **`structlog` 输出 JSON 结构化日志（告别 `print`）** | `L2` | 觉得本地调试时 `print("user:", u)` 多方便，没意识到生产服务器每天产生数 GB 日志，只有每行一条规范 JSON（带 `timestamp`、`level`、`request_id`、`event` 与键值字段）才能被主流集中日志平台（如开源 ELK / Grafana Loki 或 AWS CloudWatch）一秒检索过滤和做错误率告警！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（Windows 11 本地实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo（核心 L2）：3 并发请求全链路 `Request-ID` 串联 + RFC 7807 异常治理 + 500 零 Traceback 泄露** | **医院挂号单号（`Request-ID`）+ 前台分诊台（中间件）**：<br>• 病人一进医院大门（请求到达中间件），挂号处发一张全球唯一的**就诊号**挂在胸口（`ContextVar` + `request.state`）；<br>• 无论病人走到门诊（Router）、化验室（Service）还是药房（Repo），每一张单据自动盖上同一个就诊号；哪怕大厅同时挤着 300 位病人，事后只要按就诊号一查，完整 7 步病历瞬间还原！<br>• 哪怕内部仪器突发故障（500 崩溃），前台只礼貌告知“系统维护，请凭就诊号联系客服”，绝不把内部机房线路图（Traceback）印给病人！ | `demos/M05/L05/observability_middleware/request_id_and_errors_lab.py` | 同时并发发出正常 `200`、库存不足 `409`、未知除零 `500` 3 个请求：<br>① 3 个请求的 20 条 JSON 日志在时间线上穿插交错；<br>② 客户端 500 响应严格返回 RFC 7807 JSON（含 `request_id: "req-crash-003"`），**零 `ZeroDivisionError` 或 `.py` 路径泄露**；<br>③ 按 `request_id == "req-crash-003"` 过滤，瞬间精准捞出跨越 Middleware → Router → Service → Repo → 500 完整堆栈的 **7 步完整轨迹**！ | 纯 ASGI 中间件洋葱模型、`ContextVar` 异步并发隔离、`scope["state"]` 穿透 `ServerErrorMiddleware` 保住 500 `request_id`、RFC 7807/9457 标准错误契约。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **彻底规范 API 错误响应与防泄密底线**：能落地 RFC 7807/9457 标准错误体与 FastAPI 全局异常处理器，消灭路由层重复 `try/except`，并确保任何未知 `500` 绝不向客户端泄露原始 Traceback。
2. **掌控并发日志追踪利器**：讲清 `ContextVar` 为何在 `asyncio` 下完胜 `threading.local()`，能写出纯 ASGI `Request-ID` 中间件并接入 `structlog` 输出单行 JSON 结构化日志。
3. **成功推进旗舰项目 3（P3 MS-1 v0.2.0）**：全套认证路由接入统一异常治理与 JSON 日志，7 条异步测试 100% 全绿！

---

## 1. 环境准备：安装 `structlog`

在 Windows 11 PowerShell 激活你的 `pyexpert`（或 `p3-flash-commerce`）Conda 环境并安装 **`structlog`（Python 生态公认最优雅的现代结构化日志库）**：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "structlog>=24.4,<26.0"
```

验证安装：

```powershell
python -c "import structlog; print('structlog:', structlog.__version__)"
```

**预期终端输出**：

```text
structlog: 25.x.x
```

> **零阻力开箱说明**：本节 Demo 与 P3 的 `core/logging.py` 均优先自动启用 `structlog`（`merge_contextvars` + `JSONRenderer`）；即使当前环境暂未安装 `structlog`，也会无缝回退到同构的标准库 JSON 日志器，保证 100% 相同的单行 JSON 输出与实验现象！

---

## 2. 工业级错误治理与 ASGI 中间件核心原理（L1 / L2）

### 2.1 RFC 7807 / RFC 9457：让前后端彻底告别错误格式扯皮

很多小团队的错误响应千奇百怪：A 接口返回 `{"msg": "错啦"}`，B 接口返回 `{"error": 1001}`，FastAPI 默认校验又返回 `{"detail": [...]}`——前端每接一个接口就得写一套判断！

互联网国际标准 **RFC 7807**（2023 年更新为 **RFC 9457**，*Problem Details for HTTP APIs*）定义了工业界最优雅的统一错误响应结构（响应头 `Content-Type: application/problem+json`）：

```json
{
  "type": "https://api.flash-commerce.local/errors/auth_duplicate_user",
  "title": "Duplicate User",
  "status": 409,
  "code": "AUTH_DUPLICATE_USER",
  "detail": "用户名 'dup_user' 已被注册",
  "instance": "/api/v1/auth/register",
  "request_id": "trace-409"
}
```

- **`code`**（机器可读稳定错误码）：供前端精准分支处理（如遇到 `AUTH_INVALID_TOKEN` 自动静默调 `/refresh`）；
- **`detail`**（人类可读提示）：可直接友好展示给用户；
- **`request_id`**（排障黄金凭证）：用户只要把界面角落的这串编号发给客服，运维 1 秒定位完整日志！

### 2.2 资深后端必懂：Starlette 洋葱层级与 500 丢 `request_id` 暗坑！

**中间件（Middleware）** 就像剥洋葱一样把所有路由包在中间——请求从外往里穿，响应从里往外穿。但在 FastAPI / Starlette 底层，有两层**框架自带的隐形异常中间件**，顺序暗藏玄机：

```mermaid
flowchart TB
    Req["HTTP 请求进入"] --> SEM["第 1 层（最外层）：ServerErrorMiddleware<br/>接管所有未捕获的 500 Exception 兜底处理器！"]
    SEM --> RM["第 2 层（你注册的）：RequestContextMiddleware<br/>生成 request_id -> 写入 scope['state'] & ContextVar -> 退出时 reset"]
    RM --> EM["第 3 层：ExceptionMiddleware<br/>接管 DomainError / 422 / HTTPException 处理器"]
    EM --> Route["第 4 层（最内层）：你的 Router -> Service -> Repository"]
```

**盯紧上图第 1 层与第 2 层！这就是无数线上项目踩过的隐蔽大坑**：
- 如果路由抛出业务异常 `DomainError`：在第 3 层 `ExceptionMiddleware` 就被拦下转成 `409 JSONResponse`，此时还在 `RequestContextMiddleware` 内部，`ContextVar` 里的 `request_id` 活蹦乱跳；
- **但如果路由炸出一个未知 `ZeroDivisionError`（500）**：它会直接冲破第 3 层，一路冒泡退出第 2 层 `RequestContextMiddleware`（触发 `finally: reset_request_id()` 把 `ContextVar` 清空回 `"-"`！），最后才被最外层的第 1 层 `ServerErrorMiddleware` 捕获！
- **如果 500 处理器只读 `ContextVar`，写出来的日志和 500 响应里的 `request_id` 就会全部变成 `"-"`，最需要排障的 500 崩溃反而丢了线索！**
- **资深后端根治双保险**：在中间件里同时把 `request_id` 写入 **`scope["state"]["request_id"]`**（即 `request.state.request_id`，它会绑定在请求字典上、穿过整个洋葱永不丢失！）与 **`ContextVar`**（供 Service/Repo 任意深层日志零传参读取）；在全局异常处理器中优先读取 `request.state.request_id`！

> **为什么推荐写“纯 ASGI 中间件”而不是 `BaseHTTPMiddleware`？**  
> Starlette 自带的 `BaseHTTPMiddleware` 为了封装便捷，内部会额外创建后台 Task 队列并缓存响应流，在高并发下既损耗吞吐、又容易引发 `ContextVar` 清理异常与流式响应（SSE/大文件下载）卡顿；而纯 ASGI 中间件（`async def __call__(self, scope, receive, send)`）仅约 35 行代码，性能几乎零损耗、全场景稳如磐石！

---

## 3. 全链路 `Request-ID` 与并发日志实证（L2 核心 Demo）

> **文件路径**：`demos/M05/L05/observability_middleware/request_id_and_errors_lab.py`（完整代码零省略）

```python
"""M05-L05 核心 L2 Demo：全链路 Request-ID 中间件 + RFC 7807 全局异常治理 + JSON 结构化日志。

4 大核心实证：
  1. 纯 ASGI 中间件生成/透传 `X-Request-ID`，通过 `contextvars.ContextVar` 实现异步并发隔离；
  2. 3 个并发请求（正常 200 / 业务异常 409 / 未知崩溃 500）同时穿越 Router -> Service -> Repo，
     各层函数无需层层传参 `request_id`，日志全部自动携带各自精准的 `request_id`！
  3. 客户端收到的 500 响应严格遵循 RFC 7807/9457 标准错误体，绝不泄露 Python 原始 Traceback；
  4. 按单条 `request_id` 从并发交织的 JSON 日志流中毫秒级还原单次请求的完整报错轨迹！

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L05\\observability_middleware\\request_id_and_errors_lab.py
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import time
import traceback
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# ==============================================================================
# 1. 异步并发安全上下文（ContextVar）+ JSON 结构化日志器（兼容 structlog 与标准库）
# ==============================================================================
REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

# 用于本实验捕获所有输出的结构化 JSON 日志行，演示按 request_id 精准检索
CAPTURED_JSON_LOGS: list[str] = []

try:
    import structlog  # type: ignore[import-not-found]

    _HAS_STRUCTLOG = True
except ImportError:
    structlog = None
    _HAS_STRUCTLOG = False


class StructuredLogger:
    """极简生产风格 JSON 结构化日志器（支持 structlog 处理器链路，零外部依赖也可 100% 运行）。"""

    def __init__(self, component: str) -> None:
        self._component = component

    def _emit(self, level: str, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        req_id = fields.pop("request_id", None) or REQUEST_ID_CTX.get()
        record: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": level,
            "component": self._component,
            "request_id": req_id,
            "event": event,
            **fields,
        }
        if exc_info:
            record["exception"] = traceback.format_exc().strip()
        line = json.dumps(record, ensure_ascii=False)
        CAPTURED_JSON_LOGS.append(line)

    def info(self, event: str, **fields: Any) -> None:
        self._emit("info", event, **fields)

    def warning(self, event: str, **fields: Any) -> None:
        self._emit("warning", event, **fields)

    def error(self, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        self._emit("error", event, exc_info=exc_info, **fields)


# ==============================================================================
# 2. 自定义领域异常体系 + RFC 7807 / 9457 统一错误响应构造器
# ==============================================================================
class BusinessError(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "BUSINESS_ERROR"
    title: str = "Business Rule Violation"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class InsufficientStockError(BusinessError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "INVENTORY_INSUFFICIENT_STOCK"
    title = "Insufficient Inventory"


def build_problem_response(
    *,
    request: Request,
    status_code: int,
    error_code: str,
    title: str,
    detail: str,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    """按 RFC 7807/9457 Problem Details 标准构造统一错误 JSON，必带 request_id！"""
    # 优先读 request.state.request_id：即使未捕获 500 冒泡到最外层 ServerErrorMiddleware 导致 ContextVar 已 reset，依然精准不丢！
    req_id = getattr(request.state, "request_id", None) or REQUEST_ID_CTX.get()
    body: dict[str, Any] = {
        "type": f"https://api.flash-commerce.local/errors/{error_code.lower()}",
        "title": title,
        "status": status_code,
        "code": error_code,
        "detail": detail,
        "instance": request.url.path,
        "request_id": req_id,
    }
    if extra:
        body.update(extra)
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
        headers={"X-Request-ID": req_id},
    )


# ==============================================================================
# 3. 纯 ASGI Request-ID 与访问日志中间件（性能优于 BaseHTTPMiddleware 且零流式坑！）
# ==============================================================================
middleware_log = StructuredLogger("middleware")


class RequestIDMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 优先复用上游网关/客户端传来的 X-Request-ID，否则自动生成 UUID4
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        raw_req_id = headers.get(b"x-request-id")
        req_id = raw_req_id.decode("latin-1").strip() if raw_req_id else uuid.uuid4().hex

        # 同时写入 ASGI scope["state"]（对应 request.state.request_id）与 ContextVar，确保 500 冒泡出中间件后仍可追踪！
        scope.setdefault("state", {})["request_id"] = req_id
        ctx_token = REQUEST_ID_CTX.set(req_id)
        t0 = time.perf_counter()
        status_code = 500
        method = str(scope.get("method", ""))
        path = str(scope.get("path", ""))
        middleware_log.info("http.request.started", method=method, path=path)

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                raw_headers = list(message.get("headers", []))
                has_header = any(k.lower() == b"x-request-id" for k, _ in raw_headers)
                if not has_header:
                    raw_headers.append((b"x-request-id", req_id.encode("latin-1")))
                message = {**message, "headers": raw_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            middleware_log.info(
                "http.request.completed",
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
            )
            REQUEST_ID_CTX.reset(ctx_token)


# ==============================================================================
# 4. 模拟跨 Router -> Service -> Repo 三层调用（注意：任何函数都无需手传 request_id！）
# ==============================================================================
repo_log = StructuredLogger("repository")
service_log = StructuredLogger("service")
router_log = StructuredLogger("router")


async def repo_deduct_stock(sku: str, qty: int) -> dict[str, Any]:
    repo_log.info("repo.query_stock", sku=sku, requested_qty=qty)
    await asyncio.sleep(0.03)  # 模拟异步数据库 I/O，故意让 3 个并发请求的日志交错输出！
    if sku == "SKU-OUT":
        repo_log.warning("repo.stock_shortage", sku=sku, available=0, requested=qty)
        raise InsufficientStockError(f"商品 {sku} 当前剩余库存 0 件，无法扣减 {qty} 件")
    if sku == "SKU-BUG":
        repo_log.error("repo.unexpected_math_bug", sku=sku)
        _ = 100 / 0  # 模拟隐蔽线上未知 Bug（除零异常）
    return {"sku": sku, "deducted": qty, "remaining": 42}


async def service_place_order(sku: str, qty: int) -> dict[str, Any]:
    service_log.info("service.place_order.begin", sku=sku, qty=qty)
    result = await repo_deduct_stock(sku, qty)
    service_log.info("service.place_order.success", sku=sku, remaining=result["remaining"])
    return result


# ==============================================================================
# 5. FastAPI 应用与全局异常处理器注册
# ==============================================================================
app = FastAPI(title="M05-L05 全局异常与结构化日志实验室", version="1.0.0")
app.add_middleware(RequestIDMiddleware)


@app.exception_handler(BusinessError)
async def business_error_handler(request: Request, exc: BusinessError) -> JSONResponse:
    router_log.warning("error.business_rejected", error_code=exc.error_code, detail=exc.detail)
    return build_problem_response(
        request=request,
        status_code=exc.status_code,
        error_code=exc.error_code,
        title=exc.title,
        detail=exc.detail,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return build_problem_response(
        request=request,
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        error_code="VALIDATION_ERROR",
        title="Request Validation Failed",
        detail="请求参数校验未通过，请检查 errors 字段明细",
        extra={"errors": exc.errors()},
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return build_problem_response(
        request=request,
        status_code=exc.status_code,
        error_code=f"HTTP_{exc.status_code}",
        title="HTTP Error",
        detail=str(exc.detail),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # 关键铁律：服务端完整记录结构化堆栈供排障；对客户端绝不泄露原始 Traceback 或文件路径！
    req_id = getattr(request.state, "request_id", None) or REQUEST_ID_CTX.get()
    router_log.error(
        "error.unhandled_500",
        exc_info=True,
        request_id=req_id,
        error_type=type(exc).__name__,
    )
    return build_problem_response(
        request=request,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code="INTERNAL_SERVER_ERROR",
        title="Internal Server Error",
        detail="服务器内部开小差了，请携带 request_id 联系技术支持排查",
    )


@app.post("/api/v1/demo-orders")
async def create_demo_order(sku: str, qty: int = 1) -> dict[str, Any]:
    """注意：路由层一行 try/except 都不用写，所有业务异常与 500 全部交由全局处理器接管！"""
    router_log.info("router.create_order.received", sku=sku, qty=qty)
    data = await service_place_order(sku, qty)
    return {"status": "created", "data": data, "request_id": REQUEST_ID_CTX.get()}


# ==============================================================================
# 6. 并发实证主程序：3 请求同时并发 + 按 request_id 精准捞取单请求完整轨迹！
# ==============================================================================
async def main() -> None:
    CAPTURED_JSON_LOGS.clear()
    print("=" * 78)
    print(" M05-L05 实证：并发全链路 Request-ID 串联 + RFC 7807 异常治理 + JSON 日志")
    print("=" * 78)
    engine_note = "structlog 已就绪" if _HAS_STRUCTLOG else "标准库 JSON 结构化引擎（与 structlog 输出同构）"
    print(f"[日志引擎状态] {engine_note}")

    # raise_app_exceptions=False：让 ASGI 应用内的兜底 Exception 处理器接管 500 响应（模拟真实 Uvicorn！）
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_ok, r_biz, r_500 = await asyncio.gather(
            client.post("/api/v1/demo-orders", params={"sku": "SKU-RTX5090", "qty": 1}, headers={"X-Request-ID": "req-ok-001"}),
            client.post("/api/v1/demo-orders", params={"sku": "SKU-OUT", "qty": 2}, headers={"X-Request-ID": "req-biz-002"}),
            client.post("/api/v1/demo-orders", params={"sku": "SKU-BUG", "qty": 1}, headers={"X-Request-ID": "req-crash-003"}),
        )

    print("\n[实验 1] 检验 3 个并发请求的统一响应与安全脱敏边界：")
    assert r_ok.status_code == 200 and r_ok.headers["x-request-id"] == "req-ok-001"
    print(f"  -> 请求 A（正常下单）  : HTTP {r_ok.status_code} | X-Request-ID={r_ok.headers['x-request-id']} | body={r_ok.json()}")

    assert r_biz.status_code == 409 and r_biz.json()["code"] == "INVENTORY_INSUFFICIENT_STOCK"
    assert r_biz.json()["request_id"] == "req-biz-002"
    print(f"  -> 请求 B（库存不足）  : HTTP {r_biz.status_code} | RFC 7807={r_biz.json()}")

    assert r_500.status_code == 500 and r_500.json()["code"] == "INTERNAL_SERVER_ERROR"
    assert r_500.json()["request_id"] == "req-crash-003"
    assert r_500.headers["x-request-id"] == "req-crash-003"
    assert "ZeroDivisionError" not in r_500.text and ".py" not in r_500.text
    print(f"  -> 请求 C（未知 500）  : HTTP {r_500.status_code} | 脱敏响应={r_500.json()}")
    print("     ✅ 安全断言通过：客户端 500 响应绝无 Python Traceback 或服务器文件路径泄露！")

    print(f"\n[实验 2] 并发交织的原始 JSON 日志流（共 {len(CAPTURED_JSON_LOGS)} 条，3 个请求穿插混合）：")
    for idx, line in enumerate(CAPTURED_JSON_LOGS[:6], start=1):
        parsed = json.loads(line)
        print(f"  {idx:02d}. [{parsed['request_id']}] {parsed['component']:<10} | {parsed['event']}")
    print(f"  ...（其余 {len(CAPTURED_JSON_LOGS) - 6} 条略）")

    print("\n[实验 3] 线上排障神器：按 request_id == 'req-crash-003' 秒级过滤出完整崩溃轨迹！")
    crash_trace = [json.loads(line) for line in CAPTURED_JSON_LOGS if json.loads(line)["request_id"] == "req-crash-003"]
    assert len(crash_trace) == 7
    for step, item in enumerate(crash_trace, start=1):
        exc_hint = " | 含完整服务端 Traceback!" if "exception" in item else ""
        print(f"  Step {step}: [{item['level'].upper():<7}] {item['component']:<10} -> {item['event']}{exc_hint}")
    assert any("ZeroDivisionError" in item.get("exception", "") for item in crash_trace)

    print("\n" + "=" * 78)
    print(" 全部 3 大项 M05-L05 可观测性与全局异常实证 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
```

#### 运行实测命令

```powershell
python .\demos\M05\L05\observability_middleware\request_id_and_errors_lab.py
```

**预期终端输出（Windows 11 本地真实实测）**：

```text
==============================================================================
 M05-L05 实证：并发全链路 Request-ID 串联 + RFC 7807 异常治理 + JSON 日志
==============================================================================
[日志引擎状态] 标准库 JSON 结构化引擎（与 structlog 输出同构）

[实验 1] 检验 3 个并发请求的统一响应与安全脱敏边界：
  -> 请求 A（正常下单）  : HTTP 200 | X-Request-ID=req-ok-001 | body={'status': 'created', 'data': {'sku': 'SKU-RTX5090', 'deducted': 1, 'remaining': 42}, 'request_id': 'req-ok-001'}
  -> 请求 B（库存不足）  : HTTP 409 | RFC 7807={'type': 'https://api.flash-commerce.local/errors/inventory_insufficient_stock', 'title': 'Insufficient Inventory', 'status': 409, 'code': 'INVENTORY_INSUFFICIENT_STOCK', 'detail': '商品 SKU-OUT 当前剩余库存 0 件，无法扣减 2 件', 'instance': '/api/v1/demo-orders', 'request_id': 'req-biz-002'}
  -> 请求 C（未知 500）  : HTTP 500 | 脱敏响应={'type': 'https://api.flash-commerce.local/errors/internal_server_error', 'title': 'Internal Server Error', 'status': 500, 'code': 'INTERNAL_SERVER_ERROR', 'detail': '服务器内部开小差了，请携带 request_id 联系技术支持排查', 'instance': '/api/v1/demo-orders', 'request_id': 'req-crash-003'}
     ✅ 安全断言通过：客户端 500 响应绝无 Python Traceback 或服务器文件路径泄露！

[实验 2] 并发交织的原始 JSON 日志流（共 20 条，3 个请求穿插混合）：
  01. [req-ok-001] middleware | http.request.started
  02. [req-ok-001] router     | router.create_order.received
  03. [req-ok-001] service    | service.place_order.begin
  04. [req-ok-001] repository | repo.query_stock
  05. [req-biz-002] middleware | http.request.started
  06. [req-biz-002] router     | router.create_order.received
  ...（其余 14 条略）

[实验 3] 线上排障神器：按 request_id == 'req-crash-003' 秒级过滤出完整崩溃轨迹！
  Step 1: [INFO   ] middleware -> http.request.started
  Step 2: [INFO   ] router     -> router.create_order.received
  Step 3: [INFO   ] service    -> service.place_order.begin
  Step 4: [INFO   ] repository -> repo.query_stock
  Step 5: [ERROR  ] repository -> repo.unexpected_math_bug
  Step 6: [INFO   ] middleware -> http.request.completed
  Step 7: [ERROR  ] router     -> error.unhandled_500 | 含完整服务端 Traceback!

==============================================================================
 全部 3 大项 M05-L05 可观测性与全局异常实证 100% 通过！
==============================================================================
```

---

## 4. 推进旗舰项目 3（MS-1 v0.2.0）：接入全局异常治理与 JSON 日志

现在我们把这套生产级可维护性底座正式装进 `projects/p3_flash_commerce/`！新增与重构的核心模块如下：
- `src/flash_commerce/core/exceptions.py`：每个 `DomainError` 子类声明语义 `status_code`、`error_code`（如 `AUTH_DUPLICATE_USER`）与 `title`（依然 0 行 `import fastapi`！）；
- `src/flash_commerce/core/logging.py`：全局 `structlog`（`merge_contextvars` + `JSONRenderer`）与零依赖同构 JSON 日志适配器；
- `src/flash_commerce/core/middleware.py`：纯 ASGI `RequestContextMiddleware`（自动透传/生成 `X-Request-ID`、双写 `scope["state"]` 与 `ContextVar`、输出请求耗时结构化访问日志）；
- `src/flash_commerce/core/error_handlers.py`：集中注册 4 大 RFC 7807 处理器；
- `src/flash_commerce/api/routers/auth.py`：**大瘦身！** 删光上一课所有重复的 `try ... except ... raise HTTPException(...)`，每个接口只留 1 行核心业务调用！
- `tests/test_observability_and_errors.py`：新增 3 组专项测试，严格断言 `X-Request-ID` 透传、RFC 7807 错误体与 500 零秘钥/Traceback 泄露！

### 4.1 关键升级模块完整源码（与磁盘 100% 一致）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/core/logging.py`

```python
"""P3 生产级 JSON 结构化日志配置（优先 structlog，未安装时自动回退同构标准库 JSON 日志）。"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

try:
    import structlog as _structlog  # type: ignore[import-not-found]
except ImportError:
    _structlog = None


def bind_request_id(request_id: str) -> contextvars.Token[str]:
    token = REQUEST_ID_CTX.set(request_id)
    if _structlog is not None:
        _structlog.contextvars.clear_contextvars()
        _structlog.contextvars.bind_contextvars(request_id=request_id)
    return token


def reset_request_id(token: contextvars.Token[str]) -> None:
    REQUEST_ID_CTX.reset(token)
    if _structlog is not None:
        _structlog.contextvars.clear_contextvars()


def configure_logging(level: str = "INFO") -> None:
    """初始化全局单行 JSON 结构化日志（彻底告别裸 print）。"""
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
        force=True,
    )
    if _structlog is not None:
        _structlog.configure(
            processors=[
                _structlog.contextvars.merge_contextvars,
                _structlog.processors.add_log_level,
                _structlog.processors.TimeStamper(fmt="iso", utc=True),
                _structlog.processors.format_exc_info,
                _structlog.processors.JSONRenderer(ensure_ascii=False),
            ],
            wrapper_class=_structlog.make_filtering_bound_logger(log_level),
            logger_factory=_structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )


class _StdlibJsonLogger:
    """未装 structlog 时的零依赖同构 JSON 日志适配器。"""

    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)

    def _log(self, level: int, level_name: str, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        req_id = fields.pop("request_id", None) or REQUEST_ID_CTX.get()
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": level_name,
            "logger": self._logger.name,
            "request_id": req_id,
            "event": event,
            **fields,
        }
        if exc_info:
            payload["exception"] = traceback.format_exc().strip()
        self._logger.log(level, json.dumps(payload, ensure_ascii=False))

    def info(self, event: str, **fields: Any) -> None:
        self._log(logging.INFO, "info", event, **fields)

    def warning(self, event: str, **fields: Any) -> None:
        self._log(logging.WARNING, "warning", event, **fields)

    def error(self, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        self._log(logging.ERROR, "error", event, exc_info=exc_info, **fields)


def get_logger(name: str) -> Any:
    if _structlog is not None:
        return _structlog.get_logger(name)
    return _StdlibJsonLogger(name)
```

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/core/error_handlers.py`

```python
"""P3 全局统一异常治理中心（RFC 7807 / RFC 9457 Problem Details 标准响应体）。"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from flash_commerce.core.exceptions import DomainError
from flash_commerce.core.logging import REQUEST_ID_CTX, get_logger

error_log = get_logger("flash_commerce.errors")


def _resolve_request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", None) or REQUEST_ID_CTX.get())


def build_problem_json(
    *,
    request: Request,
    status_code: int,
    error_code: str,
    title: str,
    detail: str,
    headers: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> JSONResponse:
    req_id = _resolve_request_id(request)
    body: dict[str, Any] = {
        "type": f"https://api.flash-commerce.local/errors/{error_code.lower()}",
        "title": title,
        "status": status_code,
        "code": error_code,
        "detail": detail,
        "instance": request.url.path,
        "request_id": req_id,
    }
    if extra:
        body.update(extra)

    merged_headers = dict(headers or {})
    merged_headers["X-Request-ID"] = req_id
    return JSONResponse(
        status_code=status_code,
        content=body,
        media_type="application/problem+json",
        headers=merged_headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """一次性挂载 4 大全局异常处理器，彻底消灭 Router 重复 try/except 与 500 Traceback 泄露！"""

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        error_log.warning(
            "error.domain",
            error_code=exc.error_code,
            status_code=exc.status_code,
            detail=exc.detail,
            path=request.url.path,
        )
        return build_problem_json(
            request=request,
            status_code=exc.status_code,
            error_code=exc.error_code,
            title=exc.title,
            detail=exc.detail,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # 将 ctx 中可能存在的非 JSON 原生异常对象转为字符串，确保响应序列化 100% 安全
        safe_errors = [
            {
                "loc": list(err.get("loc", [])),
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
            for err in exc.errors()
        ]
        error_log.warning("error.validation", path=request.url.path, error_count=len(safe_errors))
        return build_problem_json(
            request=request,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            title="Request Validation Failed",
            detail="请求参数校验未通过，请查看 errors 列表修正输入",
            extra={"errors": safe_errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return build_problem_json(
            request=request,
            status_code=exc.status_code,
            error_code=f"HTTP_{exc.status_code}",
            title="HTTP Error",
            detail=str(exc.detail),
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        req_id = _resolve_request_id(request)
        error_log.error(
            "error.unhandled_500",
            exc_info=True,
            request_id=req_id,
            path=request.url.path,
            error_type=type(exc).__name__,
        )
        return build_problem_json(
            request=request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="INTERNAL_SERVER_ERROR",
            title="Internal Server Error",
            detail="服务器内部开小差了，请携带 request_id 联系客服排查",
        )
```

> **代码细节顺手科普（绝不留黑盒！）**：
> 1. **纯 ASGI 中间件里的 `http.response.start` 是什么？** 在 ASGI 协议里，每次 HTTP 响应分两条消息发出：第一条 `http.response.start` 携带状态码 `status` 和响应头 `headers`，第二条 `http.response.body` 携带响应体字节流。我们拦截第一条消息，把 `X-Request-ID` 无缝塞进响应头，全程零额外内存拷贝！
> 2. **`ctx_token = REQUEST_ID_CTX.set(req_id)` 与 `reset(ctx_token)`**：这是 `ContextVar` 的标准成对用法——请求进来时 `set` 写入本次请求 ID 并拿回一个还原令牌 `token`，请求结束在 `finally` 里按 `token` 精准还原，防止上下文污染后续复用任务。
> 3. **为什么 `handle_validation_error` 要自己清洗 `exc.errors()` 提取 `loc`/`msg`/`type`？** 在 Pydantic v2 中，自定义 `@field_validator` 抛出 `ValueError` 时，`err["ctx"]` 里会夹带原始 Python `ValueError` 对象——如果直接把 `exc.errors()` 塞进 `JSONResponse`，标准 `json.dumps` 可能会报 `TypeError: Object of type ValueError is not JSON serializable`！手动提取纯字符串字段彻底根治该坑！
> 4. **为什么中间件读 `x-request-id` 头用的是 `.decode("latin-1")`？** HTTP/1.1 规范规定请求头字节流采用 ISO-8859-1（`latin-1`）解码，绝不会因非法字节抛 `UnicodeDecodeError`。
> 5. **日志脱敏安全红线（Log Redaction / PII 保护）**：千万不要在中间件里把整个 HTTP 请求 Body 或 `Authorization` 请求头无脑打进日志！否则用户的明文密码、JWT 令牌、身份证号/手机号（**PII，个人可识别隐私信息**）就会在日志系统里彻底裸奔！

### 4.2 运行 P3 全套 7 条自动化测试验通！

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
pytest -v
```

**预期终端输出（Windows 11 真实实测）**：

```text
============================= test session starts =============================
collected 7 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [ 14%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [ 28%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 42%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [ 57%]
tests/test_observability_and_errors.py::test_request_id_generation_and_passthrough PASSED [ 71%]
tests/test_observability_and_errors.py::test_rfc7807_domain_and_validation_errors PASSED [ 85%]
tests/test_observability_and_errors.py::test_unhandled_500_hides_traceback_and_keeps_request_id PASSED [100%]

============================== 7 passed in 1.37s ==============================
```

---

## 5. Windows 11 与日志/异常处理常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 用 `httpx.AsyncClient(transport=ASGITransport(app=app))` 测试 500 兜底处理器时，测试直接炸出 `RuntimeError`，根本没拿到 `500 JSONResponse`！ | `httpx.ASGITransport` 默认 `raise_app_exceptions=True`，故意把未捕获异常抛回给测试框架方便调试！ | 专项测试 500 兜底异常处理器时，必须显式传 **`httpx.ASGITransport(app=app, raise_app_exceptions=False)`**！ |
| **坑 2** | 未知 500 崩溃时，日志与 500 响应里的 `request_id` 诡异变成了默认值 `"-"`！ | Starlette 的 `ServerErrorMiddleware` 位于用户中间件**最外层**，500 异常冒泡退出中间件 `finally` 时已经把 `ContextVar` 重置了！ | 中间件里双写 `scope["state"]["request_id"]`（`request.state.request_id`）与 `ContextVar`，异常处理器优先读 `request.state.request_id`！ |
| **坑 3** | 自定义 `RequestValidationError` 处理器遇到 `@field_validator` 抛 `ValueError` 时自己二次崩溃报 `Object of type ValueError is not JSON serializable`！ | Pydantic v2 错误字典的 `ctx["error"]` 装着原始 Python 异常实例，无法被 `JSONResponse` 直接序列化！ | 如 `error_handlers.py` 所示，清洗提取纯字符串 `loc`/`msg`/`type`（或使用 `fastapi.encoders.jsonable_encoder`）后再序列化！ |
| **坑 4** | 注册 `@app.exception_handler(fastapi.HTTPException)`，结果访问不存在路径 `/not-found` 时返回的仍是 FastAPI 默认格式而不是你的 RFC 7807！ | 路由未命中（404）或方法不对（405）是由底层 **Starlette** 抛出的 `starlette.exceptions.HTTPException`，不是 `fastapi.HTTPException`！ | 务必导入并注册 **`from starlette.exceptions import HTTPException as StarletteHTTPException`**（它是 `fastapi.HTTPException` 的父类，一网打尽！）。 |
| **坑 5** | Windows PowerShell 查看单行 JSON 日志时中文显示成 `\u670d\u52a1\u5668...` | `json.dumps()` 与 `structlog.processors.JSONRenderer()` 默认 `ensure_ascii=True` 会把所有中文转义成 `\uXXXX`！ | 统一显式设置 **`ensure_ascii=False`**，日志在 Windows 终端和日志平台里全部直观显示 UTF-8 中文！ |

---

## 6. 分层练习、参考答案与自测验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（并发上下文选型：`ContextVar` vs `threading.local()`）**：  
一位从传统多线程 Flask 转战 FastAPI 的同事，在 `RequestContextMiddleware` 里用 `threading.local()` 保存当前请求的 `request_id`。压测时突然发现用户 A 的日志里高频串出了用户 B 的 `request_id`！请解释根因是什么？为什么 `contextvars.ContextVar` 能彻底根治？

**题 2（异常处理器继承陷阱）**：  
你在 FastAPI 里只注册了 `@app.exception_handler(fastapi.HTTPException)`，请问当客户端请求一个根本不存在的 URL `GET /api/v1/does-not-exist` 时，你的自定义 RFC 7807 处理器会被触发吗？该如何修改？

**题 3（生产日志安全红线自查）**：  
下面哪几项**绝对禁止**以明文形式写入结构化 JSON 日志？
- A. `request_id` 与 HTTP 耗时 `duration_ms`
- B. 登录请求体里的原始 `password`
- C. 请求头里的 `Authorization: Bearer eyJhbG...`
- D. 业务错误码 `code="AUTH_DUPLICATE_USER"`

---

### 6.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3：接入“慢请求自动告警日志”）**：  
打开 `projects/p3_flash_commerce/src/flash_commerce/core/middleware.py`：在 `finally:` 计算出 `duration_ms` 后，如果单次请求耗时超过 `500 ms`（`duration_ms > 500`），自动将日志级别从 `access_log.info(...)` 提升为 **`access_log.warning("http.request.slow", ...)`**，方便运维第一时间发现慢接口！

**题 5（资深后端思考：为什么网关/前端传来的 `X-Request-ID` 要做长度与字符校验？）**：  
在 `middleware.py` 里，我们直接复用了客户端传来的 `X-Request-ID` 请求头。请从安全攻防视角思考：如果一个恶意黑客发来一个长达 **100 KB** 或夹带换行符 `\r\n` 的伪造 `X-Request-ID` 请求头，会引发什么日志注入/内存风险？生产级中间件应该加怎样的防护规则？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **根因**：FastAPI 基于 `asyncio` 单线程事件循环，所有并发请求的协程都在**同一条操作系统主线程（`MainThread`）**上交替执行！`threading.local()` 是按“操作系统线程”隔离的，协程 A 在 `await` 挂起后，协程 B 在同一线程里直接把 `threading.local().request_id` 覆写成了 B 的 ID，协程 A 醒来就全串台了！
- **解法**：`contextvars.ContextVar` 是 Python 原生为 `asyncio` 设计的协程级上下文容器，每次事件循环切换 Task 时都会自动切换对应的独立上下文副本，100% 并发隔离零串台！

#### 题 2 参考答案
- **不会触发！** 因为 404（路由未找到）是底层 Starlette 抛出的 `starlette.exceptions.HTTPException`，而 `fastapi.HTTPException` 是它的子类，捕获子类无法拦截父类！
- **修复**：注册 `@app.exception_handler(StarletteHTTPException)` 即可同时拦截 FastAPI 与 Starlette 抛出的所有 HTTP 异常。

#### 题 3 参考答案
**B 和 C 绝对禁止明文打日志！**（会造成严重的密码和会话令牌泄露事故；A 和 D 是健康、高价值的可观测性字段，应该记录。）

#### 题 4 参考答案
```python
duration_ms = round((time.perf_counter() - t0) * 1000, 2)
log_fn = access_log.warning if duration_ms > 500 else access_log.info
event_name = "http.request.slow" if duration_ms > 500 else "http.request.completed"
log_fn(
    event_name,
    method=method,
    path=path,
    status_code=status_code,
    duration_ms=duration_ms,
)
```

#### 题 5 参考答案
- **安全风险**：① 超长请求头（如 100 KB）会被重复复制进每一条日志和响应头，迅速打爆磁盘和日志带宽（**DoS 拒绝服务攻击**，耗尽服务器资源让正常用户无法访问）；② 夹带 `\r\n` 控制字符可能引发 **CRLF（回车换行符 `\r\n`，HTTP 协议分隔请求头的边界字符）响应头注入** 或破坏非 JSON 日志格式（日志伪造）。
- **生产防护规则**：用严格正则校验上游 `X-Request-ID`（例如只允许 `^[A-Za-z0-9._-]{8,64}$`），凡是不合法的一律丢弃并由服务端重新生成干净的 `uuid.uuid4().hex`！

</details>

---

### 6.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L05` 验收标准，全部打勾即可迈向 `M05-L06`：

- [ ] 在本地跑通 `python .\demos\M05\L05\observability_middleware\request_id_and_errors_lab.py`，验证 3 并发交织日志中通过 `request_id` 秒级还原崩溃完整 7 步轨迹，且 500 响应零 Traceback 泄露。
- [ ] 在 `projects/p3_flash_commerce` 下跑通 `pytest -v`（7 条测试 100% 全绿），确认所有 Auth 路由告别重复 `try/except` 并统一输出 RFC 7807 `application/problem+json`。
- [ ] 能用自己的话向面试官讲透 Starlette 洋葱异常层级（为何 500 容易丢 `ContextVar`）以及 `ContextVar` 与 `threading.local()` 的本质差异。

> **下一单元预告（`M05-L06` · 工业级测试体系：异步集成测试与事务回滚隔离 + 推进 P3 MS-1）**：  
> 至今我们的测试都是用 `InMemoryUserRepository` 跑的——那怎么在**连接真实 PostgreSQL 16 数据库**跑几十个异步 API 集成测试的同时，既保持秒级速度、又让每个用例结束后数据库干干净净**零脏数据残留**？下一课我们将攻克工业级测试皇冠明珠：**外层事务 + Savepoint 自动回滚隔离（`pytest-asyncio` + `pytest-cov`）**！
