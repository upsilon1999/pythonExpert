"""领域数据模型：全部使用不可变、低内存开销的 @dataclass(frozen=True, slots=True)。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LogEntry:
    """单条合法访问日志记录。"""

    timestamp: str
    client_ip: str
    method: str
    path: str
    status_code: int
    latency_ms: float

    @property
    def is_error(self) -> bool:
        """HTTP 4xx / 5xx 均记为异常响应。"""
        return self.status_code >= 400


@dataclass(frozen=True, slots=True)
class EndpointStat:
    """单个接口路径（METHOD + PATH）的延迟聚合统计。"""

    endpoint: str
    count: int
    avg_latency_ms: float
    max_latency_ms: float


@dataclass(frozen=True, slots=True)
class IpErrorStat:
    """高频异常客户端 IP 统计。"""

    client_ip: str
    error_count: int


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    """日志诊断汇总报告。"""

    total_lines: int
    valid_requests: int
    malformed_lines: int
    error_requests: int
    error_rate_pct: float
    avg_latency_ms: float
    max_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    status_distribution: dict[int, int]
    top_slow_endpoints: tuple[EndpointStat, ...]
    top_error_ips: tuple[IpErrorStat, ...]
