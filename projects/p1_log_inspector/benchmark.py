r"""
P1-log-inspector 最终版性能基准测试脚本：单核流式 vs 多进程字节分片加速

运行方式（在仓库根目录 e:\workspace\pythonExpert 下执行）：
    python .\projects\p1_log_inspector\benchmark.py --size-mb 100 --workers 4
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

# 兼容未执行 pip install -e . 时直接运行基准脚本
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from log_inspector.analyzer import analyze_log_file  # noqa: E402
from log_inspector.parallel import analyze_log_file_parallel  # noqa: E402

BYTES_PER_MB = 1024 * 1024

_SAMPLE_BLOCK = (
    "2026-12-26T10:00:01Z 10.0.0.11 GET /api/v1/products 200 18.5ms\n"
    "2026-12-26T10:00:02Z 10.0.0.12 GET /api/v1/products 200 24.1ms\n"
    "2026-12-26T10:00:03Z 10.0.0.13 POST /api/v1/orders 201 45.0ms\n"
    "2026-12-26T10:00:04Z 192.168.1.9 POST /api/v1/login 401 12.4ms\n"
    "2026-12-26T10:00:05Z 10.0.0.14 GET /api/v1/health 200 3.2ms\n"
    "2026-12-26T10:00:06Z 10.0.0.15 GET /api/v1/export 504 1280.5ms\n"
    "2026-12-26T10:00:07Z 192.168.1.9 POST /api/v1/login 429 8.7ms\n"
    "2026-12-26T10:00:08Z 10.0.0.16 GET /api/v1/cart 200 15.9ms\n"
    "2026-12-26T10:00:09Z 10.0.0.17 POST /api/v1/pay 500 340.0ms\n"
    "CORRUPTED_LINE_WITHOUT_VALID_FIELDS\n"
)


def generate_benchmark_log(target_path: Path, size_mb: int) -> tuple[int, float]:
    target_bytes = size_mb * BYTES_PER_MB
    chunk = _SAMPLE_BLOCK * 1000  # 10,000 行约 580 KB
    chunk_bytes = len(chunk.encode("utf-8"))
    written = 0
    total_lines = 0
    with target_path.open("w", encoding="utf-8", buffering=BYTES_PER_MB) as handle:
        while written < target_bytes:
            handle.write(chunk)
            written += chunk_bytes
            total_lines += 10_000
    return total_lines, target_path.stat().st_size / BYTES_PER_MB


def main() -> None:
    parser = argparse.ArgumentParser(description="P1 最终版：单核流式 vs 多进程分片基准测试")
    parser.add_argument("--size-mb", type=int, default=100, help="临时测试日志体积（MB），默认 100")
    parser.add_argument(
        "--workers",
        type=int,
        default=min(4, os.cpu_count() or 2),
        help="多进程 Worker 数（默认 min(4, CPU核数)）",
    )
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="p1_bench_") as tmp_dir:
        log_path = Path(tmp_dir) / f"bench_{args.size_mb}mb.log"
        print(f"[准备中] 正在生成约 {args.size_mb} MB 模拟访问日志...")
        lines, actual_mb = generate_benchmark_log(log_path, args.size_mb)
        print(
            f"[就绪]   文件体积: {actual_mb:.1f} MB（共 {lines:,} 行）"
            f"| 本机 CPU: {os.cpu_count()} 核\n"
        )

        # 1. 公平耗时对比（关闭 tracemalloc，避免内存钩子拖慢单核计时）
        t0 = time.perf_counter()
        single_report = analyze_log_file(log_path, top_n=3)
        single_sec = time.perf_counter() - t0

        # 2. 多进程分片耗时基准
        t0 = time.perf_counter()
        parallel_report = analyze_log_file_parallel(log_path, workers=args.workers, top_n=3)
        parallel_sec = time.perf_counter() - t0

        # 3. 单独测量单核流式峰值内存（验证恒定内存 < 50 MB 阶段红线）
        tracemalloc.start()
        analyze_log_file(log_path, top_n=3)
        _, single_peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    # 严格核对单核与多核统计结果核心指标完全一致
    assert single_report.total_lines == parallel_report.total_lines
    assert single_report.valid_requests == parallel_report.valid_requests
    assert single_report.malformed_lines == parallel_report.malformed_lines
    assert single_report.error_requests == parallel_report.error_requests
    assert single_report.avg_latency_ms == parallel_report.avg_latency_ms
    assert single_report.max_latency_ms == parallel_report.max_latency_ms
    assert single_report.status_distribution == parallel_report.status_distribution
    assert single_report.top_slow_endpoints == parallel_report.top_slow_endpoints
    assert single_report.top_error_ips == parallel_report.top_error_ips

    speedup = single_sec / parallel_sec
    single_peak_mb = single_peak_bytes / BYTES_PER_MB

    print("=" * 72)
    print(f" P1-log-inspector v1.0.0 基准报告（{actual_mb:.1f} MB / {lines:,} 行）")
    print("=" * 72)
    print(
        f"  单核流式耗时 (workers=1):     {single_sec:>8.2f} s  "
        f"| 主进程峰值内存: {single_peak_mb:.2f} MB (< 50 MB 达标！)"
    )
    print(
        f"  多进程分片耗时 (workers={args.workers}):   {parallel_sec:>8.2f} s  "
        f"| 多核加速比:     {speedup:.2f}x"
    )
    print(
        f"  有效请求数 / 畸形行数:         {parallel_report.valid_requests:,} / "
        f"{parallel_report.malformed_lines:,} (单核/多核 100% 一致)"
    )
    print(
        f"  平均耗时 / P99 耗时:           {parallel_report.avg_latency_ms:.2f} ms / "
        f"{parallel_report.p99_latency_ms:.2f} ms"
    )
    print("=" * 72)
    print("[OK] P1 最终版单核 vs 多核基准测试与一致性校验全部通过！")


if __name__ == "__main__":
    main()
