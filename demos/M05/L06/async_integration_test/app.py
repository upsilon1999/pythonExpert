"""M05-L06 被测 FastAPI + SQLAlchemy 2.0 Async 迷你业务应用（真实调用 await session.commit()）。"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, Numeric, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

TEST_DB_URL = os.getenv(
    "M05_L06_DATABASE_URL",
    "postgresql+asyncpg://test_user:test_pass@127.0.0.1:15456/test_orders_db",
)


class Base(DeclarativeBase):
    pass


class LabUser(Base):
    __tablename__ = "it_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)


class LabOrder(Base):
    __tablename__ = "it_orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("it_users.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


class OrderCreate(BaseModel):
    order_no: str = Field(..., min_length=3, max_length=40)
    user_id: int = Field(..., ge=1)
    amount: Decimal = Field(..., gt=Decimal("0"))


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_no: str
    user_id: int
    amount: Decimal


_default_engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
_default_session_factory = async_sessionmaker(_default_engine, expire_on_commit=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """生产默认数据库会话依赖（测试期间将被 conftest.py 的 Savepoint 事务会话零侵入覆写！）。"""
    async with _default_session_factory() as session:
        yield session


app = FastAPI(title="M05-L06 Savepoint 事务隔离被测服务", version="1.0.0")


@app.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LabUser:
    user = LabUser(username=payload.username)
    session.add(user)
    try:
        # 注意：业务代码照常调用真实的 await session.commit()，完全不知道自己正跑在 Savepoint 里！
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"用户名 '{payload.username}' 已存在",
        ) from exc
    return user


@app.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LabOrder:
    order = LabOrder(order_no=payload.order_no, user_id=payload.user_id, amount=payload.amount)
    session.add(order)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"订单号 '{payload.order_no}' 冲突或用户不存在",
        ) from exc
    return order


@app.get("/orders", response_model=list[OrderOut])
async def list_orders(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[LabOrder]:
    return list((await session.scalars(select(LabOrder).order_by(LabOrder.id))).all())
