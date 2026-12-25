"""命令行接口（CLI）入口（M03-L05 最终版 v1.0.0）：支持恒定内存流式与多进程分片加速。"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from log_inspector.analyzer import DEFAULT_PERCENTILE_SAMPLE_SIZE, analyze_log_file
from log_inspector.parallel import analyze_log_file_parallel
from log_inspector.reporter import render_json, render_markdown


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="log-inspector",
        description="P1-log-inspector v1.0：恒定内存流式 + 多进程分片加速日志诊断引擎",
    )
    parser.add_argument(
        "log_file",
        type=Path,
        help="待分析的访问日志文件路径",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=5,
        help="慢接口与异常 IP 榜单展示条数（默认：5）",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="输出报告格式（默认：markdown）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="可选：将报告写入指定文件路径（UTF-8 编码）；不传则打印到终端",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=DEFAULT_PERCENTILE_SAMPLE_SIZE,
        help=f"P95/P99 蓄水池最大样本数（默认：{DEFAULT_PERCENTILE_SAMPLE_SIZE}，保障大文件恒定内存）",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="并行工作进程数（默认：1 单核流式；处理百 MB / GB 级大日志建议设为 4）",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        if args.workers < 1:
            raise ValueError("workers 必须为正整数")
        if args.workers == 1:
            report = analyze_log_file(
                args.log_file,
                top_n=args.top,
                percentile_sample_size=args.sample_size,
            )
        else:
            report = analyze_log_file_parallel(
                args.log_file,
                workers=args.workers,
                top_n=args.top,
                percentile_sample_size=args.sample_size,
            )
    except (FileNotFoundError, ValueError) as err:
        print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    rendered = render_json(report) if args.format == "json" else render_markdown(report)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"[OK] 报告已写入: {args.output}")
    else:
        print(rendered, end="")

    return 0
