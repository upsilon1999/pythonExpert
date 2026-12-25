"""
M03-L01 核心 Demo 3：超大日志文件内存占用对决（readlines() 全量加载 vs yield 流式管道）

实验设计：
  1. 在系统临时目录中自动生成一份真实格式的模拟访问日志文件（默认 80 MB，可用 --size-mb 500
     进行 500 MB 极限对比；实验结束后自动删除临时文件，不残留垃圾）。
  2. 方案 A（天真全量加载 — Eager）：
     readlines() 一次把整个文件读成大列表 -> 解析为 list[ParsedRecord] -> 再过滤出错误请求列表 -> 聚合。
  3. 方案 B（工业级流式管道 — Lazy Generator Pipeline）：
     read_lines(path) -> parse_entries(lines) -> filter_errors(entries) -> aggregate(errors)
     全程逐行拉取（Pull），内存中任何时刻只驻留 1 条日志记录！
  4. 使用标准库 tracemalloc 精确测量两种方案的“峰值内存（Peak Memory）”与耗时，并断言统计结果完全一致。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py --size-mb 200
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py --size-mb 500
"""

from __future__ import annotations

import argparse
import gc
import tempfile
import time
import tracemalloc
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

BYTES_PER_MB = 1024 * 1024

# 一组 10 行循环模板（每行约 60 字节，含正常 200、慢接口 504、异常 401/429 与 1 行畸形日志）
_SAMPLE_BLOCK = (
    "2026-12-26T10:00:01Z 10.0.0.11 GET /api/v1/products 200 18.5ms\n"
    "2026-12-26T10:00:02Z 10.0.0.12 GET /api/v1/products 200 22.1ms\n"
    "2026-12-26T10:00:03Z 10.0.0.13 POST /api/v1/orders 201 45.0ms\n"
    "2026-12-26T10:00:04Z 192.168.1.9 POST /api/v1/login 401 12.4ms\n"
    "2026-12-26T10:00:05Z 10.0.0.14 GET /api/v1/health 200 3.2ms\n"
    "2026-12-26T10:00:06Z 10.0.0.15 GET /api/v1/export 504 1280.5ms\n"
    "2026-12-26T10:00:07Z 192.168.1.9 POST /api/v1/login 429 8.7ms\n"
    "2026-12-26T10:00:08Z 10.0.0.16 GET /api/v1/cart 200 15.9ms\n"
    "2026-12-26T10:00:09Z 10.0.0.17 POST /api/v1/pay 500 340.0ms\n"
    "CORRUPTED_LINE_WITHOUT_VALID_FIELDS\n"
)


@dataclass(frozen=True, slots=True)
class ParsedRecord:
    client_ip: str
    status_code: int
    latency_ms: float


@dataclass(frozen=True, slots=True)
class BattleResult:
    error_count: int
    max_error_latency_ms: float
    status_counts: dict[int, int]
    peak_memory_mb: float
    elapsed_seconds: float


def generate_synthetic_log(target_path: Path, size_mb: int) -> tuple[int, float]:
    """按块快速生成指定体积（MB）的模拟访问日志，返回 (总行数, 实际 MB)。"""
    target_bytes = size_mb * BYTES_PER_MB
    # 每次写入约 60 KB（1000 个 block = 10,000 行），几百 MB 也只需不到 1 秒
    chunk = _SAMPLE_BLOCK * 1000
    chunk_bytes = len(chunk.encode("utf-8"))
    lines_per_chunk = 10_000

    written_bytes = 0
    total_lines = 0
    with target_path.open("w", encoding="utf-8", buffering=BYTES_PER_MB) as handle:
        while written_bytes < target_bytes:
            handle.write(chunk)
            written_bytes += chunk_bytes
            total_lines += lines_per_chunk

    actual_mb = target_path.stat().st_size / BYTES_PER_MB
    return total_lines, actual_mb


def parse_line_fast(raw_line: str) -> ParsedRecord | None:
    """轻量解析单行日志：合法返回 ParsedRecord，畸形返回 None。"""
    parts = raw_line.split()
    if len(parts) != 6 or not parts[5].endswith("ms"):
        return None
    try:
        status_code = int(parts[4])
        latency_ms = float(parts[5][:-2])
    except ValueError:
        return None
    return ParsedRecord(client_ip=parts[1], status_code=status_code, latency_ms=latency_ms)


# ==============================================================================
# 方案 A：天真全量加载（Eager）—— 一次性 readlines() + 多份中间大列表
# ==============================================================================
def run_eager_pipeline(log_path: Path) -> BattleResult:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()

    # 致命点 1：把整个文件的每一行一次性塞进一个超大 list[str]
    with log_path.open("r", encoding="utf-8") as handle:
        raw_lines = handle.readlines()

    # 致命点 2：把解析后的全部对象再囤进第二个超大 list[ParsedRecord]
    parsed_records = [rec for line in raw_lines if (rec := parse_line_fast(line)) is not None]

    # 致命点 3：再建第三个列表存错误记录
    error_records = [rec for rec in parsed_records if rec.status_code >= 400]

    status_counter: Counter[int] = Counter()
    max_error_latency = 0.0
    for rec in error_records:
        status_counter[rec.status_code] += 1
        if rec.latency_ms > max_error_latency:
            max_error_latency = rec.latency_ms

    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return BattleResult(
        error_count=len(error_records),
        max_error_latency_ms=max_error_latency,
        status_counts=dict(sorted(status_counter.items())),
        peak_memory_mb=peak_bytes / BYTES_PER_MB,
        elapsed_seconds=elapsed,
    )


# ==============================================================================
# 方案 B：工业级惰性流式管道（Lazy Generator Pipeline）—— 恒定 O(1) 内存
# ==============================================================================
def stage_read_lines(log_path: Path) -> Iterator[str]:
    """管道第 1 站：逐行从磁盘流式读取（文件对象本身就是惰性迭代器）。"""
    with log_path.open("r", encoding="utf-8") as handle:
        yield from handle


def stage_parse_records(lines: Iterable[str]) -> Iterator[ParsedRecord]:
    """管道第 2 站：来一行、解析一行、立刻吐给下一站，绝不囤货。"""
    for line in lines:
        rec = parse_line_fast(line)
        if rec is not None:
            yield rec


def stage_filter_errors(records: Iterable[ParsedRecord]) -> Iterator[ParsedRecord]:
    """管道第 3 站：只放行 4xx/5xx 异常请求，其余对象即刻被引用计数回收。"""
    for rec in records:
        if rec.status_code >= 400:
            yield rec


def run_lazy_pipeline(log_path: Path) -> BattleResult:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()

    # 像搭乐高一样拼装 3 层生成器管道：下面这 3 行几乎瞬间完成，0 磁盘读取！
    lines = stage_read_lines(log_path)
    records = stage_parse_records(lines)
    errors = stage_filter_errors(records)

    # 只有当 for 循环开始“拉取”时，数据才像流水一样逐条穿过整条管道
    status_counter: Counter[int] = Counter()
    error_count = 0
    max_error_latency = 0.0
    for rec in errors:
        error_count += 1
        status_counter[rec.status_code] += 1
        if rec.latency_ms > max_error_latency:
            max_error_latency = rec.latency_ms

    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return BattleResult(
        error_count=error_count,
        max_error_latency_ms=max_error_latency,
        status_counts=dict(sorted(status_counter.items())),
        peak_memory_mb=peak_bytes / BYTES_PER_MB,
        elapsed_seconds=elapsed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="M03-L01 内存对决：readlines() vs yield 流式管道")
    parser.add_argument(
        "--size-mb",
        type=int,
        default=80,
        help="生成的测试日志文件体积（MB），默认 80 MB；可传 500 体验 500 MB 极限压测",
    )
    args = parser.parse_args()
    if args.size_mb <= 0:
        raise SystemExit("--size-mb 必须为正整数")

    with tempfile.TemporaryDirectory(prefix="m03_l01_battle_") as tmp_dir:
        log_path = Path(tmp_dir) / f"synthetic_{args.size_mb}mb.log"
        print(f"[准备中] 正在生成约 {args.size_mb} MB 的模拟访问日志文件...")
        gen_t0 = time.perf_counter()
        total_lines, actual_mb = generate_synthetic_log(log_path, args.size_mb)
        print(
            f"[就绪]   已生成 {actual_mb:.1f} MB（共 {total_lines:,} 行），"
            f"耗时 {time.perf_counter() - gen_t0:.2f} s\n"
        )

        print(">>> 第 1 轮：运行方案 A（天真全量 readlines + list 列表囤货）...")
        eager_res = run_eager_pipeline(log_path)

        print(">>> 第 2 轮：运行方案 B（工业级 yield 惰性流式管道）...")
        lazy_res = run_lazy_pipeline(log_path)

    # 校验两种方案的计算结果必须 100% 字节级一致
    assert eager_res.error_count == lazy_res.error_count
    assert eager_res.max_error_latency_ms == lazy_res.max_error_latency_ms
    assert eager_res.status_counts == lazy_res.status_counts

    ratio = eager_res.peak_memory_mb / max(lazy_res.peak_memory_mb, 1e-6)

    print("\n" + "=" * 72)
    print(f" 性能与内存对决报告（测试日志体积：{actual_mb:.1f} MB / {total_lines:,} 行）")
    print("=" * 72)
    print(f"{'指标':<24} | {'方案 A (全量 readlines)':>20} | {'方案 B (yield 流式)':>20}")
    print("-" * 72)
    print(f"{'峰值内存 (Peak RAM)':<22} | {eager_res.peak_memory_mb:>17.2f} MB | {lazy_res.peak_memory_mb:>17.4f} MB")
    print(f"{'处理耗时 (Elapsed)':<22} | {eager_res.elapsed_seconds:>18.2f} s | {lazy_res.elapsed_seconds:>18.2f} s")
    print(f"{'统计异常请求数':<21} | {eager_res.error_count:>20,} | {lazy_res.error_count:>20,}")
    print(f"{'最大异常耗时 (ms)':<21} | {eager_res.max_error_latency_ms:>20.2f} | {lazy_res.max_error_latency_ms:>20.2f}")
    print("-" * 72)
    print(f"结论：流式管道结果 100% 一致，峰值内存狂降 {ratio:,.0f} 倍！（临时文件已自动清理）")


if __name__ == "__main__":
    main()
