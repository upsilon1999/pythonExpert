"""P3 纯 ASGI 可观测性中间件：Request-ID + Trace-ID 联动 + Prometheus 四大黄金信号采集。"""

from __future__ import annotations

import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from flash_commerce.core.logging import bind_request_id, get_logger, reset_request_id
from flash_commerce.core.observability import (
    dec_in_flight,
    get_current_trace_ids,
    inc_in_flight,
    observe_http_request,
)

access_log = get_logger("flash_commerce.http")


def _resolve_low_cardinality_route(scope: Scope, fallback_path: str) -> str:
    """提取 FastAPI 路由模板（如 /api/v1/products/{product_id}），严防高基数标签打爆 Prometheus！"""
    route = scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path:
        return route_path
    return fallback_path


class RequestContextMiddleware:
    """为每个 HTTP 请求注入 X-Request-ID / X-Trace-ID，并采集四大黄金信号与 JSON 访问日志。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        raw_headers = {k.lower(): v for k, v in scope.get("headers", [])}
        incoming_id = raw_headers.get(b"x-request-id")
        request_id = incoming_id.decode("latin-1").strip() if incoming_id else uuid.uuid4().hex
        trace_id, span_id = get_current_trace_ids()

        # 双写 scope["state"] 与 ContextVar，确保未捕获 500 冒泡到 ServerErrorMiddleware 时依然能取到 request_id！
        scope.setdefault("state", {})["request_id"] = request_id
        tokens = bind_request_id(request_id, trace_id=trace_id, span_id=span_id)
        t0 = time.perf_counter()
        status_code = 500
        method = str(scope.get("method", ""))
        should_measure = path != "/metrics"

        in_flight_label = "http_active"
        if should_measure:
            inc_in_flight(in_flight_label)

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                resp_headers = list(message.get("headers", []))
                if not any(k.lower() == b"x-request-id" for k, _ in resp_headers):
                    resp_headers.append((b"x-request-id", request_id.encode("latin-1")))
                cur_trace_id, _ = get_current_trace_ids()
                effective_trace = cur_trace_id if cur_trace_id != "-" else trace_id
                if effective_trace != "-" and not any(k.lower() == b"x-trace-id" for k, _ in resp_headers):
                    resp_headers.append((b"x-trace-id", effective_trace.encode("latin-1")))
                # MS-4 OWASP API8 安全响应头加固（防 MIME 嗅探、点击劫持与敏感鉴权响应缓存）
                existing_keys = {k.lower() for k, _ in resp_headers}
                security_defaults: list[tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                    (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
                ]
                if path.startswith("/api/v1/auth/"):
                    security_defaults.append((b"cache-control", b"no-store"))
                for hdr_k, hdr_v in security_defaults:
                    if hdr_k not in existing_keys:
                        resp_headers.append((hdr_k, hdr_v))
                message = {**message, "headers": resp_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            elapsed_sec = time.perf_counter() - t0
            if should_measure:
                dec_in_flight(in_flight_label)
                route_template = _resolve_low_cardinality_route(scope, path)
                observe_http_request(method, route_template, status_code, elapsed_sec)
            duration_ms = round(elapsed_sec * 1000, 2)
            access_log.info(
                "http.request.completed",
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
            )
            reset_request_id(tokens)
