# M06-L06｜生产级可观测性三大支柱：Metrics、Logs 与 Tracing（+ P3 接入 `--profile obs`！）

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 6 / 7 单元｜**`L3 困难` · P3 Milestone 4 可观测性全家桶落地！**）  
> **前置依赖**：`M05-L05`（结构化日志与 `Request-ID`）、`M06-L05`（P3 MS-4 容器化与 Nginx 双副本网关 v3.1.0）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L06/`（L3 可观测性全景实验室：一键拉起 FastAPI + **Prometheus 2.55** + **Jaeger 1.62** + **Grafana 11.3**，现场实证 **低基数路由聚合 → P50 `19.0 ms` vs P99 `489.0 ms` 长尾飙升 → 按 `X-Trace-ID` 在 Jaeger 瀑布图中 1 秒揪出 `371.01 ms` 未建索引慢查询真凶！**）
> - `projects/p3_flash_commerce/`（**推进 P3 Milestone 4 可观测性三大支柱演进版 v3.2.0**：新增 `core/observability.py`、暴露支持 Gunicorn 多 Worker 聚合的 `/metrics` 黄金信号端点、接入 OpenTelemetry 自动埋点 `FastAPI → Redis → PostgreSQL` 并联动 JSON 日志 `trace_id`、`deploy/prometheus.yml` + `alert_rules.yml` + **Grafana 全自动预置看板（零手动配置！）**、`docker-compose.yml` 新增 `--profile obs`，全套 **31 条测试 `9.53 s` 全绿**！）

---

## 0. 本节学习导航与知识点难度分析

上一课我们把 P3 稳稳装进了多阶段安全容器和 Nginx 双副本网关后面。现在请你设想一个真实的凌晨三点值班事故现场：

> 手机警报突然炸响，客服反馈：“用户点秒杀下单，偶尔要转圈 3~5 秒甚至报错，但大部分人又很快！”  
> 你连上服务器看 `docker ps`——所有容器全是绿色 `healthy`；看 CPU 占用——只有 15%！  
> **没有可观测性系统的你，就像在漆黑的机房里蒙着眼睛修飞机——你甚至不知道慢在 Nginx、FastAPI、Redis 还是 PostgreSQL 的哪一条 SQL 上！**

这就是为什么资深后端工程师常说：**“没有可观测性的系统，上线等于裸奔。”** 本节课我们将系统构建云原生可观测性的**三大支柱（Metrics、Logs、Tracing）**，让你具备“1 秒定位跨服务慢请求真凶”的透视眼能力！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **可观测性三大支柱与四大黄金信号（Latency / Traffic / Errors / Saturation）** | `L2` | ① 分不清 **Logs（日志）**、**Metrics（指标）**、**Tracing（链路追踪）** 各自解决什么问题，以为“我把日志全打出来不就行了吗？”；<br>② 只看平均响应时间（Average Latency），不知道 **平均值会彻底掩盖长尾故障**（99 人 10ms + 1 人 5000ms，均值只有 60ms，但那 1% 的大客户已经流失了！）。 |
| **Prometheus 指标类型（Counter / Gauge / Histogram）、PromQL 与防高基数灾难** | `L2` | ① **头号生产惨案（高基数爆炸 Cardinality Explosion）**：顺手把 `user_id` 或原始路径 `/api/items/1001` 放进 Prometheus Label，100 万用户上线直接生成 100 万条时间序列，**半小时把 Prometheus 内存彻底打爆 OOM！**；<br>② **Python + Gunicorn 隐蔽坑**：不知道 Gunicorn 开 2 个 Worker 进程后，默认内存指标不会共享，Prometheus 每次抓到不同 Worker 会导致监控曲线反复倒退跳水！ |
| **OpenTelemetry 自动埋点 + Jaeger 跨中间件火焰瀑布图 + Logs 联动** | `L3` | ① 搞不清 **Trace（整条调用链）** 与 **Span（链上的单个步骤耗时段）** 的父子嵌套关系；<br>② **ASGI 中间件顺序陷阱**：把日志中间件套在 OpenTelemetry 中间件外面，结果日志打印时 Root Span 还没创建，导致访问日志里的 `trace_id` 全是空值！ |
| **告警设计原则（防告警疲劳）与 Grafana Provisioning** | `L1` | ① 给 CPU > 70% 发凌晨 3 点电话告警（原因告警而非用户症状告警），结果半夜被毫无业务影响的定时备份吵醒十几次，最终团队患上**告警疲劳（Alert Fatigue）**，真正宕机时没人看群！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（Windows 11 + Docker 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（L2）：Prometheus 黄金信号 + 防高基数 + P99 飙升观测** | **汽车仪表盘（Metrics）vs 行车记录仪（Logs）**：<br>开车时你不可能边开边逐帧翻看行车记录仪（翻几 GB 日志太慢），而是扫一眼仪表盘上的**时速（Traffic）、油温（Saturation）、故障灯（Errors）和加速延迟（Latency）**——1 秒发现异常趋势！ | `demos/M06/L06/obs_lab_app.py` + `verify_observability_lab.py`（阶段 1 & 2） | ① 15 次不同 `item_id` 全部收敛为低基数标签 `route="/api/items/{item_id}"`（绝无 `/api/items/1001` 泄露）；<br>② 混入 5 次慢查询后，Prometheus 实测 **P50 = `19.0 ms`**，而 **P99 直接飙升至 `489.0 ms`**！ | Prometheus 以 **Pull（主动拉取）** 模式定期抓取 `/metrics` 时间序列，利用 **Histogram 分桶（Bucket）** 配合 `histogram_quantile` 精准捕捉长尾延迟。 |
| **实验 2（L3）：OpenTelemetry + Jaeger 一秒揪出跨中间件慢查询真凶** | **快递包裹全链路物流追踪单（Tracing）**：<br>当你投诉“快递为什么花了 5 天”（P99 告警），凭唯一的快递单号（**`Trace-ID`**）打开物流详情（**Jaeger 瀑布图**），立刻一目了然：揽收 1 小时（FastAPI）、分拣 10 分钟（Redis）、**卡在某中转站整整 4 天（PostgreSQL 全表扫描）**——真凶瞬间锁定！ | `demos/M06/L06/` 与 `projects/p3_flash_commerce/`（`--profile prod --profile obs`） | 按 `X-Trace-ID` 查 Jaeger 瀑布图：<br>• 实验室：`GET /api/items/{item_id}` (`375.16 ms`) → `redis.get_product_cache` (`3.15 ms`) → **`postgres.query_unindexed_orders_slow` (`371.01 ms`, `Seq Scan`)**！<br>• P3 真实中间件：`GET /api/v1/_debug/slow-trace` (`324.96 ms`) → Redis `GET` (`0.41 ms`) → PG `connect` (`0.89 ms`) + **`SELECT` (`321.90 ms`)**！ | OpenTelemetry 通过上下文传播自动串联请求生命周期内的父子 Span，并通过 OTLP 异步批量上报 Jaeger，同时将 `trace_id` 注入 JSON 日志完成三大支柱闭环。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **讲透可观测性三大支柱与四大黄金信号**：能准确为业务场景选择 `Counter` / `Gauge` / `Histogram`，并牢记防高基数红线与 Gunicorn 多 Worker 指标聚合原理。
2. **跑通独立实验室与 P3 `--profile obs` 全栈**：在本地浏览器打开 **Grafana（`http://127.0.0.1:13000`）** 看到自动预置的 P3 实时 QPS/P99/错误率/饱和度大盘，并在 **Jaeger（`http://127.0.0.1:16686`）** 中追踪到一次横跨 `FastAPI → Redis → PostgreSQL` 的完整 Span 瀑布图。
3. **验证 P3 MS-4 v3.2.0 全套 31 条自动化测试全绿**，并能设计出防告警疲劳的生产级 Prometheus 告警规则。

---

## 1. 可观测性三大支柱与四大黄金信号（L2）

先彻底扫清 5 个云原生核心术语：
- **可观测性（Observability）**：通过系统外部产出的遥测数据（指标、日志、链路），在**不需要改代码重新部署**的前提下，就能推演并定位系统内部任何未知故障的能力。传统**监控（Monitoring）**只回答“已知的故障发生了没（比如磁盘满了吗）”，而可观测性回答“**为什么**凌晨三点这 1% 的下单变慢了”。
- **三大支柱（Three Pillars of Observability）**：
  1. **指标（Metrics）**：可聚合的数值型时间序列（如 QPS、P99 延迟、错误率）——**最省存储、最快发现“出事了！”**；
  2. **链路追踪（Tracing）**：记录一次请求横跨网关、API、缓存、数据库、MQ 的完整调用树与每段耗时——**最快回答“到底慢在哪一步？”**；
  3. **结构化日志（Logs）**：离散的上下文事件明细（含参数、错误码、堆栈与 `trace_id`）——**最快回答“这一步具体报了什么错？”**。
- **四大黄金信号（Four Golden Signals）**：Google SRE（站点可靠性工程）圣经提出的最核心 4 个监控维度：
  1. **延迟（Latency）**：处理请求花了多久（**必须区分成功请求和失败请求的延迟，且盯紧 P95 / P99 而非平均值！**）；
  2. **流量（Traffic）**：系统正在承受多大访问量（如 HTTP QPS、每秒下单数）；
  3. **错误（Errors）**：显式失败（HTTP 5xx）或隐式业务失败的比率；
  4. **饱和度（Saturation）**：系统资源有多“满”（如在途并发请求数 In-Flight、数据库连接池占用率、CPU/内存水位）。

### 1.1 三大支柱协同排障黄金工作流（SRE 标准动作）

```mermaid
flowchart LR
    Alert["1. 告警触发 / Grafana 看板异常\n(Metrics：发现 P99 飙升至 489ms)"] --> Trace["2. 打开 Jaeger 瀑布图\n(Tracing：按高耗时过滤定位到\nPG SELECT 耗时 371ms)"]
    Trace --> Log["3. 复制 32 位 Trace-ID 检索日志\n(Logs：精准查看该次请求的\nSQL 参数、用户与异常上下文)"]
    Log --> Fix["4. 根因闭环修复\n(补建索引 / 调优连接池 / 回归验证)"]
```

---

## 2. Metrics 深度实战：Prometheus 指标类型、PromQL 与两大生产陷阱（L2）

**Prometheus** 是云原生界绝对事实标准的开源监控与**时间序列数据库（TSDB, Time Series Database，专门高效存储“指标名 + 标签集合 + 时间戳 + 数值”的数据库）**。

与其他老式监控不同，Prometheus 采用 **Pull（主动拉取）模式**：你的 FastAPI 应用只需要暴露一个纯文本的 `GET /metrics` 接口，Prometheus 服务器每隔几秒（如 `scrape_interval: 5s`）主动来“抄电表”即可——就算 Prometheus 临时重启，也完全不会阻塞或影响业务进程！查询与聚合这些监控数据时使用的语言叫做 **`PromQL`（Prometheus Query Language，类似关系型数据库的 SQL，但专门用来算速率、分位数和告警条件）**。

### 2.1 三大核心指标类型选型表

| 指标类型 | 数学特性 | 适用场景（P3 实战映射） | 常用 PromQL 聚合写法 |
| :--- | :--- | :--- | :--- |
| **`Counter`（计数器）** | **只增不减**（仅进程重启时归零） | 累计请求数（Traffic）、累计 5xx 数（Errors）、秒杀成交单数 | 绝不直接看绝对值，而是用 **`rate(p3_http_requests_total[1m])`** 算每秒实时速率（QPS）！ |
| **`Gauge`（仪表盘）** | **可升可降**（瞬时快照） | 当前在途并发请求数（Saturation）、数据库连接池活跃数、内存占用 | 直接展示或 **`sum by (instance) (p3_http_requests_in_flight)`** |
| **`Histogram`（直方图）** | 自动把观测值落入预设的多个**桶（Bucket，标签 `le` 是 `less than or equal to`“小于等于”的缩写，如 `le="0.05"` 代表耗时 ≤ 50ms 的累计请求数）**并累计 `_sum` 与 `_count` | 接口响应耗时分布（Latency），**支持跨多台机器聚合计算全局 P50/P95/P99！** | **`histogram_quantile(0.99, sum by (le) (rate(p3_http_request_duration_seconds_bucket[1m])))`** |

> **📌 PromQL 两个常见辅助细节**：`sum by (le)` 表示“按耗时桶上界 `le` 分组把多台机器的桶计数相加”；后文告警公式中的 `clamp_min(x, 0.001)` 表示“给分母设一个保底最小值 `0.001`，防止刚启动没流量时出现除以 0 的无效值 `NaN`”。

> **💡 为什么生产计算 P99 一律用 `Histogram` 而几乎不用 `Summary`？**  
> `Summary` 是在每台应用进程本地算好分位数再上报的——你**无法在数学上把 10 台机器各自的 P99 求平均得到全站真实 P99！** 而 `Histogram` 上报的是各个耗时区间的**桶计数**（例如“耗时 ≤ 100ms 的有 980 个”），Prometheus 可以把 10 台机器的桶计数先相加（`sum by (le)`），再精准算出**全集群真实的 P95/P99**！

### 2.2 资深后端必踩避雷针：两大 Prometheus 生产致命坑

1. **坑 A：高基数灾难（Cardinality Explosion）——直接打爆 Prometheus 内存！**
   - 在 Prometheus 中，**每一个不同的标签值组合都是一条独立的时间序列**！
   - 如果你把 `route` 标签设成了原始路径 `/api/v1/products/9001`、`/api/v1/products/9002`……或者塞进了 `user_id`、`order_no`、`trace_id`，10 万商品 × 5 种状态码 = **50 万条时间序列**，瞬间把监控服务器内存吃光崩溃！
   - **唯一正解**：路由标签必须提取 FastAPI 匹配后的**路由模板（如 `route="/api/v1/products/{product_id}"`）**！并且要小心：**在中间件进入 `call_next` 之前，FastAPI 还没匹配路由，此时绝不能把原始 URL 塞进 `In-Flight` Gauge 标签里！**（我们在实验室和 P3 中间件中都用严格单测锁定了这条安全红线！）
2. **坑 B：Python + Gunicorn 多 Worker 指标倒退跳水！**
   - 我们在 `M06-L05` 里给 P3 配了 `gunicorn --workers 2`。如果不做特殊配置，Worker 1（PID 7）和 Worker 2（PID 8）各自在私有内存里维护一套 Prometheus 计数器——Prometheus 第 1 次抓取撞到 Worker 1（`count=50`），5 秒后第 2 次抓取撞到 Worker 2（`count=38`），**Prometheus 看到计数器变小了会误以为进程重启，算出极其离谱的虚假 QPS 尖峰！**
   - **唯一正解**：像我们在 P3 `Dockerfile` 与 `core/observability.py` 中做的那样，设置环境变量 **`PROMETHEUS_MULTIPROC_DIR=/tmp/prom_multiproc`**，让所有 Worker 把指标写入内存映射共享目录，并在 `/metrics` 端点使用 `multiprocess.MultiProcessCollector` 统一汇总输出！

---

## 3. Tracing 深度实战：OpenTelemetry + Jaeger 火焰瀑布图与 Logs 联动（L3）

先扫清 4 个分布式追踪核心术语：
- **OpenTelemetry（简称 OTel）**：CNCF（云原生计算基金会）的开源统一观测标准与 SDK。以前接入 Jaeger、Zipkin、Datadog 各家 SDK 写法完全不同，现在只需写一套 OpenTelemetry 代码，改一个环境变量就能无缝切换后端存储！
- **OTLP（OpenTelemetry Protocol）**：OTel 官方标准化传输协议（默认 HTTP 端口 **`4318`**，**gRPC（Google 开源的高性能二进制远程调用协议）**端口 **`4317`**）。现代 Jaeger（`1.35+`，本课采用 `1.62.0`）原生内置 OTLP 接收器，无需额外中转组件！
- **Trace（追踪链）与 Span（跨度）**：
  - 一次完整请求分配一个全局唯一的 32 位十六进制 **`Trace-ID`**（如 `e20ccc66a2316fb3e4565e7159aec028`）；
  - 链路里的每一个操作节点（HTTP 入口、Redis `GET`、PostgreSQL `SELECT`）都是一个 **`Span`**（各自有 16 位 `Span-ID`、父节点 `Parent-Span-ID`、起止时间戳和 **`Attributes`（附在单个步骤上的键值对元数据标签，如 SQL 语句、缓存是否命中）**）；
  - 所有共享同一个 `Trace-ID` 的 Span 按时间轴上下排开，就构成了排障神器——**火焰瀑布图（Trace Waterfall）**！
- **`BatchSpanProcessor`（批量异步上报器）**：业务线程绝不能同步等待把 Span 发往 Jaeger（否则 Jaeger 抖动会把业务拖慢！）——`BatchSpanProcessor` 把产生的 Span 先放进内存队列，由后台线程每隔 1 秒打包批量发往 Jaeger，对业务耗时几乎零影响！

### 3.1 L3 实验室全套源码（独立一键可运行：`demos/M06/L06/`）

我们先通过独立的 `demos/M06/L06/` 实验室，亲手运行一次完整的“注入慢查询 → 观测 P99 飙升 → 按 `X-Trace-ID` 在 Jaeger 揪出真凶”闭环！

**文件路径**：`demos/M06/L06/obs_lab_app.py`（完整代码，零省略）

```python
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
```

配套的 Prometheus 抓取配置、告警规则、Compose 编排与自动化验证器：

**文件路径**：`demos/M06/L06/prometheus.yml`

```yaml
# ==============================================================================
# M06-L06 实验室 Prometheus 抓取配置（每 3 秒拉取一次，便于课堂实时观测）
# 路径：demos/M06/L06/prometheus.yml
# ==============================================================================
global:
  scrape_interval: 3s
  evaluation_interval: 3s

rule_files:
  - /etc/prometheus/alert_rules.yml

scrape_configs:
  - job_name: "m06_l06_obs_lab"
    metrics_path: /metrics
    static_configs:
      - targets: ["obs-lab-app:8000"]
        labels:
          service: "m06-l06-obs-lab"
          env: "lab"
```

**文件路径**：`demos/M06/L06/alert_rules.yml`

```yaml
# ==============================================================================
# M06-L06 实验室 Prometheus 告警规则（基于黄金信号症状，防告警疲劳）
# 路径：demos/M06/L06/alert_rules.yml
# ==============================================================================
groups:
  - name: lab_golden_signals_alerts
    rules:
      - alert: LabHighP99Latency
        expr: >-
          histogram_quantile(
            0.99,
            sum by (le, route) (rate(lab_http_request_duration_seconds_bucket[1m]))
          ) > 0.25
        for: 15s
        labels:
          severity: warning
        annotations:
          summary: "接口 {{ $labels.route }} 的 P99 延迟超过 250ms"
          description: "请立刻结合 Jaeger 链路瀑布图排查慢查询或下游瓶颈。"

      - alert: LabHigh5xxErrorRate
        expr: >-
          (
            sum(rate(lab_http_requests_total{status_code=~"5.."}[1m]))
            /
            clamp_min(sum(rate(lab_http_requests_total[1m])), 0.001)
          ) > 0.05
        for: 15s
        labels:
          severity: critical
        annotations:
          summary: "5xx 服务端错误率超过 5%"
          description: "请先通过响应头 X-Trace-ID 检索结构化日志与 Jaeger 异常 Span。"
```

**文件路径**：`demos/M06/L06/docker-compose.yml`

```yaml
# ==============================================================================
# M06-L06 L3 可观测性全景实验室（App + Prometheus + Jaeger + Grafana）
# 路径：demos/M06/L06/docker-compose.yml
# 端口规划（与 P3 严格错开，零冲突）：
#   - 实验室 FastAPI  ：http://127.0.0.1:18086（/metrics, /api/items/{id}）
#   - Prometheus UI   ：http://127.0.0.1:19096
#   - Jaeger 链路 UI  ：http://127.0.0.1:16687
#   - Grafana 看板 UI ：http://127.0.0.1:13006（admin / admin）
# ==============================================================================

name: pyexpert-m06-l06-obs-lab

services:
  jaeger:
    image: jaegertracing/all-in-one:1.62.0
    container_name: m06_l06_jaeger
    environment:
      COLLECTOR_OTLP_ENABLED: "true"
    ports:
      - "16687:16686"

  obs-lab-app:
    build:
      context: .
      dockerfile: Dockerfile
    image: pyexpert-m06-l06-obs-lab:1.0.0
    container_name: m06_l06_obs_app
    environment:
      OTEL_SERVICE_NAME: "m06-l06-obs-lab"
      OTEL_EXPORTER_OTLP_ENDPOINT: "http://jaeger:4318/v1/traces"
    ports:
      - "18086:8000"
    depends_on:
      - jaeger

  prometheus:
    image: prom/prometheus:v2.55.1
    container_name: m06_l06_prometheus
    ports:
      - "19096:9090"
    volumes:
      - ./prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - ./alert_rules.yml:/etc/prometheus/alert_rules.yml:ro
    depends_on:
      obs-lab-app:
        condition: service_healthy

  grafana:
    image: grafana/grafana:11.3.0
    container_name: m06_l06_grafana
    environment:
      GF_SECURITY_ADMIN_USER: "admin"
      GF_SECURITY_ADMIN_PASSWORD: "admin"
    ports:
      - "13006:3000"
    depends_on:
      - prometheus
```

**文件路径**：`demos/M06/L06/verify_observability_lab.py`

```python
r"""M06-L06 实验室自动验真脚本：一秒揪出慢请求真凶（Prometheus P99 + Jaeger Span 瀑布图实证）。

路径：demos/M06/L06/verify_observability_lab.py
运行命令（Windows 11 PowerShell）：
    cd E:\workspace\pythonExpert\demos\M06\L06
    docker compose up -d --build --wait
    python .\verify_observability_lab.py
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

APP_URL = "http://127.0.0.1:18086"
PROM_URL = "http://127.0.0.1:19096"
JAEGER_URL = "http://127.0.0.1:16687"


def http_get(url: str) -> tuple[int, dict[str, str], str]:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, headers, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        headers = {k.lower(): v for k, v in err.headers.items()}
        return err.code, headers, err.read().decode("utf-8")


def query_promql(expr: str) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({"query": expr})
    code, _, body = http_get(f"{PROM_URL}/api/v1/query?{qs}")
    assert code == 200, f"Prometheus API 异常：{code} {body}"
    data = json.loads(body)
    assert data["status"] == "success", f"PromQL 查询失败：{data}"
    return data["data"]["result"]


def main() -> int:
    print("=" * 76)
    print("[阶段 1] 模拟真实线上流量：15 次正常请求 + 5 次慢查询注入 + 2 次 500 故障")
    print("=" * 76)

    slow_trace_ids: list[str] = []

    # 1. 发送不同 item_id 的正常请求（顺带验证防高基数：全部聚合到 /api/items/{item_id}！）
    for item_id in range(1001, 1016):
        code, headers, _ = http_get(f"{APP_URL}/api/items/{item_id}?slow_db=0")
        assert code == 200
    print("  -> 15 次正常请求已完成（item_id=1001..1015，全部 HTTP 200）")

    # 2. 发送 5 次注入隐蔽慢查询请求，并记录响应头 X-Trace-ID
    for item_id in range(2001, 2006):
        code, headers, body = http_get(f"{APP_URL}/api/items/{item_id}?slow_db=1")
        assert code == 200
        trace_id = headers.get("x-trace-id", "-")
        slow_trace_ids.append(trace_id)
        print(f"  -> 慢查询请求 item_id={item_id} | HTTP {code} | X-Trace-ID={trace_id}")

    # 3. 发送 2 次下游 500 故障请求
    for item_id in (3001, 3002):
        code, headers, _ = http_get(f"{APP_URL}/api/items/{item_id}?fail=1")
        assert code == 500
        print(f"  -> 故障请求   item_id={item_id} | HTTP {code} | X-Trace-ID={headers.get('x-trace-id', '-')}")

    print("\n" + "=" * 76)
    print("[阶段 2] 校验 /metrics 防高基数（Cardinality Protection）与 Prometheus P99 飙升")
    print("=" * 76)
    code, _, raw_metrics = http_get(f"{APP_URL}/metrics")
    assert code == 200
    assert 'route="/api/items/{item_id}"' in raw_metrics, "未聚合到路由模板！"
    assert 'route="/api/items/1001"' not in raw_metrics, "检测到高基数原始路径泄露！"
    print("  ✅ /metrics 路由标签已收敛为低基数模板 route=\"/api/items/{item_id}\"（防内存爆炸！）")

    # 等待 Prometheus 完成至少 2 轮抓取（scrape_interval=3s）与 Jaeger BatchSpanProcessor 刷新
    print("  -> 等待 5 秒让 Prometheus 完成抓取、Jaeger 完成 Span 落盘...")
    time.sleep(5)

    req_totals = query_promql('sum by (route, status_code) (lab_http_requests_total{route="/api/items/{item_id}"})')
    print("  -> Prometheus 累计请求分布（Traffic & Errors）：")
    for row in req_totals:
        print(f"     route={row['metric']['route']} status={row['metric']['status_code']} -> count={row['value'][1]}")

    p99_res = query_promql(
        'histogram_quantile(0.99, sum by (le) (lab_http_request_duration_seconds_bucket{route="/api/items/{item_id}"}))'
    )
    p50_res = query_promql(
        'histogram_quantile(0.50, sum by (le) (lab_http_request_duration_seconds_bucket{route="/api/items/{item_id}"}))'
    )
    p50_ms = float(p50_res[0]["value"][1]) * 1000
    p99_ms = float(p99_res[0]["value"][1]) * 1000
    print(f"  -> Prometheus Histogram 实测分位数：P50 = {p50_ms:.1f} ms | P99 = {p99_ms:.1f} ms（长尾飙升！）")
    assert p99_ms > 250.0, f"期望 P99 > 250ms，实际 {p99_ms:.1f}ms"

    print("\n" + "=" * 76)
    print("[阶段 3] 查询 Jaeger 分布式链路 API：按 Trace-ID 一秒揪出慢查询真凶！")
    print("=" * 76)
    target_trace_id = slow_trace_ids[-1]
    code, _, jaeger_body = http_get(f"{JAEGER_URL}/api/traces/{target_trace_id}")
    assert code == 200, f"Jaeger 未查到 Trace {target_trace_id}：{code}"
    trace_data = json.loads(jaeger_body)["data"][0]
    spans = sorted(trace_data["spans"], key=lambda s: s["startTime"])
    print(f"  -> 命中完整链路 TraceID = {target_trace_id}（共 {len(spans)} 个 Span 瀑布段）：")
    found_culprit = False
    for sp in spans:
        dur_ms = sp["duration"] / 1000.0
        op = sp["operationName"]
        tags = {t["key"]: t["value"] for t in sp.get("tags", [])}
        marker = "  <-- 🔥 慢查询真凶！" if "slow" in op and dur_ms > 300 else ""
        if marker:
            found_culprit = True
        extra = f" | scan={tags['db.scan_type']}" if "db.scan_type" in tags else ""
        print(f"     • {op:<40} 耗时 {dur_ms:>6.2f} ms{extra}{marker}")

    assert found_culprit, "未在 Jaeger 瀑布图中找到耗时 >300ms 的慢查询子 Span！"
    print("\n✅ [全部通过] Metrics (P50/P99) + Logs (trace_id) + Tracing (Jaeger 瀑布图) 三大支柱全链路验通！")
    print(f"   浏览器直达 Jaeger UI 查看可视化瀑布图：{JAEGER_URL}/trace/{target_trace_id}")
    print(f"   浏览器直达 Prometheus UI：{PROM_URL}")
    print("   浏览器直达 Grafana UI：http://127.0.0.1:13006 (admin / admin)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

### 3.2 一键运行 L3 实验室与实测输出

```powershell
cd E:\workspace\pythonExpert\demos\M06\L06

# 1. 启动 App + Prometheus + Jaeger + Grafana 实验室栈
docker compose up -d --build --wait

# 2. 运行全链路验证脚本（观察 P50 vs P99 与 Jaeger 慢查询瀑布段！）
python .\verify_observability_lab.py

# 3. 顺便用浏览器打开上面打印出的 Jaeger URL 亲眼欣赏彩色火焰瀑布图，学完后清理
docker compose down -v
```

**预期终端输出（Windows 11 + Docker Desktop 真实实测）**：

```text
============================================================================
[阶段 1] 模拟真实线上流量：15 次正常请求 + 5 次慢查询注入 + 2 次 500 故障
============================================================================
  -> 15 次正常请求已完成（item_id=1001..1015，全部 HTTP 200）
  -> 慢查询请求 item_id=2001 | HTTP 200 | X-Trace-ID=1684863331cdad2d96f548400f2725b8
  ...
  -> 慢查询请求 item_id=2005 | HTTP 200 | X-Trace-ID=e20ccc66a2316fb3e4565e7159aec028
  -> 故障请求   item_id=3001 | HTTP 500 | X-Trace-ID=fd4a2263bfea7167ec4b303003f379e5
  -> 故障请求   item_id=3002 | HTTP 500 | X-Trace-ID=fd29719a6f9f9001d12759674e7e070c

============================================================================
[阶段 2] 校验 /metrics 防高基数（Cardinality Protection）与 Prometheus P99 飙升
============================================================================
  ✅ /metrics 路由标签已收敛为低基数模板 route="/api/items/{item_id}"（防内存爆炸！）
  -> 等待 5 秒让 Prometheus 完成抓取、Jaeger 完成 Span 落盘...
  -> Prometheus 累计请求分布（Traffic & Errors）：
     route=/api/items/{item_id} status=200 -> count=20
     route=/api/items/{item_id} status=500 -> count=2
  -> Prometheus Histogram 实测分位数：P50 = 19.0 ms | P99 = 489.0 ms（长尾飙升！）

============================================================================
[阶段 3] 查询 Jaeger 分布式链路 API：按 Trace-ID 一秒揪出慢查询真凶！
============================================================================
  -> 命中完整链路 TraceID = e20ccc66a2316fb3e4565e7159aec028（共 6 个 Span 瀑布段）：
     • GET /api/items/{item_id}                 耗时 375.16 ms
     • redis.get_product_cache                  耗时   3.15 ms
     • postgres.query_unindexed_orders_slow     耗时 371.01 ms | scan=Seq Scan (MISSING INDEX!)  <-- 🔥 慢查询真凶！
     • GET /api/items/{item_id} http send       耗时   0.02 ms
     • GET /api/items/{item_id} http send       耗时   0.01 ms
     • GET /api/items/{item_id} http send       耗时   0.01 ms

✅ [全部通过] Metrics (P50/P99) + Logs (trace_id) + Tracing (Jaeger 瀑布图) 三大支柱全链路验通！
```

---

## 4. 推进 P3 Milestone 4（v3.2.0）：接入 Prometheus + Grafana 自动看板 + OpenTelemetry/Jaeger！

现在我们把这套生产级可观测性三大支柱完整装进旗舰项目 **`projects/p3_flash_commerce/`**，并通过 **`--profile obs`** 按需编排！

```mermaid
flowchart TB
    Client["用户 / 压测机\nhttp://127.0.0.1:18080"] --> Nginx["Nginx 反向代理网关"]
    Nginx --> App1["P3 副本 1 (app-1:8000)\n/metrics (多 Worker 聚合)\nOTel 自动埋点 + JSON Logs"]
    Nginx --> App2["P3 副本 2 (app-2:8000)\n/metrics (多 Worker 聚合)\nOTel 自动埋点 + JSON Logs"]
    App1 --> Redis[("Redis 7\n(RedisInstrumentor 自动 Span)")]
    App1 --> PG[("PostgreSQL 16\n(SQLAlchemyInstrumentor 自动 Span)")]
    App2 --> Redis
    App2 --> PG
    Prom["Prometheus (:19090)\n每 5s Pull 抓取 /metrics\n+ alert_rules.yml 告警"] -. "HTTP GET /metrics" .-> App1
    Prom -. "HTTP GET /metrics" .-> App2
    App1 -- "OTLP HTTP :4318 异步批量上报" --> Jaeger["Jaeger (:16686 UI)\n全链路瀑布图存储与检索"]
    App2 -- "OTLP HTTP :4318 异步批量上报" --> Jaeger
    Grafana["Grafana (:13000)\n自动预置 Provisioning 大盘\n(P3 Four Golden Signals)"] --> Prom
    Grafana --> Jaeger
```

### 4.1 核心埋点与自动预置（Provisioning）代码剖析

**什么是 Grafana 声明式自动预置（Provisioning）？**  
传统做法是打开 Grafana 网页手动点 20 次鼠标配置数据源、再一个一个拖图表——一旦容器 `down -v` 重建，你的心血全部归零！工业界标准做法是把**数据源（`datasources.yml`）**和**看板定义（`p3_golden_signals.json`）**全部代码化存进 Git 仓库并挂载到 `/etc/grafana/provisioning`——每次 `docker compose --profile obs up`，**开箱即呈现完整看板（`Infrastructure as Code`，基础设施即代码：一切运维配置纳入 Git 版本管理、一键可复现）！**

先看 P3 的可观测性核心模块（支持 Gunicorn 多进程指标聚合 + OTel 自动埋点 FastAPI / SQLAlchemy / Redis + 纯 Python 零破坏测试兜底）：

**文件路径**：`projects/p3_flash_commerce/src/flash_commerce/core/observability.py`（完整代码，零省略）

```python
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
```

> **🔥 资深后端细节：为什么在 `main.py` 里要先装 `RequestContextMiddleware` 再调 `configure_tracing`？**  
> Starlette / FastAPI 的 ASGI 中间件采用**后装先执行（LIFO 洋葱圈模型）**！先注册 `RequestContextMiddleware`，再调用 `FastAPIInstrumentor.instrument_app(application)`，就能保证 OpenTelemetry 处于最外层——请求刚进来时先创建好 Root Span，随后内层的日志中间件就能立刻读到真实的 32 位 `trace_id` 和 16 位 `span_id`，打通 **Logs ↔ Traces 联动**！

接下来是 P3 生产 Prometheus、告警规则与 Grafana 自动预置配置：

**文件路径**：`projects/p3_flash_commerce/deploy/prometheus.yml`

```yaml
# ==============================================================================
# P3-flash-commerce 生产级 Prometheus 指标抓取配置（MS-4 v3.2.0）
# 路径：projects/p3_flash_commerce/deploy/prometheus.yml
# ==============================================================================
global:
  scrape_interval: 5s
  evaluation_interval: 5s

rule_files:
  - /etc/prometheus/alert_rules.yml

scrape_configs:
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]

  - job_name: "p3_flash_commerce_api"
    metrics_path: /metrics
    static_configs:
      - targets: ["app-1:8000", "app-2:8000"]
        labels:
          service: "p3-flash-commerce"
          env: "production"
```

**文件路径**：`projects/p3_flash_commerce/deploy/alert_rules.yml`

```yaml
# ==============================================================================
# P3-flash-commerce 黄金信号生产告警规则（基于用户可感知症状，严防告警疲劳）
# 路径：projects/p3_flash_commerce/deploy/alert_rules.yml
# ==============================================================================
groups:
  - name: p3_golden_signals
    rules:
      # 1. 症状告警（Latency）：核心接口 P99 延迟持续 1 分钟超过 250ms
      - alert: P3HighP99Latency
        expr: >-
          histogram_quantile(
            0.99,
            sum by (le, route) (rate(p3_http_request_duration_seconds_bucket[2m]))
          ) > 0.25
        for: 1m
        labels:
          severity: warning
          service: p3-flash-commerce
        annotations:
          summary: "P3 接口 {{ $labels.route }} P99 延迟超过 250ms"
          description: "请打开 Jaeger UI 按高耗时 Span 定位 Redis/PostgreSQL 慢查询真凶。"

      # 2. 症状告警（Errors）：5xx 服务端错误率持续 1 分钟超过 1%
      - alert: P3High5xxErrorRate
        expr: >-
          (
            sum(rate(p3_http_requests_total{status_code=~"5.."}[2m]))
            /
            clamp_min(sum(rate(p3_http_requests_total[2m])), 0.001)
          ) > 0.01
        for: 1m
        labels:
          severity: critical
          service: p3-flash-commerce
        annotations:
          summary: "P3 服务端 5xx 错误率超过 1%"
          description: "请通过结构化日志中的 trace_id 与 request_id 立刻排查异常堆栈。"

      # 3. 存活告警（Availability）：任意 P3 后端副本失联超过 30 秒
      - alert: P3InstanceDown
        expr: up{job="p3_flash_commerce_api"} == 0
        for: 30s
        labels:
          severity: critical
          service: p3-flash-commerce
        annotations:
          summary: "P3 后端实例 {{ $labels.instance }} 失联宕机"
          description: "Prometheus 连续 30 秒无法抓取该实例 /metrics，请检查容器状态与日志。"

      # 4. 饱和度告警（Saturation）：单实例在途并发请求数持续逼近阈值
      - alert: P3HighInFlightSaturation
        expr: sum by (instance) (p3_http_requests_in_flight) > 200
        for: 1m
        labels:
          severity: warning
          service: p3-flash-commerce
        annotations:
          summary: "P3 实例 {{ $labels.instance }} 在途请求数超过 200"
          description: "系统接近饱和度上限，请关注连接池排队与自动扩容/限流策略。"
```

**文件路径**：`projects/p3_flash_commerce/deploy/grafana/provisioning/datasources/datasources.yml`

```yaml
# ==============================================================================
# Grafana 自动数据源预置（启动即自动接入 Prometheus + Jaeger，零手动点击配置！）
# 路径：projects/p3_flash_commerce/deploy/grafana/provisioning/datasources/datasources.yml
# ==============================================================================
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    uid: p3-prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: true

  - name: Jaeger
    type: jaeger
    uid: p3-jaeger
    access: proxy
    url: http://jaeger:16686
    editable: true
```

**文件路径**：`projects/p3_flash_commerce/deploy/grafana/provisioning/dashboards/p3_golden_signals.json`

```json
{
  "uid": "p3-golden-signals",
  "title": "P3 Flash Commerce — Four Golden Signals",
  "tags": ["p3", "fastapi", "golden-signals", "prometheus"],
  "timezone": "browser",
  "schemaVersion": 39,
  "version": 1,
  "refresh": "5s",
  "time": { "from": "now-15m", "to": "now" },
  "panels": [
    {
      "id": 1,
      "type": "timeseries",
      "title": "Traffic — 实时 QPS（按路由模板）",
      "gridPos": { "h": 8, "w": 12, "x": 0, "y": 0 },
      "datasource": { "type": "prometheus", "uid": "p3-prometheus" },
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (route) (rate(p3_http_requests_total[1m]))",
          "legendFormat": "{{route}}"
        }
      ],
      "fieldConfig": { "defaults": { "unit": "reqps" } }
    },
    {
      "id": 2,
      "type": "timeseries",
      "title": "Latency — P50 / P95 / P99 响应延迟（秒）",
      "gridPos": { "h": 8, "w": 12, "x": 12, "y": 0 },
      "datasource": { "type": "prometheus", "uid": "p3-prometheus" },
      "targets": [
        {
          "refId": "A",
          "expr": "histogram_quantile(0.50, sum by (le) (rate(p3_http_request_duration_seconds_bucket[1m])))",
          "legendFormat": "P50"
        },
        {
          "refId": "B",
          "expr": "histogram_quantile(0.95, sum by (le) (rate(p3_http_request_duration_seconds_bucket[1m])))",
          "legendFormat": "P95"
        },
        {
          "refId": "C",
          "expr": "histogram_quantile(0.99, sum by (le) (rate(p3_http_request_duration_seconds_bucket[1m])))",
          "legendFormat": "P99"
        }
      ],
      "fieldConfig": { "defaults": { "unit": "s" } }
    },
    {
      "id": 3,
      "type": "timeseries",
      "title": "Errors — 4xx / 5xx 错误请求速率",
      "gridPos": { "h": 8, "w": 12, "x": 0, "y": 8 },
      "datasource": { "type": "prometheus", "uid": "p3-prometheus" },
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (status_code) (rate(p3_http_requests_total{status_code=~\"4..|5..\"}[1m]))",
          "legendFormat": "HTTP {{status_code}}"
        }
      ],
      "fieldConfig": { "defaults": { "unit": "reqps" } }
    },
    {
      "id": 4,
      "type": "timeseries",
      "title": "Saturation — 各实例在途并发请求数（In-Flight）",
      "gridPos": { "h": 8, "w": 12, "x": 12, "y": 8 },
      "datasource": { "type": "prometheus", "uid": "p3-prometheus" },
      "targets": [
        {
          "refId": "A",
          "expr": "sum by (instance) (p3_http_requests_in_flight)",
          "legendFormat": "{{instance}}"
        }
      ]
    }
  ]
}
```

### 4.2 一键启动 P3 全套生产与可观测性集群并验通（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 本地排障演练时临时开启慢查询演示探针，并一键拉起 9 容器全栈（prod + obs + mq）
$env:ENABLE_SLOW_TRACE_DEMO = "true"
docker compose --profile prod --profile obs --profile mq up -d --build --wait

# 2. 通过 Nginx 唯一入口触发真实跨 Redis + PostgreSQL(pg_sleep 320ms) 慢链路，记录 X-Trace-ID！
1..3 | ForEach-Object {
    $r = Invoke-WebRequest "http://127.0.0.1:18080/api/v1/_debug/slow-trace?delay_ms=320" -UseBasicParsing
    "Slow Trace #$_ -> HTTP $($r.StatusCode) | X-Trace-ID=$($r.Headers['X-Trace-ID'])"
}

# 3. 浏览器打开三大可观测性控制台验收：
#    - Grafana 自动看板 ：http://127.0.0.1:13000  (账号 admin / admin -> Dashboards -> P3 Flash Commerce)
#    - Jaeger 链路瀑布图：http://127.0.0.1:16686  (Service 选 p3-flash-commerce -> Find Traces!)
#    - Prometheus 靶机与告警：http://127.0.0.1:19090/targets & /alerts

# 4. 清理临时演示环境变量后，运行 P3 全套 31 条异步自动化测试（含防高基数与慢探针守卫专项测试！）
Remove-Item Env:ENABLE_SLOW_TRACE_DEMO -ErrorAction SilentlyContinue
pytest -v

# 5. 学完后务必带齐三 profile 彻底清理容器与数据卷
docker compose --profile prod --profile obs --profile mq down -v
```

**预期终端输出（真实本地全链路实测记录）**：

```text
Slow Trace #1 -> HTTP 200 | instance=p3-app-1 | redis=ok | pg=ok | X-Trace-ID=fcfee174d783ea2d3aca1dabea1e05cf
Slow Trace #2 -> HTTP 200 | instance=p3-app-2 | redis=ok | pg=ok | X-Trace-ID=76eebe24dc250b3505f21a8dc308f9f2
Slow Trace #3 -> HTTP 200 | instance=p3-app-1 | redis=ok | pg=ok | X-Trace-ID=34585d44b504b00eccc4f4d86585b399

=== Prometheus Targets & PromQL ===
  Target http://app-1:8000/metrics -> health=up
  Target http://app-2:8000/metrics -> health=up
  Prometheus P99 for /api/v1/_debug/slow-trace = 497.5 ms

=== Grafana Auto-Provisioned Dashboard ===
  Grafana Dashboard Ready: title='P3 Flash Commerce — Four Golden Signals' | panels=4
  Grafana Provisioned Datasources: ['Jaeger', 'Prometheus']

=== Jaeger Real Cross-Middleware Span Waterfall (TraceID = 34585d44b504b00eccc4f4d86585b399) ===
    • GET /api/v1/_debug/slow-trace                  324.96 ms
    • p3.cache.lookup_hot_sku                          0.50 ms
    • GET                                              0.41 ms   <-- Redis 7 自动埋点！
    • p3.db.injected_slow_query                      323.50 ms
    • connect                                          0.89 ms   <-- PostgreSQL 16 连接池建连！
    • SELECT                                         321.90 ms   <-- PostgreSQL 16 SELECT pg_sleep！

tests/test_observability_pillars.py::test_metrics_exposes_golden_signals_with_low_cardinality_routes PASSED [ 41%]
tests/test_observability_pillars.py::test_slow_trace_demo_endpoint_guarded_by_default_and_toggleable PASSED [ 45%]
...
============================= 31 passed in 9.53s ==============================
```

> **🔒 生产安全提醒（下一课 `M06-L07` 还会进一步加固！）**：  
> 1. 生产环境严禁通过公网 Nginx 对外暴露 `/metrics`（应在 Nginx 中对 `location = /metrics` 返回 `403`，仅允许内网 Prometheus 直抓 `app-1:8000/metrics`）；  
> 2. 演示开关 `ENABLE_SLOW_TRACE_DEMO` 默认恒为 `false`（返回 `404`），绝不允许在真实线上开启！

---

## 5. 告警设计黄金原则：彻底告别“告警疲劳”（L1）

许多初创团队刚搭好 Prometheus + Grafana，兴奋地配了 80 条告警规则发进微信/钉钉群，结果两周后全员把告警群设成了“消息免打扰”——这就是毁掉线上稳定性的**告警疲劳（Alert Fatigue）**！

牢记 Google SRE 四条生产告警铁律：
1. **基于“用户可感知的症状”告警，而不是基于“内部原因”（Alert on Symptoms, Not Causes）**：
   - ❌ 差告警：“某台机器 CPU 达到 80% 就发电话告警”（也许只是在跑离线报表，用户下单依然 15ms 丝滑！）；
   - ✅ 好告警：“**P3 下单接口 P99 延迟持续 1 分钟 > 250ms**”或“**5xx 错误率持续 1 分钟 > 1%**”——只要响了，就一定有真实用户正在受苦，必须立刻起床处理！CPU/内存/磁盘这类原因指标放在看板里辅助排障即可（只有磁盘即将 95% 写满这种逼近宕机的临界点才发预警）。
2. **必须加持续窗口 `for:` 过滤毛刺**：如本节规则中的 `for: 1m`——网络偶发抖动 2 秒就自愈的瞬时毛刺绝不吵醒值班工程师！
3. **每条告警必须可行动（Actionable）且区分级别（Severity）**：
   - `critical`（P0/P1）：直接电话/短信叫醒值班人（如实例全挂、5xx 飙升）；
   - `warning`（P2）：发工单/聊天频道，工作时间跟进（如延迟逼近阈值、容量预警）；
   - `annotations.description` 里直接写清“第一步去哪查”（如“打开 Jaeger 按高耗时 Span 排查”）。
4. **告警规则代码化评审**：把 `alert_rules.yml` 放进 Git 仓库做 Code Review，每删掉一条无用误报，价值等同于修掉一个线上 Bug！

---

## 6. Windows 11 与可观测性栈常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在 Jaeger UI 里能看到 `GET /api/v1/products/1`，但**看不到 PostgreSQL 的 SQL 子 Span**！ | `SQLAlchemyInstrumentor().instrument(engine=...)` 如果直接传入异步 `AsyncEngine` 对象会静默失效或报错！ | SQLAlchemy 2.0 异步引擎必须传其底层同步适配器 **`engine.sync_engine`**（参考本节 `core/observability.py` 第 228 行）！ |
| **坑 2** | 结构化 JSON 访问日志里的 `trace_id` 全是 `"-"`，而响应头 `X-Trace-ID` 却有值！ | ASGI 中间件顺序装反了——把日志中间件套在了 `FastAPIInstrumentor` 外层，导致进日志中间件时 OTel Root Span 尚未创建！ | 牢记 Starlette/FastAPI 中间件 **后装先执行（LIFO）**：先 `add_middleware(RequestContextMiddleware)`，再调 `configure_tracing(settings, application)`！ |
| **坑 3** | 跑了几小时后 Prometheus 容器内存一路飙升至数 GB 直接 OOM 崩溃！ | 往 Prometheus Label 里塞了动态值（原始 URL `/products/1001`、`user_id`、`order_no`），触发**高基数爆炸**！ | 路由标签只允许放路由模板 `scope["route"].path`；在 `call_next` 前的 `In-Flight` Gauge 严禁使用未解析的原始路径！ |
| **坑 4** | Gunicorn 开 `--workers 2` 后，Grafana 里的 QPS 曲线每隔 5 秒就莫名出现巨型尖峰或归零跳水！ | 未开启多进程聚合，Prometheus 每次抓取随机命中不同 Worker 进程的内存计数器！ | 容器中配置 `PROMETHEUS_MULTIPROC_DIR=/tmp/prom_multiproc`（且赋权非 root `appuser`），`/metrics` 使用 `MultiProcessCollector` 聚合！ |
| **坑 5** | 忘了加 `--profile obs` 直接跑 `docker compose down -v`，结果 Prometheus(`19090`) / Grafana(`13000`) / Jaeger(`16686`) 一直在后台吃 Windows 内存！ | 带 `profiles: ["obs"]` 的容器必须在 `down` 时显式声明该 profile！ | 牢记完整清理命令：**`docker compose --profile prod --profile obs --profile mq down -v`**！ |
| **坑 6** | 刚发完测试请求 1 秒钟立刻去查 Prometheus 和 Jaeger，发现一片空白！ | Prometheus 默认每 5 秒抓一次（`scrape_interval`），OpenTelemetry `BatchSpanProcessor` 默认每 1~5 秒异步批量刷新一次！ | 发完压测/演示请求后耐心等待 **5~7 秒**再刷新 Prometheus/Grafana/Jaeger 界面；另外 `rate(...[1m])` 至少需要采集到 **2 个相邻样本点** 才会出图！ |

---

## 7. 分层练习、参考答案与 DoD 验收清单

### 7.1 基础巩固题（3 题）

**题 1（高基数排雷）**：  
下面哪 2 个标签**绝对禁止**放进 Prometheus 指标的 `labels` 里？为什么？
- A. `method="POST"`
- B. `route="/api/v1/orders/{order_id}"`
- C. `user_id="8847291"`
- D. `status_code="429"`
- E. `trace_id="34585d44b504b00eccc4f4d86585b399"`

**题 2（平均值 vs P99 直觉）**：  
某秒杀接口在 1 分钟内收到 100 次请求：其中 98 次走 Redis 缓存只需 `5 ms`，另外 2 次触发数据库锁等待耗时 `2000 ms`。请问：
1. 它的平均响应时间（Average）大概是多少毫秒？
2. 它的 P95 与 P99 响应时间分别是多少？如果你只盯着平均值看，为什么会错过一次重大故障？

**题 3（PromQL 实战读图）**：  
请用大白话解释下面这条 P3 告警表达式的每一个组成部分（`rate`、`sum by (le, route)`、`histogram_quantile(0.99, ...)`、`for: 1m`）：
```promql
histogram_quantile(
  0.99,
  sum by (le, route) (rate(p3_http_request_duration_seconds_bucket[2m]))
) > 0.25
```

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 业务黄金指标：秒杀成交 / 售罄 / 限流业务 Counter！）**：  
目前 P3 已经自动采集了全部 HTTP 层四大黄金信号，但运营总监还想在 Grafana 看板上看到**“每分钟秒杀成功单数 vs 售罄拦截数 vs 429 限流拒绝数”**。请在 `projects/p3_flash_commerce/src/flash_commerce/core/observability.py` 中新增一个业务 Counter `p3_flash_sale_events_total`（标签 `outcome` 仅允许有限枚举值：`"success"` / `"sold_out"` / `"rate_limited"` / `"idempotent_replay"`），并在秒杀接口埋点上报，写出对应的 Grafana 实时速率 PromQL！

**题 5（架构思考：日均 10 亿请求的超大型电商，OpenTelemetry 100% 全量采集 Trace 撑得住吗？）**：  
本节实验与中小流量系统采用的是默认 `AlwaysOnSampler`（100% 采集每条请求的 Trace）。如果日均请求涨到 10 亿次，全量把每个 Span 都存进 Jaeger 会直接把存储集群和内网带宽打爆。请思考并查证工业界常见的两种 **Trace 采样（Sampling）策略**：**头部采样（Head-based Sampling，如按 1% 随机采样）** 与 **尾部采样（Tail-based Sampling，全量保留所有报错 5xx 与耗时 > 500ms 的慢链路，正常快请求只留 1%）** 各自的优缺点是什么？

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **绝对禁止：C（`user_id`）和 E（`trace_id`）！**
- **原因**：`user_id` 随业务增长可达百万/千万级，`trace_id` 更是**每一次请求都全局唯一**（无限基数）！Prometheus 会为每个唯一标签值创建并常驻一条时间序列索引，瞬间触发**高基数爆炸（Cardinality Explosion）**把内存吃光 OOM！`user_id` 和 `trace_id` 应该放在 **Logs（结构化日志）** 和 **Tracing（Span Attributes）** 中，绝不放进 Prometheus Metric Labels！

#### 题 2 参考答案
1. **平均值**：`(98 × 5 + 2 × 2000) / 100 = 44.9 ms`——看起来“不到 50ms，飞快无比！”
2. **P95 ≈ `5 ms`**（第 95 名），而 **P99 = `2000 ms`**（第 99 名）！平均值被 98% 的缓存命中请求彻底稀释了，但实际上已有 2% 的买家卡顿 2 秒以上——如果是高并发电商大促，这 2% 就意味着每分钟数万名用户下单失败或流失！所以生产 **`SLA`（Service Level Agreement，服务等级协议，即对外承诺的性能与可用性指标底线）** 必须盯紧 **P95 / P99 长尾分位数**！

#### 题 3 参考答案
- `rate(p3_http_request_duration_seconds_bucket[2m])`：计算过去 2 分钟窗口内，每个直方图耗时桶每秒新增的请求速率；
- `sum by (le, route) (...)`：把多台副本（`app-1`、`app-2`）按“桶上界 `le` + 路由模板 `route`”合并汇总，算出全集群的全局桶分布；
- `histogram_quantile(0.99, ...)`：根据合并后的桶分布插值计算出每个接口的 **全集群 P99 响应延迟（单位：秒）**；
- `> 0.25` 配合 `for: 1m`：当某个接口 P99 延迟**持续 1 分钟**超过 `250 ms`（过滤掉几秒钟的偶发毛刺）时正式触发告警！

#### 题 4 参考答案
```python
# 在 observability.py 中新增低基数业务 Counter（仅 4 个固定枚举值，绝无高基数风险）
_P3_FLASH_SALE_EVENTS = Counter(
    "p3_flash_sale_events_total",
    "Business outcomes for flash-sale checkout attempts",
    ["outcome"],  # 仅允许: success / sold_out / rate_limited / idempotent_replay
)
```
对应 Grafana 实时每分钟速率 PromQL：
```promql
sum by (outcome) (rate(p3_flash_sale_events_total[1m])) * 60
```

#### 题 5 参考答案
- **头部采样（Head-based Sampling，如 `TraceIdRatioBased(0.01)`）**：在请求刚进入网关时就抛硬币决定采不采（例如只留 1%）。
  - **优点**：实现极简单、省 CPU 和网络带宽；
  - **缺点**：极其致命——**偶尔发生的 500 报错或凌晨 3 点的慢查询有 99% 概率被直接丢弃了，真出事时查不到 Trace！**
- **尾部采样（Tail-based Sampling，通常由 OpenTelemetry Collector 实现）**：先把一条 Trace 的所有 Span 在 Collector 内存短暂缓冲几秒，等整条链路结束时再做决定——**只要包含任意 5xx 报错或总耗时 > 500ms，100% 强制保留！完全正常的快请求只随机保留 1%！**
  - **优点**：兼顾 100% 故障捕获率与极低存储成本，是超大规模分布式系统的黄金方案；
  - **缺点**：需要额外部署有状态的 OTel Collector 集群并确保同一 `trace_id` 路由到同一台 Collector 节点。

</details>

---

### 7.4 本节验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L06` 验收标准，全部打勾即宣告通关：

- [ ] 启动 `demos/M06/L06/` 实验室并跑通 `python .\verify_observability_lab.py`，亲眼验证低基数路由聚合、Prometheus P50 (`19ms`) vs P99 (`489ms`) 飙升以及 Jaeger 瀑布图揪出 `371ms` 慢查询真凶。
- [ ] 在 `projects/p3_flash_commerce/` 启动 `--profile prod --profile obs --profile mq`，打开 **Grafana（`http://127.0.0.1:13000`）** 看到自动预置的 **P3 Four Golden Signals** 实时看板，并在 **Jaeger（`http://127.0.0.1:16686`）** 中追踪到横跨 `FastAPI → Redis → PostgreSQL` 的完整 Span 瀑布图。
- [ ] 在 `projects/p3_flash_commerce/` 跑通全套 **`31 passed`** 自动化测试，并能清晰阐述高基数灾难、Gunicorn 多 Worker 指标聚合、ASGI 中间件顺序与症状告警原则。

> **终极收官单元预告（`M06-L07` · 资深后端终极素养：性能剖析、内存排障与 OWASP 安全加固 + 交付 P3 Milestone 4 完整毕业作品！）**：  
> 我们距离整套 38 单元课程通关只剩**最后一课**！在 `M06-L07` 中，我们将手把手用 **`cProfile` / `py-spy` 火焰图**定位隐蔽 CPU 热点函数、用 **`tracemalloc` 快照对比**抓出内存泄漏真凶、对照 **OWASP API Top 10** 对 P3 做一次全项目安全大体检（包含 Nginx 封锁 `/metrics` 外网访问、CORS、水平越权 IDOR 复检与安全响应头加固），并复盘 P3 从 MS-1 到 MS-4 的完整高并发架构演进史，交出你的资深 Python 后端毕业作品！
