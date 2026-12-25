"""核心统计与诊断引擎（全部为纯函数，便于单元测试且天然支持后续 M03 流式升级）。"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence

from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry


def calculate_percentile(sorted_values: Sequence[float], percentile: float) -> float:
    """
    基于最近秩法（Nearest-Rank Method）计算已升序排列数据的百分位数（如 P95 / P99）。
    - sorted_values 必须已按升序排列；
    - percentile 范围必须在 (0, 100] 内。
    """
    if not (0.0 < percentile <= 100.0):
        raise ValueError(f"百分位必须在 (0, 100] 区间内，收到: {percentile}")
    if not sorted_values:
        return 0.0

    rank = math.ceil((percentile / 100.0) * len(sorted_values))
    index = max(0, min(rank - 1, len(sorted_values) - 1))
    return sorted_values[index]


def analyze_entries(
    entries: Iterable[LogEntry],
    *,
    total_lines: int | None = None,
    malformed_lines: int = 0,
    top_n: int = 5,
) -> AnalysisReport:
    """对日志条目序列进行全维度指标聚合，产出不可变的 AnalysisReport。"""
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")

    latencies: list[float] = []
    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    endpoint_latencies: dict[str, list[float]] = defaultdict(list)

    valid_count = 0
    error_count = 0

    for entry in entries:
        valid_count += 1
        latencies.append(entry.latency_ms)
        status_counter[entry.status_code] += 1

        endpoint_key = f"{entry.method} {entry.path}"
        endpoint_latencies[endpoint_key].append(entry.latency_ms)

        if entry.is_error:
            error_count += 1
            error_ip_counter[entry.client_ip] += 1

    resolved_total = valid_count + malformed_lines if total_lines is None else total_lines

    if valid_count == 0:
        return AnalysisReport(
            total_lines=resolved_total,
            valid_requests=0,
            malformed_lines=malformed_lines,
            error_requests=0,
            error_rate_pct=0.0,
            avg_latency_ms=0.0,
            max_latency_ms=0.0,
            p95_latency_ms=0.0,
            p99_latency_ms=0.0,
            status_distribution={},
            top_slow_endpoints=(),
            top_error_ips=(),
        )

    sorted_latencies = sorted(latencies)
    avg_latency = round(sum(sorted_latencies) / valid_count, 2)
    max_latency = round(sorted_latencies[-1], 2)
    p95 = round(calculate_percentile(sorted_latencies, 95.0), 2)
    p99 = round(calculate_percentile(sorted_latencies, 99.0), 2)
    error_rate = round((error_count / valid_count) * 100.0, 2)

    endpoint_stats = [
        EndpointStat(
            endpoint=ep,
            count=len(vals),
            avg_latency_ms=round(sum(vals) / len(vals), 2),
            max_latency_ms=round(max(vals), 2),
        )
        for ep, vals in endpoint_latencies.items()
    ]
    endpoint_stats.sort(key=lambda item: (-item.avg_latency_ms, item.endpoint))

    top_error_ips = tuple(
        IpErrorStat(client_ip=ip, error_count=cnt)
        for ip, cnt in sorted(error_ip_counter.items(), key=lambda pair: (-pair[1], pair[0]))[
            :top_n
        ]
    )

    return AnalysisReport(
        total_lines=resolved_total,
        valid_requests=valid_count,
        malformed_lines=malformed_lines,
        error_requests=error_count,
        error_rate_pct=error_rate,
        avg_latency_ms=avg_latency,
        max_latency_ms=max_latency,
        p95_latency_ms=p95,
        p99_latency_ms=p99,
        status_distribution=dict(sorted(status_counter.items())),
        top_slow_endpoints=tuple(endpoint_stats[:top_n]),
        top_error_ips=top_error_ips,
    )
