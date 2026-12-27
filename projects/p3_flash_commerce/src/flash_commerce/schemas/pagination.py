"""通用游标分页（Keyset / Cursor Pagination）契约与不透明游标编解码器。"""

from __future__ import annotations

import base64
import json
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from flash_commerce.core.exceptions import InvalidCursorError

T = TypeVar("T")


def encode_id_cursor(last_id: int) -> str:
    """将最后一条记录的主键 ID 编码为 URL-safe Base64 不透明游标（隐藏内部主键结构）。"""
    raw = json.dumps({"id": last_id}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_id_cursor(cursor: str) -> int:
    """解码客户端传回的不透明游标；任何篡改或畸形字符串均抛出 400 InvalidCursorError。"""
    if not cursor or len(cursor) > 128:
        raise InvalidCursorError("游标参数格式非法或过长")
    padding = "=" * (-len(cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(cursor + padding)
        payload = json.loads(decoded.decode("utf-8"))
    except Exception as exc:
        raise InvalidCursorError("游标解码失败，请使用接口返回的 next_cursor 原样传参") from exc

    if not isinstance(payload, dict) or "id" not in payload:
        raise InvalidCursorError("游标缺少必须的 id 锚点字段")
    cursor_id = payload["id"]
    if not isinstance(cursor_id, int) or isinstance(cursor_id, bool) or cursor_id <= 0:
        raise InvalidCursorError("游标锚点 id 必须为正整数")
    return cursor_id


class CursorPage(BaseModel, Generic[T]):
    """工业级游标分页统一响应外壳（无需昂贵的 SELECT COUNT(*) 全表计数）。"""

    items: list[T]
    next_cursor: str | None = Field(
        default=None, description="下一页不透明游标；为 null 表示已到最后一页"
    )
    has_more: bool = Field(..., description="是否还有更多数据")
    limit: int = Field(..., ge=1, le=100, description="本次请求每页条数上限")
