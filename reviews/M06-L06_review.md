# M06-L06 自学者视角审查报告与优化记录

> **审查对象**：`docs/M06_senior_backend/M06-L06_observability_metrics_logs_and_tracing.md`、`demos/M06/L06/`、`projects/p3_flash_commerce/`（**P3 Milestone 4 可观测性三大支柱演进版 v3.2.0**）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`PromQL` 首次定义、`le` 与 `clamp_min`、`gRPC / Span Attributes / SLA`、`Infrastructure as Code`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（**关键真坑！** 4.2 节第 1 步在当前终端设置了 `$env:ENABLE_SLOW_TRACE_DEMO = "true"`，若学员同终端直接跑到第 4 步 `pytest -v`，会污染默认关闭基线断言导致单测报错！） | 高 | 已双保险修复（测试内 `monkeypatch.delenv` + 文档显式清理环境变量） |
| 3. 认知跨度检查 | 0 处（配齐“汽车仪表盘 vs 行车记录仪”与“快递全链路追踪单”生活类比、SRE 排障工作流与 P3 全景架构两张 Mermaid 图） | — | 通过 |
| 4. 深度与原理检查 | 0 处（讲透高基数灾难与 `call_next` 前 In-Flight 误用原始 URL 的真实踩坑、Gunicorn 多 Worker `PROMETHEUS_MULTIPROC_DIR` 聚合、ASGI LIFO 中间件顺序与 `trace_id` 日志联动、`SQLAlchemyInstrumentor(engine.sync_engine)` 及症状告警原则） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 **10 份**内嵌源码经自动化脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖高基数排雷、平均值 vs P99 量化计算、PromQL 拆解、业务 Counter 动手扩展与 Head/Tail Sampling 架构思考） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 2.1 节）**：`PromQL` 在表头出现前缺少一句话大白话定义，且直方图桶标签 `le`（`less than or equal to`）与告警公式里的 `clamp_min` 未解释含义。
   - **修复方案**：在 2.1 节前补充 `PromQL` 通俗定义，在表内补齐 `le` 释义，并在表后新增「PromQL 两个常见辅助细节」提示框解释 `sum by (le)` 与 `clamp_min(..., 0.001)`。
2. **问题 2（第 3 节 & 4.1 节 & 7.3 节）**：`gRPC`、`Span Attributes`、`Infrastructure as Code` 与 `SLA` 缺少 0 基础中文释义。
   - **修复方案**：全部补充大白话定义，消除黑话阅读门槛。

### 维度二：步骤连贯性检查（高价值实测防坑！）
3. **问题 3（第 4.2 节 + `tests/test_observability_pillars.py`）**：学员按 4.2 节在同一 PowerShell 终端顺序执行时，步骤 1 设了 `$env:ENABLE_SLOW_TRACE_DEMO = "true"`，若直接跑步骤 4 的 `pytest -v`，会污染默认关闭 `404` 守卫测试！
   - **修复方案（双保险）**：① 在 `test_observability_pillars.py` 中使用 `monkeypatch.delenv("ENABLE_SLOW_TRACE_DEMO", raising=False)` 让单测彻底免疫宿主机终端环境变量污染；② 同时在文档 4.2 节步骤 4 前增加 `Remove-Item Env:ENABLE_SLOW_TRACE_DEMO -ErrorAction SilentlyContinue`！

### 实测捕获的底层代码优化 & `.gitignore` 审计
4. **问题 4（`demos/M06/L06/obs_lab_app.py` 实测捕获高基数 Bug）**：初版中间件在 `call_next` 前给 `HTTP_IN_FLIGHT` 打上了尚未解析的原始路径标签 `route="/api/items/1001"`，被我们自己的防高基数断言当场拦下！已修复为不带动态 URL 标签的全局在途并发 Gauge。
5. **问题 5（`projects/p3_flash_commerce/src/flash_commerce/main.py` 中间件顺序优化）**：调整为先注册 `RequestContextMiddleware` 再执行 `configure_tracing(settings, application)`，遵循 Starlette ASGI 后装先执行（LIFO）顺序，确保 OTel Root Span 位于最外层、每条业务与访问 JSON 日志均自动携带真实 `trace_id`/`span_id`。
6. **`.gitignore` 审计**：`git status -s` 零垃圾缓存与敏感密钥泄露；`deploy/grafana/provisioning/` 仅含声明式 YAML/JSON 配置代码，无任何运行期 SQLite 数据文件。

---

## 3. 本地实测验证记录
- **L3 可观测性全景实验室（`demos/M06/L06/`，FastAPI + Prometheus 2.55 + Jaeger 1.62 + Grafana 11.3）**：
  - `verify_observability_lab.py` 全项通过：15 次正常请求 + 5 次慢查询 + 2 次 500 故障全部收敛为低基数标签 `route="/api/items/{item_id}"`（零高基数泄露）；
  - Prometheus PromQL 实测：`status=200 -> 20`、`status=500 -> 2`、**`P50 = 19.0 ms` vs `P99 = 489.0 ms`**；
  - Jaeger HTTP API 按 `X-Trace-ID` 命中 6 段完整瀑布图：`GET /api/items/{item_id} (375.16 ms)` → `redis.get_product_cache (3.15 ms)` → **`postgres.query_unindexed_orders_slow (371.01 ms | Seq Scan)`**；验证后已 `down -v` 清理。
- **旗舰项目 3（`P3-flash-commerce` MS-4 可观测性三大支柱演进版 v3.2.0）全栈实测**：
  - `docker compose --profile prod --profile obs --profile mq up -d --build --wait` 全栈 9 个运行容器（`postgres` / `redis` / `rabbitmq` / `app-1` / `app-2` / `nginx` / `prometheus` / `grafana` / `jaeger`）全部就绪，`migrate` 成功退出；
  - Prometheus `/api/v1/targets` 验真：`app-1:8000/metrics` 与 `app-2:8000/metrics` 双靶机均为 `health=up`，慢演练路由实测 `P99 = 497.5 ms`；
  - Grafana Provisioning API 验真：自动加载 `Prometheus` 与 `Jaeger` 双数据源，预设看板 `P3 Flash Commerce — Four Golden Signals`（4 大黄金信号面板）开箱即用；
  - Jaeger API 验真真实跨中间件 8 段瀑布图（`TraceID=34585d44b504b00eccc4f4d86585b399`）：`GET /api/v1/_debug/slow-trace (324.96 ms)` → `p3.cache.lookup_hot_sku (0.50 ms)` → **真实 Redis `GET` (`0.41 ms`)** → `p3.db.injected_slow_query (323.50 ms)` → **真实 PostgreSQL `connect` (`0.89 ms`) + `SELECT` (`321.90 ms`)**；
  - 全套测试（在线）：**`31 passed in 9.53s`**；清理全部容器后降级复测：**`22 passed, 9 skipped in 15.13s`**；终端注入 `$env:ENABLE_SLOW_TRACE_DEMO="true"` 隔离复测 `test_observability_pillars.py` 依然 **`2 passed`**。
- **文码一致性检查**：全部 **10 份**内嵌源码与磁盘真实文件逐字节比对 `exact_match=True`（100% 一致）。
