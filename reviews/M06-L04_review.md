# M06-L04 自学者视角审查报告与优化记录

> **审查对象**：`docs/M06_senior_backend/M06-L04_celery_rabbitmq_and_outbox.md`、`demos/M06/L04/outbox_pattern_demo/`、`projects/p3_flash_commerce/`（**P3 Milestone 3 事件驱动与可靠异步完整版 v3.0.0**）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`POSIX fork()`、`SIGKILL`、`Log Tailing`、`kombu` 依赖来源、`aggregate_type/aggregate_id`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 0 处（独立三件套容器 `15464/16404/5674`、P3 `--profile mq` 成对启停提示、Windows Celery `--pool=solo` 铁律与 `0003` 迁移零漂移全部顺畅连贯） | — | 通过 |
| 3. 认知跨度检查 | 0 处（配齐“公司前台寄件登记本”与“15 分钟叫号作废沙漏”两大生活类比、全链路 Mermaid 架构图以及 At-Least-Once + 消费幂等 = Exactly-Once 递进剖析） | — | 通过 |
| 4. 深度与原理检查 | 0 处（深度讲透 DB 事务内严禁同步调 MQ/HTTP 的双重致命根因、`FOR UPDATE SKIP LOCKED` 并发跳锁扫描、Celery 四大防丢参数、DLX 延迟防队头阻塞与仅回补库存保留 `buyers` 防黄牛刷退机制） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 5 份内嵌源码经 PowerShell 脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖事务内直连 MQ 批判、Celery OOM 丢任务排雷、Outbox 重复发送窗口辨析、`failed` 死信告警动手单测与多梯度延迟队列破除队头阻塞思考） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 1.2 节）**：`POSIX fork()` 与 `SIGKILL` 缺少 0 基础大白话释义。
   - **修复方案**：分别补充“Linux/macOS 用来快速克隆子进程的底层系统调用”与“操作系统发出的强制立即终止进程信号，连 `finally` 代码都来不及跑”。
2. **问题 2（第 2.2 节）**：`Log Tailing` 英文术语缺少直觉解释。
   - **修复方案**：补充“日志尾随，像实时盯着账本最新一行一样持续读取数据库底层写入日志”。
3. **问题 3（第 3.2 节）**：代码里直接 `from kombu import ...`，自学者可能疑惑未手动装过 `kombu` 为何可用；此外 `aggregate_type`/`aggregate_id` 属于 DDD 术语。
   - **修复方案**：在代码块前增补「顺手科普」提示框，点明 `kombu` 是 Celery 官方内置的 AMQP 库（装 `celery` 即自带），并用“事件所属业务对象类型与唯一编号”解释 `aggregate_type/id`。

### 收尾 `.gitignore` 规则同步增补
4. **问题 4（根目录 `.gitignore`）**：本单元新引入 Celery Beat 调度器，默认会在当前目录生成 `celerybeat-schedule*` 与 `celerybeat.pid` 临时调度文件，原 `.gitignore` 尚未覆盖。
   - **修复方案**：已在根目录 `.gitignore` 第 5 节补充 `celerybeat-schedule*` 与 `celerybeat.pid` 忽略规则，防止后续误提交垃圾文件。

---

## 3. 本地实测验证记录
- **L3 Outbox + RabbitMQ DLX 实验室（真实 Docker PG 16 `15464` + Redis 7 `16404` + RabbitMQ 3 `5674`）**：
  - 实验一（Outbox 断点自愈）：MQ 断网时成功写入 2 笔订单 + 2 条 Outbox 事件（库存 `10 -> 7`）；首次 Relay 投递断网端口失败留存 `2` 条（`retry_count=1`，0 丢消息）；恢复真实 RabbitMQ 3 后 Relay 补发 `2` 条全部标记 `published`；
  - 实验二（DLX 3 秒延迟自动关单）：`3.00 s` 后死信队列弹出 2 条超时消息并手动 ACK——未支付 `ORD-UNPAID-001` 自动改为 `cancelled` 并双回补 PG & Redis 库存 `+2`（`7 -> 9`），已支付 `ORD-PAID-002` 与重复投递消息全部幂等跳过；验证后已 `down -v` 清理。
- **旗舰项目 3（`P3-flash-commerce` MS-3 完整交付版 v3.0.0）全套实测**：
  - `docker compose --profile mq up -d --wait` 三容器（PG 16 / Redis 7 / RabbitMQ 3）全健康；
  - Alembic 全流程：`alembic upgrade head`（`0001 -> 0003_outbox_events`）→ `alembic check`（`No new upgrade operations detected.` 零漂移）→ `alembic downgrade -1` → `alembic upgrade head` 全通过；
  - 全套测试（三容器在线）：**`26 passed in 9.34s`**（含 Celery 配置校验、PG 16 同事务 Outbox + 断网补发 + 幂等关单回补双库存、真实 RabbitMQ 3 DLX 1 秒延迟往返、以及 `outbox_events` 0 残留验真）；
  - 停容器降级复测：`docker compose --profile mq down -v` 后 `pytest -v` 输出 **`17 passed, 9 skipped in 15.20s`**；
  - 顺手将 `celery_app.py` 与 `dlx_consumer.py` 头部路径文档字符串改为原始字符串 `r"""..."""`，消除 Python 3.12+ 路径反斜杠转义告警。
- **文码一致性检查**：全部 5 份内嵌源码与磁盘文件逐字节校验 `exact_match=True`（100% 一致）。
