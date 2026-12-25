"""P1-log-inspector：命令行日志分析与异常诊断引擎（M03-L01 流式升级版）。"""

from __future__ import annotations

from log_inspector.analyzer import analyze_entries, analyze_log_file, calculate_percentile
from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry
from log_inspector.parser import ParseStats, iter_log_entries, parse_log_file, parse_log_line
from log_inspector.reporter import render_json, render_markdown

__version__ = "0.2.0"

__all__ = [
    "AnalysisReport",
    "EndpointStat",
    "IpErrorStat",
    "LogEntry",
    "ParseStats",
    "__version__",
    "analyze_entries",
    "analyze_log_file",
    "calculate_percentile",
    "iter_log_entries",
    "parse_log_file",
    "parse_log_line",
    "render_json",
    "render_markdown",
]
