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
            headers=exc.headers,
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
