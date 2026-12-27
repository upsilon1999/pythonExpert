# M06-L03｜系统自保与抗压验证：限流算法与 Locust 压测实战（+ 交付 P3 MS-2）

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 3 / 7 单元｜**`L3 困难` · P3 Milestone 2 正式收官！**）  
> **前置依赖**：`M06-L01`（防击穿缓存）、`M06-L02`（分布式锁 + Redis Lua 零超卖 + 幂等防重）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L03/`（独立 Redis 7 `16403` + L3 核心实验室 `rate_limiter_lua.py`：实证固定窗口临界突刺事故 vs 滑动窗口 ZSet Lua vs 分布式令牌桶 Lua + 熔断器三态状态机！）
> - `projects/p3_flash_commerce/`（**正式交付 P3 Milestone 2 高并发防超卖完整版 v2.0.0**：接入 Redis + Lua 分布式令牌桶限流守卫返回标准 `429 Too Many Requests` + `Retry-After`、交付标准 Locust 压测脚本 `loadtest/locustfile.py` 与一键对比压测器 `loadtest/ms1_vs_ms2_benchmark.py`，全套 **22 条测试全绿**，并输出 MS-1 vs MS-2 真实 QPS / P99 对比报告！）

---

## 0. 本节学习导航与知识点难度分析

前面两课，我们给旗舰项目 **P3** 装上了“防击穿缓存”与“Redis Lua 零超卖 + `Idempotency-Key` 幂等防重”。但距离真正敢在双 11 晚上 8 点开闸放流，还差最后两项资深后端的看家本领：

1. **系统自保能力**：如果突发流量超过整个集群的物理承载极限（例如恶意脚本 1 秒狂刷 50,000 次接口），没有**限流（Rate Limiting）**与**熔断（Circuit Breaking）**，哪怕代码写得再优雅，服务器也会在几秒内耗尽 CPU 和连接池集体雪崩！**与其放所有人进来一起死，不如拦住超额流量返回 `429 Too Many Requests`，保住 99% 正常用户的流畅体验！**
2. **用真实压测数据说话**：资深工程师从不凭感觉说“我觉得改完性能变快了”，而是用 **Locust 压测** 给出硬核的 **QPS、P50 / P95 / P99 长尾延迟、错误率与零超卖铁证**——而且本节我们还将亲眼见证**真实高并发压测是如何一枪揪出隐藏在 `order_repo.py` 里、普通单元测试完全漏掉的 `MissingGreenlet` 生产级 Bug 的！**

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **四大限流算法对比（固定窗口 / 滑动窗口 / 令牌桶 / 漏桶）** | `L2` | 分不清**令牌桶**和**漏桶**的本质区别！记住最简直觉：**漏桶像窄口漏斗，不管外面雨多大，出口永远严格匀速滴水（彻底抹平突发）**；**令牌桶提前在桶里攒了一批通行证，平时匀速发证，突发高峰时允许一口气用光桶里攒下的通行证（容忍合法瞬时突发，最适合 Web API 与秒杀！）**。 |
| **Redis + Lua 分布式滑动窗口 / 令牌桶限流** | `L3` | ① 习惯在 Python 内存字典里计数限流，没想到上线 4 个容器副本后每台各自为战，实际限额被悄悄放大了 4 倍！<br>② 在 Redis 里用“先读令牌数 → Python 算新余额 → 写回 Redis”两步法，高并发下照样发生竞态漏放——必须用 **Lua 脚本**在 Redis 单线程内原子算桶！ |
| **熔断、降级与超时控制（Timeout 铁律）** | `L2` | 写代码调外部接口最爱漏写 `timeout`（默认无限等），完全没意识到下游 1 个不重要的服务卡死 60 秒，会把上游所有协程和连接池全部拖成活死人（**级联雪崩**）。 |
| **Locust 压测与 P50 / P95 / P99 长尾延迟分析** | `L2` | **新手最大误区：只看平均响应时间（Avg Latency）！** 99 个请求 10ms + 1 个请求 10,000ms，平均值才 110ms 看起来很美，但 P99 已经高达 10 秒！另一个常见坑是把秒杀正常的 `409 售罄` 和 `429 限流` 错当成服务器报错失败率。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（真实 PG 16 + Redis 7 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（L2/L3）：固定窗口突刺 vs 滑动窗口 Lua** | **景区“每整点限入 5 人”漏洞**：<br>保安只看手表整点清零——游客在 `00:59` 涌入 5 人，1 秒后 `01:00` 钟声一响计数器归零又涌入 5 人，短短 2 秒内景区挤进 **10 人（2 倍踩踏！）**；**滑动窗口**像保安手里拿张滚动记录纸，每次有人来都往前倒推整整 60 秒数人数，彻底堵死跨点漏洞！ | `demos/M06/L03/rate_limiter_lua.py`（`exp1`） | 限额 `5 req/s`，在 `t=900ms` 和 `t=1050ms` 跨秒边界 150ms 内突发 10 次：<br>• ❌ 固定窗口：放行 **`10` 次**（2 倍超载突刺！）；<br>• ✅ Redis ZSet + Lua 滑动窗口：精准放行 **`5` 次**、拦截 **`5` 次**！ | Redis ZSet 以毫秒时间戳为 `score`，Lua 原子执行 `ZREMRANGEBYSCORE` 清理过期记录 + `ZCARD` 统计精准窗口内计数。 |
| **实验 2（核心 L3）：Redis + Lua 分布式令牌桶** | **游乐园匀速发券 + 券箱限容**：<br>入口券箱最多存 5 张券（允许瞬间来 5 人直接进场），机器每秒匀速往箱里补 5 张新券；人太多拿空了就告知“请等 `retry_after_ms` 毫秒再来”！ | `demos/M06/L03/rate_limiter_lua.py`（`exp2`） | 桶容 `5`、速率 `5/s`：<br>• 第 1 波突发 8 并发 → 放行 **`5`**、限流 **`3`**（`retry_after_ms=199 ms`）；<br>• 等 `0.45s` 后自动补桶再发 4 并发 → 精准放行 **`2`**、限流 **`2`**！ | **惰性补桶算法（Lazy Refill）**：无需后台定时器每秒往 Redis 塞令牌，而是在每次请求到来时用 Lua 按 `(now - last_ms) * rate` 原子计算应补令牌数！ |
| **实验 3（L2）：熔断器三态状态机** | **家里配电箱空气开关（跳闸保护）**：<br>电路短路连续跳火 3 次，空气开关立刻**跳闸断电（`OPEN`）**防烧毁整栋楼；等冷却修好后尝试推上开关试通一次（`HALF_OPEN`），正常供电就恢复**闭合（`CLOSED`）**！ | `demos/M06/L03/rate_limiter_lua.py`（`exp3`） | 连续 3 次下游超时 → 状态自动切换 `OPEN`，熔断期内请求 0ms 快速失败；冷却 `0.25s` 后放行探针进入 `HALF_OPEN`，探针成功后自愈回 `CLOSED`！ | 熔断器状态机阻断故障向上游蔓延，用快速降级替代漫长超时等待。 |
| **实验 4（核心 L3）：P3 MS-1 vs MS-2 实时压测报告** | **全员挤进单窗口排队 vs 前置电子摇号 + 限流护栏**：<br>MS-1 让 240 人全挤到 PostgreSQL 行锁窗口排队；MS-2 用 Redis Lua 亚毫秒完成摇号、并用令牌桶挡住高频刷子！ | `projects/p3_flash_commerce/loadtest/ms1_vs_ms2_benchmark.py` & `locustfile.py` | 真实 PG 16 + Redis 7 并发对决 20 件限量商品：<br>• **MS-1 直连 DB**：`242.3 QPS`、`P50=857.7ms`、`P99=896.5ms`；<br>• **MS-2 Lua+限流**：**`462.7 QPS（+91%）`**、**`P50=397.4ms（-54%）`**、**`P99=515.0ms（-43%）`**、`429` 优雅限流 5 次、**0 超卖、0 个 5xx**！ | Redis 内存单线程预扣 + 分布式限流把 90%+ 无效写流量拦截在 PG 连接池之外，大幅压低长尾延迟。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **掌握限流选型与 Lua 落地**：清晰对比四大限流算法优劣，能写出 Redis + Lua 分布式令牌桶限流器并返回标准 `429 Too Many Requests` + `Retry-After` 响应头。
2. **独立压测并读懂 P99 长尾延迟**：能运行 Locust 与 `ms1_vs_ms2_benchmark.py`，并用数学直觉解释为何高并发系统绝不能只看平均耗时而必须死盯 **P95 / P99**。
3. **正式验收 P3 Milestone 2（v2.0.0）**：在本地验证 P3 MS-2 高并发下**零超卖、超限请求优雅返回 `429`、全套 22 条测试全绿**。

---

## 1. 四大经典限流算法深度对比与分布式 Lua 实现（L2 / L3）

**限流（Rate Limiting，在系统入口处按设定规则限制单位时间内的请求放行速率，拒绝超额流量以保护核心服务不被打垮的自保机制）**。

### 1.1 四大限流算法选型对照表

| 算法名称 | 核心思想 | 是否容忍合法瞬时突发？ | 有无临界突刺？ | Redis 内存开销 | 典型工业界适用场景 |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **1. 固定窗口**<br>(Fixed Window) | 按整秒/整分钟分桶计数（`INCR`），超额即拒 | 局部容忍 | ❌ **有（2 倍突刺漏洞！）** | 极低（1 个整数） | 要求不严的粗粒度统计（如每日短信发送总上限） |
| **2. 滑动窗口日志**<br>(Sliding Window Log) | 用 Redis `ZSet` 存每次请求的毫秒时间戳，动态用 `ZREMRANGEBYSCORE`（按时间区间删掉过期记录）并数 `ZCARD`（统计集合内剩余元素总数） | 窗口内允许 | ✅ **完全无突刺（最精确）** | 中（存每条请求记录，高 QPS 占内存） | 登录防爆破、短信验证码频控、中低 QPS 精确风控 |
| **3. 令牌桶**<br>(Token Bucket) | 以恒定速率往容量为 `C` 的桶里放令牌，请求取走 1 个令牌放行，无令牌则拒 | ✅ **允许（最多一次性消化 `C` 个突发！）** | ✅ 无 | 极低（1 个 Hash 仅存 2 个数字） | **Web API 网关、秒杀防刷、Cloudflare / Nginx / AWS API Gateway 默认首选（P3 MS-2 采用！）** |
| **4. 漏桶**<br>(Leaky Bucket) | 请求先入队列，出口严格以恒定速率匀速流出，队满直接丢弃 | ❌ **严格不允许突发（绝对整形平滑）** | ✅ 无 | 中（需缓冲队列） | 调用严格限速的第三方外部银行/短信网关（匀速出站保护下游） |

### 1.2 为什么令牌桶在 Redis 中采用“惰性补桶（Lazy Refill）”？

很多 0 基础同学第一次听“令牌桶每秒匀速往桶里放 5 个令牌”，脑海里立刻浮现出写一个 `while True: time.sleep(0.2); redis.incr(key)` 的后台死循环！

**千万别这么干！** 如果系统有 100 万个用户，难道要开 100 万个后台定时任务每秒往 Redis 里塞令牌吗？那还没等黑客攻击，你自己先把 Redis 刷爆了！

工业界真正使用的天才技巧叫**惰性补桶（Lazy Refill，平时什么都不做，直到下一次请求真正到来时，才按“距上次访问过了多少毫秒 × 补充速率”一次性补算令牌余额）**：
$$\text{tokens}_{\text{new}} = \min\Big(\text{capacity},\ \text{tokens}_{\text{old}} + \frac{\text{now\_ms} - \text{last\_ms}}{1000} \times \text{refill\_rate}\Big)$$

把这段公式放进 Redis **Lua 脚本**（仅需一个通过 `HMGET`/`HSET` 一次性读写 `tokens` 与 `last_ms` 两个字段的极小 Hash，并附带 `PEXPIRE` 自动清理僵尸用户的桶），**0 个后台线程、1 次网络 RTT、绝对原子并发安全、还能顺手精确算出还需等待多久（`retry_after_ms`）返给客户端的 `Retry-After` 响应头！**

---

## 2. 系统自保三板斧：超时控制、熔断器与优雅降级（L2）

限流是**保护自己不被上游流量打死**，而**超时控制 + 熔断 + 降级**则是**保护自己不被故障的下游服务拖死**！

### 2.1 超时铁律（Timeout Rule）：严禁任何无超时的网络 I/O

在微服务或后端调用第三方接口（支付、物流、短信、Redis、PG）时，最致命的新手代码就是 `httpx.get("https://third-party.api/...")` 却忘了设 `timeout`！
- 一旦下游服务因网络丢包或死锁进入“只建连、不回包”的假死状态，你的 FastAPI 协程/工作线程就会无限挂起占用内存与**文件描述符（File Descriptor，操作系统为每个网络连接分配的有限编号槽位，耗尽后新用户连 TCP 握手都连不上）**；
- 几十秒后，几千个请求全部堆死在这个慢接口上，引发**级联雪崩（Cascading Failure，一个边缘小服务故障像多米诺骨牌一样把整座核心系统全部拖垮）**！
- **生产铁律**：
  - Redis 连接/读写超时：`1s ~ 3s`（我们在 P3 `main.py` 已强制配置 `socket_timeout=3.0`）；
  - HTTP 内部服务调用超时：`2s ~ 5s`（明确区分连接超时 `connect=1.0s` 与读取超时 `read=3.0s`）；
  - 数据库单条查询超时：PostgreSQL 配置 **`statement_timeout`（单条 SQL 最大允许执行时长参数，如 `5000ms`，超时自动强杀慢查询释放连接）**，绝不让一条慢 SQL 拖死整个连接池！

### 2.2 熔断器（Circuit Breaker）三态自愈状态机

```mermaid
stateDiagram-v2
    [*] --> CLOSED : 初始正常闭合（全量放行）
    CLOSED --> OPEN : 连续失败次数 >= 阈值（或错误率飙升）\n⚡ 跳闸熔断！
    OPEN --> OPEN : 冷却期内所有请求 0ms 快速失败降级
    OPEN --> HALF_OPEN : 冷却期满（recovery_timeout）\n放行少量试探请求
    HALF_OPEN --> CLOSED : 探针调用成功\n✅ 下游恢复，自动闭合！
    HALF_OPEN --> OPEN : 探针依然失败\n⚡ 重新跳闸继续冷却
```

### 2.3 优雅降级（Graceful Degradation）：丢车保帅的艺术

当系统极端过载或非核心中间件抖动时，必须预先设计好**降级预案（保核心交易、弃边缘体验）**：
- **读降级**：个性化猜你喜欢推荐服务挂了 → 降级返回静态热门榜单 JSON；
- **写降级**：下单后发积分/发营销短信的边缘服务超时 → 记录日志稍后异步补偿，绝不因此回滚主订单；
- **中间件容错降级（Fail-Open vs Fail-Close）**：
  - 本项目 `RedisProductCache` 与 `RedisTokenBucketLimiter` 遇到 `RedisError` 时采取 **Fail-Open（故障开放降级）**——打一条结构化告警日志并放行主流程，避免“Redis 闪断 2 秒导致整个电商网站全盘 500 不可用”；
  - 反之，涉及资金强安全的反欺诈风控检查，在故障时则应采取 **Fail-Close（故障关闭，宁可拦截拒绝也不放行高危交易）**！

---

## 3. 压测核心指标课：为什么资深工程师绝不看平均延迟，只盯 P95 / P99？

在打开 Locust 跑压测之前，先彻底吃透 4 个性能工程核心指标：

| 指标 | 全称与大白话含义 | 线上健康参考信号 |
| :--- | :--- | :--- |
| **QPS / RPS** | **Queries / Requests Per Second（每秒成功处理的请求数）**，衡量系统最大吞吐容量 | 随并发增加先线性上升，触及瓶颈后进入平顶（饱和点），再加压反而下降 |
| **错误率（Error Rate）** | 真正异常失败（`5xx` / 连接超时 / 连接重置）占总请求的百分比 | 核心交易压测红线：**`0%` 5xx 错误**（注意：`409 售罄` 和 `429 限流` 属于正常业务拦截，不是服务器错误！） |
| **P50（中位数延迟）** | 将全部请求耗时从小到大排序后，排在第 **50%** 位置的耗时（代表“普通用户”的典型手感） | 读接口通常 `< 50ms`，写交易 `< 200ms` |
| **P95 / P99（长尾延迟）** | 排在第 **95% / 99%** 位置的耗时——即 **99% 的请求都能在这个时间内完成，最倒霉的那 1% 会比它更慢** | **资深工程师头号核心指标！** 专门暴露 GC 停顿、锁排队、连接池等待等隐蔽卡顿 |

> **一道 30 秒看穿“平均延迟谎言”的数学题**：  
> 假设你的接口跑了 100 次：99 次极快只需 `10 ms`，但有 1 次撞上数据库行锁排队卡了 `10,000 ms`（10 秒）！
> - **平均延迟** = $(99 \times 10 + 1 \times 10000) / 100 = 109.9\text{ ms}$ → 看平均值你会以为“才 0.1 秒，性能贼好！”
> - **P99 长尾延迟** = **`10,000 ms`（10 秒）** → 直接撕下伪装！更恐怖的是，现代 Web 页面打开一次往往要调用 10 个后端接口，只要单个接口有 1% 的概率卡死，整页卡死的概率高达 $1 - 0.99^{10} \approx \mathbf{9.6\%}$——相当于**每 10 个用户就有 1 个人在对着白屏转圈！**

---

## 4. L3 核心实验室：分布式限流算法对决与熔断器（完整零省略）

### 4.1 独立实验容器（Redis 7 端口 `16403`）

> **文件路径**：`demos/M06/L03/docker-compose.yml`

```yaml
# ==============================================================================
# M06-L03 L3 实验室基础设施：Redis + Lua 分布式滑动窗口与令牌桶限流（Redis 7）
# 路径：demos/M06/L03/docker-compose.yml
#
# 端口规划（避免与 P2/P3 及 M06-L01/L02 的 16401/16402 冲突）：
#   - Redis 7：宿主机 16403 -> 容器 6379
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动实验容器：docker compose -f .\demos\M06\L03\docker-compose.yml up -d --wait
#   2. 运行限流实验：python .\demos\M06\L03\rate_limiter_lua.py
#   3. 停止彻底清理：docker compose -f .\demos\M06\L03\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m06-l03-ratelimit-lab

services:
  redis:
    image: redis:7-alpine
    container_name: m06_l03_redis
    ports:
      - "${M06_L03_REDIS_PORT:-16403}:6379"
    command:
      - "redis-server"
      - "--maxmemory"
      - "128mb"
      - "--maxmemory-policy"
      - "allkeys-lru"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 3s
      timeout: 3s
      retries: 10
```

### 4.2 分布式限流 + 熔断器三合一实验室完整源码

> **文件路径**：`demos/M06/L03/rate_limiter_lua.py`

```python
"""M06-L03 L3 核心实验室：Redis + Lua 分布式限流算法对决（固定窗口突刺 vs 滑动窗口 vs 令牌桶）+ 熔断器状态机。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L03\docker-compose.yml up -d --wait
    2. python .\demos\M06\L03\rate_limiter_lua.py
    3. docker compose -f .\demos\M06\L03\docker-compose.yml down -v

你将亲眼看到 3 组硬核实证：
    1. 固定窗口临界突刺事故 vs 滑动窗口（ZSet + Lua）：
       限额“每 1 秒最多 5 次”——固定窗口在 0.90s 和 1.05s 跨边界瞬间放过 10 次（2 倍突刺！）；
       Redis ZSet 滑动窗口精准拦截后 5 次，任意连续 1 秒内绝不超过 5 次！
    2. Redis + Lua 分布式令牌桶（Token Bucket）：
       支持合法瞬时突发（桶容量 5 瞬间放行 5 次、拒绝 3 次并返回 retry_after_ms），
       0.45 秒后匀速补充 2 个令牌再次放行 2 次！
    3. 熔断器（Circuit Breaker）三态自动演进：CLOSED -> OPEN（快速失败保护上游）-> HALF_OPEN -> CLOSED！
"""

from __future__ import annotations

import asyncio
import math
import os
import time
import uuid
from enum import StrEnum

import redis.asyncio as aioredis

REDIS_URL = os.getenv("M06_L03_REDIS_URL", "redis://127.0.0.1:16403/0")

# ==============================================================================
# 1. Redis + Lua 分布式滑动窗口日志限流（ZSet：score=毫秒时间戳，member=唯一请求ID）
#    KEYS[1] = 限流 ZSet Key
#    ARGV[1] = 当前毫秒时间戳 now_ms
#    ARGV[2] = 窗口长度毫秒 window_ms
#    ARGV[3] = 窗口内最大允许次数 limit
#    ARGV[4] = 本次请求唯一 member
#    返回：{allowed(1/0), current_count}
# ==============================================================================
SLIDING_WINDOW_LUA = """
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call("ZREMRANGEBYSCORE", KEYS[1], 0, now_ms - window_ms)
local count = redis.call("ZCARD", KEYS[1])
if count >= limit then
    return {0, count}
end
redis.call("ZADD", KEYS[1], now_ms, member)
redis.call("PEXPIRE", KEYS[1], window_ms + 1000)
return {1, count + 1}
"""

# ==============================================================================
# 2. Redis + Lua 分布式令牌桶限流（Hash 存 tokens 与 last_refill_ms，原子计算补桶+扣减）
#    KEYS[1] = 令牌桶 Hash Key
#    ARGV[1] = 桶最大容量 capacity（允许的最大瞬时突发量）
#    ARGV[2] = 每秒补充令牌速率 refill_rate（tokens/sec）
#    ARGV[3] = 当前毫秒时间戳 now_ms
#    ARGV[4] = 本次请求消耗令牌数 requested（通常为 1）
#    返回：{allowed(1/0), remaining_floor, retry_after_ms}
# ==============================================================================
TOKEN_BUCKET_LUA = """
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now_ms = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local data = redis.call("HMGET", KEYS[1], "tokens", "last_ms")
local tokens = tonumber(data[1])
local last_ms = tonumber(data[2])

if tokens == nil or last_ms == nil then
    tokens = capacity
    last_ms = now_ms
else
    local elapsed_ms = math.max(0, now_ms - last_ms)
    local refilled = (elapsed_ms / 1000.0) * refill_rate
    tokens = math.min(capacity, tokens + refilled)
    last_ms = now_ms
end

local allowed = 0
local retry_after_ms = 0
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
else
    local deficit = requested - tokens
    retry_after_ms = math.ceil((deficit / refill_rate) * 1000.0)
end

local ttl_ms = math.ceil((capacity / refill_rate) * 1000.0 * 2) + 1000
redis.call("HSET", KEYS[1], "tokens", tostring(tokens), "last_ms", tostring(last_ms))
redis.call("PEXPIRE", KEYS[1], ttl_ms)
return {allowed, math.floor(tokens), retry_after_ms}
"""


async def exp1_fixed_window_spike_vs_sliding_window(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验一：固定窗口“临界突刺（2倍超载）”事故 vs Redis ZSet+Lua 滑动窗口限流")
    print("=" * 78)
    await rds.flushdb()

    limit = 5
    window_ms = 1000
    sliding_script = rds.register_script(SLIDING_WINDOW_LUA)

    async def fixed_window_allow(user: str, ts_ms: int) -> bool:
        bucket = ts_ms // window_ms
        key = f"rl:fixed:{user}:{bucket}"
        cnt = await rds.incr(key)
        if cnt == 1:
            await rds.pexpire(key, window_ms + 500)
        return cnt <= limit

    async def sliding_window_allow(user: str, ts_ms: int) -> bool:
        res = await sliding_script(
            keys=[f"rl:slide:{user}"],
            args=[str(ts_ms), str(window_ms), str(limit), uuid.uuid4().hex],
        )
        return int(res[0]) == 1

    # 模拟真实临界攻击：t = 900ms 发 5 次，紧接着跨过整秒边界在 t = 1050ms 再发 5 次（间隔仅 150ms！）
    timestamps = [900, 910, 920, 930, 940, 1050, 1060, 1070, 1080, 1090]
    fixed_allowed = sum([1 for ts in timestamps if await fixed_window_allow("u1", ts)])
    sliding_allowed = sum([1 for ts in timestamps if await sliding_window_allow("u1", ts)])

    print(
        f"  [❌ 固定窗口限流(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 = {fixed_allowed:2d} 次！"
        f"（严重超载 2 倍突刺！）"
    )
    print(
        f"  [✅ 滑动窗口 Lua(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 = {sliding_allowed:2d} 次，"
        f"拦截 = {10 - sliding_allowed} 次！（严格守住任意 1 秒红线）\n"
    )
    assert fixed_allowed == 10 and sliding_allowed == 5


async def exp2_token_bucket_lua(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（核心 L3）：Redis + Lua 分布式令牌桶（容忍合法突发 + 匀速补充 + Retry-After）")
    print("=" * 78)
    await rds.flushdb()

    bucket_script = rds.register_script(TOKEN_BUCKET_LUA)
    capacity = 5
    refill_rate = 5.0  # 每秒匀速补 5 个令牌（即每 200ms 补 1 个）

    async def take_token() -> tuple[bool, int, int]:
        now_ms = int(time.time() * 1000)
        res = await bucket_script(
            keys=["rl:tb:flash_sale:user_42"],
            args=[str(capacity), str(refill_rate), str(now_ms), "1"],
        )
        return bool(int(res[0])), int(res[1]), int(res[2])

    # 1. 第 1 波：瞬间突发 8 个并发请求（桶满=5 -> 放行 5 个，拒绝 3 个！）
    wave1 = await asyncio.gather(*(take_token() for _ in range(8)))
    w1_ok = sum(1 for ok, _, _ in wave1 if ok)
    w1_denied = [(rem, retry) for ok, rem, retry in wave1 if not ok]
    print(
        f"  [第 1 波突发 8 并发] 放行={w1_ok} | 限流429={len(w1_denied)} | "
        f"建议重试等待 retry_after_ms={w1_denied[0][1]} ms（约 {math.ceil(w1_denied[0][1] / 1000)}s）"
    )
    assert w1_ok == 5 and len(w1_denied) == 3

    # 2. 等待 0.45 秒 -> 匀速补充约 2.25 个令牌 -> 第 2 波发 4 个请求，精准放行 2 个、拒绝 2 个！
    await asyncio.sleep(0.45)
    wave2 = await asyncio.gather(*(take_token() for _ in range(4)))
    w2_ok = sum(1 for ok, _, _ in wave2 if ok)
    w2_denied = sum(1 for ok, _, _ in wave2 if not ok)
    print(f"  [等待 0.45s 后再发 4 并发] 自动补桶约 2 个令牌 -> 放行={w2_ok} | 限流429={w2_denied}\n")
    assert w2_ok == 2 and w2_denied == 2


class BreakerState(StrEnum):
    CLOSED = "CLOSED"        # 正常闭合：请求全部放行
    OPEN = "OPEN"            # 熔断跳闸：0ms 快速失败降级，保护上游不雪崩
    HALF_OPEN = "HALF_OPEN"  # 半开试探：冷却期后放行探针检查下游是否恢复


class SimpleCircuitBreaker:
    """极简熔断器状态机：连续失败达阈值自动跳闸，冷却后半开探针自愈。"""

    def __init__(self, failure_threshold: int = 3, recovery_timeout_s: float = 0.25) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_timeout_s = recovery_timeout_s
        self.state = BreakerState.CLOSED
        self.failure_count = 0
        self.opened_at = 0.0

    def allow_request(self) -> bool:
        if self.state is BreakerState.OPEN:
            if time.monotonic() - self.opened_at >= self.recovery_timeout_s:
                self.state = BreakerState.HALF_OPEN
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = BreakerState.CLOSED

    def record_failure(self) -> None:
        self.failure_count += 1
        if self.state is BreakerState.HALF_OPEN or self.failure_count >= self.failure_threshold:
            self.state = BreakerState.OPEN
            self.opened_at = time.monotonic()


async def exp3_circuit_breaker_demo() -> None:
    print("=" * 78)
    print("实验三（L2）：熔断器（Circuit Breaker）三态自保演进（CLOSED -> OPEN -> HALF_OPEN -> CLOSED）")
    print("=" * 78)
    cb = SimpleCircuitBreaker(failure_threshold=3, recovery_timeout_s=0.25)

    # 1. 下游支付服务连续失败 3 次 -> 触发熔断跳闸 OPEN
    for i in range(1, 4):
        assert cb.allow_request()
        cb.record_failure()
        print(f"  [第 {i} 次调用下游超时] failure_count={cb.failure_count} -> 状态={cb.state.value}")
    assert cb.state is BreakerState.OPEN

    # 2. 熔断期间请求直接 0ms 快速失败降级（绝不傻等 30 秒超时拖垮线程池！）
    fast_rejected = not cb.allow_request()
    print(f"  [熔断期内新请求到达] 是否直接快速降级拒绝={fast_rejected}（状态={cb.state.value}，0ms 返回兜底提示）")
    assert fast_rejected

    # 3. 冷却 0.30s 后进入 HALF_OPEN 放行 1 个探针 -> 下游恢复成功 -> 熔断器自愈闭合 CLOSED！
    await asyncio.sleep(0.30)
    assert cb.allow_request() and cb.state is BreakerState.HALF_OPEN
    print(f"  [冷却期满探针放行  ] 进入试探态={cb.state.value}")
    cb.record_success()
    print(f"  [探针调用恢复正常  ] 自动自愈闭合 -> 状态={cb.state.value}（恢复全量放行！）")
    assert cb.state is BreakerState.CLOSED


async def main() -> None:
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_fixed_window_spike_vs_sliding_window(rds)
        await exp2_token_bucket_lua(rds)
        await exp3_circuit_breaker_demo()
    finally:
        await rds.aclose()


if __name__ == "__main__":
    asyncio.run(main())
```

### 4.3 运行命令与真实实测输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce

# 1. 启动 M06-L03 独立 Redis 7 实验容器（端口 16403）
docker compose -f .\demos\M06\L03\docker-compose.yml up -d --wait

# 2. 运行分布式限流对决与熔断器实验
python .\demos\M06\L03\rate_limiter_lua.py

# 3. 停止并清理容器
docker compose -f .\demos\M06\L03\docker-compose.yml down -v
```

**预期终端输出（真实 Redis 7 实测）**：

```text
==============================================================================
实验一：固定窗口“临界突刺（2倍超载）”事故 vs Redis ZSet+Lua 滑动窗口限流
==============================================================================
  [❌ 固定窗口限流(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 = 10 次！（严重超载 2 倍突刺！）
  [✅ 滑动窗口 Lua(5req/s)] 在 150ms 跨边界突发 10 次 -> 放行 =  5 次，拦截 = 5 次！（严格守住任意 1 秒红线）

==============================================================================
实验二（核心 L3）：Redis + Lua 分布式令牌桶（容忍合法突发 + 匀速补充 + Retry-After）
==============================================================================
  [第 1 波突发 8 并发] 放行=5 | 限流429=3 | 建议重试等待 retry_after_ms=199 ms（约 1s）
  [等待 0.45s 后再发 4 并发] 自动补桶约 2 个令牌 -> 放行=2 | 限流429=2

==============================================================================
实验三（L2）：熔断器（Circuit Breaker）三态自保演进（CLOSED -> OPEN -> HALF_OPEN -> CLOSED）
==============================================================================
  [第 1 次调用下游超时] failure_count=1 -> 状态=CLOSED
  [第 2 次调用下游超时] failure_count=2 -> 状态=CLOSED
  [第 3 次调用下游超时] failure_count=3 -> 状态=OPEN
  [熔断期内新请求到达] 是否直接快速降级拒绝=True（状态=OPEN，0ms 返回兜底提示）
  [冷却期满探针放行  ] 进入试探态=HALF_OPEN
  [探针调用恢复正常  ] 自动自愈闭合 -> 状态=CLOSED（恢复全量放行！）
```

---

## 5. 正式交付旗舰项目 P3 Milestone 2（v2.0.0）与压测实证报告

经过 `M06-L01 ~ M06-L03` 三课连续攻坚，**P3 Milestone 2（v2.0.0 高并发防超卖完整版）** 现已全面交付！

### 5.1 P3 分布式令牌桶限流器与标准 Locust 压测脚本（完整零省略）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/repositories/rate_limiter.py`

```python
"""P3 MS-2 分布式令牌桶限流器（Redis 7 + Lua 原子算桶 + Fail-Open 容错 + 纯内存单测实现）。"""

from __future__ import annotations

import math
import time
from typing import Any

from redis.exceptions import RedisError

from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import RateLimitDecision

rl_log = get_logger("flash_commerce.ratelimit")

TOKEN_BUCKET_LUA = """
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now_ms = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local data = redis.call("HMGET", KEYS[1], "tokens", "last_ms")
local tokens = tonumber(data[1])
local last_ms = tonumber(data[2])

if tokens == nil or last_ms == nil then
    tokens = capacity
    last_ms = now_ms
else
    local elapsed_ms = math.max(0, now_ms - last_ms)
    local refilled = (elapsed_ms / 1000.0) * refill_rate
    tokens = math.min(capacity, tokens + refilled)
    last_ms = now_ms
end

local allowed = 0
local retry_after_ms = 0
if tokens >= requested then
    tokens = tokens - requested
    allowed = 1
else
    local deficit = requested - tokens
    retry_after_ms = math.ceil((deficit / refill_rate) * 1000.0)
end

local ttl_ms = math.ceil((capacity / refill_rate) * 1000.0 * 2) + 1000
redis.call("HSET", KEYS[1], "tokens", tostring(tokens), "last_ms", tostring(last_ms))
redis.call("PEXPIRE", KEYS[1], ttl_ms)
return {allowed, math.floor(tokens), retry_after_ms}
"""


class RedisTokenBucketLimiter:
    """生产级 Redis 7 + Lua 分布式令牌桶限流器（支持 Fail-Open 容错）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _key(bucket_key: str) -> str:
        return f"p3:rl:tb:{bucket_key}"

    async def allow(
        self,
        *,
        bucket_key: str,
        capacity: int,
        refill_rate: float,
        requested: int = 1,
    ) -> RateLimitDecision:
        now_ms = int(time.time() * 1000)
        try:
            res = await self._redis.eval(
                TOKEN_BUCKET_LUA,
                1,
                self._key(bucket_key),
                str(capacity),
                str(refill_rate),
                str(now_ms),
                str(requested),
            )
            return RateLimitDecision(
                allowed=bool(int(res[0])),
                limit=capacity,
                remaining=int(res[1]),
                retry_after_ms=int(res[2]),
            )
        except RedisError as exc:
            rl_log.warning("ratelimit.redis_failed_open", bucket_key=bucket_key, error=str(exc))
            return RateLimitDecision(
                allowed=True,
                limit=capacity,
                remaining=capacity,
                retry_after_ms=0,
            )


class InMemoryTokenBucketLimiter:
    """毫秒级单元测试专用纯内存令牌桶限流器（单调时钟精确补桶）。"""

    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, float]] = {}

    async def allow(
        self,
        *,
        bucket_key: str,
        capacity: int,
        refill_rate: float,
        requested: int = 1,
    ) -> RateLimitDecision:
        now = time.monotonic()
        entry = self._buckets.get(bucket_key)
        if entry is None:
            tokens = float(capacity)
            last_t = now
        else:
            prev_tokens, last_t = entry
            elapsed = max(0.0, now - last_t)
            tokens = min(float(capacity), prev_tokens + elapsed * refill_rate)
            last_t = now

        if tokens >= requested:
            tokens -= requested
            self._buckets[bucket_key] = (tokens, last_t)
            return RateLimitDecision(
                allowed=True,
                limit=capacity,
                remaining=int(math.floor(tokens)),
                retry_after_ms=0,
            )

        deficit = requested - tokens
        retry_ms = int(math.ceil((deficit / refill_rate) * 1000.0))
        self._buckets[bucket_key] = (tokens, last_t)
        return RateLimitDecision(
            allowed=False,
            limit=capacity,
            remaining=int(math.floor(tokens)),
            retry_after_ms=retry_ms,
        )
```

> **文件路径**：`projects/p3_flash_commerce/loadtest/locustfile.py`

```python
"""P3-flash-commerce MS-2 Locust 高并发阶梯压测脚本（支持 MS-1 直连 DB vs MS-2 Redis Lua 对比）。

前置条件（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. 启动中间件并初始化表：
       docker compose up -d --wait
       alembic upgrade head
    2. 启动后端服务：
       uvicorn flash_commerce.main:app --app-dir src --host 127.0.0.1 --port 8000
    3. 准备秒杀商品与预热库存（或直接运行 loadtest/ms1_vs_ms2_benchmark.py 一键自动对比！）
    4. 启动 Locust Web 压测控制台（打开浏览器 http://127.0.0.1:8089）：
       locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000
    5. 或无头模式命令行一键压测 20 秒（50 并发用户，每秒递增 10 人）：
       locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 20s

环境变量可调：
    - TARGET_PRODUCT_ID：被压测秒杀商品 ID（默认 1）
    - LOADTEST_MODE    ：ms2（默认，走缓存详情 + Lua 秒杀 + 限流429）或 ms1（直连 DB /api/v1/orders）
"""

from __future__ import annotations

import os
import uuid

from locust import HttpUser, between, task

TARGET_PRODUCT_ID = int(os.getenv("TARGET_PRODUCT_ID", "1"))
LOADTEST_MODE = os.getenv("LOADTEST_MODE", "ms2").lower()


class FlashCommerceBuyer(HttpUser):
    """仿真秒杀买家：注册登录领 JWT -> 高频刷新商品详情（读）+ 抢购下单（写）。"""

    wait_time = between(0.05, 0.2)

    def on_start(self) -> None:
        uid = uuid.uuid4().hex[:10]
        username = f"lt_{uid}"
        password = "LoadTest2026"
        self.client.post(
            "/api/v1/auth/register",
            json={"username": username, "email": f"{username}@load.test", "password": password},
            name="/api/v1/auth/register",
        )
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            name="/api/v1/auth/login",
        )
        token = resp.json().get("access_token", "") if resp.status_code == 200 else ""
        self.auth_headers = {"Authorization": f"Bearer {token}"}

    @task(4)
    def view_hot_product(self) -> None:
        """高频刷商品详情（权重 4：验证 Redis 防击穿缓存读吞吐与低 P99 延迟）。"""
        self.client.get(
            f"/api/v1/products/{TARGET_PRODUCT_ID}",
            name="/api/v1/products/{id}",
        )

    @task(2)
    def attempt_purchase(self) -> None:
        """抢购下单（权重 2：验证 201 中签、409 售罄/一人一单、429 优雅限流均无 5xx 崩溃！）。"""
        headers = {
            **self.auth_headers,
            "Idempotency-Key": f"lt-idem-{uuid.uuid4().hex}",
        }
        if LOADTEST_MODE == "ms1":
            with self.client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": TARGET_PRODUCT_ID, "quantity": 1}]},
                name="MS1:/api/v1/orders (DB锁)",
                catch_response=True,
            ) as resp:
                if resp.status_code in (201, 409):
                    resp.success()
                else:
                    resp.failure(f"意外状态码 {resp.status_code}")
            return

        with self.client.post(
            "/api/v1/orders/flash-sale",
            headers=headers,
            json={"product_id": TARGET_PRODUCT_ID, "quantity": 1},
            name="MS2:/api/v1/orders/flash-sale (Lua+限流)",
            catch_response=True,
        ) as resp:
            # 201=抢购成功, 409=售罄或一人一单拦截, 429=令牌桶优雅限流 —— 均属预期业务防护！
            if resp.status_code in (201, 409, 429):
                resp.success()
            else:
                resp.failure(f"意外状态码 {resp.status_code}: {resp.text[:120]}")
```

### 5.2 真实高并发压测实战：MS-1 vs MS-2 对比报告（含压测现场揪出的真 Bug！）

> **压测不止测性能，更是照妖镜（本节真实生产级抓虫实录！）**：  
> 在我们首次运行 `ms1_vs_ms2_benchmark.py` 向 MS-1 直连 DB 下单轰入 240 并发请求时，压测立刻抓出了一个单测根本没暴露的隐蔽生产 Bug：  
> 在 `SqlAlchemyOrderRepository.create_order_with_stock_deduction` 中，当商品抢光触发 `if product.stock < qty:` 时，旧代码先写了 `await self._session.rollback()`，**紧接着在下一行读取 `product.name` 和 `product.sku` 拼接报错文案**！而 SQLAlchemy 的 `rollback()` 会瞬间让当前 Session 中所有 ORM 实例属性过期，异步环境下同步读属性直接炸成 `500 MissingGreenlet`！  
> 修复方法极其干净：**先提取 `err_msg` 字符串，再执行 `await self._session.rollback()` 并抛出 `InsufficientStockError`**！这就是为什么**真实数据库高并发压测绝不可替代**！

#### 一键复现全量 22 条测试 + MS-1 vs MS-2 真实压测对比（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 启动 PG 16 (15443) + Redis 7 (16393) 并建表校验
docker compose up -d --wait
alembic upgrade head
alembic check

# 2. 运行 P3 MS-2 v2.0.0 全套 22 条异步测试（含令牌桶 429 与恢复测试 + 真 Redis 7 联调）
pytest -v

# 3. 一键运行真实 PG 16 + Redis 7 并发压测对比器（MS-1 直连 DB 行锁 vs MS-2 Redis Lua + 令牌桶限流！）
$env:PYTHONPATH = "src"
python .\loadtest\ms1_vs_ms2_benchmark.py

# 4. 可选：体验 Locust 阶梯压测面板（若尚未安装：pip install "locust>=2.32,<3.0"）
#    提示：独立运行 locustfile.py 前，先通过 Swagger 创建 1 件商品并调用 /api/v1/products/1/flash-sale/preload 预热库存；
#    参数说明：--headless=无网页纯命令行模式 | -u 50=峰值50并发用户 | -r 10=每秒爬坡10人 | -t 20s=压测20秒
#    终端 A：uvicorn flash_commerce.main:app --app-dir src --host 127.0.0.1 --port 8000
#    终端 B：locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 20s

# 5. 学完后彻底清理容器
docker compose down -v
```

**预期终端输出（真实 PG 16 + Redis 7 实测对比报告）**：

```text
================================================================================
P3 秒杀并发压测对比报告：MS-1（直连 PG 行锁）vs MS-2（Redis Lua 原子预扣 + 限流429）
================================================================================
[MS-1 直连 DB 行锁  ] 请求数=240 | 总耗时=0.991s | QPS= 242.3 | P50= 857.7ms | P95= 892.2ms | P99= 896.5ms
                      状态码={201: 20, 409: 220} | PG最终库存=0
[MS-2 Lua+令牌桶限流] 请求数=248 | 总耗时=0.536s | QPS= 462.7 | P50= 397.4ms | P95= 507.8ms | P99= 515.0ms
                      状态码={201: 20, 409: 223, 429: 5} | PG最终库存=0

[零超卖权威核验] 20+20 件商品累计生成真实订单总数 = 40（严格等于 40，0 超卖，0 个 5xx！）
```

| 核心对比指标 | MS-1（直连 PostgreSQL 行锁） | MS-2（Redis Lua + 令牌桶限流） | 优化幅度 |
| :--- | :---: | :---: | :---: |
| **系统吞吐量（QPS）** | `242.3 req/s` | **`462.7 req/s`** | **+91.0%（接近翻倍！）** |
| **P50 中位延迟** | `857.7 ms` | **`397.4 ms`** | **-53.7%** |
| **P99 长尾延迟** | `896.5 ms` | **`515.0 ms`** | **-42.6%** |
| **超频刷单拦截（429）** | 无保护（全砸数据库） | **`5` 次优雅返回 429** | 守住入口防刷 |
| **超卖数 / 5xx 错误数** | `0` / `0` | **`0` / `0`** | 绝对资金安全 |

> **放眼真实万级秒杀场景**：在上面 240 并发实验中，MS-2 已经接近翻倍提速；而当并发放大到 **10,000 人抢 20 件** 时，MS-1 会因为 9,980 个抢不到货的请求全都争抢 PostgreSQL 行锁而直接把连接池（`10+20`）彻底打死超时，而 MS-2 的 9,980 个未中签请求全部在 Redis Lua 与令牌桶层以 **亚毫秒级** 直接拦截返回，PostgreSQL 依然风平浪静！

---

## 6. Windows 11 与限流 / 压测常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 高并发压测缺货时，接口没返回 `409` 反而突然炸出一大片 `500 MissingGreenlet`！ | **本节压测亲手抓获的经典坑！** SQLAlchemy 异步会话调用 `await session.rollback()` 后，会话中所有 ORM 实例属性会被立刻过期；若在 `rollback()` 之后再读 `product.name` 拼错误文案，瞬间触发同步懒刷新崩溃！ | 凡是需要在回滚前读取 ORM 对象字段构造异常文案或日志的，**必须先提取成纯 Python 字符串变量，再调用 `await session.rollback()`**！ |
| **坑 2** | 服务部署到 Nginx 反向代理后面后，按客户端 IP 限流结果发现 1 个用户触发限流，全公司/全站用户全都跟着吃 `429`！ | Nginx 反代后，FastAPI 看到的 `request.client.host` 全是 Nginx 容器内网 IP（如 `172.18.0.5`）！ | ① 登录态接口优先按 **`user_id`** 限流（如 P3 秒杀守卫）；② 未登录接口按 IP 限流时，必须只信任自家 Nginx 覆写的 `X-Real-IP` / `X-Forwarded-For`（且 Nginx 侧覆盖伪造请求头防黑客自填假 IP 绕过限流）！ |
| **坑 3** | 返回 `429 Too Many Requests` 时没带 **`Retry-After`** 响应头，结果移动端 App 收到报错后 0 毫秒死循环疯狂重试，把限流服务本身也打死了！ | 缺乏客户端退避指引导致“重试风暴（Retry Storm）”！ | 像 P3 `RateLimitExceededError` 一样同时返回 **`Retry-After`**、**`X-RateLimit-Limit`**、**`X-RateLimit-Remaining`** 标准头，并要求客户端配合指数退避 + 随机抖动重试！ |
| **坑 4** | 用 Locust 压测秒杀接口，看到面板上“失败率 95%”吓坏了，以为服务彻底崩了！ | Locust 默认把所有非 `2xx/3xx` 响应（包括正常的 `409 库存已抢光` 和 `429 优雅限流`）都计入 Failure！ | 像 `loadtest/locustfile.py` 一样使用 `with self.client.post(..., catch_response=True) as resp:`，明确将业务预期的 `(201, 409, 429)` 标记为 `resp.success()`，只对真正异常的 `5xx` 或超时记失败！ |
| **坑 5** | 在同一台 Windows 11 笔记本上同时开 Locust 500 并发 + Uvicorn + PG + Redis，发现 QPS 死活上不去且 CPU 100%！ | 压测发压端（Locust）和被测服务端（Uvicorn）在抢同一颗笔记本 CPU，测出来的其实是“压测机自己的上限”！ | 本地笔记本只做**相对对比（MS-1 vs MS-2 同等条件比增量）**；生产级精准压测必须把 Locust 放在独立压测机上，且 Uvicorn 在 Linux 生产环境需开启多 Worker 进程（`M06-L05` 实战）！ |
| **坑 6** | 在 PowerShell 跑 `python .\loadtest\ms1_vs_ms2_benchmark.py` 报 `ModuleNotFoundError: No module named 'flash_commerce'`！ | `projects/p3_flash_commerce` 采用标准 `src/` 布局，直接跑子目录脚本时 Python 默认只把 `loadtest/` 加入 `sys.path`。 | 运行前设一次临时环境变量 **`$env:PYTHONPATH = "src"`**，或在 `projects/p3_flash_commerce` 下执行一次 `pip install -e . --no-build-isolation --no-deps`（跳过联网构建，离线秒装本地源码包）！ |

---

## 7. 分层练习、参考答案与 P3 MS-2 收官验收清单（DoD）

### 7.1 基础巩固题（3 题）

**题 1（四大限流算法精准选型）**：  
请为下面 3 个业务场景选出最合适的限流算法并说明理由：
- 场景 A：某短信平台接口合同死规定“每秒最多接收 10 条请求，哪怕一瞬间来 11 条也会封号 1 小时”，我们需要在调用它的出站客户端做整形控制；
- 场景 B：电商秒杀抢购入口，允许正常用户在开抢瞬间短促点击 3~5 次，但长期限制在每秒 2 次以内；
- 场景 C：登录接口防暴力破解密码，严格要求任意连续 60 秒内同一账号最多尝试 5 次（绝不允许跨分钟边界 2 秒内试 10 次）。

**题 2（P99 长尾延迟直觉辨析）**：  
有两套秒杀系统 A 和 B，实测数据如下：
- 系统 A：平均延迟 `60 ms`，P50 `45 ms`，P99 `2,800 ms`；
- 系统 B：平均延迟 `85 ms`，P50 `75 ms`，P99 `180 ms`。
如果你是电商架构师，生产环境应该上线哪一套？为什么？

**题 3（`429` 响应契约要素）**：  
当服务端触发限流拒绝请求时，除了返回 HTTP 状态码 **`429 Too Many Requests`** 外，为什么强烈建议在响应头中一并返回 **`Retry-After`** 与 **`X-RateLimit-Remaining`**？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 MS-2：给 `POST /api/v1/auth/login` 加上按 IP 防暴力撞库限流守卫！）**：  
模仿 `api/dependencies.py` 中的 `enforce_flash_sale_rate_limit`，新增一个依赖函数 `enforce_login_rate_limit(request: Request, response: Response, ...)`：
1. 以 `f"login:ip:{client_ip}"` 为桶 Key（注意优先读取 `X-Real-IP`，否则回退 `request.client.host`）；
2. 在 `api/routers/auth.py` 的 `/login` 路由上挂载该限流守卫（默认桶容 `60`、速率 `10/s`，避免影响现有 50 买家测试）；
3. 在 `tests/test_rate_limiting.py` 中用紧致配置（`capacity=2`）补写一条单测，验证同一 IP 连续错密码撞库第 3 次直接收到 `429 RATE_LIMIT_EXCEEDED`！

**题 5（资深架构思考：MS-2 已经这么强了，为什么还需要 MS-3 的 RabbitMQ + Celery + Outbox？）**：  
回看我们在本节的 `ms1_vs_ms2_benchmark.py` 实测结果，**P3 MS-2** 已经做到了防击穿缓存、Lua 零超卖、幂等防重和令牌桶限流。但假设双 11 有一场 **50,000 件爆款库存、瞬间 50,000 人同时中签** 的超大秒杀活动，并且有 10,000 个中签用户抢完后一直不付款——请指出当前 **MS-2 同步落单架构** 还会遇到的 **2 个核心瓶颈**，推导下一课 **`M06-L04`（MS-3）** 的必然演进方向！

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **场景 A**：**漏桶算法（Leaky Bucket）** — 出口绝对匀速平滑，绝不放过任何超出 10 req/s 的瞬时突刺，完美避免触发第三方封号；
- **场景 B**：**令牌桶算法（Token Bucket）** — 允许利用桶内攒好的容量消化合法瞬时突发，同时严格限制长期平均速率；
- **场景 C**：**滑动窗口日志算法（Sliding Window Log，Redis ZSet + Lua）** — 彻底消除固定窗口跨整分钟 2 倍突刺漏洞，精准死守任意连续 60 秒 5 次红线！

#### 题 2 参考答案
- **果断选择系统 B！**
- 系统 A 虽然平均延迟低了 25ms，但 P99 高达 **2.8 秒**（说明存在严重的长尾抖动，如偶发锁排队、慢查询或连接池争抢），在真实多接口页面或高并发洪峰下会迅速放大为大量用户卡顿甚至雪崩；系统 B 的延迟分布极其平稳可控（P99 仅 `180 ms`），系统稳定性远胜系统 A！

#### 题 3 参考答案
- **`Retry-After`**：以秒为单位明确告诉规范的客户端/SDK/爬虫“过几秒再来试才会有新令牌”，防止客户端立刻 0ms 重试引发**重试风暴**；
- **`X-RateLimit-Remaining`**：让合法的 API 调用方提前感知剩余配额并主动放慢调用节奏，是现代 RESTful API 友好可观测性的标准实践。

#### 题 4 参考答案思路
```python
async def enforce_login_rate_limit(
    request: Request,
    response: Response,
    limiter: Annotated[RateLimiterProtocol, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    if not settings.rate_limit_enabled:
        return
    client_ip = request.headers.get("x-real-ip") or (
        request.client.host if request.client else "unknown"
    )
    decision = await limiter.allow(
        bucket_key=f"login:ip:{client_ip}",
        capacity=60,
        refill_rate=10.0,
    )
    response.headers["X-RateLimit-Limit"] = str(decision.limit)
    response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
    if not decision.allowed:
        retry_sec = max(1, math.ceil(decision.retry_after_ms / 1000.0))
        raise RateLimitExceededError(
            f"登录尝试过于频繁，请在 {retry_sec} 秒后重试",
            limit=decision.limit,
            remaining=decision.remaining,
            retry_after_sec=retry_sec,
        )
```

#### 题 5 参考答案
1. **瓶颈 A（中签瞬间同步插库写洪峰）**：当不是 20 件而是 **50,000 件库存瞬间全部中签** 时，MS-2 目前会在 Redis Lua 预扣后**同步直接往 PostgreSQL 狂插 50,000 笔订单**，PostgreSQL 写入 I/O 与连接池瞬间被打爆！→ 必须引入 **`M06-L04` RabbitMQ + Celery 异步削峰落单**，Lua 预扣成功立刻发消息返回 `202 Accepted`（“抢购成功，正在生成订单”），由后台 Worker 按数据库最舒服的匀速批量落盘！
2. **瓶颈 B（10,000 笔中签不付款的僵尸订单永久霸占库存）**：目前没有超时自动关单机制，抢到不付钱的库存将永远无法回流释放！→ 必须引入 **`M06-L04` RabbitMQ 死信队列（DLX）延迟消息**，实现 **15 分钟超时未支付自动关单并精准回补数据库与 Redis 库存**，同时用 **Transactional Outbox（事务发件箱）**保证 DB 与 MQ 之间绝对不丢消息！

</details>

---

### 7.4 本节与 P3 Milestone 2 收官验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L03` 与 **P3 MS-2** 验收标准，全部打勾即完成 **P3 Milestone 2 圆满交付**！

- [ ] 启动 `16403` 实验 Redis 容器并跑通 `python .\demos\M06\L03\rate_limiter_lua.py`，亲眼验证固定窗口 2 倍突刺 vs 滑动窗口精准拦截、令牌桶突发与补桶、以及熔断器三态演进。
- [ ] 在 `projects/p3_flash_commerce` 跑通 **P3 MS-2 v2.0.0 全套 22 条测试**（含令牌桶 `429 Too Many Requests` + `Retry-After` 自动恢复测试与真 PG 16 / Redis 7 联调）。
- [ ] 运行 `python .\loadtest\ms1_vs_ms2_benchmark.py`（并体验 `locust -f .\loadtest\locustfile.py`），亲眼见证 MS-2 相比 MS-1 的 QPS 跃升、P99 延迟骤降，以及高并发下**零超卖、超限优雅返回 `429`、零 `5xx`**！

> **下一单元预告（`M06-L04` · 异步任务与可靠事件驱动：Celery + RabbitMQ + Outbox + 交付 P3 MS-3！）**：  
> **P3 Milestone 2（高并发防超卖与限流）正式收官！** 下一课我们将正式迈向 **P3 Milestone 3（事件驱动异步架构）**——启用 `--profile mq` 启动 RabbitMQ 3，打通 **Celery 异步落单削峰 + Transactional Outbox（事务发件箱防丢消息）+ 死信队列（DLX）超时未支付自动关单回滚库存**全闭环！
