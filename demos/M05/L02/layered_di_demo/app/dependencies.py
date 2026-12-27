"""FastAPI 依赖注入装配中心（Dependencies）。

完整依赖链（Dependency Graph）：
    get_settings()
        ├──> get_user_repo()  (含 yield 生命周期：请求进入自动建连，请求退出/报错必关闭！)
        │        └──> get_user_service()  ──> 注入 Router
        └──> verify_demo_api_key()        ──> 演示请求头鉴权守卫（复用同一份 Settings）
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings
from app.repositories.base import UserRepositoryProtocol
from app.repositories.memory_repo import InMemoryUserRepository
from app.repositories.sql_repo import SqlUserRepository, init_sql_schema
from app.services.user_service import UserService

# 进程级共享内存仓储（仅在 STORAGE_BACKEND=memory 时使用，让多次 HTTP 请求能看到彼此写入的数据）
_SHARED_MEMORY_REPO = InMemoryUserRepository()

# 用于实验观测：忠实记录每次 SQL 连接的打开与关闭事件，证明 yield 依赖绝不泄漏连接！
DB_LIFECYCLE_EVENTS: list[str] = []


def get_shared_memory_repo() -> InMemoryUserRepository:
    return _SHARED_MEMORY_REPO


def get_user_repo(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[UserRepositoryProtocol]:
    """核心 `yield` 依赖：按配置动态决定注入哪种存储实现，并严格守护数据库连接生命周期。"""
    if settings.storage_backend == "memory":
        yield _SHARED_MEMORY_REPO
        return

    # SQL 模式：每次请求获取独立连接，请求结束后（无论成功还是抛异常）finally 必定关闭！
    db_path = settings.resolved_sql_db_path
    # check_same_thread=False：允许在 FastAPI AnyIO 线程池的同步依赖/路由中安全复用同一请求连接
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_sql_schema(conn)
    DB_LIFECYCLE_EVENTS.append(f"OPEN:{db_path.name}")
    try:
        yield SqlUserRepository(conn)
    finally:
        conn.close()
        DB_LIFECYCLE_EVENTS.append(f"CLOSE:{db_path.name}")


def get_user_service(
    repo: Annotated[UserRepositoryProtocol, Depends(get_user_repo)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserService:
    """组装业务层 UserService：FastAPI 自动先解析上游的 repo 与 settings 依赖。"""
    return UserService(repo=repo, welcome_points=settings.default_welcome_points)


def verify_demo_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header(description="演示管理密钥请求头（默认见 .env.example）")] = None,
) -> str:
    """演示鉴权依赖：可按需挂载到敏感写接口上，统一拦截未授权请求。"""
    if x_api_key != settings.demo_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少或无效的 X-API-Key 请求头（默认开发环境密钥见 .env.example）",
        )
    return x_api_key
