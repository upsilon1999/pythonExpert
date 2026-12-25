"""结构化报告渲染器：支持 Markdown 与 JSON 两种输出格式。"""

from __future__ import annotations

import json
from dataclasses import asdict

from log_inspector.models import AnalysisReport


def render_json(report: AnalysisReport) -> str:
    """将诊断报告序列化为带缩进、中文友好的 JSON 字符串。"""
    payload = asdict(report)
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_markdown(report: AnalysisReport) -> str:
    """将诊断报告渲染为清晰的 Markdown 运维诊断书。"""
    lines: list[str] = [
        "# 访问日志诊断报告（P1-log-inspector）",
        "",
        "## 1. 核心概览",
        "",
        "| 指标 | 数值 |",
        "| :--- | ---: |",
        f"| 非空日志总行数 | {report.total_lines} |",
        f"| 有效请求数 | {report.valid_requests} |",
        f"| 畸形日志行数 | {report.malformed_lines} |",
        f"| 异常请求数 (4xx/5xx) | {report.error_requests} |",
        f"| 异常率 | {report.error_rate_pct:.2f}% |",
        f"| 平均耗时 | {report.avg_latency_ms:.2f} ms |",
        f"| P95 耗时 | {report.p95_latency_ms:.2f} ms |",
        f"| P99 耗时 | {report.p99_latency_ms:.2f} ms |",
        f"| 最大耗时 | {report.max_latency_ms:.2f} ms |",
        "",
        "## 2. HTTP 状态码分布",
        "",
    ]

    if report.status_distribution:
        lines.extend(["| 状态码 | 请求次数 |", "| :---: | ---: |"])
        for code, count in report.status_distribution.items():
            lines.append(f"| {code} | {count} |")
    else:
        lines.append("_暂无有效请求记录_")

    lines.extend(["", "## 3. Top 慢接口排行", ""])
    if report.top_slow_endpoints:
        lines.extend(
            [
                "| 接口 | 调用次数 | 平均耗时 (ms) | 最大耗时 (ms) |",
                "| :--- | ---: | ---: | ---: |",
            ]
        )
        for item in report.top_slow_endpoints:
            lines.append(
                f"| `{item.endpoint}` | {item.count} | "
                f"{item.avg_latency_ms:.2f} | {item.max_latency_ms:.2f} |"
            )
    else:
        lines.append("_暂无接口耗时数据_")

    lines.extend(["", "## 4. 高频异常 IP 排行", ""])
    if report.top_error_ips:
        lines.extend(["| 客户端 IP | 异常次数 (4xx/5xx) |", "| :--- | ---: |"])
        for ip_stat in report.top_error_ips:
            lines.append(f"| `{ip_stat.client_ip}` | {ip_stat.error_count} |")
    else:
        lines.append("_未发现异常请求 IP_")

    return "\n".join(lines) + "\n"
