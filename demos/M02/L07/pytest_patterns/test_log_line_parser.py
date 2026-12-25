"""
M02-L07 Demo 2（测试套件）：pytest 单元测试四大核心模式实战

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    pytest -v .\\demos\\M02\\L07\\pytest_patterns\\test_log_line_parser.py
"""

from __future__ import annotations

from pathlib import Path

import pytest

from log_line_parser import (
    ParsedLine,
    build_alert_prefix,
    is_slow_request,
    parse_log_line,
)


# ---------------------------------------------------------------------------
# 模式 1：Fixture 测试夹具——把重复构造的测试样本抽出来复用
# ---------------------------------------------------------------------------
@pytest.fixture
def sample_slow_entry() -> ParsedLine:
    return ParsedLine(
        timestamp="2026-12-25T10:00:05Z",
        client_ip="10.0.0.8",
        method="POST",
        path="/api/v1/checkout",
        status_code=200,
        latency_ms=850.5,
    )


# ---------------------------------------------------------------------------
# 模式 2：@pytest.mark.parametrize 参数化——一份代码批量轰炸所有边界用例！
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("raw_line", "expected_status", "expected_latency"),
    [
        ("2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 200 12.5ms", 200, 12.5),
        ("2026-12-25T10:00:02Z 10.0.0.2 POST /api/pay 500 12345.67ms", 500, 12345.67),
        ("  2026-12-25T10:00:03Z 10.0.0.3 GET /health 200 0ms  \n", 200, 0.0),
    ],
    ids=["normal_200", "huge_latency_500", "trimmed_zero_ms"],
)
def test_parse_valid_lines(
    raw_line: str,
    expected_status: int,
    expected_latency: float,
) -> None:
    parsed = parse_log_line(raw_line)
    assert parsed is not None
    assert parsed.status_code == expected_status
    assert parsed.latency_ms == pytest.approx(expected_latency)


@pytest.mark.parametrize(
    "bad_line",
    [
        "",
        "    \t\n",
        "THIS IS A CORRUPTED LOG LINE",
        "2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 999 10ms",  # 非法 HTTP 状态码
        "2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 200 -5ms",  # 负数耗时
    ],
    ids=["empty", "whitespace_only", "corrupted_text", "invalid_status_999", "negative_latency"],
)
def test_parse_invalid_lines_return_none(bad_line: str) -> None:
    assert parse_log_line(bad_line) is None


# ---------------------------------------------------------------------------
# 模式 3：pytest.raises 异常断言 + 使用自定义 Fixture
# ---------------------------------------------------------------------------
def test_is_slow_request_with_fixture(sample_slow_entry: ParsedLine) -> None:
    assert is_slow_request(sample_slow_entry, threshold_ms=500.0) is True
    assert is_slow_request(sample_slow_entry, threshold_ms=1000.0) is False


def test_is_slow_request_rejects_negative_threshold(sample_slow_entry: ParsedLine) -> None:
    with pytest.raises(ValueError, match="不能为负数"):
        is_slow_request(sample_slow_entry, threshold_ms=-1.0)


# ---------------------------------------------------------------------------
# 模式 4：monkeypatch 环境变量隔离 + 内置 tmp_path 临时目录夹具
# ---------------------------------------------------------------------------
def test_build_alert_prefix_isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    assert build_alert_prefix() == "[PROD-ALERT]"

    monkeypatch.delenv("APP_ENV", raising=False)
    assert build_alert_prefix() == "[DEV-ALERT]"


def test_parse_lines_from_temp_file(tmp_path: Path) -> None:
    log_file = tmp_path / "mini.log"
    log_file.write_text(
        "2026-12-25T10:00:01Z 10.0.0.1 GET /a 200 10ms\n"
        "bad line\n"
        "2026-12-25T10:00:02Z 10.0.0.2 GET /b 503 900ms\n",
        encoding="utf-8",
    )
    valid = [
        entry
        for line in log_file.read_text(encoding="utf-8").splitlines()
        if (entry := parse_log_line(line)) is not None
    ]
    assert len(valid) == 2
    assert valid[1].status_code == 503
