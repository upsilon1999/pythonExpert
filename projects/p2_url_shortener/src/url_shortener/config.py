"""P2-mini-url-shortener v1.0.0 多环境强类型配置（pydantic-settings）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ShortenerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = (
        "postgresql+asyncpg://shortener:shortener_dev_pass@127.0.0.1:15442/shortener_db"
    )
    redis_url: str = "redis://127.0.0.1:16392/0"
    base_short_url: str = "http://127.0.0.1:8000"

    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_echo: bool = False

    cache_base_ttl: int = Field(default=3600, ge=10)
    cache_jitter_sec: int = Field(default=300, ge=0)
    cache_null_ttl: int = Field(default=30, ge=5)


@lru_cache(maxsize=1)
def get_settings() -> ShortenerSettings:
    return ShortenerSettings()
