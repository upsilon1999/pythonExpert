"""M05-L01 核心 Demo 1：FastAPI RESTful API、Pydantic v2 强校验与 response_model 防敏感字段泄露。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    1. 启动开发服务器（支持保存自动热重载）：
       uvicorn fastapi_basics_app:app --app-dir .\\demos\\M05\\L01 --reload --port 8000
    2. 浏览器打开自动交互文档（Swagger UI）：
       http://127.0.0.1:8000/docs
    3. 或直接运行自动化验收脚本一键观测全部实验现象：
       python .\\demos\\M05\\L01\\verify_api.py
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timezone
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ==============================================================================
# 1. 创建 FastAPI 应用实例（元数据会自动渲染进 Swagger UI 与 /openapi.json）
# ==============================================================================
app = FastAPI(
    title="M05-L01 用户管理实战 API",
    description=(
        "演示 FastAPI 路由参数、Pydantic v2 强校验（Field / 字段校验器 / 跨字段校验器 / "
        "extra='forbid'）以及 response_model 防止 password_hash 等敏感字段泄露。"
    ),
    version="1.0.0",
)

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
RESERVED_USERNAMES = {"admin", "root", "system", "superuser"}


def hash_password_demo(raw_password: str) -> str:
    """用 Python 标准库 PBKDF2-SHA256 模拟加盐密码哈希（M05-L04 将升级为 Argon2/bcrypt）。"""
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


# ==============================================================================
# 2. 工业级 Schema 隔离设计（严禁把“输入 / 内部存储 / 对外输出”混成一个类！）
# ==============================================================================
class UserBase(BaseModel):
    """公共基础字段：只放输入与输出共用的安全字段。"""

    username: str = Field(
        ...,
        min_length=3,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_]+$",
        description="用户名：3~20 位字母、数字或下划线",
        examples=["bob_dev"],
    )
    email: str = Field(
        ...,
        description="用户邮箱地址",
        examples=["bob@example.com"],
    )
    nickname: str = Field(
        default="新同学",
        min_length=1,
        max_length=30,
        description="对外展示昵称",
        examples=["后端练习生"],
    )

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入类似 user@example.com 的标准邮箱")
        return normalized


class UserCreate(UserBase):
    """【输入模型】创建用户请求体：严格拦截多余非法字段与弱密码。"""

    # str_strip_whitespace=True：自动去除字符串首尾误输入空格
    # extra="forbid"：拒绝任何未声明的多余字段（防御批量赋值攻击，如恶意塞入 is_admin=True）
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    password: str = Field(
        ...,
        min_length=8,
        max_length=64,
        description="明文密码：至少 8 位，且同时包含字母与数字",
        examples=["SecurePass2026"],
    )
    confirm_password: str = Field(
        ...,
        min_length=8,
        max_length=64,
        description="确认密码：必须与 password 完全一致",
        examples=["SecurePass2026"],
    )

    @field_validator("username")
    @classmethod
    def reject_reserved_username(cls, value: str) -> str:
        if value.lower() in RESERVED_USERNAMES:
            raise ValueError(f"用户名 '{value}' 为系统保留词，禁止注册")
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        has_alpha = any(ch.isalpha() for ch in value)
        has_digit = any(ch.isdigit() for ch in value)
        if not (has_alpha and has_digit):
            raise ValueError("密码安全强度不足：必须同时包含至少 1 个英文字母和 1 个数字")
        return value

    @model_validator(mode="after")
    def verify_passwords_match(self) -> UserCreate:
        """跨字段校验：当所有单字段都合法后，校验两次密码是否一致。"""
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致，请重新确认")
        return self


class UserUpdate(BaseModel):
    """【局部更新输入模型】配合 PATCH 使用：所有字段均为可选。"""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: str | None = Field(default=None, description="新邮箱地址")
    nickname: str | None = Field(default=None, min_length=1, max_length=30, description="新昵称")

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入类似 user@example.com 的标准邮箱")
        return normalized


class UserInDB(UserBase):
    """【内部存储模型】模拟数据库一行记录：包含绝对不能直接返给前端的敏感字段！"""

    id: int
    password_hash: str
    internal_risk_score: int = 0
    is_admin: bool = False
    created_at: datetime


class UserPublic(UserBase):
    """【对外输出模型】白名单脱敏视图：彻底剔除 password_hash / internal_risk_score / is_admin。"""

    id: int = Field(..., description="用户唯一主键 ID")
    created_at: datetime = Field(..., description="账户创建时间（UTC）")


class UserListResponse(BaseModel):
    """分页列表响应模型。"""

    total: int = Field(..., description="满足筛选条件的总记录数")
    limit: int = Field(..., description="本次最多返回条数")
    offset: int = Field(..., description="跳过条数")
    items: list[UserPublic] = Field(..., description="当前页安全用户列表")


# ==============================================================================
# 3. 内存模拟数据库（本节聚焦 FastAPI 与 Pydantic，M05-L03 将接入真实 PostgreSQL）
# ==============================================================================
_FAKE_USERS_DB: dict[int, UserInDB] = {}
_NEXT_USER_ID: int = 1


def reset_demo_db() -> None:
    """初始化并预置 1 条演示数据，便于开箱在 Swagger UI 或测试脚本中直接体验。"""
    global _NEXT_USER_ID
    _FAKE_USERS_DB.clear()
    _FAKE_USERS_DB[1] = UserInDB(
        id=1,
        username="alice",
        email="alice@example.com",
        nickname="架构师小爱",
        password_hash=hash_password_demo("AliceSecret2026"),
        internal_risk_score=88,
        is_admin=False,
        created_at=datetime(2026, 12, 27, 2, 0, 0, tzinfo=timezone.utc),
    )
    _NEXT_USER_ID = 2


reset_demo_db()


# ==============================================================================
# 4. RESTful API 路由定义
# ==============================================================================
@app.get("/health", tags=["系统探针"], summary="服务存活健康检查")
async def health_check() -> dict[str, str]:
    """最轻量的存活探针（供容器平台 / 负载均衡器检测服务是否在线）。"""
    return {"status": "ok", "service": "m05-l01-fastapi-basics"}


@app.post(
    "/api/v1/users",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["用户管理"],
    summary="注册新用户（强校验 + 201 Created + 自动脱敏）",
)
async def create_user(payload: UserCreate) -> UserInDB:
    """创建新用户：

    注意返回值类型是内部模型 `UserInDB`（含 `password_hash`），
    但因为装饰器声明了 `response_model=UserPublic`，FastAPI 会在序列化响应前
    严格按 `UserPublic` 白名单字段过滤，敏感字段绝不会流出网络！
    """
    global _NEXT_USER_ID

    for existing in _FAKE_USERS_DB.values():
        if existing.username.lower() == payload.username.lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"用户名 '{payload.username}' 已被注册",
            )
        if existing.email == payload.email:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"邮箱 '{payload.email}' 已被占用",
            )

    new_user = UserInDB(
        id=_NEXT_USER_ID,
        username=payload.username,
        email=payload.email,
        nickname=payload.nickname,
        password_hash=hash_password_demo(payload.password),
        internal_risk_score=15,
        is_admin=False,
        created_at=datetime.now(timezone.utc),
    )
    _FAKE_USERS_DB[_NEXT_USER_ID] = new_user
    _NEXT_USER_ID += 1
    return new_user


@app.get(
    "/api/v1/users",
    response_model=UserListResponse,
    tags=["用户管理"],
    summary="分页查询用户列表（Query 查询参数校验）",
)
async def list_users(
    keyword: Annotated[
        str | None,
        Query(min_length=1, max_length=20, description="按用户名或昵称模糊搜索"),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=50, description="单页返回上限（1~50）"),
    ] = 10,
    offset: Annotated[
        int,
        Query(ge=0, description="分页偏移量（>= 0）"),
    ] = 0,
) -> dict[str, object]:
    users = list(_FAKE_USERS_DB.values())
    if keyword:
        kw = keyword.lower()
        users = [u for u in users if kw in u.username.lower() or kw in u.nickname.lower()]

    total = len(users)
    page_items = users[offset : offset + limit]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": page_items,
    }


# 关键避坑点：静态路径 `/users/me` 必须写在动态路径 `/users/{user_id}` 之前！
# 否则请求 `/api/v1/users/me` 时，FastAPI 会先匹配 `{user_id}` 并尝试把 "me" 转成 int 而报 422！
@app.get(
    "/api/v1/users/me",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="获取当前登录用户（演示静态路由优先级）",
)
async def get_current_user_demo() -> UserInDB:
    """演示静态路由：假定当前登录用户为 1 号演示账号（真实 JWT 鉴权将在 M05-L04 实现）。"""
    user = _FAKE_USERS_DB.get(1)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="当前演示用户不存在")
    return user


# ==============================================================================
# 【反面教材】故意不设置 response_model，演示真实生产中最惨烈的敏感字段泄露事故！
# ==============================================================================
@app.get(
    "/api/v1/users/{user_id}/unsafe-leak",
    tags=["安全事故对比（反面教材）"],
    summary="【反面教材】未配 response_model 导致 password_hash 裸奔泄露",
)
async def get_user_unsafe_leak(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> dict[str, object]:
    """危险写法：直接将内部数据库记录序列化输出，没有任何响应模型过滤！"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    # 灾难发生：password_hash、internal_risk_score、is_admin 全部原样暴露给公网调用方！
    return user.model_dump()


@app.get(
    "/api/v1/users/{user_id}",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="【安全标准版】按 ID 查询用户（response_model 自动过滤敏感字段）",
)
async def get_user_safe(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> UserInDB:
    """工业标准写法：尽管函数返回的是同一份内部记录，response_model=UserPublic 会自动裁剪敏感字段。"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    return user


@app.patch(
    "/api/v1/users/{user_id}",
    response_model=UserPublic,
    tags=["用户管理"],
    summary="局部更新用户信息（PATCH + exclude_unset=True）",
)
async def update_user_partial(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
    payload: UserUpdate,
) -> UserInDB:
    """仅更新客户端真正传了的字段，未传字段原样保留。"""
    user = _FAKE_USERS_DB.get(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")

    # 核心技巧：exclude_unset=True 只提取 JSON 里实际出现过的字段，避免把未传字段覆盖成 None！
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请至少提供一个需要更新的字段（email 或 nickname）",
        )

    if "email" in updates:
        for uid, existing in _FAKE_USERS_DB.items():
            if uid != user_id and existing.email == updates["email"]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"邮箱 '{updates['email']}' 已被其他用户占用",
                )

    updated_user = user.model_copy(update=updates)
    _FAKE_USERS_DB[user_id] = updated_user
    return updated_user


@app.delete(
    "/api/v1/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["用户管理"],
    summary="删除指定用户（RESTful 204 No Content）",
)
async def delete_user(
    user_id: Annotated[int, Path(ge=1, description="用户 ID（必须 >= 1）")],
) -> Response:
    if user_id not in _FAKE_USERS_DB:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"用户 {user_id} 不存在")
    del _FAKE_USERS_DB[user_id]
    return Response(status_code=status.HTTP_204_NO_CONTENT)
