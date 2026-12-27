"""P3 纯 ASGI Request-ID 注入与结构化访问日志中间件。"""

from __future__ import annotations

import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from flash_commerce.core.logging import bind_request_id, get_logger, reset_request_id

access_log = get_logger("flash_commerce.http")


class RequestContextMiddleware:
    """为每个 HTTP 请求注入全局唯一 X-Request-ID，并记录耗时与状态码结构化日志。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_headers = {k.lower(): v for k, v in scope.get("headers", [])}
        incoming_id = raw_headers.get(b"x-request-id")
        request_id = incoming_id.decode("latin-1").strip() if incoming_id else uuid.uuid4().hex

        # 双写 scope["state"] 与 ContextVar，确保未捕获 500 冒泡到 ServerErrorMiddleware 时依然能取到 request_id！
        scope.setdefault("state", {})["request_id"] = request_id
        token = bind_request_id(request_id)
        t0 = time.perf_counter()
        status_code = 500
        method = str(scope.get("method", ""))
        path = str(scope.get("path", ""))

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                resp_headers = list(message.get("headers", []))
                if not any(k.lower() == b"x-request-id" for k, _ in resp_headers):
                    resp_headers.append((b"x-request-id", request_id.encode("latin-1")))
                message = {**message, "headers": resp_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            access_log.info(
                "http.request.completed",
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
            )
            reset_request_id(token)
