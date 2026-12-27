"""FastAPI 应用总装配入口。

启动方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    uvicorn app.main:app --app-dir .\\demos\\M05\\L02\\layered_di_demo --reload --port 8000
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI

from app.config import Settings, get_settings
from app.routers import users as users_router


def create_app() -> FastAPI:
    """应用工厂函数：组装元数据、探针与各业务子路由。"""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description="M05-L02 演示：Router -> Service -> Repository 分层、Depends + yield 依赖注入与 pydantic-settings。",
        version="1.0.0",
    )

    @application.get("/health", tags=["系统探针"], summary="健康检查与当前运行模式")
    def health(current_settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, object]:
        return {
            "status": "ok",
            "app_env": current_settings.app_env,
            "storage_backend": current_settings.storage_backend,
            "default_welcome_points": current_settings.default_welcome_points,
        }

    application.include_router(users_router.router)
    return application


app = create_app()
