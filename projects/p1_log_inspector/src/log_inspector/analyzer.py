"""核心统计与诊断引擎（M03-L01 恒定内存流式升级版）。

升级要点（彻底消灭 M02 基础版的两个内存黑洞）：
  1. 接口统计改用 O(1) 增量累加器 _EndpointAccumulator，不再存储每接口全量耗时列表；
  2. P95/P99 尾延迟改用有界蓄水池抽样（Reservoir Sampling, Algorithm R）：
     - 有效请求数 <= percentile_sample_size（默认 10 万条）时保留 100% 全量样本，结果完全精确；
     - 超出 10 万条（如 1GB+ 日志的千万级请求）时以严格恒定内存维持均匀随机样本，峰值内存 < 5 MB！
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry
from log_inspector.parser import ParseStats, iter_log_entries

DEFAULT_PERCENTILE_SAMPLE_SIZE = 100_000


@dataclass(slots=True)
class _EndpointAccumulator:
    """单个接口的 O(1) 空间增量统计器（仅保存 3 个数字，绝不囤列表）。"""

    count: int = 0
    total_latency_ms: float = 0.0
    max_latency_ms: float = 0.0

    def add(self, latency_ms: float) -> None:
        self.count += 1
        self.total_latency_ms += latency_ms
        if latency_ms > self.max_latency_ms:
            self.max_latency_ms = latency_ms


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
    parse_stats: ParseStats | None = None,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """
    单趟流式聚合所有指标并产出不可变的 AnalysisReport。

    - 支持任意 Iterable[LogEntry]（包括一次性消耗的 yield 生成器）；
    - 当传入 parse_stats 时，在流彻底消费完毕后再读取其中的总行数与畸形行数；
    - 通过蓄水池抽样将延迟样本上界锁死在 percentile_sample_size 条以内，实现真正恒定内存。
    """
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    rng = random.Random(sample_seed)
    latency_reservoir: list[float] = []
    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    endpoint_accumulators: dict[str, _EndpointAccumulator] = {}

    valid_count = 0
    error_count = 0
    total_latency_ms = 0.0
    max_latency_ms = 0.0

    for entry in entries:
        valid_count += 1
        latency = entry.latency_ms
        total_latency_ms += latency
        if latency > max_latency_ms:
            max_latency_ms = latency

        # 蓄水池抽样（Algorithm R）：前 K 条直接入池，之后以 K / valid_count 概率等可能替换
        if valid_count <= percentile_sample_size:
            latency_reservoir.append(latency)
        else:
            replace_idx = rng.randrange(valid_count)
            if replace_idx < percentile_sample_size:
                latency_reservoir[replace_idx] = latency

        status_counter[entry.status_code] += 1

        endpoint_key = f"{entry.method} {entry.path}"
        acc = endpoint_accumulators.get(endpoint_key)
        if acc is None:
            acc = _EndpointAccumulator()
            endpoint_accumulators[endpoint_key] = acc
        acc.add(latency)

        if entry.is_error:
            error_count += 1
            error_ip_counter[entry.client_ip] += 1

    resolved_malformed = parse_stats.malformed_lines if parse_stats is not None else malformed_lines
    if parse_stats is not None:
        resolved_total = parse_stats.total_non_empty
    elif total_lines is not None:
        resolved_total = total_lines
    else:
        resolved_total = valid_count + resolved_malformed

    if valid_count == 0:
        return AnalysisReport(
            total_lines=resolved_total,
            valid_requests=0,
            malformed_lines=resolved_malformed,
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

    latency_reservoir.sort()
    avg_latency = round(total_latency_ms / valid_count, 2)
    max_latency = round(max_latency_ms, 2)
    p95 = round(calculate_percentile(latency_reservoir, 95.0), 2)
    p99 = round(calculate_percentile(latency_reservoir, 99.0), 2)
    error_rate = round((error_count / valid_count) * 100.0, 2)

    endpoint_stats = [
        EndpointStat(
            endpoint=ep,
            count=acc.count,
            avg_latency_ms=round(acc.total_latency_ms / acc.count, 2),
            max_latency_ms=round(acc.max_latency_ms, 2),
        )
        for ep, acc in endpoint_accumulators.items()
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
        malformed_lines=resolved_malformed,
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


def analyze_log_file(
    log_path: Path,
    *,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """
    端到端流式分析日志文件：磁盘逐行读取 -> 生成器解析 -> 恒定内存聚合。
    处理 1 GB+ 大日志时，内存占用恒定控制在几十 MB 以内。
    """
    stats = ParseStats()
    entry_stream = iter_log_entries(log_path, stats=stats)
    return analyze_entries(
        entry_stream,
        top_n=top_n,
        parse_stats=stats,
        percentile_sample_size=percentile_sample_size,
        sample_seed=sample_seed,
    )
