"""P3-flash-commerce 旗舰项目 FastAPI 应用装配入口（MS-1 完整单体 v1.0.0）。

启动命令（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. docker compose up -d --wait
    2. alembic upgrade head
    3. uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import FastAPI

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
            "P3 旗舰电商系统 MS-3 事件驱动与可靠异步交付版 v3.0.0："
            "MS-1/MS-2 全能力 + Transactional Outbox 同事务发件箱 + Celery/RabbitMQ(--profile mq) + DLX 15 分钟超时自动关单。"
        ),
        version="3.0.0",
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)

    @application.get("/health", tags=["系统探针"], summary="服务健康检查")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p3-flash-commerce", "milestone": "MS-3-v3.0.0"}

    application.include_router(auth_router.router)
    application.include_router(products_router.router)
    application.include_router(orders_router.router)
    return application


app = create_app()
