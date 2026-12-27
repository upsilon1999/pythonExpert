"""用户仓储抽象协议（依赖倒置原则的核心：Service 只依赖接口契约，不依赖具体数据库！）。"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.models.user import UserRecord


class UserRepositoryProtocol(Protocol):
    """任何存储后端（内存 / SQLite / PostgreSQL）只要实现以下方法，即可无缝注入 UserService。"""

    backend_name: str

    def get_by_id(self, user_id: int) -> UserRecord | None: ...

    def get_by_username(self, username: str) -> UserRecord | None: ...

    def get_by_email(self, email: str) -> UserRecord | None: ...

    def list_all(self) -> list[UserRecord]: ...

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord: ...
