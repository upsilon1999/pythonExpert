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
