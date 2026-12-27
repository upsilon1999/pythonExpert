"""多环境配置管理模块（基于 pydantic-settings）。

配置覆盖优先级（从高到低）：
    1. 操作系统环境变量（如 PowerShell `$env:STORAGE_BACKEND = "sql"`）
    2. 项目目录下的 `.env` 文件
    3. Settings 类字段上声明的默认值
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 定位到 layered_di_demo/.env（确保无论在仓库根目录还是子目录启动都能精准找到 .env）
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "M05-L02 分层架构与依赖注入实战服务"
    app_env: Literal["development", "testing", "production"] = "development"
    storage_backend: Literal["memory", "sql"] = "memory"
    sql_db_path: str = "demo_users.sqlite3"
    default_welcome_points: int = Field(default=100, ge=0, le=10_000)
    demo_api_key: str = "dev-secret-key-2026"

    @property
    def resolved_sql_db_path(self) -> Path:
        path = Path(self.sql_db_path)
        return path if path.is_absolute() else BASE_DIR / path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """使用 @lru_cache 单例缓存配置对象，避免每次 HTTP 请求重复读取磁盘 .env 文件。"""
    return Settings()
