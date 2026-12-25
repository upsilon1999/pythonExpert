"""
M02-L07 Demo 2（被测模块）：日志行解析器与慢请求告警横幅

本模块专门配合 `test_log_line_parser.py` 演示 pytest 单元测试四大模式：
  - 基础断言
  - @pytest.mark.parametrize 参数化边界测试
  - @pytest.fixture 夹具与 tmp_path
  - pytest.raises 异常断言与 monkeypatch 环境隔离
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

# 匹配格式：2026-12-25T10:00:01Z 10.0.0.1 GET /api/orders 200 45.2ms
_LOG_PATTERN = re.compile(
    r"^(?P<ts>\S+)\s+"
    r"(?P<ip>\S+)\s+"
    r"(?P<method>[A-Z]+)\s+"
    r"(?P<path>\S+)\s+"
    r"(?P<status>\d{3})\s+"
    r"(?P<latency>\d+(?:\.\d+)?)ms$"
)


@dataclass(frozen=True, slots=True)
class ParsedLine:
    timestamp: str
    client_ip: str
    method: str
    path: str
    status_code: int
    latency_ms: float


def parse_log_line(raw_line: str) -> ParsedLine | None:
    """
    解析单行访问日志：
    - 空行、纯空白行或不符合格式的畸形行返回 None（由调用方统计坏行数）；
    - 合法行返回不可变的 ParsedLine 值对象。
    """
    stripped = raw_line.strip()
    if not stripped:
        return None

    match = _LOG_PATTERN.match(stripped)
    if match is None:
        return None

    status_code = int(match.group("status"))
    if not (100 <= status_code <= 599):
        return None

    return ParsedLine(
        timestamp=match.group("ts"),
        client_ip=match.group("ip"),
        method=match.group("method"),
        path=match.group("path"),
        status_code=status_code,
        latency_ms=float(match.group("latency")),
    )


def is_slow_request(entry: ParsedLine, *, threshold_ms: float = 500.0) -> bool:
    """判断单条请求是否超过慢接口阈值；阈值为负数时显式抛出 ValueError。"""
    if threshold_ms < 0:
        raise ValueError("慢请求阈值不能为负数")
    return entry.latency_ms >= threshold_ms


def build_alert_prefix() -> str:
    """读取环境变量 APP_ENV 生成告警前缀（演示用 monkeypatch 隔离测试）。"""
    env_name = os.getenv("APP_ENV", "dev").upper()
    return f"[{env_name}-ALERT]"
