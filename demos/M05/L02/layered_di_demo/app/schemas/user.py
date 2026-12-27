"""用户模块 API 数据契约（Pydantic v2 Schema）。"""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class UserCreate(BaseModel):
    """创建用户请求体契约。"""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    email: str = Field(..., examples=["alice@example.com"])
    password: str = Field(..., min_length=8, max_length=64, examples=["SecurePass2026"])

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入标准邮箱地址")
        return normalized


class UserPublic(BaseModel):
    """对外安全输出契约：开启 from_attributes=True 以兼容 dataclass / ORM 实体对象！"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    points: int
    created_at: datetime


class UserListResponse(BaseModel):
    """分页/全量用户列表响应契约（顺带回显当前注入的底层存储后端，方便观测 DI 效果）。"""

    storage_backend: str
    total: int
    items: list[UserPublic]
