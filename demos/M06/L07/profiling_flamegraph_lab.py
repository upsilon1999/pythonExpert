r"""M06-L07 L3 性能剖析与内存泄漏排障实验室：cProfile + SVG 火焰图 + tracemalloc 快照对比。

路径：demos/M06/L07/profiling_flamegraph_lab.py
运行命令（Windows 11 PowerShell，零第三方依赖，直接运行！）：
    cd E:\workspace\pythonExpert\demos\M06\L07
    python .\profiling_flamegraph_lab.py

可选使用 py-spy 对本脚本实时采样生成外部火焰图（需 pip install py-spy）：
    py-spy record -o flamegraph_pyspy.svg -- python .\profiling_flamegraph_lab.py --pyspy-target
"""

from __future__ import annotations

import argparse
import cProfile
import gc
import html
import io
import pstats
import re
import time
import tracemalloc
from pathlib import Path
from typing import Any

# ==============================================================================
# 实验 1：故意埋雷的 CPU 热点函数 vs 优化后版本（cProfile + SVG 火焰图定位）
# ==============================================================================

# 模拟 1500 条热销商品与 1500 条用户订单数据
CATALOG_SKUS = [f"SKU-GPU-{i:05d}" for i in range(1500)]
VIP_WHITELIST = [f"user_{i:05d}@shop.com" for i in range(1200)]


def _slow_validate_email_regex(email: str) -> bool:
    """【CPU 暗雷 #1】每次循环都现场编译正则 + 线性扫描大列表 O(N)！"""
    # 反模式：把 re.compile 写在高频热循环内部，且在 list 上做 O(N) 线性查找
    pattern = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
    if not pattern.match(email):
        return False
    return email in VIP_WHITELIST


def _slow_match_sku_discount(sku: str) -> float:
    """【CPU 暗雷 #2】O(N) 线性搜索 + 冗余字符串拼接校验。"""
    normalized = "".join(ch.upper() for ch in sku.strip())
    for idx, candidate in enumerate(CATALOG_SKUS):
        if candidate == normalized:
            return 0.85 if idx % 2 == 0 else 0.95
    return 1.0


def run_slow_order_pricing_batch(orders: list[tuple[str, str]]) -> float:
    """故意埋雷的慢速批量算价入口（O(M × N) 嵌套扫描 + 重复正则编译）。"""
    total = 0.0
    for email, sku in orders:
        is_vip = _slow_validate_email_regex(email)
        discount = _slow_match_sku_discount(sku)
        total += 100.0 * discount * (0.9 if is_vip else 1.0)
    return total


# --- 优化后版本：预编译正则 + 哈希集合/字典 O(1) 查表 ---
_EMAIL_PATTERN_COMPILED = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
_VIP_SET = set(VIP_WHITELIST)
_SKU_DISCOUNT_MAP = {sku: (0.85 if idx % 2 == 0 else 0.95) for idx, sku in enumerate(CATALOG_SKUS)}


def run_fast_order_pricing_batch(orders: list[tuple[str, str]]) -> float:
    """火焰图定位优化后的高速版本（O(1) 哈希查找 + 预编译正则）。"""
    total = 0.0
    for email, sku in orders:
        is_vip = bool(_EMAIL_PATTERN_COMPILED.match(email)) and (email in _VIP_SET)
        discount = _SKU_DISCOUNT_MAP.get(sku.strip().upper(), 1.0)
        total += 100.0 * discount * (0.9 if is_vip else 1.0)
    return total


def export_simple_flamegraph_svg(stats: pstats.Stats, output_path: Path) -> None:
    """将 cProfile 函数累计耗时数据渲染为可直接用浏览器打开的水平火焰条形图 SVG。

    注：生产中可直接用 `py-spy record -o flamegraph.svg --pid <PID>` 对线上进程零侵入采样；
    此处内置零依赖 SVG 渲染器，确保纯标准库也能立即生成直观的可视化热点火焰图！
    """
    rows: list[tuple[str, float, float, int]] = []
    for (filename, lineno, func_name), (_cc, nc, tt, ct, _callers) in stats.stats.items():
        if Path(filename).name == Path(__file__).name or "re" in filename:
            label = f"{Path(filename).name}:{lineno} {func_name}()"
            rows.append((label, ct * 1000.0, tt * 1000.0, nc))

    rows.sort(key=lambda r: r[1], reverse=True)
    top_rows = rows[:10]
    max_ms = max((r[1] for r in top_rows), default=1.0)

    width = 960
    bar_h = 30
    gap = 8
    height = 90 + len(top_rows) * (bar_h + gap)
    palette = ["#d9480f", "#e8590c", "#f76707", "#fd7e14", "#ff922b", "#ffa94d", "#ffc078"]

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#111827"/>',
        '<text x="20" y="34" fill="#f9fafb" font-family="Segoe UI, sans-serif" font-size="18" font-weight="bold">'
        "M06-L07 CPU Profiling Flame View (Sorted by Cumulative Time - Wider = Hotter!)</text>",
        '<text x="20" y="56" fill="#9ca3af" font-family="Segoe UI, sans-serif" font-size="12">'
        "Tip: Width represents cumulative CPU ms. Look for the widest plateau bar to spot the real bottleneck!</text>",
    ]

    for idx, (label, cum_ms, self_ms, calls) in enumerate(top_rows):
        y = 75 + idx * (bar_h + gap)
        bar_w = max(8.0, (cum_ms / max_ms) * (width - 40))
        color = palette[min(idx, len(palette) - 1)]
        text = html.escape(f"{label}  | cum={cum_ms:.1f}ms  self={self_ms:.1f}ms  calls={calls}")
        svg_lines.append(
            f'<rect x="20" y="{y}" width="{bar_w:.1f}" height="{bar_h}" rx="4" fill="{color}"/>'
        )
        svg_lines.append(
            f'<text x="28" y="{y + 20}" fill="#ffffff" font-family="Consolas, monospace" font-size="12">{text}</text>'
        )

    svg_lines.append("</svg>")
    output_path.write_text("\n".join(svg_lines), encoding="utf-8")


# ==============================================================================
# 实验 2：隐蔽内存泄漏（无上限全局审计缓存）+ tracemalloc 快照精准定位行号
# ==============================================================================

_LEAKY_AUDIT_CACHE: list[dict[str, Any]] = []  # 暗雷：只进不出、无 TTL、无 LRU 上限！


def process_request_with_memory_leak(batch_id: int) -> None:
    """模拟每次请求都把 4KB 独立请求快照塞进全局列表且永不清理的典型内存泄漏。"""
    # 注意：构造每条不同的动态字符串（避免 CPython 编译期常量折叠复用同一对象）
    payload_copy = f"req-{batch_id:06d}-" + ("X" * 4080)
    _LEAKY_AUDIT_CACHE.append({"batch_id": batch_id, "raw_body": payload_copy})


def run_memory_leak_diagnosis() -> None:
    print("\n" + "=" * 76)
    print("[实验 2] 内存泄漏排障：使用 tracemalloc 对比两次内存快照精准定位泄漏行号")
    print("=" * 76)

    _LEAKY_AUDIT_CACHE.clear()
    gc.collect()
    tracemalloc.start(10)

    # 预热 50 次请求后拍下基准快照 1
    for i in range(50):
        process_request_with_memory_leak(i)
    snap_before = tracemalloc.take_snapshot()

    # 模拟线上持续运行新增 600 次请求后拍下快照 2
    for i in range(50, 650):
        process_request_with_memory_leak(i)
    snap_after = tracemalloc.take_snapshot()

    diffs = snap_after.compare_to(snap_before, "lineno")
    current_kb, peak_kb = (v / 1024.0 for v in tracemalloc.get_traced_memory())
    tracemalloc.stop()

    print(f"  -> 当前追踪内存：{current_kb:.1f} KiB | 峰值：{peak_kb:.1f} KiB")
    print("  -> 快照对比 Top 3 内存增长热点（一眼锁定具体文件与行号！）：")
    for rank, stat in enumerate(diffs[:3], start=1):
        print(f"     #{rank} {stat}")

    top_diff_text = str(diffs[0])
    assert Path(__file__).name in top_diff_text, f"未定位到本文件泄漏点：{top_diff_text}"
    assert diffs[0].size_diff > 2_000_000, f"预期增长 > 2MB，实际 {diffs[0].size_diff} bytes"
    _LEAKY_AUDIT_CACHE.clear()
    print("  ✅ [通过] tracemalloc 快照精准锁定全局缓存只增不减的泄漏源码行！（解法：改用 functools.lru_cache / collections.deque(maxlen=N) 或 Redis TTL）")


def run_cpu_profiling_lab() -> None:
    print("=" * 76)
    print("[实验 1] CPU 性能剖析：cProfile + 火焰图定位 O(M×N) 热点并实测优化提速")
    print("=" * 76)

    orders = [(f"user_{i % 1500:05d}@shop.com", f"sku-gpu-{i % 1500:05d}") for i in range(2500)]

    # 1. 对慢版本开启 cProfile 采样剖析
    profiler = cProfile.Profile()
    t0 = time.perf_counter()
    profiler.enable()
    slow_total = run_slow_order_pricing_batch(orders)
    profiler.disable()
    slow_ms = (time.perf_counter() - t0) * 1000.0

    # 2. 打印 Top 6 累计耗时热点（cumtime）
    buf = io.StringIO()
    stats = pstats.Stats(profiler, stream=buf).sort_stats("cumtime")
    stats.print_stats(6)
    print(f"  -> 优化前（慢版本）耗时：{slow_ms:.2f} ms | 订单总额：{slow_total:.2f}")
    print("  -> cProfile 热点函数排行（前 6 项）：")
    for line in buf.getvalue().splitlines()[4:13]:
        if line.strip():
            print(f"     {line}")

    # 3. 导出 SVG 火焰图（文件名符合 .gitignore 中的 flamegraph*.svg，不污染 Git 仓库！）
    svg_path = Path(__file__).resolve().parent / "flamegraph_cpu_hotspots.svg"
    export_simple_flamegraph_svg(stats, svg_path)
    print(f"  -> 已生成可视化 CPU 火焰图：{svg_path}（可直接拖进 Edge/Chrome 浏览器查看！）")

    # 4. 运行优化后版本对比耗时与结果等价性
    t1 = time.perf_counter()
    fast_total = run_fast_order_pricing_batch(orders)
    fast_ms = (time.perf_counter() - t1) * 1000.0
    speedup = slow_ms / max(fast_ms, 0.001)

    assert abs(slow_total - fast_total) < 1e-6, "优化前后计算结果不一致！"
    print(f"  -> 优化后（快版本）耗时：{fast_ms:.2f} ms | 订单总额：{fast_total:.2f}")
    print(f"  ✅ [通过] 性能提速 {speedup:.1f}x（从 {slow_ms:.1f}ms 压至 {fast_ms:.2f}ms，计算结果 100% 等价）！")
    assert speedup > 10.0, f"提速倍数低于预期：{speedup:.1f}x"


def main() -> int:
    parser = argparse.ArgumentParser(description="M06-L07 CPU 火焰图与 tracemalloc 内存泄漏排障实验室")
    parser.add_argument(
        "--pyspy-target",
        action="store_true",
        help="循环运行慢函数约 3 秒，便于用 py-spy record -o flamegraph_pyspy.svg -- python ... 外部采样",
    )
    args = parser.parse_args()

    if args.pyspy_target:
        orders = [(f"user_{i % 1500:05d}@shop.com", f"sku-gpu-{i % 1500:05d}") for i in range(2500)]
        for _ in range(8):
            run_slow_order_pricing_batch(orders)
        return 0

    run_cpu_profiling_lab()
    run_memory_leak_diagnosis()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
