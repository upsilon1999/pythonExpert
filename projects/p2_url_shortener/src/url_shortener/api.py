"""P2-mini-url-shortener v1.0.0 异步 FastAPI Web 应用入口。

本地启动命令（Windows 11 PowerShell，在 projects/p2_url_shortener 目录下执行）：
    1. 启动中间件：docker compose up -d --wait
    2. 执行迁移  ：alembic upgrade head
    3. 启动服务  ：uvicorn url_shortener.api:app --app-dir src --reload --host 127.0.0.1 --port 8000
    4. 访问文档  ：http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response, status
from fastapi.responses import RedirectResponse

from url_shortener.async_repo import ShortLinkDTO
from url_shortener.async_service import AsyncShortLinkService
from url_shortener.config import ShortenerSettings, get_settings
from url_shortener.db import create_async_db_engine, create_session_factory
from url_shortener.dependencies import get_short_link_service
from url_shortener.schemas import ShortLinkCreate, ShortLinkPublic, TopLinkItem

ServiceDep = Annotated[AsyncShortLinkService, Depends(get_short_link_service)]
SettingsDep = Annotated[ShortenerSettings, Depends(get_settings)]


def _to_public(dto: ShortLinkDTO, base_short_url: str) -> ShortLinkPublic:
    base = base_short_url.rstrip("/")
    return ShortLinkPublic(
        id=dto.id,
        short_code=dto.short_code,
        short_url=f"{base}/{dto.short_code}",
        original_url=dto.original_url,
        is_active=dto.is_active,
        expires_at=dto.expires_at,
        description=dto.description,
        created_at=dto.created_at,
    )


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """FastAPI 现代生命周期管理器：启动时初始化 PG 异步连接池与 Redis 连接池，关闭时优雅释放！"""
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
    application = FastAPI(
        title="P2-mini-url-shortener（v1.0.0 异步工程最终版）",
        description="基于 FastAPI + SQLAlchemy 2.0 Async + Alembic + PostgreSQL 16 + Redis 7 构建的高性能短链服务。",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.get("/health", tags=["系统探针"], summary="服务健康检查")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p2-mini-url-shortener", "version": "1.0.0"}

    @application.post(
        "/api/v1/links",
        response_model=ShortLinkPublic,
        status_code=status.HTTP_201_CREATED,
        tags=["短链管理"],
        summary="创建短链（支持 SHA-256 防重复生成与过期时间）",
    )
    async def create_short_link(
        payload: ShortLinkCreate,
        service: ServiceDep,
        settings: SettingsDep,
    ) -> ShortLinkPublic:
        try:
            dto = await service.create_short_link(
                payload.original_url,
                expires_at=payload.expires_at,
                description=payload.description,
                deduplicate=payload.deduplicate,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return _to_public(dto, settings.base_short_url)

    @application.get(
        "/api/v1/links/{short_code}",
        response_model=ShortLinkPublic,
        tags=["短链管理"],
        summary="查询短链元数据详情",
    )
    async def get_short_link_detail(
        short_code: Annotated[str, Path(min_length=4, max_length=12, description="Base62 短码")],
        service: ServiceDep,
        settings: SettingsDep,
    ) -> ShortLinkPublic:
        dto = await service.get_link_detail(short_code)
        if dto is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在")
        return _to_public(dto, settings.base_short_url)

    @application.delete(
        "/api/v1/links/{short_code}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["短链管理"],
        summary="停用短链（软删除 PG 记录 + 同步清理 Redis 缓存）",
    )
    async def disable_short_link(
        short_code: Annotated[str, Path(min_length=4, max_length=12, description="Base62 短码")],
        service: ServiceDep,
    ) -> Response:
        disabled = await service.disable_short_link(short_code)
        if not disabled:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在或已停用")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get(
        "/api/v1/stats/top",
        response_model=list[TopLinkItem],
        tags=["点击分析"],
        summary="获取点击量 Top-N 热门短链排行榜（Redis ZSet）",
    )
    async def get_top_links(
        service: ServiceDep,
        top_n: Annotated[int, Query(ge=1, le=50, description="返回前 N 名")] = 10,
    ) -> list[TopLinkItem]:
        pairs = await service.get_top_links(top_n=top_n)
        return [TopLinkItem(short_code=code, clicks=clicks) for code, clicks in pairs]

    # 关键：通配 302 跳转路由放最后，绝不拦截 /health、/docs、/openapi.json 与 /api/v1/...
    @application.get(
        "/{short_code}",
        status_code=status.HTTP_302_FOUND,
        tags=["短链跳转"],
        summary="高并发短链 302 重定向（Cache-Aside + 双重防穿透）",
    )
    async def redirect_short_link(
        short_code: Annotated[str, Path(min_length=1, max_length=32, description="短码")],
        service: ServiceDep,
    ) -> RedirectResponse:
        target_url = await service.resolve_short_code(short_code)
        if target_url is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在或已过期")
        return RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)

    return application


app = create_app()
