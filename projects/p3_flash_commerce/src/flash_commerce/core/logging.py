"""P3 生产级 JSON 结构化日志配置（优先 structlog，未安装时自动回退同构标准库 JSON 日志）。"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

try:
    import structlog as _structlog  # type: ignore[import-not-found]
except ImportError:
    _structlog = None


def bind_request_id(request_id: str) -> contextvars.Token[str]:
    token = REQUEST_ID_CTX.set(request_id)
    if _structlog is not None:
        _structlog.contextvars.clear_contextvars()
        _structlog.contextvars.bind_contextvars(request_id=request_id)
    return token


def reset_request_id(token: contextvars.Token[str]) -> None:
    REQUEST_ID_CTX.reset(token)
    if _structlog is not None:
        _structlog.contextvars.clear_contextvars()


def configure_logging(level: str = "INFO") -> None:
    """初始化全局单行 JSON 结构化日志（彻底告别裸 print）。"""
    log_level = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
        force=True,
    )
    if _structlog is not None:
        _structlog.configure(
            processors=[
                _structlog.contextvars.merge_contextvars,
                _structlog.processors.add_log_level,
                _structlog.processors.TimeStamper(fmt="iso", utc=True),
                _structlog.processors.format_exc_info,
                _structlog.processors.JSONRenderer(ensure_ascii=False),
            ],
            wrapper_class=_structlog.make_filtering_bound_logger(log_level),
            logger_factory=_structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )


class _StdlibJsonLogger:
    """未装 structlog 时的零依赖同构 JSON 日志适配器。"""

    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)

    def _log(self, level: int, level_name: str, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        req_id = fields.pop("request_id", None) or REQUEST_ID_CTX.get()
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": level_name,
            "logger": self._logger.name,
            "request_id": req_id,
            "event": event,
            **fields,
        }
        if exc_info:
            payload["exception"] = traceback.format_exc().strip()
        self._logger.log(level, json.dumps(payload, ensure_ascii=False))

    def info(self, event: str, **fields: Any) -> None:
        self._log(logging.INFO, "info", event, **fields)

    def warning(self, event: str, **fields: Any) -> None:
        self._log(logging.WARNING, "warning", event, **fields)

    def error(self, event: str, *, exc_info: bool = False, **fields: Any) -> None:
        self._log(logging.ERROR, "error", event, exc_info=exc_info, **fields)


def get_logger(name: str) -> Any:
    if _structlog is not None:
        return _structlog.get_logger(name)
    return _StdlibJsonLogger(name)
