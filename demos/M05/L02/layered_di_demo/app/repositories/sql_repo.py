"""SQL 关系型数据库版用户仓储实现（演示真实 SQL 持久化与连接生命周期管理）。

说明：
    本节使用 Python 标准库 `sqlite3` 执行标准参数化 SQL，让你无需启动 Docker 即可在
    Windows 11 秒级实测“从内存存储零侵入切换为真实关系型数据库存储”的完整流程。
    下一课（M05-L03）我们将把本类无缝替换为 SQLAlchemy 2.0 Async + PostgreSQL 16，
    而上层的 UserService 与 Router 代码几乎一行不用改！
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.models.user import UserRecord


def init_sql_schema(conn: sqlite3.Connection) -> None:
    """确保 users 表存在（幂等建表）。"""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            points INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


class SqlUserRepository:
    """基于标准 SQL 连接的持久化仓储实现（满足 UserRepositoryProtocol 协议）。"""

    backend_name: str = "sql"

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            id=int(row["id"]),
            username=str(row["username"]),
            email=str(row["email"]),
            password_hash=str(row["password_hash"]),
            points=int(row["points"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    def get_by_id(self, user_id: int) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def get_by_username(self, username: str) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at "
            "FROM users WHERE LOWER(username) = LOWER(?)",
            (username,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def get_by_email(self, email: str) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at "
            "FROM users WHERE LOWER(email) = LOWER(?)",
            (email,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_all(self) -> list[UserRecord]:
        rows = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord:
        cursor = self._conn.execute(
            """
            INSERT INTO users (username, email, password_hash, points, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, email, password_hash, points, created_at.isoformat()),
        )
        self._conn.commit()
        new_id = int(cursor.lastrowid)
        return UserRecord(
            id=new_id,
            username=username,
            email=email,
            password_hash=password_hash,
            points=points,
            created_at=created_at,
        )
