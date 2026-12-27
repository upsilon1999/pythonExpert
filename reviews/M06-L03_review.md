# M06-L03 自学者视角审查报告与优化记录

> **审查对象**：`docs/M06_senior_backend/M06-L03_rate_limiting_resilience_and_locust.md`、`demos/M06/L03/`、`projects/p3_flash_commerce/`（**P3 Milestone 2 高并发防超卖完整版 v2.0.0**）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 6 处（`ZREMRANGEBYSCORE/ZCARD`、`HMGET/HSET`、`文件描述符 File Descriptor`、`statement_timeout`、Locust `-u/-r/-t` 参数与 `--no-build-isolation`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（独立执行 `locustfile.py` 时默认目标为 `TARGET_PRODUCT_ID=1`，需提醒自学者先建商品并预热库存，避免直接看到 404） | 中 | 已补充 1 行衔接提示 |
| 3. 认知跨度检查 | 0 处（配齐四大限流算法选型表、惰性补桶 LaTeX 公式、熔断器 `stateDiagram-v2`、平均延迟谎言数学题与 MS-1 vs MS-2 真实压测对比表） | — | 通过 |
| 4. 深度与原理检查 | 0 处（深度讲透固定窗口临界突刺、ZSet 滑动窗口、令牌桶惰性补桶、超时与级联雪崩、Fail-Open vs Fail-Close 边界、P99 长尾放大效应，并完整记录压测现场捕杀 `order_repo.py` `rollback()` 后 `MissingGreenlet` 真 Bug 的实战案例） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 4 份内嵌源码文件经 PowerShell 脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖四大算法场景选型、P99 稳定性抉择、`429 Retry-After` 契约价值、登录防爆破 IP 限流扩展动手题与 MS-2 迈向 MS-3 异步削峰架构推导） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 1.1 节 & 第 1.2 节）**：Redis 指令 `ZREMRANGEBYSCORE`、`ZCARD`、`HMGET`、`HSET` 缺少即刻括号释义。
   - **修复方案**：分别补充简明功能说明（按时间区间删过期记录、统计集合总数、一次性读写 Hash 多个字段）。
2. **问题 2（第 2.1 节）**：`文件描述符` 与 `statement_timeout` 对 0 基础读者略显陌生。
   - **修复方案**：补齐“操作系统为每个网络连接分配的有限编号槽位”与“PostgreSQL 单条 SQL 最大允许执行时长参数，超时自动强杀慢查询”。
3. **问题 3（第 5.2 节 & 第 6 节）**：Locust 参数 `--headless -u 50 -r 10 -t 20s` 与 `--no-build-isolation --no-deps` 缺少逐项解释。
   - **修复方案**：逐一标注各参数含义，确保复制粘贴的每一串参数都知其所以然。

### 维度二：步骤连贯性检查
4. **问题 4（第 5.2 节步骤 4）**：若自学者跳过自动对比脚本直接运行 `locust -f .\loadtest\locustfile.py`，空库下压测 `TARGET_PRODUCT_ID=1` 会全报 404。
   - **修复方案**：在命令注释中增补前置准备提示（先经 Swagger 建 1 号商品并调 `/flash-sale/preload` 预热，或直接运行一键全自动的 `ms1_vs_ms2_benchmark.py`）。

---

## 3. 本地实测验证、压测真 Bug 捕杀与 `.gitignore` 检查记录
- **L3 分布式限流与熔断器实验室（真实 Docker Redis 7 `16403`）**：
  - 实验一（固定窗口突刺 vs 滑动窗口 Lua）：150ms 跨边界突发 10 次 -> 固定窗口放行 **`10` 次（2 倍超载突刺）** vs Redis ZSet + Lua 滑动窗口精准放行 **`5` 次、拦截 `5` 次**；
  - 实验二（Redis + Lua 令牌桶）：第 1 波突发 8 并发放行 **`5`**、限流 **`3`**（`retry_after_ms=199 ms`）；等 `0.45s` 后自动补桶再发 4 并发精准放行 **`2`**、限流 **`2`**；
  - 实验三（熔断器状态机）：`CLOSED -> OPEN -> HALF_OPEN -> CLOSED` 自愈全验证；验证后已 `down -v` 清理。
- **压测实战捕杀真 Bug（`order_repo.py`）**：
  - 首轮 240 并发压测精准暴露 `SqlAlchemyOrderRepository.create_order_with_stock_deduction` 在缺货分支先调用 `rollback()` 再读取 `product.name`/`product.sku` 触发异步 `MissingGreenlet` 500 的隐藏缺陷！修复为先提取错误文案再 `rollback()`，并沉淀至第 5.2 节与第 6 节第 1 坑。
- **旗舰项目 3（`P3-flash-commerce` MS-2 完整交付版 v2.0.0）实测**：
  - **MS-1 vs MS-2 实时压测对比（真实 PG 16 + Redis 7）**：
    - MS-1 直连 DB 行锁：`242.3 QPS`、`P50=857.7 ms`、`P95=892.2 ms`、`P99=896.5 ms`、`{201: 20, 409: 220}`、`PG库存=0`；
    - MS-2 Redis Lua + 令牌桶限流：**`462.7 QPS（+91.0%）`**、**`P50=397.4 ms（-53.7%）`**、**`P95=507.8 ms`**、**`P99=515.0 ms（-42.6%）`**、`{201: 20, 409: 223, 429: 5}`、`PG库存=0`；
    - 累计 40 件商品真实生成 40 笔订单，**0 超卖、0 个 5xx**！
  - `loadtest/locustfile.py` 通过 `python -m py_compile` 零语法错误校验；
  - 全套异步测试（开 Docker）：**`22 passed in 7.59s`**；停 Docker 降级复测：**`16 passed, 6 skipped in 9.00s`**。
- **文码一致性与 `.gitignore` 检查**：全部 4 份内嵌源码与磁盘文件逐字节校验 `exact_match=True`（100% 一致）；根目录 `.gitignore` 已完整覆盖，无需增补规则。
