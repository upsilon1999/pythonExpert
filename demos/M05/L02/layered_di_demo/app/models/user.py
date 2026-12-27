"""内部领域实体模型（与对外 API Schema 严格隔离）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class UserRecord:
    """系统内部流转的用户实体（含敏感字段 password_hash，严禁直接裸露给前端）。"""

    id: int
    username: str
    email: str
    password_hash: str
    points: int
    created_at: datetime
