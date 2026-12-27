"""P3 仓储层与 Token 吊销黑名单抽象协议（依赖倒置）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class UserDTO:
    """跨层传递的用户纯数据对象。"""

    id: int
    username: str
    email: str
    password_hash: str
    role: str
    is_active: bool
    created_at: datetime


class AsyncUserRepositoryProtocol(Protocol):
    async def get_by_id(self, user_id: int) -> UserDTO | None: ...

    async def get_by_username(self, username: str) -> UserDTO | None: ...

    async def get_by_email(self, email: str) -> UserDTO | None: ...

    async def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        role: str,
    ) -> UserDTO: ...


class TokenBlacklistProtocol(Protocol):
    """Refresh Token 吊销黑名单协议（生产用 Redis SET EX 自动过期，测试用内存集合）。"""

    async def revoke(self, jti: str, *, ttl_sec: int) -> None: ...

    async def is_revoked(self, jti: str) -> bool: ...
