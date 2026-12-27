"""P3-flash-commerce 生产级可观测性核心模块（Metrics + OpenTelemetry Tracing + Logs 联动）。

路径：projects/p3_flash_commerce/src/flash_commerce/core/observability.py
设计要点：
  1. Prometheus 四大黄金信号（Traffic / Errors / Latency / Saturation）：
     - 优先使用官方 prometheus_client，并自动识别 PROMETHEUS_MULTIPROC_DIR 支持 Gunicorn 多 Worker 精准聚合；
     - 未安装 prometheus_client 的极简测试环境下自动回退为同构纯 Python OpenMetrics 渲染器，零破坏！
  2. OpenTelemetry 自动 + 手动分布式链路追踪（OTLP HTTP -> Jaeger）：
     - 仅当 OTEL_ENABLED=true 且安装 SDK 时激活，避免本地单元测试产生外联噪声；
     - 自动挂载 FastAPI、SQLAlchemy 引擎与 Redis 埋点，并向 structlog 日志与响应头透出 trace_id / span_id！
"""

from __future__ import annotations

import os
import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from flash_commerce.core.config import Settings

LATENCY_BUCKETS: tuple[float, ...] = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
PROMETHEUS_TEXT_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

try:
    from prometheus_client import (  # type: ignore[import-not-found]
        CONTENT_TYPE_LATEST,
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
        multiprocess,
    )

    _HAS_PROMETHEUS = True
except ImportError:
    _HAS_PROMETHEUS = False

try:
    from opentelemetry import trace as _otel_trace  # type: ignore[import-not-found]
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-not-found]
        OTLPSpanExporter,
    )
    from opentelemetry.instrumentation.fastapi import (  # type: ignore[import-not-found]
        FastAPIInstrumentor,
    )
    from opentelemetry.instrumentation.redis import (  # type: ignore[import-not-found]
        RedisInstrumentor,
    )
    from opentelemetry.instrumentation.sqlalchemy import (  # type: ignore[import-not-found]
        SQLAlchemyInstrumentor,
    )
    from opentelemetry.sdk.resources import Resource  # type: ignore[import-not-found]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-not-found]
    from opentelemetry.sdk.trace.export import BatchSpanProcessor  # type: ignore[import-not-found]

    _HAS_OTEL = True
except ImportError:
    _HAS_OTEL = False


class _FallbackMetricsStore:
    """未安装 prometheus_client 时的线程安全同构 OpenMetrics 兜底采集器。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._req_total: dict[tuple[str, str, str], int] = defaultdict(int)
        self._in_flight: dict[str, int] = defaultdict(int)
        self._dur_buckets: dict[tuple[str, str, float], int] = defaultdict(int)
        self._dur_sum: dict[tuple[str, str], float] = defaultdict(float)
        self._dur_count: dict[tuple[str, str], int] = defaultdict(int)

    def inc_in_flight(self, route: str) -> None:
        with self._lock:
            self._in_flight[route] += 1

    def dec_in_flight(self, route: str) -> None:
        with self._lock:
            self._in_flight[route] = max(0, self._in_flight[route] - 1)

    def record_request(self, method: str, route: str, status_code: int, duration_sec: float) -> None:
        with self._lock:
            self._req_total[(method, route, str(status_code))] += 1
            self._dur_sum[(method, route)] += duration_sec
            self._dur_count[(method, route)] += 1
            for bound in LATENCY_BUCKETS:
                if duration_sec <= bound:
                    self._dur_buckets[(method, route, bound)] += 1

    def render(self) -> tuple[bytes, str]:
        lines: list[str] = [
            "# HELP p3_http_requests_total Total HTTP requests by method, route template, and status code",
            "# TYPE p3_http_requests_total counter",
        ]
        with self._lock:
            for (method, route, code), val in sorted(self._req_total.items()):
                lines.append(
                    f'p3_http_requests_total{{method="{method}",route="{route}",status_code="{code}"}} {val}'
                )
            lines.append("# HELP p3_http_requests_in_flight Current in-flight HTTP requests (Saturation)")
            lines.append("# TYPE p3_http_requests_in_flight gauge")
            for route, val in sorted(self._in_flight.items()):
                lines.append(f'p3_http_requests_in_flight{{route="{route}"}} {val}')
            lines.append("# HELP p3_http_request_duration_seconds HTTP request latency histogram")
            lines.append("# TYPE p3_http_request_duration_seconds histogram")
            for (method, route), count in sorted(self._dur_count.items()):
                for bound in LATENCY_BUCKETS:
                    b_val = self._dur_buckets.get((method, route, bound), 0)
                    lines.append(
                        f'p3_http_request_duration_seconds_bucket{{le="{bound}",method="{method}",route="{route}"}} {b_val}'
                    )
                lines.append(
                    f'p3_http_request_duration_seconds_bucket{{le="+Inf",method="{method}",route="{route}"}} {count}'
                )
                lines.append(
                    f'p3_http_request_duration_seconds_sum{{method="{method}",route="{route}"}} {self._dur_sum[(method, route)]:.6f}'
                )
                lines.append(
                    f'p3_http_request_duration_seconds_count{{method="{method}",route="{route}"}} {count}'
                )
        return ("\n".join(lines) + "\n").encode("utf-8"), PROMETHEUS_TEXT_CONTENT_TYPE


_FALLBACK_STORE = _FallbackMetricsStore()

if _HAS_PROMETHEUS:
    _multiproc_dir = os.getenv("PROMETHEUS_MULTIPROC_DIR")
    if _multiproc_dir:
        Path(_multiproc_dir).mkdir(parents=True, exist_ok=True)

    _P3_HTTP_REQUESTS_TOTAL = Counter(
        "p3_http_requests_total",
        "Total HTTP requests by method, route template, and status code",
        ["method", "route", "status_code"],
    )
    _P3_HTTP_REQUEST_DURATION = Histogram(
        "p3_http_request_duration_seconds",
        "HTTP request latency histogram in seconds (for P50/P95/P99 PromQL)",
        ["method", "route"],
        buckets=LATENCY_BUCKETS,
    )
    _P3_HTTP_IN_FLIGHT = Gauge(
        "p3_http_requests_in_flight",
        "Current in-flight HTTP requests (Saturation Golden Signal)",
        ["route"],
        multiprocess_mode="livesum",
    )


def inc_in_flight(route: str) -> None:
    if _HAS_PROMETHEUS:
        _P3_HTTP_IN_FLIGHT.labels(route=route).inc()
    else:
        _FALLBACK_STORE.inc_in_flight(route)


def dec_in_flight(route: str) -> None:
    if _HAS_PROMETHEUS:
        _P3_HTTP_IN_FLIGHT.labels(route=route).dec()
    else:
        _FALLBACK_STORE.dec_in_flight(route)


def observe_http_request(method: str, route: str, status_code: int, duration_sec: float) -> None:
    if _HAS_PROMETHEUS:
        _P3_HTTP_REQUESTS_TOTAL.labels(
            method=method,
            route=route,
            status_code=str(status_code),
        ).inc()
        _P3_HTTP_REQUEST_DURATION.labels(method=method, route=route).observe(duration_sec)
    else:
        _FALLBACK_STORE.record_request(method, route, status_code, duration_sec)


def render_prometheus_metrics() -> tuple[bytes, str]:
    """渲染 Prometheus 文本抓取格式（自动适配 Gunicorn 多 Worker 聚合模式）。"""
    if not _HAS_PROMETHEUS:
        return _FALLBACK_STORE.render()

    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry), CONTENT_TYPE_LATEST
    return generate_latest(), CONTENT_TYPE_LATEST


_OTEL_INITIALIZED = False
_REDIS_INSTRUMENTED = False


def configure_tracing(settings: Settings, application: FastAPI) -> bool:
    """按配置初始化 OpenTelemetry OTLP 链路追踪与 FastAPI/Redis 自动埋点。"""
    global _OTEL_INITIALIZED, _REDIS_INSTRUMENTED

    if not settings.otel_enabled or not _HAS_OTEL:
        return False

    if not _OTEL_INITIALIZED:
        resource = Resource.create(
            {
                "service.name": settings.otel_service_name,
                "service.version": "3.2.0",
                "deployment.environment": settings.app_env,
                "service.instance.id": os.getenv("INSTANCE_NAME", "local"),
            }
        )
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint),
                schedule_delay_millis=1000,
            )
        )
        _otel_trace.set_tracer_provider(provider)
        _OTEL_INITIALIZED = True

    if not _REDIS_INSTRUMENTED:
        RedisInstrumentor().instrument()
        _REDIS_INSTRUMENTED = True

    FastAPIInstrumentor.instrument_app(
        application,
        excluded_urls="/metrics,/health,/healthz,/readyz",
    )
    return True


def instrument_sqlalchemy_engine(settings: Settings, async_engine: Any) -> bool:
    """为 SQLAlchemy 2.0 异步引擎挂载自动 SQL 链路埋点（在 Jaeger 中展示每条 SQL 耗时）。"""
    if not settings.otel_enabled or not _HAS_OTEL:
        return False
    sync_engine = getattr(async_engine, "sync_engine", None)
    if sync_engine is None:
        return False
    SQLAlchemyInstrumentor().instrument(engine=sync_engine)
    return True


def get_current_trace_ids() -> tuple[str, str]:
    """提取当前活跃 OpenTelemetry Span 的 (trace_id, span_id)，未激活时返回 ('-', '-')。"""
    if not _HAS_OTEL:
        return "-", "-"
    span_ctx = _otel_trace.get_current_span().get_span_context()
    if span_ctx and span_ctx.is_valid:
        return f"{span_ctx.trace_id:032x}", f"{span_ctx.span_id:016x}"
    return "-", "-"


@contextmanager
def start_span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
    """安全创建自定义业务 Span（未安装/未启用 OTel 时零开销透传）。"""
    if not _HAS_OTEL or not _OTEL_INITIALIZED:
        yield None
        return
    tracer = _otel_trace.get_tracer("flash_commerce")
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, val in attributes.items():
                span.set_attribute(key, val)
        yield span
