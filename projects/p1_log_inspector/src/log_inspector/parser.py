"""访问日志解析器（M03-L01 流式升级版）：支持恒定内存的生成器逐行解析。"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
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


@dataclass(slots=True)
class ParseStats:
    """流式解析过程中实时累加的元数据统计（随生成器推进而动态更新）。"""

    total_non_empty: int = 0
    valid_entries: int = 0
    malformed_lines: int = 0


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


def _stream_entries(log_path: Path, stats: ParseStats) -> Iterator[LogEntry]:
    """内部生成器函数：真正执行逐行读取与解析的惰性流水线。"""
    with log_path.open(mode="r", encoding="utf-8") as handle:
        for raw_line in handle:
            if not raw_line.strip():
                continue
            stats.total_non_empty += 1
            entry = parse_log_line(raw_line)
            if entry is None:
                stats.malformed_lines += 1
            else:
                stats.valid_entries += 1
                yield entry


def iter_log_entries(
    log_path: Path,
    stats: ParseStats | None = None,
) -> Iterator[LogEntry]:
    """
    流式逐行解析日志文件，返回按需产出 LogEntry 的惰性迭代器（O(1) 内存）。

    设计细节：
    - 在返回生成器前立刻校验文件存在性，避免生成器“延迟报错”陷阱；
    - 若传入 stats 对象，随着调用方迭代消耗，stats 会实时记录总行数、有效行数与畸形行数。
    """
    if not log_path.exists():
        raise FileNotFoundError(f"日志文件不存在: {log_path}")

    resolved_stats = stats if stats is not None else ParseStats()
    return _stream_entries(log_path, resolved_stats)


def parse_log_file(log_path: Path) -> tuple[list[LogEntry], int, int]:
    """
    兼容 M02 基础版接口：一次性将所有合法日志条目收集为列表返回。
    注意：仅适合中小型文件或单元测试；处理数百 MB / GB 级大文件请使用 iter_log_entries。
    """
    stats = ParseStats()
    entries = list(iter_log_entries(log_path, stats=stats))
    return entries, stats.total_non_empty, stats.malformed_lines
