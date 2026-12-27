"""内存版用户仓储实现：极速零依赖，专为本地开发与毫秒级单元测试而生。"""

from __future__ import annotations

from datetime import datetime

from app.models.user import UserRecord


class InMemoryUserRepository:
    """用 Python 字典模拟表存储（满足 UserRepositoryProtocol 协议）。"""

    backend_name: str = "memory"

    def __init__(self) -> None:
        self._store: dict[int, UserRecord] = {}
        self._next_id: int = 1

    def clear(self) -> None:
        self._store.clear()
        self._next_id = 1

    def get_by_id(self, user_id: int) -> UserRecord | None:
        return self._store.get(user_id)

    def get_by_username(self, username: str) -> UserRecord | None:
        target = username.lower()
        for record in self._store.values():
            if record.username.lower() == target:
                return record
        return None

    def get_by_email(self, email: str) -> UserRecord | None:
        target = email.lower()
        for record in self._store.values():
            if record.email.lower() == target:
                return record
        return None

    def list_all(self) -> list[UserRecord]:
        return list(self._store.values())

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord:
        record = UserRecord(
            id=self._next_id,
            username=username,
            email=email,
            password_hash=password_hash,
            points=points,
            created_at=created_at,
        )
        self._store[self._next_id] = record
        self._next_id += 1
        return record
