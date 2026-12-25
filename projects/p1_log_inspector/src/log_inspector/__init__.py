"""P1-log-inspector：命令行日志分析与异常诊断引擎（最终版 v1.0.0：流式 + 多进程加速）。"""

from __future__ import annotations

from log_inspector.analyzer import analyze_entries, analyze_log_file, calculate_percentile
from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry
from log_inspector.parallel import (
    ChunkPartialResult,
    analyze_log_file_parallel,
    compute_file_chunks,
    merge_partial_results,
)
from log_inspector.parser import ParseStats, iter_log_entries, parse_log_file, parse_log_line
from log_inspector.reporter import render_json, render_markdown

__version__ = "1.0.0"

__all__ = [
    "AnalysisReport",
    "ChunkPartialResult",
    "EndpointStat",
    "IpErrorStat",
    "LogEntry",
    "ParseStats",
    "__version__",
    "analyze_entries",
    "analyze_log_file",
    "analyze_log_file_parallel",
    "calculate_percentile",
    "compute_file_chunks",
    "iter_log_entries",
    "merge_partial_results",
    "parse_log_file",
    "parse_log_line",
    "render_json",
    "render_markdown",
]
