"""访问日志解析器：纯函数单行解析 + 文件批量加载（基础版，M03-L01 将重构为流式生成器）。"""

from __future__ import annotations

import re
from pathlib import Path

from log_inspector.models import LogEntry

# 匹配格式：2026-12-25T10:00:01Z 10.0.0.11 GET /api/v1/products 200 24.5ms
_LINE_PATTERN = re.compile(
    r"^(?P<ts>\S+)\s+"
    r"(?P<ip>\S+)\s+"
    r"(?P<method>[A-Z]+)\s+"
    r"(?P<path>\S+)\s+"
    r"(?P<status>\d{3})\s+"
    r"(?P<latency>\d+(?:\.\d+)?)ms$"
)


def parse_log_line(raw_line: str) -> LogEntry | None:
    """
    解析单行日志：
    - 空行或畸形行返回 None；
    - 合法行返回不可变的 LogEntry 对象。
    """
    stripped = raw_line.strip()
    if not stripped:
        return None

    match = _LINE_PATTERN.match(stripped)
    if match is None:
        return None

    status_code = int(match.group("status"))
    if not (100 <= status_code <= 599):
        return None

    return LogEntry(
        timestamp=match.group("ts"),
        client_ip=match.group("ip"),
        method=match.group("method"),
        path=match.group("path"),
        status_code=status_code,
        latency_ms=float(match.group("latency")),
    )


def parse_log_file(log_path: Path) -> tuple[list[LogEntry], int, int]:
    """
    读取并解析整个日志文件，返回 (有效条目列表, 总非空行数, 畸形行数)。
    若文件不存在，主动抛出 FileNotFoundError，绝不吞异常。
    """
    if not log_path.exists():
        raise FileNotFoundError(f"日志文件不存在: {log_path}")

    entries: list[LogEntry] = []
    total_non_empty = 0
    malformed = 0

    with log_path.open(mode="r", encoding="utf-8") as handle:
        for raw_line in handle:
            if not raw_line.strip():
                continue
            total_non_empty += 1
            entry = parse_log_line(raw_line)
            if entry is None:
                malformed += 1
            else:
                entries.append(entry)

    return entries, total_non_empty, malformed
