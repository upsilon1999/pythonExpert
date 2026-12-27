"""P2 短链服务 FastAPI 请求/响应 Pydantic v2 契约。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ShortLinkCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    original_url: str = Field(
        ...,
        min_length=10,
        max_length=2048,
        description="待缩短的目标长链接（仅允许 http:// 或 https://）",
        examples=["https://docs.python.org/3.12/library/asyncio.html"],
    )
    expires_at: datetime | None = Field(
        default=None,
        description="可选过期时间（UTC ISO-8601 格式，留空表示永不过期）",
    )
    description: str | None = Field(
        default=None,
        max_length=200,
        description="可选备注说明（由 Alembic 0002 迁移新增）",
        examples=["Python 3.12 官方异步文档"],
    )
    deduplicate: bool = Field(
        default=True,
        description="是否开启防重复生成（同长链接复用已有活跃短码）",
    )

    @field_validator("original_url")
    @classmethod
    def validate_http_scheme(cls, value: str) -> str:
        if not (value.startswith("http://") or value.startswith("https://")):
            raise ValueError("仅允许以 http:// 或 https:// 开头的合法 URL")
        return value


class ShortLinkPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    short_code: str
    short_url: str
    original_url: str
    is_active: bool
    expires_at: datetime | None
    description: str | None
    created_at: datetime


class TopLinkItem(BaseModel):
    short_code: str
    clicks: int
