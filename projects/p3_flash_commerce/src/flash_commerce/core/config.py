"""P3-flash-commerce 多环境强类型配置（pydantic-settings）。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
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

    # MS-2 高并发商品详情缓存防穿透/防击穿/防雪崩参数
    product_cache_ttl_sec: int = Field(default=300, ge=5, le=86400)
    product_cache_jitter_sec: int = Field(default=60, ge=0, le=3600)
    product_cache_null_ttl_sec: int = Field(default=30, ge=5, le=600)
    product_cache_lock_ttl_ms: int = Field(default=5000, ge=500, le=30000)

    # MS-2 分布式令牌桶限流配置（默认保护秒杀入口防刷，返回标准 429 + Retry-After）
    rate_limit_enabled: bool = True
    flash_sale_rate_capacity: int = Field(default=5, ge=1, le=10000)
    flash_sale_rate_refill_per_sec: float = Field(default=2.0, gt=0.0, le=10000.0)

    # MS-3 RabbitMQ + Celery + Transactional Outbox + 15 分钟超时自动关单配置
    rabbitmq_url: str = "amqp://commerce:commerce_dev_pass@127.0.0.1:5683//"
    celery_result_backend: str = "redis://127.0.0.1:16393/1"
    order_payment_timeout_sec: int = Field(default=900, ge=1, le=86400)

    # MS-4 可观测性三大支柱配置（Prometheus Metrics + OpenTelemetry/Jaeger Tracing）
    metrics_enabled: bool = True
    otel_enabled: bool = False
    otel_service_name: str = "p3-flash-commerce"
    otel_exporter_otlp_endpoint: str = "http://127.0.0.1:4318/v1/traces"
    # 慢查询链路演示开关：默认严格关闭，仅在本地 --profile obs 排障演练时显式开启
    enable_slow_trace_demo: bool = False

    # MS-4 OWASP 安全加固配置（v4.0.0 毕业完整版）
    cors_allow_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:3000", "http://localhost:3000"]
    )
    security_headers_enabled: bool = True
    docs_enabled: bool = True

    @model_validator(mode="after")
    def _enforce_production_security_baseline(self) -> Settings:
        """OWASP API2 & API8 生产启动熔断：严禁携带开发默认占位 JWT 密钥或危险 CORS 通配符上线！"""
        if self.app_env == "production":
            lowered_key = self.jwt_secret_key.lower()
            if "dev-only" in lowered_key or "change-me" in lowered_key:
                raise ValueError(
                    "生产环境禁止使用开发默认 JWT_SECRET_KEY，请通过 secrets.token_urlsafe(48) 生成强随机密钥！"
                )
            if "*" in self.cors_allow_origins:
                raise ValueError(
                    "生产环境禁止在 CORS_ALLOW_ORIGINS 中配置通配符 '*'，请明确填写前端白名单域名！"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
