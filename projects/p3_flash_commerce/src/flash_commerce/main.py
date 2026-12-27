"""P3-flash-commerce 旗舰项目 FastAPI 应用装配入口（MS-4 生产容器化与网关版 v3.1.0）。

本地开发启动命令（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. docker compose up -d --wait
    2. alembic upgrade head
    3. uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

生产容器化双副本 + Nginx 网关一键启动：
    docker compose --profile prod up -d --build --wait
"""

from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response, status
from sqlalchemy import text

from flash_commerce.api.routers import auth as auth_router
from flash_commerce.api.routers import orders as orders_router
from flash_commerce.api.routers import products as products_router
from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.error_handlers import register_exception_handlers
from flash_commerce.core.logging import configure_logging
from flash_commerce.core.middleware import RequestContextMiddleware


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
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
            "P3 旗舰电商系统 MS-4 生产容器化与网关演进版 v3.1.0："
            "MS-1~MS-3 全能力 + 多阶段安全 Dockerfile + Gunicorn 多 Worker + /healthz & /readyz 生产探针 + Nginx 双副本负载均衡。"
        ),
        version="3.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)

    @application.get("/health", tags=["系统探针"], summary="基础健康检查（向后兼容）")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p3-flash-commerce", "milestone": "MS-4-v3.1.0"}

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

    application.include_router(auth_router.router)
    application.include_router(products_router.router)
    application.include_router(orders_router.router)
    return application


app = create_app()
