"""用户异步仓储：SQLAlchemy 2.0 PostgreSQL 实现 + 纯内存单测实现。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.models.user import User
from flash_commerce.repositories.base import UserDTO


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_dto(row: User) -> UserDTO:
        return UserDTO(
            id=row.id,
            username=row.username,
            email=row.email,
            password_hash=row.password_hash,
            role=row.role,
            is_active=row.is_active,
            created_at=row.created_at,
        )

    async def get_by_id(self, user_id: int) -> UserDTO | None:
        row = await self._session.scalar(select(User).where(User.id == user_id))
        return self._to_dto(row) if row is not None else None

    async def get_by_username(self, username: str) -> UserDTO | None:
        stmt = select(User).where(func.lower(User.username) == username.lower())
        row = await self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    async def get_by_email(self, email: str) -> UserDTO | None:
        stmt = select(User).where(func.lower(User.email) == email.lower())
        row = await self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    async def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        role: str,
    ) -> UserDTO:
        entity = User(
            username=username,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
        )
        self._session.add(entity)
        await self._session.commit()
        return self._to_dto(entity)


class InMemoryUserRepository:
    """毫秒级单元测试与集成测试专用纯内存用户仓储。"""

    def __init__(self) -> None:
        self._next_id = 1
        self._by_id: dict[int, UserDTO] = {}

    async def get_by_id(self, user_id: int) -> UserDTO | None:
        return self._by_id.get(user_id)

    async def get_by_username(self, username: str) -> UserDTO | None:
        target = username.lower()
        for u in self._by_id.values():
            if u.username.lower() == target:
                return u
        return None

    async def get_by_email(self, email: str) -> UserDTO | None:
        target = email.lower()
        for u in self._by_id.values():
            if u.email.lower() == target:
                return u
        return None

    async def create_user(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        role: str,
    ) -> UserDTO:
        uid = self._next_id
        self._next_id += 1
        dto = UserDTO(
            id=uid,
            username=username,
            email=email,
            password_hash=password_hash,
            role=role,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        self._by_id[uid] = dto
        return dto
