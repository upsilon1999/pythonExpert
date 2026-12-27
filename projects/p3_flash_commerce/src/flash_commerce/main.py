"""P3-flash-commerce 旗舰项目 FastAPI 应用装配入口（MS-4 可观测性三大支柱演进版 v3.2.0）。

本地开发启动命令（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. docker compose up -d --wait
    2. alembic upgrade head
    3. uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

生产容器化 + 全套可观测性栈（Nginx + Prometheus + Grafana + Jaeger）一键启动：
    docker compose --profile prod --profile obs up -d --build --wait
"""

from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from flash_commerce.api.routers import auth as auth_router
from flash_commerce.api.routers import orders as orders_router
from flash_commerce.api.routers import products as products_router
from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.error_handlers import register_exception_handlers
from flash_commerce.core.logging import configure_logging, get_logger
from flash_commerce.core.middleware import RequestContextMiddleware
from flash_commerce.core.observability import (
    configure_tracing,
    get_current_trace_ids,
    instrument_sqlalchemy_engine,
    render_prometheus_metrics,
    start_span,
)

obs_log = get_logger("flash_commerce.observability")


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    instrument_sqlalchemy_engine(settings, engine)
    application.state.engine = engine
    application.state.session_factory = create_session_factory(engine)
    application.state.redis_client = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=3.0,
    )
    try:
        yield
    finally:
        await application.state.redis_client.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description=(
            "P3 旗舰电商系统 MS-4 完整毕业交付版 v4.0.0："
            "高并发防超卖 + Transactional Outbox & DLX 超时关单 + 多阶段安全容器 & Nginx 双副本网关 + "
            "Prometheus/Grafana/Jaeger 可观测性 + OWASP API Top 10 安全基线加固。"
        ),
        version="4.0.0",
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        lifespan=lifespan,
    )
    # 严格白名单 CORS（绝不把 allow_origins=['*'] 与 allow_credentials=True 混用！）
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )
    # 重要：先注册 RequestContextMiddleware，再挂载 OpenTelemetry（ASGI 中间件后装先执行），
    # 确保 OTel 在最外层先创建 Root Span，使每一条结构化访问日志都能自动带上真实的 trace_id/span_id！
    application.add_middleware(RequestContextMiddleware)
    configure_tracing(settings, application)
    register_exception_handlers(application)

    @application.get("/health", tags=["系统探针"], summary="基础健康检查（向后兼容）")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p3-flash-commerce", "milestone": "MS-4-v4.0.0"}

    @application.get("/healthz", tags=["系统探针"], summary="存活探针（Liveness Probe）")
    async def healthz() -> dict[str, Any]:
        """零外部 I/O 存活探针：仅确认应用进程与事件循环正常，避免依赖抖动触发误杀重启。"""
        return {
            "status": "alive",
            "service": "p3-flash-commerce",
            "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
            "pid": os.getpid(),
        }

    @application.get("/readyz", tags=["系统探针"], summary="就绪探针（Readiness Probe）")
    async def readyz(request: Request, response: Response) -> dict[str, Any]:
        """依赖就绪探针：主动探测 PostgreSQL 与 Redis，任一不可用返回 503 阻止网关导流。"""
        checks: dict[str, str] = {}
        all_ok = True

        engine = getattr(request.app.state, "engine", None)
        if engine is None:
            checks["postgres"] = "uninitialized"
            all_ok = False
        else:
            try:
                async with asyncio.timeout(2.0):
                    async with engine.connect() as conn:
                        await conn.execute(text("SELECT 1"))
                checks["postgres"] = "ok"
            except Exception as exc:  # noqa: BLE001
                checks["postgres"] = f"error: {type(exc).__name__}"
                all_ok = False

        redis_client = getattr(request.app.state, "redis_client", None)
        if redis_client is None:
            checks["redis"] = "uninitialized"
            all_ok = False
        else:
            try:
                async with asyncio.timeout(2.0):
                    pong = await redis_client.ping()
                checks["redis"] = "ok" if pong else "error: ping_false"
                if not pong:
                    all_ok = False
            except Exception as exc:  # noqa: BLE001
                checks["redis"] = f"error: {type(exc).__name__}"
                all_ok = False

        if not all_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return {
            "status": "ready" if all_ok else "not_ready",
            "service": "p3-flash-commerce",
            "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
            "checks": checks,
        }

    @application.get("/metrics", tags=["可观测性"], include_in_schema=False)
    async def prometheus_metrics() -> Response:
        """暴露 Prometheus 指标抓取端点（覆盖四大黄金信号，自动支持 Gunicorn 多 Worker 聚合）。"""
        payload, content_type = render_prometheus_metrics()
        return Response(content=payload, media_type=content_type)

    @application.get("/api/v1/_debug/slow-trace", tags=["可观测性"], summary="慢查询链路演练探针（默认关闭）")
    async def debug_slow_trace(
        request: Request,
        delay_ms: int = Query(default=300, ge=0, le=3000),
    ) -> dict[str, Any]:
        """受环境守卫保护的排障演练端点：真实串联 FastAPI -> Redis -> PostgreSQL(pg_sleep) 生成 Jaeger 瀑布图。"""
        if not get_settings().enable_slow_trace_demo:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slow trace demo is disabled")

        redis_status = "skipped"
        redis_client = getattr(request.app.state, "redis_client", None)
        with start_span("p3.cache.lookup_hot_sku", {"cache.key": "p3:obs:probe"}):
            if redis_client is not None:
                await redis_client.get("p3:obs:probe")
                redis_status = "ok"

        pg_status = "skipped"
        engine = getattr(request.app.state, "engine", None)
        with start_span("p3.db.injected_slow_query", {"db.delay_ms": delay_ms}):
            if engine is not None:
                async with engine.connect() as conn:
                    await conn.execute(text("SELECT pg_sleep(:sec)"), {"sec": delay_ms / 1000.0})
                pg_status = "ok"
            elif delay_ms > 0:
                await asyncio.sleep(delay_ms / 1000.0)
                pg_status = "simulated"

        trace_id, _ = get_current_trace_ids()
        obs_log.warning("obs.slow_trace_demo.executed", delay_ms=delay_ms, redis=redis_status, pg=pg_status)
        return {
            "status": "ok",
            "injected_delay_ms": delay_ms,
            "redis": redis_status,
            "postgres": pg_status,
            "trace_id": trace_id,
            "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
        }

    application.include_router(auth_router.router)
    application.include_router(products_router.router)
    application.include_router(orders_router.router)
    return application


app = create_app()
