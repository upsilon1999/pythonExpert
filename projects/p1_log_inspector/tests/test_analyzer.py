"""analyzer 模块单元测试：覆盖百分位算法、聚合指标与空数据边界。"""

from __future__ import annotations

import pytest

from log_inspector.analyzer import analyze_entries, calculate_percentile
from log_inspector.models import LogEntry


def test_calculate_percentile_nearest_rank() -> None:
    values = [float(i) for i in range(1, 101)]  # 1.0 .. 100.0
    assert calculate_percentile(values, 50.0) == 50.0
    assert calculate_percentile(values, 95.0) == 95.0
    assert calculate_percentile(values, 99.0) == 99.0
    assert calculate_percentile([], 95.0) == 0.0


@pytest.mark.parametrize("bad_p", [0.0, -5.0, 100.1])
def test_calculate_percentile_invalid_bounds(bad_p: float) -> None:
    with pytest.raises(ValueError, match="百分位必须在"):
        calculate_percentile([1.0, 2.0], bad_p)


def test_analyze_entries_metrics(sample_entries: list[LogEntry]) -> None:
    report = analyze_entries(sample_entries, malformed_lines=2, top_n=2)

    assert report.total_lines == 7
    assert report.valid_requests == 5
    assert report.malformed_lines == 2
    assert report.error_requests == 3
    assert report.error_rate_pct == 60.0
    assert report.max_latency_ms == 1200.0
    assert report.p95_latency_ms == 1200.0
    assert report.status_distribution == {200: 2, 401: 1, 429: 1, 504: 1}

    # 最慢接口应为 GET /api/export (1200ms)，其次 GET /api/items (均值 30ms)
    assert len(report.top_slow_endpoints) == 2
    assert report.top_slow_endpoints[0].endpoint == "GET /api/export"
    assert report.top_slow_endpoints[1].endpoint == "GET /api/items"
    assert report.top_slow_endpoints[1].avg_latency_ms == 30.0

    # 高频异常 IP 第 1 名应为 192.168.1.9 (2 次)
    assert report.top_error_ips[0].client_ip == "192.168.1.9"
    assert report.top_error_ips[0].error_count == 2


def test_analyze_entries_empty_input() -> None:
    report = analyze_entries([], malformed_lines=3, top_n=3)
    assert report.total_lines == 3
    assert report.valid_requests == 0
    assert report.error_rate_pct == 0.0
    assert report.top_slow_endpoints == ()
    assert report.top_error_ips == ()


def test_analyze_entries_rejects_non_positive_top_n() -> None:
    with pytest.raises(ValueError, match="top_n"):
        analyze_entries([], top_n=0)
