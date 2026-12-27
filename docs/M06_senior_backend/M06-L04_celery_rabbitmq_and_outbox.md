# M06-L04｜异步任务与可靠事件驱动：Celery + RabbitMQ + Outbox（+ 交付 P3 MS-3）

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 4 / 7 单元｜**`L3 困难` · P3 Milestone 3 正式收官！**）  
> **前置依赖**：`M04-L07`（RabbitMQ AMQP 与死信队列基础）、`M06-L02`（Redis Lua 与幂等性）、`M06-L03`（P3 MS-2 v2.0.0）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L04/outbox_pattern_demo/`（L3 核心实验室：独立 PG 16 `15464` + Redis 7 `16404` + RabbitMQ 3 `5674 / UI 15674`，现场实证 **MQ 断网期间正常下单 → Outbox 断点恢复补发 → DLX 延迟自动关单双回补 PG/Redis 库存**！）
> - `projects/p3_flash_commerce/`（**正式交付 P3 Milestone 3 事件驱动与可靠异步完整版 v3.0.0**：`docker-compose.yml` 新增 `--profile mq` RabbitMQ 3、Alembic `0003` 新增 `outbox_events` 发件箱表、下单同事务原子写 Outbox、`FOR UPDATE SKIP LOCKED` Outbox Relay、Celery 5 生产调优与 DLX 15 分钟超时自动关单消费者，全套 **26 条测试 `9.34 s` 全绿**！）

---

## 0. 本节学习导航与知识点难度分析

上一课我们交付了高并发抗压的 **P3 MS-2（v2.0.0）**，但在 `M06-L03` 结尾的架构深思中，我们留下了两个真实电商系统绕不过去的终极难题：

1. **僵尸订单永久霸占库存怎么办？** 如果 100 名用户抢到限量显卡生成了 `pending` 订单，但故意不付款，库存就会被永远锁死！电商标准解法是 **“15 分钟超时未支付自动关单并回滚库存”**——用定时轮询扫全表太慢且不精准，工业界标准武器是 **RabbitMQ 死信队列（DLX）延迟消息**！
2. **数据库写成功了，发 RabbitMQ 突然断网失败怎么办？** 只要系统同时操作 PostgreSQL 和 RabbitMQ，就会立刻撞上分布式系统最经典的“跨中间件双写一致性”深渊！今天我们要亲手落地微服务界最优雅的解题范式——**事务发件箱（Transactional Outbox）模式**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **Celery 架构（Producer / Broker / Worker / Backend）与生产调优** | `L2` | ① 分不清 **Broker（消息中转站，如 RabbitMQ）** 与 **Result Backend（存放任务返回值的结果库，如 Redis）** 的分工；<br>② **Windows 11 头号崩溃坑**：照着 Linux 教程敲 `celery worker` 直接崩溃，因为 Windows 没有 POSIX `fork()`，本地必须加 **`--pool=solo`**！ |
| **任务幂等、指数退避重试与死信告警** | `L3` | 习惯开 Celery 默认配置，根本不知道默认是 **收到任务立刻 ACK（`acks_late=False`）**——只要 Worker 执行到一半 OOM 被杀，这条下单/关单任务就**永久人间蒸发**！ |
| **事务发件箱（Transactional Outbox）模式** | `L3` | **最大认知误区**：觉得“我在 PostgreSQL 事务里顺手调一下 `rabbitmq.publish()`，如果 MQ 报错就让 DB 回滚，不就原子一致了吗？”——错得离谱！这不仅会让外部网络抖动死占数据库连接池，更解决不了“MQ 刚发完但 DB `COMMIT` 网络超时失败”导致的幽灵消息！ |
| **RabbitMQ 死信队列（DLX + TTL）实现 15 分钟超时关单** | `L3` | ① 纳闷“为什么延迟队列不能挂消费者？”——因为延迟队列就是靠**故意不消费，让消息静静躺到 TTL 过期变成死信**，再由 RabbitMQ 自动转发到真正干活的关单队列！<br>② 忘了处理“用户 3 分钟就付完款了，第 15 分钟延迟消息还是会准时到来”的场景——关单逻辑必须用 `WHERE status = 'pending'` 严格幂等防误关！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（真实 PG 16 + Redis 7 + RabbitMQ 3 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（核心 L3）：Transactional Outbox 断点自愈** | **公司前台的“寄件登记本（发件箱）”**：<br>销售签完合同（写 DB 订单），绝不会亲自冒着暴雨等快递员（绝不在 DB 事务里直连 MQ），而是**在签合同的同一张桌子上顺手把快递单放进前台发件箱（同事务写 `outbox_events`）**！就算外面快递站停业断网（MQ 宕机），合同照样秒签；等快递站恢复营业，专职邮差（Outbox Relay）挨个把发件箱里未寄出的包裹补发出去，一单不丢！ | `demos/M06/L04/outbox_pattern_demo/outbox_and_dlx_lab.py`（`实验一`） | ① MQ 宕机状态下正常写入 2 笔订单 + 2 条 Outbox 事件（PG/Redis 库存同步扣至 `7`）；<br>② Relay 首次投递断网端口：成功 `0`、失败留存 `2`（`retry_count=1`，0 丢消息）；<br>③ 恢复真实 RabbitMQ 3 后 Relay 补发：成功 **`2`**、失败 **`0`**，状态更新为 `published`！ | 借助单库本地 ACID 事务把业务写入与事件记录捆绑为原子操作，再用 `SELECT ... FOR UPDATE SKIP LOCKED` 异步中继投递，实现至少一次（At-Least-Once）可靠事件交付。 |
| **实验 2（核心 L3）：RabbitMQ DLX 超时自动关单回滚库存** | **餐厅“15 分钟叫号作废沙漏”**：<br>顾客领号下单后，服务员把号牌扔进一个 15 分钟才会漏完的沙漏盒（延迟队列，没人提前取）；15 分钟一到号牌自动掉进作废处理台（死信队列），工作人员先核对“这桌付款了吗？”——没付款立刻作废把空位退回（回补 PG + Redis 库存）；已付款则直接撕掉号牌绝不赶走客人！ | `demos/M06/L04/outbox_pattern_demo/outbox_and_dlx_lab.py`（`实验二`，默认 `--delay 3`，支持 `--delay 30`） | 延迟 `3.00 s` 后死信队列精准弹出 2 条消息并手动 ACK：<br>• 未支付 `ORD-UNPAID-001` 自动改为 `cancelled`，**PG & Redis 库存同步回补 `+2`（`7 -> 9`）**；<br>• 已支付 `ORD-PAID-002` 与重复投递的 `ORD-UNPAID-001` 全部幂等跳过，绝不误关、绝不多加库存！ | RabbitMQ 原生 `x-message-ttl` + `x-dead-letter-exchange` 实现零轮询延迟调度 + 消费者手动 ACK + 数据库条件更新 `WHERE status = 'pending'` 构成端到端幂等闭环。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **讲透事务内严禁直连外部 MQ/HTTP 的根因**：能清晰阐述为何必须使用 **Transactional Outbox** 而非在数据库事务内直接发消息或调外部 API。
2. **配置生产级 Celery 5 与 RabbitMQ DLX 拓扑**：熟练掌握 `task_acks_late`、`worker_prefetch_multiplier=1`、指数退避抖动重试及 Windows 11 `--pool=solo` 运行规范。
3. **跑通 P3 Milestone 3（v3.0.0）全链路闭环**：在本地通过 `docker compose --profile mq up -d --wait` + `alembic upgrade head` + `pytest -v` 验通 **26 条全绿测试**与 Outbox + DLX 实验室！

---

## 1. Celery 5 分布式异步架构与四大生产可靠性铁律（L2 / L3）

**Celery** 是 Python 生态中最成熟的**分布式异步任务队列（Distributed Task Queue，把耗时操作或异步事件交给独立后台进程池去削峰执行的框架）**。

### 1.1 一张图看懂 P3 MS-3 事件驱动与 Celery 全链路架构

```mermaid
flowchart LR
    Client["买家请求\nPOST /api/v1/orders"] --> API["FastAPI 应用\n(Producer 生产者)"]
    API -- "单事务 ACID 原子写入\norders + outbox_events" --> PG[("PostgreSQL 16\n业务表 + 发件箱表")]
    Beat["Celery Beat\n定时调度器 (每5秒)"] -- "触发扫表任务" --> Worker["Celery Worker\nOutbox Relay\n(FOR UPDATE SKIP LOCKED)"]
    Worker -- "读取 pending 事件" --> PG
    Worker -- "发布持久化延迟消息\ndelivery_mode=2" --> DelayQ["RabbitMQ 3 (Broker)\n延迟队列 p3.order.delay.900s.q\n(无消费者 · 等待 TTL 过期)"]
    DelayQ -- "15分钟超时变死信\n自动路由 DLX" --> TimeoutQ["RabbitMQ 3\n死信关单队列\np3.order.timeout.q"]
    TimeoutQ -- "手动 ACK 消费" --> Consumer["DLX 超时关单消费者\n(幂等 WHERE status='pending')"]
    Consumer -- "关单并回补 DB 库存" --> PG
    Consumer -- "清详情缓存 + 仅回补库存\n(保留 buyers 防黄牛)" --> Redis[("Redis 7\n缓存 / 秒杀池 / Result Backend")]
```

先扫清 Celery 四大核心组件术语：
- **Producer（任务生产者）**：发布任务的一方（如 FastAPI 接口或 Celery Beat）；
- **Broker（消息代理）**：存放待执行任务的“任务邮局”（本课程选用 **RabbitMQ 3**，原生支持可靠 ACK 与 DLX 死信路由）；
- **Worker（任务执行器）**：真正从邮局领任务并运行 Python 函数的后台独立进程；
- **Result Backend（结果后端）**：可选组件，用于暂存任务返回值与执行状态（本课程复用 **Redis 7** 的 DB 1，并配 `result_expires=3600` 防止爆内存）；
- **Celery Beat（定时调度器）**：类似分布式闹钟（Cron），按周期定时派发任务（如每 5 秒触发一次 `dispatch_outbox_events`）。

### 1.2 Celery 生产级防丢任务四大黄金配置（P3 `celery_app.py` 已内置）

| 配置项 | 默认值（坑！） | 生产推荐值 | 解决什么致命生产事故？ |
| :--- | :---: | :---: | :--- |
| **`task_acks_late`** | `False` | **`True`** | 默认 Worker 一领到任务还没执行完就先给 RabbitMQ 发 ACK，一旦执行中途进程被杀任务永久丢失！设为 `True` 后必须**等函数正常返回才发 ACK**！ |
| **`task_reject_on_worker_lost`** | `False` | **`True`** | 当 Worker 因内存溢出（OOM）被操作系统直接 **`SIGKILL`（强制立即终止进程信号，连 `finally` 代码都来不及跑）**强杀时，RabbitMQ 立即把未确认任务重新放回队列交给其他健康 Worker！ |
| **`worker_prefetch_multiplier`** | `4` | **`1`** | 默认每个 Worker 一口气预抓 4 条任务囤在手里；若第 1 条是 30 秒慢任务，后面 3 条快任务全被饿死干等！设为 `1` 实现“做完一条再领下一条”的公平调度！ |
| **指数退避 + 随机抖动重试** | 无 | `autoretry_for=(Exception,)`<br>`retry_backoff=True`<br>`retry_jitter=True` | 下游偶发抖动时按 `2s -> 4s -> 8s -> 16s` 叠加随机偏移自动重试，既能自愈又防止成千上万失败任务同一秒集体重试把下游打死！ |

> **⚠️ Windows 11 专属铁律（必记！）**：  
> Linux 生产环境运行 Celery 默认用 `prefork` 多进程池，但 **Windows 操作系统不支持 POSIX `fork()`（Linux/macOS 用来快速克隆子进程的底层系统调用）**！在 Windows 11 PowerShell 本地启动 Celery Worker **必须加 `--pool=solo`（单进程池）或 `--pool=threads`**，否则一启动就会抛出 `ValueError: not enough values to unpack`！

---

## 2. 事务发件箱（Transactional Outbox）模式：为什么绝不能在 DB 事务内发 MQ？（L3）

这是本节 **DoD 必考核心架构原理**。假设下单后需要发一条“15 分钟超时关单”消息到 RabbitMQ，初学者常写出两种看似合理、实则灾难的代码：

### 2.1 反面教材：为什么“跨 DB 与 MQ 直接双写”注定无解？

- **反模式 A（在数据库事务外：先 `COMMIT` DB，再发 MQ）**：
  - PostgreSQL 刚提交完订单，下一毫秒 RabbitMQ 闪断或应用进程重启 → **数据库里已经扣了库存建了单，但 RabbitMQ 压根没收到超时关单消息** → 如果买家不付款，这笔库存将永久变成僵尸锁死！
- **反模式 B（在数据库事务内：`INSERT order` → 同步 `rabbitmq.publish()` → `COMMIT` DB）**：
  1. **长事务拖死数据库连接池**：RabbitMQ 或外部 HTTP 哪怕抖动 5 秒，你的 PostgreSQL 事务就会霸占着数据库连接和商品行锁整整 5 秒，高并发下瞬间把 30 个连接池全部耗尽拖垮全站！
  2. **依然无法保证原子性**：就算 `rabbitmq.publish()` 成功发出去了，最后一行 `await session.commit()` 时 PostgreSQL 突然报死锁或连接断开回滚了——**数据库里根本没有这笔订单，但 RabbitMQ 里已经发出了一条无法撤回的“幽灵消息”！**

### 2.2 工业界终极正解：Transactional Outbox（事务发件箱模式）

破局思路极其优雅：**既然无法让 PostgreSQL 和 RabbitMQ 共享一个分布式事务，那就只操作 PostgreSQL 自己！**
1. **同事务原子落盘**：在 PostgreSQL 里建一张 **`outbox_events`（发件箱表）**。下单事务内**绝不碰任何外部网络**，只做两件纯本地数据库写入：插入 `orders` 表 + 插入 `outbox_events` 表（状态 `pending`），一起 `COMMIT`！—— **要么订单和事件同时成功，要么同时回滚，100% 原子一致！**
2. **独立中继异步投递（Outbox Relay）**：由后台 Celery Beat / 独立进程定期扫描 `outbox_events` 表，把 `pending` 事件发往 RabbitMQ，发送成功后再将状态改为 `published`；如果 RabbitMQ 正在维护宕机，只需递增 `retry_count` 记录 `last_error`，等 MQ 恢复后自动补发（超过 `max_retries` 标记为 `failed` 并触发告警进入人工/死信排查）！
3. **多副本并发防重复扫描神技：`SELECT ... FOR UPDATE SKIP LOCKED`**：
   - 当你部署了 3 个 Outbox Relay 副本同时扫表时，普通 `SELECT` 会让 3 台机器抓到同一批事件发 3 遍！
   - 加上 PostgreSQL 原生支持的 **`FOR UPDATE SKIP LOCKED`（锁住我抢到的这 50 行，如果某行已被其他 Relay 实例锁住就直接跳过不排队，去拿后面没锁的行！）**，多台 Relay 可以无阻塞并发水平扩展！
4. **超大规模进阶认知（Log Tailing / CDC）**：当每秒写入数万条事件时，高频轮询扫表会给 DB 带来压力，大厂会改用 **Debezium** 通过 **Log Tailing（日志尾随，像实时盯着账本最新一行一样持续读取数据库底层写入日志）**直接监听 PostgreSQL 的 **WAL（预写日志）** 流式捕获 `outbox_events` 的新增行并推入 MQ，实现**零轮询、毫秒级延迟**的事务发件箱！

> **一致性提示（At-Least-Once 至少一次交付）**：  
> 思考一个边界场景——如果 Outbox Relay 刚把消息成功发进 RabbitMQ，还没来得及把 `outbox_events.status` 更新成 `published` 时进程就断电了，重启后它会把同一条消息**再发第 2 遍**！因此，**Transactional Outbox 保证的是“至少一次交付（绝不丢消息）”，必须配合下游消费者的幂等设计（如 `WHERE status = 'pending'`）才能构成完美的“端到端精确一次（Exactly-Once Effect）”！**

---

## 3. L3 核心实验室：Outbox 断点自愈 + RabbitMQ DLX 延迟关单（完整零省略）

### 3.1 独立三件套容器（PG 16 `15464` + Redis 7 `16404` + RabbitMQ 3 `5674`）

> **文件路径**：`demos/M06/L04/outbox_pattern_demo/docker-compose.yml`

```yaml
# ==============================================================================
# M06-L04 L3 实验室基础设施：Transactional Outbox 断点恢复 + RabbitMQ DLX 延迟关单
# 路径：demos/M06/L04/outbox_pattern_demo/docker-compose.yml
#
# 端口规划（避免与 P2/P3、M04-L07 及 M06-L01~L03 所有实验端口冲突）：
#   - PostgreSQL 16      ：宿主机 15464 -> 容器 5432
#   - Redis 7            ：宿主机 16404 -> 容器 6379
#   - RabbitMQ 3 (AMQP)  ：宿主机 5674  -> 容器 5672
#   - RabbitMQ 3 (Web UI)：宿主机 15674 -> 容器 15672（http://127.0.0.1:15674，账号 outbox / outbox_pass）
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动实验容器：docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml up -d --wait
#   2. 运行实证实验：python .\demos\M06\L04\outbox_pattern_demo\outbox_and_dlx_lab.py --delay 3
#   3. 停止彻底清理：docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m06-l04-outbox-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m06_l04_postgres
    ports:
      - "${M06_L04_PG_PORT:-15464}:5432"
    environment:
      POSTGRES_USER: "${M06_L04_PG_USER:-outbox_user}"
      POSTGRES_PASSWORD: "${M06_L04_PG_PASS:-outbox_pass}"
      POSTGRES_DB: "${M06_L04_PG_DB:-outbox_shop_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${M06_L04_PG_USER:-outbox_user} -d ${M06_L04_PG_DB:-outbox_shop_db}"]
      interval: 3s
      timeout: 3s
      retries: 15

  redis:
    image: redis:7-alpine
    container_name: m06_l04_redis
    ports:
      - "${M06_L04_REDIS_PORT:-16404}:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 3s
      timeout: 3s
      retries: 10

  rabbitmq:
    image: rabbitmq:3-management-alpine
    container_name: m06_l04_rabbitmq
    ports:
      - "${M06_L04_AMQP_PORT:-5674}:5672"
      - "${M06_L04_AMQP_UI_PORT:-15674}:15672"
    environment:
      RABBITMQ_DEFAULT_USER: "${M06_L04_MQ_USER:-outbox}"
      RABBITMQ_DEFAULT_PASS: "${M06_L04_MQ_PASS:-outbox_pass}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 5s
      timeout: 5s
      retries: 15
```

### 3.2 Outbox 断点恢复 + DLX 延迟自动关单完整源码

> **顺手科普（消除黑盒）**：下方代码中 `from kombu import Connection, ...` 里的 **`kombu`** 是 Celery 官方自带的底层 RabbitMQ/AMQP 通信库，只要安装了 `celery` 就已自动就绪，无需额外 `pip install`！另外，发件箱表里的 `aggregate_type` / `aggregate_id` 是领域驱动设计（DDD）常用命名，大白话就是“这条事件属于哪类业务对象（如 `order`）及其唯一编号（如订单号）”。

> **文件路径**：`demos/M06/L04/outbox_pattern_demo/outbox_and_dlx_lab.py`

```python
"""M06-L04 L3 核心实验室：Transactional Outbox 断网断点恢复 + RabbitMQ DLX 超时未支付自动关单回滚库存。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml up -d --wait
    2. python .\demos\M06\L04\outbox_pattern_demo\outbox_and_dlx_lab.py --delay 3
       （注：也可传 --delay 30 体验 30 秒真实延迟并在 http://127.0.0.1:15674 观察队列堆积！）
    3. docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml down -v

你将亲眼见证两大分布式可靠性核心闭环：
    1. Outbox 断点恢复：RabbitMQ 断网不可达时，下单仍 100% 成功提交订单 + Outbox 事件（同事务原子落盘）；
       Relay 首次投递失败仅递增 retry_count 绝不丢消息；MQ 恢复后自动扫描 FOR UPDATE SKIP LOCKED 补发成功！
    2. DLX 延迟自动关单：订单进入 RabbitMQ 延迟队列，到期自动转入死信队列触发超时关单消费者——
       未支付订单自动改为 cancelled 并双回补 PostgreSQL + Redis 库存；已支付订单被幂等保护绝不误关！
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from typing import Any

import asyncpg
import redis.asyncio as aioredis
from kombu import Connection, Consumer, Exchange, Producer, Queue

PG_DSN = os.getenv(
    "M06_L04_PG_DSN",
    "postgresql://outbox_user:outbox_pass@127.0.0.1:15464/outbox_shop_db",
)
REDIS_URL = os.getenv("M06_L04_REDIS_URL", "redis://127.0.0.1:16404/0")
REAL_AMQP_URL = os.getenv("M06_L04_AMQP_URL", "amqp://outbox:outbox_pass@127.0.0.1:5674//")
BROKEN_AMQP_URL = "amqp://outbox:outbox_pass@127.0.0.1:19999//"  # 故意指向不通端口模拟 MQ 宕机！


async def init_schema(pool: asyncpg.Pool, rds: aioredis.Redis) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ob_products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                stock INTEGER NOT NULL CHECK (stock >= 0)
            );
            CREATE TABLE IF NOT EXISTS ob_orders (
                order_no VARCHAR(40) PRIMARY KEY,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                status VARCHAR(20) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ob_outbox_events (
                id BIGSERIAL PRIMARY KEY,
                aggregate_id VARCHAR(40) NOT NULL,
                event_type VARCHAR(40) NOT NULL,
                payload TEXT NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT
            );
            TRUNCATE TABLE ob_products, ob_orders, ob_outbox_events RESTART IDENTITY;
            INSERT INTO ob_products (id, name, stock) VALUES (1, '限量机械键盘', 10);
            """
        )
    await rds.flushdb()
    await rds.set("ob:flash:stock:1", "10")


async def place_order_with_outbox(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    *,
    order_no: str,
    quantity: int,
    mark_paid: bool = False,
) -> None:
    """核心铁律：在同一个 PostgreSQL 事务内原子写入订单 + 扣库存 + 写 Outbox 事件，绝不在事务内连 MQ！"""
    await rds.decrby("ob:flash:stock:1", quantity)
    status = "paid" if mark_paid else "pending"
    payload = json.dumps({"order_no": order_no, "product_id": 1, "quantity": quantity})
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("UPDATE ob_products SET stock = stock - $1 WHERE id = 1", quantity)
            await conn.execute(
                "INSERT INTO ob_orders (order_no, product_id, quantity, status) VALUES ($1, 1, $2, $3)",
                order_no,
                quantity,
                status,
            )
            await conn.execute(
                """
                INSERT INTO ob_outbox_events (aggregate_id, event_type, payload, status)
                VALUES ($1, 'order.timeout_check', $2, 'pending')
                """,
                order_no,
                payload,
            )


def publish_to_delay_queue(amqp_url: str, payload_json: str, *, delay_sec: int) -> None:
    """使用 RabbitMQ TTL + DLX（死信交换机）拓扑投递延迟消息（开启持久化与连接超时）。"""
    delay_ex = Exchange("demo.order.delay.ex", type="direct", durable=True)
    dlx_ex = Exchange("demo.order.dlx.ex", type="direct", durable=True)

    # 延迟队列不挂任何消费者，TTL 到期后由 RabbitMQ 自动转发到死信交换机 -> 超时关单队列！
    delay_queue = Queue(
        name=f"demo.order.delay.{delay_sec}s.q",
        exchange=delay_ex,
        routing_key=f"delay.{delay_sec}s",
        durable=True,
        queue_arguments={
            "x-message-ttl": delay_sec * 1000,
            "x-dead-letter-exchange": "demo.order.dlx.ex",
            "x-dead-letter-routing-key": "order.timeout",
        },
    )
    timeout_queue = Queue(
        name="demo.order.timeout.q",
        exchange=dlx_ex,
        routing_key="order.timeout",
        durable=True,
    )

    with Connection(amqp_url, connect_timeout=2) as conn:
        channel = conn.channel()
        delay_queue.maybe_bind(channel)
        delay_queue.declare()
        timeout_queue.maybe_bind(channel)
        timeout_queue.declare()
        producer = Producer(channel, exchange=delay_ex, routing_key=f"delay.{delay_sec}s")
        producer.publish(
            payload_json,
            content_type="application/json",
            delivery_mode=2,  # 2 = 磁盘持久化消息，防止 RabbitMQ 重启丢消息！
        )


async def run_outbox_relay_once(pool: asyncpg.Pool, *, amqp_url: str, delay_sec: int) -> tuple[int, int]:
    """Outbox 中继投递器：使用 FOR UPDATE SKIP LOCKED 并发安全扫描待发事件，失败重试绝不丢单！"""
    published = 0
    failed = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            rows = await conn.fetch(
                """
                SELECT id, aggregate_id, payload, retry_count
                FROM ob_outbox_events
                WHERE status = 'pending'
                ORDER BY id ASC
                LIMIT 20
                FOR UPDATE SKIP LOCKED
                """
            )
            for row in rows:
                try:
                    await asyncio.to_thread(
                        publish_to_delay_queue, amqp_url, row["payload"], delay_sec=delay_sec
                    )
                    await conn.execute(
                        "UPDATE ob_outbox_events SET status = 'published', last_error = NULL WHERE id = $1",
                        row["id"],
                    )
                    published += 1
                except Exception as exc:
                    await conn.execute(
                        """
                        UPDATE ob_outbox_events
                        SET retry_count = retry_count + 1, last_error = $2
                        WHERE id = $1
                        """,
                        row["id"],
                        str(exc)[:200],
                    )
                    failed += 1
    return published, failed


def consume_timeout_messages(amqp_url: str, *, expected_count: int, timeout_s: float) -> list[dict[str, Any]]:
    """消费 RabbitMQ 死信队列中的超时关单事件（手动 ACK 确保处理完再确认）。"""
    dlx_ex = Exchange("demo.order.dlx.ex", type="direct", durable=True)
    timeout_queue = Queue(
        name="demo.order.timeout.q",
        exchange=dlx_ex,
        routing_key="order.timeout",
        durable=True,
    )
    received: list[dict[str, Any]] = []

    def _on_message(body: Any, message: Any) -> None:
        data = json.loads(body) if isinstance(body, str) else body
        received.append(data)
        message.ack()  # 手动 ACK：绝不用自动 ACK！

    with Connection(amqp_url, connect_timeout=3) as conn:
        with Consumer(conn, queues=[timeout_queue], callbacks=[_on_message], accept=["json"]):
            deadline = time.monotonic() + timeout_s
            while len(received) < expected_count and time.monotonic() < deadline:
                try:
                    conn.drain_events(timeout=0.5)
                except TimeoutError:
                    continue
    return received


async def handle_timeout_cancel(pool: asyncpg.Pool, rds: aioredis.Redis, event: dict[str, Any]) -> str:
    """幂等超时关单处理器：仅当订单仍为 pending 时才关单并回补 PG + Redis 库存，已支付订单绝对安全！"""
    order_no = str(event["order_no"])
    product_id = int(event["product_id"])
    quantity = int(event["quantity"])

    async with pool.acquire() as conn:
        async with conn.transaction():
            updated = await conn.fetchval(
                """
                UPDATE ob_orders
                SET status = 'cancelled'
                WHERE order_no = $1 AND status = 'pending'
                RETURNING order_no
                """,
                order_no,
            )
            if updated is None:
                return f"跳过 {order_no}（非 pending 状态或已被处理，幂等保护生效！）"

            await conn.execute(
                "UPDATE ob_products SET stock = stock + $1 WHERE id = $2",
                quantity,
                product_id,
            )
    await rds.incrby(f"ob:flash:stock:{product_id}", quantity)
    return f"已超时自动关单 {order_no}（pending -> cancelled），并回补 PG & Redis 库存 +{quantity}！"


async def main(delay_sec: int) -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=2, max_size=10)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await init_schema(pool, rds)

        print("=" * 78)
        print("实验一（核心 L3）：Transactional Outbox 断点恢复（模拟 RabbitMQ 宕机期间正常下单）")
        print("=" * 78)
        # 下两笔单：ORD-UNPAID-001（未支付，买 2 件）与 ORD-PAID-002（已支付，买 1 件）
        await place_order_with_outbox(pool, rds, order_no="ORD-UNPAID-001", quantity=2, mark_paid=False)
        await place_order_with_outbox(pool, rds, order_no="ORD-PAID-002", quantity=1, mark_paid=True)

        async with pool.acquire() as conn:
            pg_stock_after_buy = await conn.fetchval("SELECT stock FROM ob_products WHERE id = 1")
        redis_stock_after_buy = int(await rds.get("ob:flash:stock:1") or 0)
        print(
            f"  [1. MQ 宕机状态下正常下单] 已写入 2 笔订单 + 2 条 Outbox 事件 | "
            f"PG库存={pg_stock_after_buy} | Redis库存={redis_stock_after_buy}"
        )

        # Relay 尝试向断网端口投递 -> 失败但 0 丢消息，retry_count 自动 +1
        pub1, fail1 = await run_outbox_relay_once(pool, amqp_url=BROKEN_AMQP_URL, delay_sec=delay_sec)
        print(f"  [2. Relay 首次投递断网 MQ] 成功={pub1} | 失败留存={fail1}（Outbox 仍为 pending，retry_count=1，零消息丢失！）")
        assert pub1 == 0 and fail1 == 2

        # MQ 恢复正常 -> Relay 自动扫描补发成功！
        pub2, fail2 = await run_outbox_relay_once(pool, amqp_url=REAL_AMQP_URL, delay_sec=delay_sec)
        print(f"  [3. MQ 恢复后 Relay 补发 ] 成功={pub2} | 失败={fail2}（全部 Outbox 已标记 published 并进入 {delay_sec}s 延迟队列！）\n")
        assert pub2 == 2 and fail2 == 0

        print("=" * 78)
        print(f"实验二（核心 L3）：RabbitMQ DLX {delay_sec} 秒超时自动关单并双回补 PG + Redis 库存")
        print("=" * 78)
        print(f"  [等待延迟到期] 消息正在 RabbitMQ 延迟队列倒计时 {delay_sec} 秒，到期自动路由至死信队列...")
        t0 = time.perf_counter()
        events = await asyncio.to_thread(
            consume_timeout_messages,
            REAL_AMQP_URL,
            expected_count=2,
            timeout_s=delay_sec + 8.0,
        )
        waited = time.perf_counter() - t0
        print(f"  [死信队列触发] {waited:.2f} s 后成功收到 {len(events)} 条超时关单事件（已手动 ACK）！")
        assert len(events) == 2

        for ev in events:
            msg = await handle_timeout_cancel(pool, rds, ev)
            print(f"    -> {msg}")

        # 幂等复测：故意重放一次 ORD-UNPAID-001 超时消息 -> 绝不重复回补库存！
        replay_msg = await handle_timeout_cancel(pool, rds, {"order_no": "ORD-UNPAID-001", "product_id": 1, "quantity": 2})
        print(f"    -> [重复消息幂等复测] {replay_msg}")

        async with pool.acquire() as conn:
            final_pg_stock = await conn.fetchval("SELECT stock FROM ob_products WHERE id = 1")
            statuses = dict(await conn.fetch("SELECT order_no, status FROM ob_orders ORDER BY order_no"))
        final_redis_stock = int(await rds.get("ob:flash:stock:1") or 0)
        print(
            f"\n  [最终一致性核验] 订单状态={statuses} | PG库存={final_pg_stock}（10-2-1+2=9）| "
            f"Redis库存={final_redis_stock}（严格一致！）"
        )
        assert statuses == {"ORD-PAID-002": "paid", "ORD-UNPAID-001": "cancelled"}
        assert final_pg_stock == 9 and final_redis_stock == 9
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="M06-L04 Outbox + RabbitMQ DLX 延迟关单实验室")
    parser.add_argument("--delay", type=int, default=3, help="模拟超时关单延迟秒数（默认 3 秒，可设 30 秒观察 UI）")
    args = parser.parse_args()
    asyncio.run(main(delay_sec=max(1, args.delay)))
```

### 3.3 运行命令与真实实测输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce

# 1. 启动 M06-L04 独立三件套容器（PG 16: 15464 + Redis 7: 16404 + RabbitMQ 3: 5674 / UI 15674）
docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml up -d --wait

# 2. 运行 Outbox 断点恢复 + 3 秒超时自动关单实验（也可传 --delay 30 在浏览器 http://127.0.0.1:15674 实时看消息流转！）
python .\demos\M06\L04\outbox_pattern_demo\outbox_and_dlx_lab.py --delay 3

# 3. 实验完毕后彻底清理容器
docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml down -v
```

**预期终端输出（真实 PG 16 + Redis 7 + RabbitMQ 3 实测）**：

```text
==============================================================================
实验一（核心 L3）：Transactional Outbox 断点恢复（模拟 RabbitMQ 宕机期间正常下单）
==============================================================================
  [1. MQ 宕机状态下正常下单] 已写入 2 笔订单 + 2 条 Outbox 事件 | PG库存=7 | Redis库存=7
  [2. Relay 首次投递断网 MQ] 成功=0 | 失败留存=2（Outbox 仍为 pending，retry_count=1，零消息丢失！）
  [3. MQ 恢复后 Relay 补发 ] 成功=2 | 失败=0（全部 Outbox 已标记 published 并进入 3s 延迟队列！）

==============================================================================
实验二（核心 L3）：RabbitMQ DLX 3 秒超时自动关单并双回补 PG + Redis 库存
==============================================================================
  [等待延迟到期] 消息正在 RabbitMQ 延迟队列倒计时 3 秒，到期自动路由至死信队列...
  [死信队列触发] 3.00 s 后成功收到 2 条超时关单事件（已手动 ACK）！
    -> 已超时自动关单 ORD-UNPAID-001（pending -> cancelled），并回补 PG & Redis 库存 +2！
    -> 跳过 ORD-PAID-002（非 pending 状态或已被处理，幂等保护生效！）
    -> [重复消息幂等复测] 跳过 ORD-UNPAID-001（非 pending 状态或已被处理，幂等保护生效！）

  [最终一致性核验] 订单状态={'ORD-PAID-002': 'paid', 'ORD-UNPAID-001': 'cancelled'} | PG库存=9（10-2-1+2=9）| Redis库存=9（严格一致！）
```

---

## 4. 正式交付旗舰项目 P3 Milestone 3（v3.0.0）全链路指南

现在，**`projects/p3_flash_commerce/`** 已正式升级至 **Milestone 3 完整版（v3.0.0）**：
- `docker-compose.yml` 新增 `--profile mq` 按需编排 **RabbitMQ 3**（AMQP `5683` / 管理界面 `15683`，平时不加 `--profile mq` 节省 Win11 内存）；
- Alembic 新增 `0003_outbox_events` 迁移创建 `outbox_events` 发件箱表，下单同事务自动落盘事件；
- 新增 `src/flash_commerce/workers/` 包：`outbox_relay.py`、`celery_app.py`、`tasks.py`、`dlx_consumer.py`！

### 4.1 P3 生产级 Outbox Relay 与 Celery 5 核心源码（完整零省略）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/workers/outbox_relay.py`

```python
"""P3 MS-3 事务发件箱中继器（Outbox Relay）与 RabbitMQ DLX 延迟队列发布器。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from kombu import Connection, Exchange, Producer, Queue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.logging import get_logger
from flash_commerce.models.outbox import OutboxEvent, OutboxEventStatus

outbox_log = get_logger("flash_commerce.outbox")

ORDER_DELAY_EXCHANGE = "p3.order.delay.ex"
ORDER_DLX_EXCHANGE = "p3.order.dlx.ex"
ORDER_TIMEOUT_QUEUE = "p3.order.timeout.q"
ORDER_TIMEOUT_ROUTING_KEY = "order.timeout"


class EventPublisherProtocol(Protocol):
    """事件发布抽象协议（生产用 RabbitMQ DLX 发布器，单测用内存/故障注入发布器）。"""

    def publish_order_timeout_event(self, payload_json: str, *, delay_sec: int) -> None: ...


class RabbitMQDelayPublisher:
    """基于 kombu 的 RabbitMQ 3 DLX 延迟消息发布器（开启持久化 delivery_mode=2 与连接超时）。"""

    def __init__(self, amqp_url: str, *, connect_timeout: float = 3.0) -> None:
        self._amqp_url = amqp_url
        self._connect_timeout = connect_timeout

    def publish_order_timeout_event(self, payload_json: str, *, delay_sec: int) -> None:
        delay_ex = Exchange(ORDER_DELAY_EXCHANGE, type="direct", durable=True)
        dlx_ex = Exchange(ORDER_DLX_EXCHANGE, type="direct", durable=True)
        routing_key = f"delay.{delay_sec}s"

        delay_queue = Queue(
            name=f"p3.order.delay.{delay_sec}s.q",
            exchange=delay_ex,
            routing_key=routing_key,
            durable=True,
            queue_arguments={
                "x-message-ttl": delay_sec * 1000,
                "x-dead-letter-exchange": ORDER_DLX_EXCHANGE,
                "x-dead-letter-routing-key": ORDER_TIMEOUT_ROUTING_KEY,
            },
        )
        timeout_queue = Queue(
            name=ORDER_TIMEOUT_QUEUE,
            exchange=dlx_ex,
            routing_key=ORDER_TIMEOUT_ROUTING_KEY,
            durable=True,
        )

        with Connection(self._amqp_url, connect_timeout=self._connect_timeout) as conn:
            channel = conn.channel()
            delay_queue.maybe_bind(channel)
            delay_queue.declare()
            timeout_queue.maybe_bind(channel)
            timeout_queue.declare()
            producer = Producer(channel, exchange=delay_ex, routing_key=routing_key)
            producer.publish(
                payload_json,
                content_type="application/json",
                delivery_mode=2,  # 磁盘持久化，防止 RabbitMQ 节点重启丢消息
            )


@dataclass(slots=True)
class RelayBatchStats:
    scanned: int
    published: int
    retried: int
    dead_lettered: int


class OutboxRelay:
    """并发安全的 Outbox 中继投递器：利用 PostgreSQL FOR UPDATE SKIP LOCKED 支持多副本水平扩展！"""

    def __init__(
        self,
        publisher: EventPublisherProtocol,
        *,
        delay_sec: int = 900,
        max_retries: int = 5,
    ) -> None:
        self._publisher = publisher
        self._delay_sec = delay_sec
        self._max_retries = max_retries

    async def relay_batch(
        self,
        session: AsyncSession,
        *,
        batch_size: int = 50,
    ) -> RelayBatchStats:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == OutboxEventStatus.PENDING.value)
            .order_by(OutboxEvent.id.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        events = list((await session.scalars(stmt)).all())

        published = 0
        retried = 0
        dead_lettered = 0

        for ev in events:
            try:
                await asyncio.to_thread(
                    self._publisher.publish_order_timeout_event,
                    ev.payload,
                    delay_sec=self._delay_sec,
                )
                ev.status = OutboxEventStatus.PUBLISHED.value
                ev.published_at = datetime.now(UTC)
                ev.last_error = None
                published += 1
            except Exception as exc:
                ev.retry_count += 1
                ev.last_error = str(exc)[:500]
                if ev.retry_count >= self._max_retries:
                    ev.status = OutboxEventStatus.FAILED.value
                    dead_lettered += 1
                    outbox_log.error(
                        "outbox.event_dead_lettered",
                        event_id=ev.id,
                        aggregate_id=ev.aggregate_id,
                        retry_count=ev.retry_count,
                        error=ev.last_error,
                    )
                else:
                    retried += 1
                    outbox_log.warning(
                        "outbox.event_publish_retry",
                        event_id=ev.id,
                        aggregate_id=ev.aggregate_id,
                        retry_count=ev.retry_count,
                        error=ev.last_error,
                    )

        await session.commit()
        return RelayBatchStats(
            scanned=len(events),
            published=published,
            retried=retried,
            dead_lettered=dead_lettered,
        )
```

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/workers/celery_app.py`

```python
r"""P3 MS-3 Celery 5 生产级异步任务应用配置（RabbitMQ Broker + Redis Backend + 可靠性调优）。

Windows 11 PowerShell 启动 Celery Worker 命令（牢记 Windows 必须加 --pool=solo！）：
    cd E:\workspace\pythonExpert\projects\p3_flash_commerce
    $env:PYTHONPATH = "src"
    celery -A flash_commerce.workers.celery_app:celery_app worker --loglevel=info --pool=solo

启动 Celery Beat 定时调度器（每 5 秒触发一次 Outbox Relay 扫表补发）：
    celery -A flash_commerce.workers.celery_app:celery_app beat --loglevel=info
"""

from __future__ import annotations

from celery import Celery

from flash_commerce.core.config import get_settings


def create_celery_app() -> Celery:
    settings = get_settings()
    app = Celery(
        "flash_commerce",
        broker=settings.rabbitmq_url,
        backend=settings.celery_result_backend,
        include=["flash_commerce.workers.tasks"],
    )
    # 工业界四大生产可靠性调优铁律：
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        # 1. 任务真正执行完毕后再向 RabbitMQ 发送 ACK（防 Worker 崩溃丢任务！）
        task_acks_late=True,
        # 2. Worker 意外强杀（OOM / SIGKILL）时重新入队而非静默丢弃
        task_reject_on_worker_lost=True,
        # 3. 每次仅预取 1 条任务，防止慢任务饿死其他空闲 Worker
        worker_prefetch_multiplier=1,
        # 4. 限制任务结果在 Redis 中的保留时长，防止内存泄漏
        result_expires=3600,
        # 5. Celery Beat 定时驱动 Outbox Relay 扫表投递（默认每 5 秒）
        beat_schedule={
            "relay-pending-outbox-events-every-5s": {
                "task": "flash_commerce.dispatch_outbox_events",
                "schedule": 5.0,
            },
        },
    )
    return app


celery_app = create_celery_app()
```

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/workers/tasks.py`

```python
"""P3 MS-3 Celery 生产任务集：Outbox 中继投递 + 幂等超时自动关单回滚库存（含指数退避重试）。"""

from __future__ import annotations

import asyncio
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import ProductCacheProtocol
from flash_commerce.repositories.flash_sale_store import RedisFlashSaleStore
from flash_commerce.repositories.order_repo import SqlAlchemyOrderRepository
from flash_commerce.repositories.product_cache import RedisProductCache
from flash_commerce.workers.celery_app import celery_app
from flash_commerce.workers.outbox_relay import OutboxRelay, RabbitMQDelayPublisher

task_log = get_logger("flash_commerce.tasks")


async def execute_auto_cancel_unpaid_order(
    session: AsyncSession,
    *,
    order_id: int,
    product_cache: ProductCacheProtocol | None = None,
    flash_sale_store: Any | None = None,
) -> dict[str, Any]:
    """核心幂等关单执行器（可供 Celery Task、DLX 消费者与单元测试共享复用！）。"""
    order_repo = SqlAlchemyOrderRepository(session)
    cancelled = await order_repo.auto_cancel_if_pending(order_id)
    if cancelled is None:
        return {"order_id": order_id, "action": "skipped_not_pending"}

    # 关单提交成功后，联动清理商品详情缓存并回补 Redis 秒杀池库存（保留 buyers 集合防黄牛刷退）
    for item in cancelled.items:
        if product_cache is not None:
            await product_cache.delete_product(item.product_id)
        if flash_sale_store is not None:
            await flash_sale_store.restore_stock_only(item.product_id, quantity=item.quantity)

    task_log.info(
        "order.auto_cancelled_on_timeout",
        order_id=cancelled.id,
        order_no=cancelled.order_no,
        restored_items=len(cancelled.items),
    )
    return {
        "order_id": cancelled.id,
        "order_no": cancelled.order_no,
        "action": "cancelled_and_restored",
    }


async def _run_outbox_relay_batch(batch_size: int = 50) -> dict[str, int]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    publisher = RabbitMQDelayPublisher(settings.rabbitmq_url)
    relay = OutboxRelay(publisher, delay_sec=settings.order_payment_timeout_sec)
    try:
        async with session_factory() as session:
            stats = await relay.relay_batch(session, batch_size=batch_size)
        return {
            "scanned": stats.scanned,
            "published": stats.published,
            "retried": stats.retried,
            "dead_lettered": stats.dead_lettered,
        }
    finally:
        await engine.dispose()


async def _run_auto_cancel_order(order_id: int) -> dict[str, Any]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    rds = aioredis.from_url(settings.redis_url, decode_responses=True, socket_timeout=3.0)
    try:
        async with session_factory() as session:
            return await execute_auto_cancel_unpaid_order(
                session,
                order_id=order_id,
                product_cache=RedisProductCache(rds),
                flash_sale_store=RedisFlashSaleStore(rds),
            )
    finally:
        await rds.aclose()
        await engine.dispose()


@celery_app.task(
    name="flash_commerce.dispatch_outbox_events",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=5,
)
def dispatch_outbox_events(batch_size: int = 50) -> dict[str, int]:
    """Celery 定时任务：扫描 PostgreSQL outbox_events 并可靠投递至 RabbitMQ 延迟队列。"""
    return asyncio.run(_run_outbox_relay_batch(batch_size=batch_size))


@celery_app.task(
    name="flash_commerce.auto_cancel_unpaid_order",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
    max_retries=5,
)
def auto_cancel_unpaid_order(order_id: int) -> dict[str, Any]:
    """Celery 幂等超时关单任务（指数退避 + 随机抖动重试）：关闭未支付订单并回滚双端库存。"""
    return asyncio.run(_run_auto_cancel_order(order_id=order_id))
```

### 4.2 一键启动 P3 MS-3（`--profile mq`）与 26 条全绿测试实测

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 启动 PG 16 (15443) + Redis 7 (16393) + RabbitMQ 3 (5683 / Web UI 15683)
docker compose --profile mq up -d --wait

# 2. 执行 Alembic 迁移（0001 -> 0003 含 outbox_events）并校验零漂移
alembic upgrade head
alembic check

# 3. 运行全套 26 条测试（含 Outbox 断网自愈、超时自动关单双回补与真实 RabbitMQ 3 DLX 延迟投递！）
pytest -v

# 4. 可选：在独立 PowerShell 窗口分别体验 Celery Worker / Beat / DLX 消费者
#    $env:PYTHONPATH = "src"
#    celery -A flash_commerce.workers.celery_app:celery_app worker --loglevel=info --pool=solo
#    celery -A flash_commerce.workers.celery_app:celery_app beat --loglevel=info
#    python -m flash_commerce.workers.dlx_consumer

# 5. 学完后清理全部容器（⚠️ 必须也带 --profile mq 才会连同 RabbitMQ 一起停掉！）
docker compose --profile mq down -v
```

**预期终端输出（真实 PG 16 + Redis 7 + RabbitMQ 3 实测）**：

```text
INFO  [alembic.runtime.migration] Running upgrade 0002_products_and_orders -> 0003_outbox_events, create outbox_events table for P3 MS-3 transactional outbox
No new upgrade operations detected.
...
============================= test session starts =============================
collected 26 items
...
tests/test_outbox_and_timeout_cancel.py::test_celery_production_reliability_settings PASSED [ 38%]
tests/test_outbox_and_timeout_cancel.py::test_pg_outbox_atomic_write_outage_recovery_and_timeout_cancel PASSED [ 42%]
tests/test_outbox_and_timeout_cancel.py::test_real_rabbitmq3_dlx_delay_roundtrip PASSED [ 46%]
tests/test_outbox_and_timeout_cancel.py::test_pg_outbox_table_clean_after_rollback PASSED [ 50%]
...
tests/test_rate_limiting.py::test_flash_sale_token_bucket_returns_429_and_recovers PASSED [100%]

============================= 26 passed in 9.34s ==============================
```

---

## 5. Windows 11 与 Celery / RabbitMQ / Outbox 常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在 Windows 11 敲 `celery -A ... worker` 刚接到任务就爆出 `ValueError: not enough values to unpack (expected 3, got 0)`！ | Windows 系统没有 POSIX `fork()`，Celery 5 默认 `prefork` 多进程池在 Windows 上直接不兼容！ | Windows 11 开发调试必须显式加上 **`--pool=solo`**（单协程池）或 `--pool=threads`；部署到 Linux Docker 容器（下一课 `M06-L05`）后再切回 `prefork` 多进程！ |
| **坑 2** | 执行 `docker compose down -v` 后发现 `p3_commerce_rabbitmq` 容器居然还在后台活着，下次启动报端口 `5683` 被占用！ | 带 `profiles: ["mq"]` 的服务在停机时如果漏写 `--profile mq`，Docker Compose 默认**只关默认 Profile 的 PG 和 Redis**！ | 牢记成对命令：**`docker compose --profile mq up -d --wait`** 与 **`docker compose --profile mq down -v`**！ |
| **坑 3** | 修改了延迟队列的 `x-message-ttl`（比如从 `3000` 改成 `10000`）后重跑代码，RabbitMQ 直接甩出 `406 PRECONDITION_FAILED: inequivalent arg 'x-message-ttl'`！ | RabbitMQ 严禁同名队列在已存在状态下修改 `queue_arguments`！ | ① 像本节一样把秒数编进队列名（`p3.order.delay.{delay_sec}s.q`）；② 或测试时删掉旧队列 / `down -v` 重建！ |
| **坑 4** | 部署了 2 个 Outbox Relay 副本后，发现每笔订单的超时消息都被重复发了 2 遍到 RabbitMQ！ | 扫表 SQL 只写了普通 `SELECT ... WHERE status = 'pending'`，没加行锁导致两台机器同时扫到同一批行！ | 必须加上 PostgreSQL 原生 **`FOR UPDATE SKIP LOCKED`**（同时下游消费者保持幂等作为双保险）！ |
| **坑 5** | 在 PostgreSQL 事务内直接调用 `rabbitmq.publish()`，MQ 稍微卡顿 3 秒，整个网站连登录和商品列表全盘 504 超时！ | 外部网络 I/O 放进数据库事务内部会长期霸占数据库连接池与行锁！ | 铁律：**数据库事务内只做纯本地 SQL 操作**，外部事件一律写入同库 `outbox_events` 表由异步 Relay 投递！ |
| **坑 6** | 跑完 `pytest` 发现 Celery Beat 在工作目录残留了 `celerybeat-schedule.bak/dat/dir` 三个本地调度数据库文件！ | Celery Beat 默认会在当前目录生成本地文件记录上次调度时间！ | ① 启动 Beat 时可通过 `-s /tmp/celerybeat-schedule` 指定临时目录；② 已同步检查根目录 `.gitignore` 将 `celerybeat-schedule*` 纳入忽略，绝不污染 Git 仓库！ |

---

## 6. 分层练习、参考答案与 P3 MS-3 收官验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（灵魂拷问：为什么绝对不能在数据库事务内同步调用 RabbitMQ / 第三方 HTTP？）**：  
请用自己的话写出 **2 条** 最核心的架构致命后果（分别从**数据库连接池/锁资源**与**分布式双写一致性**角度回答）。

**题 2（Celery 可靠性三件套辨析）**：  
如果把 Celery 的 `task_acks_late` 保持默认 `False`，且 `worker_prefetch_multiplier` 保持默认 `4`，在线上某台 Worker 执行耗时的订单归档任务时突然遭遇 OOM（内存溢出）被 Linux 内核 `SIGKILL` 杀掉，会发生什么灾难？

**题 3（Outbox 为什么只能保证“至少一次交付”而非“严格恰好一次发送”？）**：  
请指出 `OutboxRelay.relay_batch` 中哪两行代码之间发生进程断电崩溃，会导致同一条 `order.created` 事件被重复发送到 RabbitMQ 两次？我们的超时关单消费者是怎么做到哪怕收到 2 次也绝不多加库存的？

---

### 6.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 MS-3：验证 Outbox 超过最大重试次数进入 `failed` 死信告警态！）**：  
在 `projects/p3_flash_commerce/tests/test_outbox_and_timeout_cancel.py` 中新增一条测试：
1. 创建 1 笔真实订单生成 1 条 `pending` Outbox 事件；
2. 用 `FlakyMemoryPublisher(fail_mode=True)` 搭配 `OutboxRelay(flaky_pub, max_retries=3)` 连续执行 3 轮 `relay_batch(pg_session)`；
3. 断言前 2 轮 `retried == 1`、事件保持 `pending`，第 3 轮 `dead_lettered == 1`、事件状态变为 **`failed`** 且 `last_error` 记录了故障原因，第 4 轮不再被无限重复扫描拖垮系统！

**题 5（架构深思：RabbitMQ 队列级 TTL 的“队头阻塞 Head-of-Line Blocking”陷阱怎么破？）**：  
本节中我们在队列属性设置了固定的 `x-message-ttl: 900000`（所有进这个队列的订单统一 15 分钟过期）。现在运营提了个新需求：**普通订单 15 分钟超时关单，但限量秒杀订单要求 3 分钟超时关单，VIP 订单允许 30 分钟超时关单！**  
思考：如果把 3 分钟、15 分钟、30 分钟的订单全塞进**同一个延迟队列**并分别设置消息级 `expiration`，当一条 30 分钟消息排在一条 3 分钟消息前面时，RabbitMQ 会发生什么经典 Bug？应该怎么设计队列拓扑解决？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **拖死数据库连接池与行锁**：数据库事务开启期间一直霸占宝贵的 PostgreSQL 连接与行锁；把不可控的外部网络 I/O（MQ/HTTP）放进事务里，一旦外部抖动 5 秒，高并发下 30 个连接池瞬间全部耗尽导致整站瘫痪！
2. **无法解决分布式双写原子性**：如果先发 MQ 再 `COMMIT` DB，发完 MQ 后 DB 提交失败回滚，MQ 已经发出了无法撤回的幽灵消息；如果先 `COMMIT` DB 再发 MQ，发 MQ 失败就会永久丢消息！唯一正解是 **同库 Transactional Outbox**！

#### 题 2 参考答案
- 正在执行的第 1 条任务因为早就自动发了 ACK，OOM 被杀后 RabbitMQ 以为它已经成功完成了，**任务永久丢失**！
- 更惨的是，另外 3 条被提前预取（`prefetch=4`）囤在这台 Worker 内存里的无辜任务，也跟着一起延迟甚至丢失！开启 `task_acks_late=True` + `task_reject_on_worker_lost=True` + `worker_prefetch_multiplier=1` 才能彻底根治！

#### 题 3 参考答案
- **崩溃窗口**：在 `publish_order_timeout_event(...)` 成功发进 RabbitMQ **之后**、数据库 `await session.commit()` 把 `status` 改成 `'published'` **之前**断电崩溃！重启后 Relay 看到它还是 `pending`，会再次补发第 2 遍！
- **端到端幂等闭环**：下游 `execute_auto_cancel_unpaid_order` 在行锁保护下严格判断 **`if order is None or order.status != 'pending': return None`**——第 1 次执行把订单改成 `cancelled` 并回补库存，第 2 次重复消息到达时发现订单已是 `cancelled`，直接安全跳过，绝不重复加库存！

#### 题 4 参考答案
```python
@pytest.mark.integration
async def test_outbox_dead_letters_after_max_retries(
    pg_client: httpx.AsyncClient,
    pg_session: AsyncSession,
) -> None:
    # 省略建用户/商品/下单前置步骤（复用同文件写法），假定已生成 1 条 pending Outbox
    flaky = FlakyMemoryPublisher(fail_mode=True)
    relay = OutboxRelay(flaky, delay_sec=5, max_retries=3)

    s1 = await relay.relay_batch(pg_session)
    assert s1.retried == 1 and s1.dead_lettered == 0
    s2 = await relay.relay_batch(pg_session)
    assert s2.retried == 1 and s2.dead_lettered == 0
    s3 = await relay.relay_batch(pg_session)
    assert s3.retried == 0 and s3.dead_lettered == 1

    # 第 4 轮扫描不再抓取已转入 failed 死信告警态的事件
    s4 = await relay.relay_batch(pg_session)
    assert s4.scanned == 0
```

#### 题 5 参考答案
- **经典 Bug（RabbitMQ 队头阻塞 Head-of-Line Blocking）**：RabbitMQ 只会检查**队列最头部那 1 条消息**是否过期！如果 30 分钟消息排在最前面，排在它后面的 3 分钟消息即使早已过期，也必须傻等整整 30 分钟直到前面那条出队才会被路由到死信队列！
- **两种工业界标准解法**：
  1. **按固定梯度拆分多条独立延迟队列（最简单稳定！）**：分别建立 `delay.3m.q`、`delay.15m.q`、`delay.30m.q` 三条队列，每条队列内所有消息 TTL 完全相同，天生先入先出（FIFO）零队头阻塞！（就像本节已经按 `p3.order.delay.{delay_sec}s.q` 命名的设计！）
  2. **安装 RabbitMQ 官方延迟插件 `rabbitmq_delayed_message_exchange`（或使用 Redis ZSet 延迟轮询 / 时间轮）**：支持任意自定义单条消息精准延迟时间且无队头阻塞！

</details>

---

### 6.4 本节与 P3 Milestone 3 收官验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L04` 与 **P3 MS-3** 验收标准，全部打勾即完成 **P3 Milestone 3 圆满交付**！

- [ ] 启动 `15464`/`16404`/`5674` 实验三件套并跑通 `python .\demos\M06\L04\outbox_pattern_demo\outbox_and_dlx_lab.py --delay 3`（亲眼验证断网下单 → Outbox 补发 → DLX 超时自动关单双回补 PG/Redis 库存）。
- [ ] 在 `projects/p3_flash_commerce` 执行 `docker compose --profile mq up -d --wait` → `alembic upgrade head` → `alembic check`（零漂移）→ `pytest -v`（**全套 26 条测试全绿**）。
- [ ] 能清晰阐述为何不能在数据库事务内直接调用外部 MQ/HTTP，以及 `FOR UPDATE SKIP LOCKED` + 下游幂等如何协同构成可靠事件驱动闭环。

> **下一单元预告（`M06-L05` · 生产级容器化部署：多阶段 Dockerfile、Nginx 网关与 CI/CD + 开启 P3 MS-4！）**：  
> **P3 Milestone 3（异步削峰与可靠事件驱动）正式收官！** 从下一课起，我们将迈入课程最终里程碑 **P3 Milestone 4（生产容器化、可观测性与安全加固毕业作品）**——亲手写出将镜像从 **1.2GB 瘦身至 ~180MB** 的非 root 安全多阶段 `Dockerfile`，用 **Nginx 反向代理 + 双副本负载均衡**实现单节点停机无感切换，并配置完整的 **GitHub Actions CI 自动化流水线**！
