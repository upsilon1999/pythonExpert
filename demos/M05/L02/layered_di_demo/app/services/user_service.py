"""用户业务逻辑层（Service 层）。

铁律检查：
    1. 本文件严禁 `import fastapi`，严禁抛出 `HTTPException`；
    2. 本文件严禁出现任何 SQL 语句或具体数据库驱动（不关心底层是内存、SQLite 还是 PostgreSQL）；
    3. 所有外部依赖（repo、welcome_points）均通过构造函数注入，极度容易做单元测试！
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from app.exceptions import DuplicateUserError, ReservedUsernameError, UserNotFoundError
from app.models.user import UserRecord
from app.repositories.base import UserRepositoryProtocol
from app.schemas.user import UserCreate

RESERVED_USERNAMES = {"admin", "root", "system", "superuser"}


def _hash_password(raw_password: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


class UserService:
    """纯粹的用户领域业务编排器。"""

    def __init__(self, repo: UserRepositoryProtocol, welcome_points: int) -> None:
        self._repo = repo
        self._welcome_points = welcome_points

    @property
    def backend_name(self) -> str:
        return self._repo.backend_name

    def register_user(self, payload: UserCreate) -> UserRecord:
        if payload.username.lower() in RESERVED_USERNAMES:
            raise ReservedUsernameError(f"用户名 '{payload.username}' 为系统保留词，禁止注册")

        if self._repo.get_by_username(payload.username) is not None:
            raise DuplicateUserError(f"用户名 '{payload.username}' 已被注册")

        if self._repo.get_by_email(payload.email) is not None:
            raise DuplicateUserError(f"邮箱 '{payload.email}' 已被占用")

        return self._repo.create(
            username=payload.username,
            email=payload.email,
            password_hash=_hash_password(payload.password),
            points=self._welcome_points,
            created_at=datetime.now(timezone.utc),
        )

    def get_user(self, user_id: int) -> UserRecord:
        record = self._repo.get_by_id(user_id)
        if record is None:
            raise UserNotFoundError(f"用户 {user_id} 不存在")
        return record

    def list_users(self) -> list[UserRecord]:
        return self._repo.list_all()
