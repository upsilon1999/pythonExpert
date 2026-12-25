"""M03-L01 流式读取与恒定内存回归测试。"""

from __future__ import annotations

import tracemalloc
from collections.abc import Iterator
from pathlib import Path

import pytest

from log_inspector.analyzer import analyze_entries, analyze_log_file
from log_inspector.models import LogEntry
from log_inspector.parser import ParseStats, iter_log_entries, parse_log_file


def test_iter_log_entries_is_lazy_and_updates_stats(sample_log_file: Path) -> None:
    stats = ParseStats()
    stream = iter_log_entries(sample_log_file, stats=stats)

    assert isinstance(stream, Iterator)
    # 生成器尚未被拉取，此时还没读盘，计数必须全为 0
    assert stats.total_non_empty == 0
    assert stats.valid_entries == 0
    assert stats.malformed_lines == 0

    first = next(stream)
    assert first.path == "/api/items"
    assert stats.total_non_empty == 1
    assert stats.valid_entries == 1

    # 消耗剩余流
    rest = list(stream)
    assert len(rest) == 2
    assert stats.total_non_empty == 4
    assert stats.valid_entries == 3
    assert stats.malformed_lines == 1


def test_iter_log_entries_missing_file_raises_eagerly(tmp_path: Path) -> None:
    """即使不调用 next()，传错路径也必须立即抛出 FileNotFoundError。"""
    missing = tmp_path / "missing.log"
    with pytest.raises(FileNotFoundError, match="日志文件不存在"):
        iter_log_entries(missing)


def test_analyze_log_file_matches_eager_result(sample_log_file: Path) -> None:
    entries, total_lines, malformed = parse_log_file(sample_log_file)
    eager_report = analyze_entries(
        entries,
        total_lines=total_lines,
        malformed_lines=malformed,
        top_n=3,
    )
    stream_report = analyze_log_file(sample_log_file, top_n=3)
    assert stream_report == eager_report


def test_reservoir_sampling_keeps_bounded_memory_and_accuracy() -> None:
    """
    模拟 50,000 条流式日志（延迟在 1.0ms ~ 100.0ms 均匀分布），
    将蓄水池容量锁死在 2,000 条：
    1. avg / max 必须 100% 精确；
    2. P95 / P99 估算值与理论值误差极小；
    3. 整个分析过程峰值内存必须远低于 5 MB。
    """

    def synthetic_stream() -> Iterator[LogEntry]:
        for i in range(50_000):
            latency = float((i % 100) + 1)  # 1.0 .. 100.0 严格均匀分布
            yield LogEntry(
                timestamp="2026-12-26T10:00:00Z",
                client_ip="10.0.0.1",
                method="GET",
                path="/api/items",
                status_code=200,
                latency_ms=latency,
            )

    tracemalloc.start()
    report = analyze_entries(
        synthetic_stream(),
        percentile_sample_size=2_000,
        sample_seed=42,
    )
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert report.valid_requests == 50_000
    assert report.avg_latency_ms == 50.5
    assert report.max_latency_ms == 100.0
    assert 93.0 <= report.p95_latency_ms <= 97.0
    assert 97.0 <= report.p99_latency_ms <= 100.0
    assert peak_bytes < 5 * 1024 * 1024  # 远小于 5 MB


def test_analyze_entries_rejects_non_positive_sample_size() -> None:
    with pytest.raises(ValueError, match="percentile_sample_size"):
        analyze_entries([], percentile_sample_size=0)
