"""多进程字节分片并行分析引擎（M03-L05 P1 最终版核心模块）。

架构亮点：
  1. 字节偏移分片 + 换行符对齐（compute_file_chunks）：
     将大日志文件按字节近似均分后，把每个切割点向后微调至最近换行符 '\\n' 之后，
     从数学上保证“每行日志归属且仅归属 1 个分片”，绝不腰斩任何一行、绝不重复统计！
  2. 零对象 IPC 通信：
     每个子进程独立以流式 O(1) 内存扫描自己负责的字节区间，只把几 KB 的聚合摘要
     （ChunkPartialResult）传回主进程合并，绝不通过 pickle 传输海量 LogEntry 对象！
  3. Windows spawn 友好：
     所有子进程入口函数（_analyze_chunk_worker）与返回数据结构均位于模块顶层且可 pickle 序列化。
"""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from log_inspector.analyzer import (
    DEFAULT_PERCENTILE_SAMPLE_SIZE,
    _EndpointAccumulator,
    analyze_log_file,
    calculate_percentile,
)
from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat
from log_inspector.parser import parse_log_line

DEFAULT_MIN_CHUNK_BYTES = 64 * 1024  # 小于 64 KB 的文件走单进程更快（避免 Windows spawn 冷启动开销）


@dataclass(frozen=True, slots=True)
class ChunkPartialResult:
    """单个文件分片在子进程内流式聚合后的轻量摘要（可安全跨进程 pickle 传输）。"""

    total_non_empty: int
    valid_count: int
    malformed_lines: int
    error_count: int
    total_latency_ms: float
    max_latency_ms: float
    status_counts: dict[int, int]
    error_ip_counts: dict[str, int]
    endpoint_stats: dict[str, tuple[int, float, float]]  # endpoint -> (count, total_ms, max_ms)
    latency_sample: list[float]


def compute_file_chunks(
    log_path: Path,
    num_chunks: int,
    *,
    min_chunk_bytes: int = DEFAULT_MIN_CHUNK_BYTES,
) -> list[tuple[int, int]]:
    """
    将文件切分为至多 num_chunks 个按换行符对齐的 [start_byte, end_byte) 字节区间。
    """
    if not log_path.exists():
        raise FileNotFoundError(f"日志文件不存在: {log_path}")
    if num_chunks < 1:
        raise ValueError("workers / num_chunks 必须 >= 1")

    file_size = log_path.stat().st_size
    if file_size == 0:
        return []
    if num_chunks == 1 or file_size < min_chunk_bytes:
        return [(0, file_size)]

    # 以二进制只读模式定位换行符，避免文本模式 seek/tell 冲突与编码偏移误差
    approx_step = max(1, file_size // num_chunks)
    boundaries: list[int] = [0]

    with log_path.open("rb") as handle:
        for idx in range(1, num_chunks):
            target = idx * approx_step
            if target <= boundaries[-1] or target >= file_size:
                continue
            handle.seek(target)
            # 读到当前所在行的行尾 '\n'，把切割点稳稳落在下一行第 1 个字节上
            handle.readline()
            aligned = handle.tell()
            if boundaries[-1] < aligned < file_size:
                boundaries.append(aligned)

    boundaries.append(file_size)
    return [(boundaries[i], boundaries[i + 1]) for i in range(len(boundaries) - 1)]


def _analyze_chunk_worker(
    task: tuple[Path, int, int, int, int | None],
) -> ChunkPartialResult:
    """
    子进程顶层工作函数（Windows spawn 可安全序列化导入）：
    只流式读取 [start_byte, end_byte) 范围内的字节，恒定内存产出局部统计摘要。
    """
    log_path, start_byte, end_byte, chunk_sample_limit, seed = task
    rng = random.Random(seed)

    total_non_empty = 0
    valid_count = 0
    malformed_lines = 0
    error_count = 0
    total_latency_ms = 0.0
    max_latency_ms = 0.0

    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    endpoint_accumulators: dict[str, _EndpointAccumulator] = {}
    latency_reservoir: list[float] = []

    with log_path.open("rb") as handle:
        handle.seek(start_byte)
        pos = start_byte
        while pos < end_byte:
            raw_bytes = handle.readline()
            if not raw_bytes:
                break
            pos += len(raw_bytes)
            raw_line = raw_bytes.decode("utf-8", errors="replace")
            if not raw_line.strip():
                continue

            total_non_empty += 1
            entry = parse_log_line(raw_line)
            if entry is None:
                malformed_lines += 1
                continue

            valid_count += 1
            latency = entry.latency_ms
            total_latency_ms += latency
            if latency > max_latency_ms:
                max_latency_ms = latency

            if valid_count <= chunk_sample_limit:
                latency_reservoir.append(latency)
            else:
                replace_idx = rng.randrange(valid_count)
                if replace_idx < chunk_sample_limit:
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

    return ChunkPartialResult(
        total_non_empty=total_non_empty,
        valid_count=valid_count,
        malformed_lines=malformed_lines,
        error_count=error_count,
        total_latency_ms=total_latency_ms,
        max_latency_ms=max_latency_ms,
        status_counts=dict(status_counter),
        error_ip_counts=dict(error_ip_counter),
        endpoint_stats={
            ep: (acc.count, acc.total_latency_ms, acc.max_latency_ms)
            for ep, acc in endpoint_accumulators.items()
        },
        latency_sample=latency_reservoir,
    )


def merge_partial_results(
    partials: Sequence[ChunkPartialResult],
    *,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """将多个子进程的局部统计摘要无损归并（Reduce）为最终的全局 AnalysisReport。"""
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    total_non_empty = sum(p.total_non_empty for p in partials)
    valid_count = sum(p.valid_count for p in partials)
    malformed_lines = sum(p.malformed_lines for p in partials)
    error_count = sum(p.error_count for p in partials)
    total_latency_ms = sum(p.total_latency_ms for p in partials)
    max_latency_ms = max((p.max_latency_ms for p in partials), default=0.0)

    if valid_count == 0:
        return AnalysisReport(
            total_lines=total_non_empty,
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

    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    merged_endpoints: dict[str, _EndpointAccumulator] = {}

    for part in partials:
        status_counter.update(part.status_counts)
        error_ip_counter.update(part.error_ip_counts)
        for ep, (cnt, ep_total, ep_max) in part.endpoint_stats.items():
            acc = merged_endpoints.get(ep)
            if acc is None:
                acc = _EndpointAccumulator()
                merged_endpoints[ep] = acc
            acc.count += cnt
            acc.total_latency_ms += ep_total
            if ep_max > acc.max_latency_ms:
                acc.max_latency_ms = ep_max

    # 合并各分片的延迟蓄水池样本：
    # - 总有效量 <= 上限时保留 100% 精确样本；
    # - 超过上限时按各分片有效请求占比等权抽样合并，保证全局均匀且内存受控。
    rng = random.Random(sample_seed)
    combined_latencies: list[float] = []
    if valid_count <= percentile_sample_size:
        for part in partials:
            combined_latencies.extend(part.latency_sample)
    else:
        for part in partials:
            if not part.latency_sample:
                continue
            quota = max(1, round(percentile_sample_size * (part.valid_count / valid_count)))
            if len(part.latency_sample) <= quota:
                combined_latencies.extend(part.latency_sample)
            else:
                combined_latencies.extend(rng.sample(part.latency_sample, quota))

    combined_latencies.sort()

    avg_latency = round(total_latency_ms / valid_count, 2)
    max_latency = round(max_latency_ms, 2)
    p95 = round(calculate_percentile(combined_latencies, 95.0), 2)
    p99 = round(calculate_percentile(combined_latencies, 99.0), 2)
    error_rate = round((error_count / valid_count) * 100.0, 2)

    endpoint_stats = [
        EndpointStat(
            endpoint=ep,
            count=acc.count,
            avg_latency_ms=round(acc.total_latency_ms / acc.count, 2),
            max_latency_ms=round(acc.max_latency_ms, 2),
        )
        for ep, acc in merged_endpoints.items()
    ]
    endpoint_stats.sort(key=lambda item: (-item.avg_latency_ms, item.endpoint))

    top_error_ips = tuple(
        IpErrorStat(client_ip=ip, error_count=cnt)
        for ip, cnt in sorted(error_ip_counter.items(), key=lambda pair: (-pair[1], pair[0]))[
            :top_n
        ]
    )

    return AnalysisReport(
        total_lines=total_non_empty,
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


def analyze_log_file_parallel(
    log_path: Path,
    *,
    workers: int | None = None,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
    min_chunk_bytes: int = DEFAULT_MIN_CHUNK_BYTES,
) -> AnalysisReport:
    """
    多进程分片并行分析日志文件（Map-Reduce 架构）：
    - 当 workers == 1 或文件过小（< min_chunk_bytes）时自动回退单进程流式引擎，避免冷启动损耗；
    - 否则按换行符对齐分片，用 ProcessPoolExecutor 打满多核加速解析与聚合。
    """
    resolved_workers = workers if workers is not None else min(4, os.cpu_count() or 2)
    if resolved_workers < 1:
        raise ValueError("workers 必须为正整数")
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    chunks = compute_file_chunks(log_path, resolved_workers, min_chunk_bytes=min_chunk_bytes)
    if len(chunks) <= 1:
        return analyze_log_file(
            log_path,
            top_n=top_n,
            percentile_sample_size=percentile_sample_size,
            sample_seed=sample_seed,
        )

    # 给每个分片预留充足且受控的蓄水池容量（小文件 100% 精确，大文件内存仍远低于 50 MB）
    per_chunk_limit = max(1, (percentile_sample_size // len(chunks)) * 2)
    if len(chunks) * per_chunk_limit < percentile_sample_size:
        per_chunk_limit = percentile_sample_size

    tasks = [
        (
            log_path,
            start,
            end,
            per_chunk_limit,
            None if sample_seed is None else sample_seed + idx,
        )
        for idx, (start, end) in enumerate(chunks)
    ]

    with ProcessPoolExecutor(max_workers=len(chunks)) as executor:
        partials = list(executor.map(_analyze_chunk_worker, tasks))

    return merge_partial_results(
        partials,
        top_n=top_n,
        percentile_sample_size=percentile_sample_size,
        sample_seed=sample_seed,
    )
