"""P3-flash-commerce 多环境强类型配置（pydantic-settings）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "P3-flash-commerce 高并发秒杀与订单系统"
    app_env: Literal["development", "testing", "production"] = "development"

    database_url: str = (
        "postgresql+asyncpg://commerce:commerce_dev_pass@127.0.0.1:15443/commerce_db"
    )
    redis_url: str = "redis://127.0.0.1:16393/0"
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_echo: bool = False

    # JWT 安全参数：强校验密钥长度 >= 32 字节（HS256 安全底线）
    jwt_secret_key: str = Field(
        default="dev-only-change-me-in-prod-at-least-32-random-bytes-2026",
        min_length=32,
    )
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_expire_minutes: int = Field(default=15, ge=1, le=120)
    jwt_refresh_expire_days: int = Field(default=7, ge=1, le=30)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
