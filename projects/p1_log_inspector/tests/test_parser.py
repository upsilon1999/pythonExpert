"""parser 模块单元测试：覆盖合法日志、边界值、畸形行与文件缺失异常。"""

from __future__ import annotations

from pathlib import Path

import pytest

from log_inspector.parser import parse_log_file, parse_log_line


@pytest.mark.parametrize(
    ("raw_line", "expected_method", "expected_status", "expected_latency"),
    [
        ("2026-12-25T10:00:01Z 10.0.0.1 GET /api/v1/items 200 18.5ms", "GET", 200, 18.5),
        ("2026-12-25T10:00:02Z 10.0.0.2 POST /api/v1/pay 504 99999.99ms", "POST", 504, 99999.99),
        ("  2026-12-25T10:00:03Z 127.0.0.1 DELETE /cache 204 0ms  ", "DELETE", 204, 0.0),
    ],
)
def test_parse_log_line_valid(
    raw_line: str,
    expected_method: str,
    expected_status: int,
    expected_latency: float,
) -> None:
    entry = parse_log_line(raw_line)
    assert entry is not None
    assert entry.method == expected_method
    assert entry.status_code == expected_status
    assert entry.latency_ms == pytest.approx(expected_latency)


@pytest.mark.parametrize(
    "raw_line",
    [
        "",
        "   \t\n",
        "INVALID LOG FORMAT",
        "2026-12-25T10:00:01Z 10.0.0.1 GET /items 999 10ms",
        "2026-12-25T10:00:01Z 10.0.0.1 GET /items 200 -3.2ms",
        "2026-12-25T10:00:01Z 10.0.0.1 GET /items 200 10s",
    ],
)
def test_parse_log_line_invalid(raw_line: str) -> None:
    assert parse_log_line(raw_line) is None


def test_parse_log_file_counts_valid_and_malformed(sample_log_file: Path) -> None:
    entries, total_non_empty, malformed = parse_log_file(sample_log_file)
    assert len(entries) == 3
    assert total_non_empty == 4
    assert malformed == 1
    assert entries[1].is_error is True


def test_parse_log_file_missing_raises(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.log"
    with pytest.raises(FileNotFoundError, match="日志文件不存在"):
        parse_log_file(missing)
