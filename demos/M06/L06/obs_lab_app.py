"""M06-L06 L3 可观测性全景实验室：Metrics + Logs + Tracing 三大支柱联动与慢查询排障。

路径：demos/M06/L06/obs_lab_app.py
核心演示：
  1. Metrics（Prometheus 四大黄金信号）：Counter(流量/错误) + Histogram(P50/P95/P99 延迟) + Gauge(在途并发饱和度)；
     并采用路由模板 route.path 替代原始 URL 防高基数（Cardinality Explosion）打爆内存！
  2. Tracing（OpenTelemetry -> Jaeger OTLP HTTP）：手动 + 自动嵌套 Span，
     直观展现 FastAPI -> Redis -> PostgreSQL 每一段耗时，一秒揪出 slow_db=1 注入的隐蔽慢查询！
  3. Logs（JSON 结构化日志）：每条日志自动附带 trace_id 与 span_id，实现 Logs <-> Traces 一键联动！
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import sys
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# -------------------- 1. 初始化 OpenTelemetry Tracing --------------------
SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "m06-l06-obs-lab")
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://jaeger:4318/v1/traces")

resource = Resource.create({"service.name": SERVICE_NAME, "service.version": "1.0.0"})
tracer_provider = TracerProvider(resource=resource)
tracer_provider.add_span_processor(
    BatchSpanProcessor(
        OTLPSpanExporter(endpoint=OTLP_ENDPOINT),
        schedule_delay_millis=500,  # 实验环境加速上报，方便 1 秒内在 Jaeger 看到
    )
)
trace.set_tracer_provider(tracer_provider)
tracer = trace.get_tracer("m06.l06.obs_lab")

# -------------------- 2. 初始化 Prometheus 四大黄金信号指标 --------------------
HTTP_REQUESTS_TOTAL = Counter(
    "lab_http_requests_total",
    "HTTP 请求总次数（黄金信号：Traffic 与 Errors）",
    ["method", "route", "status_code"],
)
HTTP_REQUEST_DURATION = Histogram(
    "lab_http_request_duration_seconds",
    "HTTP 请求耗时分布（黄金信号：Latency，用于 PromQL 计算 P50/P95/P99）",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
HTTP_IN_FLIGHT = Gauge(
    "lab_http_requests_in_flight",
    "当前正在处理的在途并发请求数（黄金信号：Saturation）",
)

# -------------------- 3. JSON 结构化日志（自动绑定 trace_id / span_id）----------
logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
logger = logging.getLogger("m06.l06.obs_lab")


def log_json(event: str, **fields: Any) -> None:
    span_ctx = trace.get_current_span().get_span_context()
    trace_id = f"{span_ctx.trace_id:032x}" if span_ctx.is_valid else "-"
    span_id = f"{span_ctx.span_id:016x}" if span_ctx.is_valid else "-"
    payload = {
        "service": SERVICE_NAME,
        "event": event,
        "trace_id": trace_id,
        "span_id": span_id,
        **fields,
    }
    logger.info(json.dumps(payload, ensure_ascii=False))


# -------------------- 4. FastAPI 应用与黄金信号采集中间件 --------------------
app = FastAPI(title="M06-L06 Observability Pillars Lab", version="1.0.0")
FastAPIInstrumentor.instrument_app(app, excluded_urls="/metrics,/healthz")


@app.middleware("http")
async def golden_signals_middleware(request: Request, call_next: Any) -> Response:
    if request.url.path == "/metrics":
        return await call_next(request)

    t0 = time.perf_counter()
    # 注意：进入 call_next 之前 FastAPI 尚未解析路由模板，因此 in_flight 不带原始 URL 标签（严防高基数！）
    HTTP_IN_FLIGHT.inc()
    status_code = 500
    try:
        response: Response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        elapsed = time.perf_counter() - t0
        HTTP_IN_FLIGHT.dec()
        resolved_route = getattr(request.scope.get("route"), "path", request.url.path)
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            route=resolved_route,
            status_code=str(status_code),
        ).inc()
        HTTP_REQUEST_DURATION.labels(
            method=request.method,
            route=resolved_route,
        ).observe(elapsed)

        span_ctx = trace.get_current_span().get_span_context()
        trace_id = f"{span_ctx.trace_id:032x}" if span_ctx.is_valid else "-"
        if "response" in locals():
            response.headers["X-Trace-ID"] = trace_id
        log_json(
            "http.request.completed",
            method=request.method,
            route=resolved_route,
            status_code=status_code,
            duration_ms=round(elapsed * 1000, 2),
        )


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "alive", "service": SERVICE_NAME}


@app.get("/metrics")
async def metrics() -> Response:
    """Prometheus 标准抓取端点（OpenMetrics / Text Exposition 格式）。"""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/items/{item_id}")
async def get_item_detail(item_id: int, slow_db: int = 0, fail: int = 0) -> dict[str, Any]:
    """模拟电商商品详情/下单链路：FastAPI -> Redis 缓存 -> PostgreSQL 查询。

    参数说明：
      - slow_db=0（默认）：正常走索引，Redis ~3ms + PG ~10ms；
      - slow_db=1：人为注入隐蔽慢查询（全表扫描 350ms），在 Jaeger 瀑布图中一秒现形！
      - fail=1：模拟下游故障抛出 HTTP 500，用于在 Prometheus/Grafana 观测错误率告警！
    """
    if fail:
        with tracer.start_as_current_span("payment.gateway.charge") as span:
            span.set_attribute("error", True)
            span.set_attribute("payment.provider", "mock-pay")
            log_json("payment.gateway.error", item_id=item_id, reason="upstream timeout")
            raise HTTPException(status_code=500, detail="Simulated downstream payment error")

    # 子 Span 1：Redis 缓存与防刷探测（极快 ~3ms）
    with tracer.start_as_current_span("redis.get_product_cache") as redis_span:
        redis_span.set_attribute("db.system", "redis")
        redis_span.set_attribute("db.statement", f"GET p3:product:{item_id}")
        await asyncio.sleep(0.003 + random.uniform(0.0, 0.002))
        redis_span.set_attribute("cache.hit", False)

    # 子 Span 2：PostgreSQL 查询（正常 10ms vs 注入慢查询 350ms！）
    if slow_db:
        with tracer.start_as_current_span("postgres.query_unindexed_orders_slow") as pg_span:
            pg_span.set_attribute("db.system", "postgresql")
            pg_span.set_attribute(
                "db.statement",
                "SELECT * FROM orders WHERE lower(buyer_email) = $1 ORDER BY created_at DESC",
            )
            pg_span.set_attribute("db.scan_type", "Seq Scan (MISSING INDEX!)")
            await asyncio.sleep(0.35 + random.uniform(0.0, 0.03))
            log_json("db.slow_query.detected", item_id=item_id, query_ms=350)
    else:
        with tracer.start_as_current_span("postgres.select_product_by_pk") as pg_span:
            pg_span.set_attribute("db.system", "postgresql")
            pg_span.set_attribute("db.statement", "SELECT id, name, stock FROM products WHERE id = $1")
            pg_span.set_attribute("db.scan_type", "Index Scan")
            await asyncio.sleep(0.008 + random.uniform(0.0, 0.004))

    span_ctx = trace.get_current_span().get_span_context()
    return {
        "item_id": item_id,
        "slow_db": bool(slow_db),
        "trace_id": f"{span_ctx.trace_id:032x}" if span_ctx.is_valid else "-",
    }
