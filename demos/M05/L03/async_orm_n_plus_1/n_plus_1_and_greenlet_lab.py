"""M05-L03 核心 L3 Demo：SQLAlchemy 2.0 Async 懒加载 MissingGreenlet、N+1 雪崩与 selectinload 实测。

实证 4 大异步 ORM 生产高频坑与正解：
  实验 1：复现异步 ORM 最大坑——默认懒加载（Lazy Loading）直接炸出 `MissingGreenlet`；
  实验 2：复现天真循环补查触发的 **N+1 查询雪崩**（查 20 位用户及订单竟发出 21 条 SQL！）；
  实验 3：使用 `selectinload(User.orders)` 预加载，瞬间将 21 条 SQL 压缩为 **仅 2 条 SQL**；
  实验 4：实证 `async_sessionmaker(expire_on_commit=False)` 为什么是异步 ORM 铁律！

前置准备（Windows 11 PowerShell）：
    docker compose -f .\\demos\\M05\\L03\\async_orm_n_plus_1\\docker-compose.yml up -d --wait
运行方式：
    python .\\demos\\M05\\L03\\async_orm_n_plus_1\\n_plus_1_and_greenlet_lab.py
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time
from decimal import Decimal
from typing import Any

from sqlalchemy import ForeignKey, Numeric, String, event, select
from sqlalchemy.exc import MissingGreenlet
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

DEFAULT_DSN = os.getenv(
    "ORM_LAB_DSN",
    "postgresql+asyncpg://orm_lab:orm_lab_pass@127.0.0.1:15453/orm_lab_db",
)


# ==============================================================================
# 1. SQLAlchemy 2.0 现代声明式模型（强类型 Mapped + mapped_column）
# ==============================================================================
class Base(DeclarativeBase):
    """所有 ORM 表模型的统一基类（Alembic 也会扫描 Base.metadata）。"""


class User(Base):
    __tablename__ = "lab_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    # 1:N 关联：一个用户拥有多笔订单（默认 lazy="select"，在异步模式下直接访问会炸 MissingGreenlet！）
    orders: Mapped[list[Order]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Order(Base):
    __tablename__ = "lab_orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("lab_users.id", ondelete="CASCADE"), index=True)

    user: Mapped[User] = relationship(back_populates="orders")


# ==============================================================================
# 2. SQL 计数器（挂载到异步引擎底层 sync_engine，精准抓包每条发往 PG 的 SQL！）
# ==============================================================================
class SqlCounter:
    def __init__(self, engine: AsyncEngine) -> None:
        self.queries: list[str] = []
        event.listen(engine.sync_engine, "before_cursor_execute", self._on_query)

    def _on_query(
        self,
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        self.queries.append(" ".join(statement.split()))

    def reset(self) -> None:
        self.queries.clear()


async def seed_data(engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]) -> None:
    """重建表并写入 20 位用户 × 每人 3 笔订单（共 60 笔订单）。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        users = [
            User(
                username=f"user_{i:02d}",
                orders=[
                    Order(order_no=f"ORD-{i:02d}-{j}", amount=Decimal("99.50") * j)
                    for j in range(1, 4)
                ],
            )
            for i in range(1, 21)
        ]
        session.add_all(users)
        await session.commit()


async def run_lab(dsn: str, echo: bool) -> None:
    # 生产级异步引擎与连接池调参示范
    engine = create_async_engine(
        dsn,
        echo=echo,
        pool_size=10,          # 常驻连接池大小
        max_overflow=20,       # 高峰期允许临时溢出的最大额外连接数（总上限 30）
        pool_timeout=30,       # 池满时最多等待 30 秒，超时抛异常避免请求无限挂死
        pool_pre_ping=True,    # 每次借用连接前探活，自动剔除被防火墙/数据库重启断掉的死连接
        pool_recycle=1800,     # 连接最多存活 30 分钟强制回收重建
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    print("=" * 78)
    print(" M05-L03 异步 ORM 实测：MissingGreenlet 爆雷 vs N+1 雪崩 vs selectinload 正解")
    print("=" * 78)

    await seed_data(engine, session_factory)
    counter = SqlCounter(engine)
    print("[初始化完成] 已向 PostgreSQL 16 写入 20 位用户 × 3 笔订单 = 60 笔测试数据。")

    try:
        # ----------------------------------------------------------------------
        # 实验 1：异步懒加载直接触发 MissingGreenlet 异常！
        # ----------------------------------------------------------------------
        print("\n[实验 1] 异步 ORM 最大坑：不加预加载，直接访问 user.orders（触发懒加载）")
        counter.reset()
        async with session_factory() as session:
            users = list((await session.scalars(select(User).order_by(User.id))).all())
            try:
                _ = users[0].orders  # 致命点：同步属性访问试图隐式发 SQL！
                raise AssertionError("预期应触发 MissingGreenlet")
            except MissingGreenlet as exc:
                first_line = str(exc).splitlines()[0]
                print(f"  -> 💥 精准复现报错：{type(exc).__name__}")
                print(f"     异常摘要：{first_line}")
                print("     根因解读：在 async 模式下，Python 严禁通过普通属性点号隐式发起网络 I/O！")

        # ----------------------------------------------------------------------
        # 实验 2：天真手写循环补查 -> 触发惨烈的 N+1 查询雪崩（21 条 SQL）！
        # ----------------------------------------------------------------------
        print("\n[实验 2] 反面教材：为了绕开报错，手写 for 循环逐个查订单（N+1 查询雪崩！）")
        counter.reset()
        t0 = time.perf_counter()
        async with session_factory() as session:
            users = list((await session.scalars(select(User).order_by(User.id))).all())
            total_orders_n1 = 0
            for u in users:
                user_orders = list(
                    (await session.scalars(select(Order).where(Order.user_id == u.id))).all()
                )
                total_orders_n1 += len(user_orders)
        elapsed_n1_ms = (time.perf_counter() - t0) * 1000
        n1_sql_count = len(counter.queries)
        print(f"  -> 查出 {len(users)} 位用户共 {total_orders_n1} 笔订单")
        print(f"  -> 🚨 实际发出 SQL 总数 = {n1_sql_count} 条（1 条查用户 + 20 条循环查订单）| 耗时 = {elapsed_n1_ms:.2f} ms")
        print(f"     示例第 1 条：{counter.queries[0]}")
        print(f"     示例第 2 条：{counter.queries[1]}")
        print(f"     示例第 21 条：{counter.queries[-1]}")
        assert n1_sql_count == 21 and total_orders_n1 == 60

        # ----------------------------------------------------------------------
        # 实验 3：工业级正解——selectinload(User.orders) 一行代码压缩至 2 条 SQL！
        # ----------------------------------------------------------------------
        print("\n[实验 3] 工业级正解：使用 .options(selectinload(User.orders)) 批量预加载")
        counter.reset()
        t0 = time.perf_counter()
        async with session_factory() as session:
            stmt = select(User).options(selectinload(User.orders)).order_by(User.id)
            users = list((await session.scalars(stmt)).all())
            total_orders_opt = sum(len(u.orders) for u in users)
        elapsed_opt_ms = (time.perf_counter() - t0) * 1000
        opt_sql_count = len(counter.queries)
        print(f"  -> 查出 {len(users)} 位用户共 {total_orders_opt} 笔订单（零 MissingGreenlet！）")
        print(f"  -> ✅ 实际发出 SQL 总数 = {opt_sql_count} 条 | 耗时 = {elapsed_opt_ms:.2f} ms（SQL 数骤降 {n1_sql_count / opt_sql_count:.1f} 倍！）")
        for idx, sql in enumerate(counter.queries, start=1):
            print(f"     第 {idx} 条 SQL：{sql}")
        assert opt_sql_count == 2 and total_orders_opt == 60

        # ----------------------------------------------------------------------
        # 实验 4：为什么 async_sessionmaker 必须设置 expire_on_commit=False？
        # ----------------------------------------------------------------------
        print("\n[实验 4] 避坑实证：忘记设置 expire_on_commit=False 时 commit() 后读字段也会炸！")
        bad_factory = async_sessionmaker(engine, expire_on_commit=True)  # SQLAlchemy 默认值！
        async with bad_factory() as bad_session:
            new_u = User(username="expire_test_user")
            bad_session.add(new_u)
            await bad_session.commit()
            try:
                _ = new_u.username  # commit 后对象字段全部被标过期，访问会试图隐式发 SELECT -> 炸！
                raise AssertionError("预期 expire_on_commit=True 会触发 MissingGreenlet")
            except MissingGreenlet:
                print("  -> 💥 expire_on_commit=True：await session.commit() 后读取 new_u.username 立刻炸 MissingGreenlet！")

        async with session_factory() as good_session:
            good_u = User(username="safe_commit_user")
            good_session.add(good_u)
            await good_session.commit()
            print(f"  -> ✅ expire_on_commit=False：commit() 后直接读取 good_u.id={good_u.id}, username={good_u.username!r} 丝滑无异常！")

    finally:
        await engine.dispose()

    print("\n" + "=" * 78)
    print(" 全部 4 项 M05-L03 异步 ORM 实证 100% 通过！")
    print("=" * 78)


def main() -> None:
    parser = argparse.ArgumentParser(description="M05-L03 SQLAlchemy 2.0 Async N+1 与 MissingGreenlet 实验室")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help="PostgreSQL asyncpg 连接串")
    parser.add_argument("--echo", action="store_true", help="开启 SQLAlchemy echo=True 打印完整 SQL 日志")
    args = parser.parse_args()
    try:
        asyncio.run(run_lab(args.dsn, args.echo))
    except Exception as exc:
        raise SystemExit(
            f"[错误] 连接或运行 PostgreSQL 16 实验失败：{exc}\n"
            "请先启动本节实验容器：docker compose -f .\\demos\\M05\\L03\\async_orm_n_plus_1\\docker-compose.yml up -d --wait"
        ) from exc


if __name__ == "__main__":
    main()
