"""P1-log-inspector：命令行日志分析与异常诊断引擎（基础版）。"""

from __future__ import annotations

from log_inspector.analyzer import analyze_entries, calculate_percentile
from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry
from log_inspector.parser import parse_log_file, parse_log_line
from log_inspector.reporter import render_json, render_markdown

__version__ = "0.1.0"

__all__ = [
    "AnalysisReport",
    "EndpointStat",
    "IpErrorStat",
    "LogEntry",
    "__version__",
    "analyze_entries",
    "calculate_percentile",
    "parse_log_file",
    "parse_log_line",
    "render_json",
    "render_markdown",
]
