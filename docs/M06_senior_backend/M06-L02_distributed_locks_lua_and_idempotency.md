# M06-L02｜分布式锁、原子 Lua 脚本与接口幂等性设计

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 2 / 7 单元｜**`L3 困难` · 秒杀零超卖与资金防重核心**）  
> **前置依赖**：`M04-L04`（数据库事务与锁）、`M06-L01`（高并发缓存与 P3 MS-2 v1.1.0）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L02/`（独立 PG 16 `15462` + Redis 7 `16402` + 两套 L3 核心实验室：`redis_lua_stock.py` 500 并发秒杀零超卖 & Watchdog 自动续期锁 + `idempotency_lab.py` 支付网关 5 并发重复回调防御 & `Idempotency-Key` 幂等防重！）
> - `projects/p3_flash_commerce/`（**推进 P3 Milestone 2 至 v1.2.0**：新增秒杀库存预热接口、Redis Lua 原子预扣零超卖 + 一人一单防刷 + 异常回滚引擎、`Idempotency-Key`（含 SHA-256 指纹防篡改）幂等下单防线，全套 **21 条异步测试 `7.19 s` 全绿**！）

---

## 0. 本节学习导航与知识点难度分析

上一课 `M06-L01` 我们用 Redis 防穿透/防击穿/防雪崩缓存成功守住了**高并发读流量（瓶颈 1）**。今天，我们正式踏入整个电商交易系统最凶险的**高并发写战场（瓶颈 2）**——同时攻克三大生产级难题：

1. **多实例并发争抢临界资源怎么办？** → **Redis 分布式锁（`SET NX PX` + Watchdog 续期 + Lua 原子释放）**；
2. **500 人同时抢最后 10 台显卡，怎样不碰 PostgreSQL 行锁、还保证绝对 0 超卖？** → **Redis Lua 单线程原子预扣库存脚本**；
3. **弱网用户狂点 5 次“提交订单”、支付网关超时重发 5 次相同回调，怎样保证绝不重复扣款、绝不重复建单？** → **接口幂等性全方案（`Idempotency-Key` + 数据库唯一约束 + 状态机条件更新）**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **Redis 分布式锁（`SET NX PX` + 唯一令牌 + Lua 原子释放）** | `L3` | 以为“加锁 `SET NX`、干完活 `DEL`”就完了，根本没想到：**如果业务耗时不小心超过锁的 TTL，锁自动过期被别人抢走，自己醒来一脚 `DEL` 会把别人的锁删掉**，引发灾难性并发穿透！ |
| **锁续期（Watchdog 机制）与 Redlock 争议认知** | `L2` | ① 觉得“把锁 TTL 直接设成 10 分钟不就不会超时了吗？”——但如果持锁进程刚好崩溃宕机，全站业务就要干等 10 分钟彻底瘫痪！② 容易把 **Redlock** 当成绝对银弹，不了解分布式系统时钟漂移与主从异步复制的真实边界。 |
| **Redis Lua 原子预扣库存（秒杀零超卖核心）** | `L3` | 疑惑“为什么用 Python 先 `GET` 库存判断 `> 0` 再 `DECR` 会超卖到 `-490`，换写成 Lua 脚本丢给 Redis 就能严格扣到 `0`？”——核心在于 **TOCTOU 竞态窗口（检查与扣减分两步，中间夹杂几百个并发请求）** vs **Redis 单线程执行 Lua 脚本期间不可插队的原子性**！ |
| **接口幂等性全方案（`Idempotency-Key` / 唯一约束 / 状态机）** | `L3` | ① 把“防重”简单理解成前端把按钮置灰（黑客绕过前端或网关超时重试瞬间击穿！）；② 忘了校验**同 `Idempotency-Key` 篡改请求参数**的风险，或忘了把 `user_id` 编进幂等作用域导致跨用户数据泄露！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（真实 PG 16 + Redis 7 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1A（核心 L3）：500 并发抢 10 件零超卖** | **窗口发 10 张限量号牌**：<br>• 非原子 `GET+DECR` 像 500 人先探头看一眼黑板上写着“余票 10”，觉得有票就全冲进来各自撕一张，结果硬生生发出去 500 张（透支 `-490`）；<br>• **Redis Lua 脚本**像只留 1 个检票员，每次把门关死完成“查余票 + 查是否领过 + 减 1 + 记名字”一整套动作才放下一个，绝无可能多发 1 张！ | `demos/M06/L02/redis_lua_stock.py`（`exp1`） | 500 并发抢 10 件：<br>• ❌ 天真 `GET+DECR`：成功 **`500` 人**，Redis 最终库存 **`-490`**（灾难超卖）；<br>• ✅ Redis Lua 原子预扣：成功 **`10` 人**、优雅拒单 **`490` 人**、剩余库存 **`0`**，已中签用户二次抢购拦截返回 **`-2`**！ | Redis 单线程事件循环保证整段 Lua 脚本原子不可分割，消除检查与扣减之间的 TOCTOU 竞态窗口，并把多次网络 RTT 压缩为 1 次。 |
| **实验 1B（L3/L2）：分布式锁误删 vs Watchdog 续期** | **带自动续租的保险箱钥匙**：<br>你借钥匙进保险库盘账，门禁 200ms 自动锁门。如果盘账花了 450ms，门禁提前失效把下一个人放了进来，你出来还顺手把门拆了（直接 `DEL`）！**Watchdog（看门狗）**就像派一名助手站在门口，只要你还在库里干活，每隔 66ms 帮你给门禁续租 200ms；若你突然晕倒（进程崩溃），助手也停止续租，门禁 200ms 后自动释放绝不死锁！ | `demos/M06/L02/redis_lua_stock.py`（`exp2`） | 450ms 慢任务使用 200ms TTL 锁：<br>• ❌ 无续期 + 直接 `DEL`：临界区最大同时进入协程数 = **`2`**（互斥失效）；<br>• ✅ Watchdog + Lua 原子释放：临界区最大并发数严格为 **`1`**，Watchdog 自动续期 **`9` 次**！ | 后台守护协程按 `TTL / 3` 周期执行 Lua 令牌校验续期（`PEXPIRE`），兼顾“长任务不提前丢锁”与“宕机后短时间自动释放”。 |
| **实验 2A（核心 L3）：支付网关 5 并发重复回调防御** | **银行凭唯一回单号记账**：<br>汇款人因信号不好连发 5 张一模一样的 ¥100 汇款回单（单号都是 `PAY-2026-8888`）。银行柜台先把单号登记进**唯一回单簿（`UNIQUE` 约束）**——第 1 张登记成功入账 ¥100，后面 4 张一查单号已存在直接盖章“已受理”，绝不白给 500 块！ | `demos/M06/L02/idempotency_lab.py`（`exp1`） | 支付网关 5 并发推送同一笔 ¥100 回调：<br>• ❌ 无幂等：商户余额暴涨至 **`¥500.00`**（多入账 ¥400 资损）；<br>• ✅ DB 唯一约束幂等表（`ON CONFLICT DO NOTHING`）+ 状态机条件更新：入账 **`1` 次**、拦截 **`4` 次**、余额精准 **`¥100.00`**！ | 利用 PostgreSQL 唯一索引原子排他性与同事务 ACID 约束，在存储层建立不可绕过的最终幂等防线。 |
| **实验 2B（L3）：`Idempotency-Key` 弱网下单防重** | **点餐牌号防重下**：<br>顾客在手机上点一次“提交”，前端先生成唯一餐牌号 `idem-buyer-001`；弱网连点 3 次都带同一牌号，厨房只炒 1 份菜并记住成品，后续重发直接把同一份单号递给顾客；如果顾客拿同一个旧牌号偷偷把“1 份面”改成“99 份面”，立刻拒单报错 `409`！ | `demos/M06/L02/idempotency_lab.py`（`exp2`） | • 3 并发连点：建单 **`1`** 笔、并发拦截 **`2`** 次（409）；<br>• 相同 Key 重放：原样返回原订单号，建单数仍为 **`1`**；<br>• 同 Key 篡改数量 `2 -> 99`：SHA-256 指纹校验拦截 **`409 IDEMPOTENCY_CONFLICT`**！ | `SET NX` 原子占位 + 状态机（`processing -> completed`）+ 请求体 SHA-256 指纹比对。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **手写防误删 Redis 分布式锁**：写出带唯一令牌、`SET NX PX`、Watchdog 续期与 Lua 原子释放的完整分布式锁代码，并能客观点评 **Redlock** 的适用边界与争议。
2. **用 Redis Lua 实现秒杀零超卖**：跑通 500 并发抢 10 件实验与 **P3 MS-2 v1.2.0 全套 21 条测试**，熟练掌握 Lua 原子预扣 + 一人一单 + 下游 DB 失败精准回滚。
3. **针对三大交易场景给出精准幂等架构**：能清晰说出“创建订单”“扣减余额”“支付回调”各自应该用哪套幂等组合拳。

---

## 1. Redis 分布式锁全貌：从防误删、Watchdog 到 Redlock 争议（L3 / L2）

在单机单进程里，我们用 `M03-L05` 的 `threading.Lock` 或 `asyncio.Lock` 就能互斥保护**临界区（Critical Section，同一时刻只允许一个执行单元进入的核心共享资源操作代码）**。可一旦部署了 4 个 FastAPI 容器实例，进程内存互不相通，就必须请出所有实例共同信任的外部裁判——**分布式锁（Distributed Lock，跨多台服务器/多进程协调共享资源互斥访问的全局锁）**。

### 1.1 一张图看透“超时锁直接 `DEL` 误删他人锁”的惊魂事故

为什么分布式锁**绝对不能**只写 `await redis.set(key, "1", nx=True, px=200)` + `await redis.delete(key)`？看下面这张真实事故时序图：

```mermaid
sequenceDiagram
    autonumber
    participant A as Worker-A（慢任务 450ms）
    participant B as Worker-B（正常任务 350ms）
    participant C as Worker-C（正常任务 100ms）
    participant R as Redis 7（lock TTL = 200ms）

    A->>R: 0ms: SET lock "A" NX PX 200 -> OK（拿到锁进入临界区）
    Note over R: 200ms: A 还没干完活，但锁已到期自动释放！
    B->>R: 250ms: SET lock "B" NX PX 200 -> OK（B 闯入临界区，此时 A 和 B 同时在里面！）
    A->>R: 450ms: A 终于干完，直接执行 DEL lock ❌（一把删掉了 B 刚续上的锁！）
    C->>R: 480ms: SET lock "C" NX PX 200 -> OK（B 还没出来，C 又闯了进来，彻底失控！）
```

### 1.2 工业级 Redis 分布式锁的 4 条铁律

要彻底根除上述灾难，必须同时落实 4 条铁律（已在 `demos/M06/L02/redis_lua_stock.py` 完整落地）：
1. **原子加锁 + 必设过期**：必须用单条原子命令 `SET lock_key <token> NX PX <ttl_ms>`（严禁先 `SETNX` 再 `EXPIRE` 两步分离，防止第一步刚完进程崩溃变成永久死锁！）。
2. **唯一随机令牌（Token）**：锁的 Value 绝不能写死 `"1"`，必须写入本次加锁独一无二的随机令牌（如 `uuid.uuid4().hex`），明确“这把锁归谁所有”。
3. **Lua 脚本原子释放**：释放前必须检查 `GET(lock_key) == my_token` 再 `DEL`。因为“读值比较 + 删除”分成两步依然存在竞态，必须放进一段 **Lua 脚本** 让 Redis 单线程原子执行！
4. **Watchdog（看门狗）自动续期**：不要拍脑袋把 TTL 设成 10 分钟（宕机会卡死 10 分钟），而是设一个较短的基础 TTL（如 `10s`，实验里为演示设 `200ms`），拿到锁后启动一个后台守护协程，每隔 **`TTL / 3`** 用 Lua 脚本比对 `token` 确认锁仍归自己所有就执行 **`PEXPIRE`（Redis 毫秒级重置过期时间的命令）**续期；任务结束在 `finally` 中取消看门狗并原子解锁；如果进程突然断电崩溃，看门狗随之消亡，锁在几秒内自动过期释放！

### 1.3 资深后端必知：Redlock 算法与分布式锁的终极争议（L2）

面试官追问资深候选人时，经常会抛出一个高阶问题：

> **“单机 Redis 主从架构下，主节点刚加锁成功还没来得及同步给从节点就突然断电，从节点晋升为新主——新主上根本没有这把锁，别人又能加锁成功怎么办？”**

这就是经典的**主从异步复制（主节点先回复客户端“写入成功”，后台再异步把数据同步给备机）丢锁问题**，它引出了分布式领域著名的 **Redlock 论战**：
- **Redis 作者（antirez）提出的 Redlock 算法**：部署 **5 个完全独立、互不主从复制的 Redis 节点**；客户端依次向 5 个节点申请加锁，只有在 **半数以上（≥ 3 个）节点都加锁成功**且总耗时小于锁 TTL 时，才算真正拿到锁（释放时向 5 个节点全发 Lua 解锁）。
- **分布式大师 Martin Kleppmann 的经典反驳**：Redlock 依然无法保证 100% 绝对正确性！比如客户端 A 拿到 Redlock 后发生一次长达 15 秒的 **GC（垃圾回收）停顿 / 虚拟机卡顿**，锁在 10 秒时过期被 B 抢走，A 醒来毫不知情继续往共享存储写数据，照样覆写破坏！此外，若某台 Redis 节点因 **NTP（网络时间协议）时钟同步跳变**，TTL 会提前失效。
- **工业界务实架构决策（直接背下来，面试满分！）**：
  1. **为了“效率（Efficiency）”的锁**（防缓存击穿、防止定时任务重复跑一次无副作用计算，偶尔多跑 1 次只浪费一点 CPU 不丢钱）→ **普通单主 Redis 锁 + Watchdog 性价比最高**，根本没必要折腾运维沉重的 5 节点 Redlock！
  2. **为了“绝对正确性（Correctness）”的锁**（资金扣款、库存扣减、财务入账，多执行 1 次就会资损）→ **绝不能只依赖分布式锁！** 必须在最终存储层叠加 **Fencing Token（单调递增栅栏令牌，存储层拒绝旧令牌写入）**，或直接使用 **PostgreSQL 唯一约束 / 乐观锁版本号 / 状态机条件更新 / Redis Lua 单节点原子脚本** 作为终极铁闸！

---

## 2. 秒杀零超卖核心：Redis Lua 原子预扣库存与防少卖回滚（L3）

### 2.1 为什么非原子 `GET + DECR` 在 500 并发下会超卖到 `-490`？

在 `redis_lua_stock.py` 的实验 1A 中，我们亲眼看到 500 个协程同时抢 10 件商品时，天真写法：
```python
cur = int(await rds.get("naive:stock:1") or 0)  # 步骤 1：检查 (Check)
if cur <= 0:
    return False
await rds.decr("naive:stock:1")                 # 步骤 2：扣减 (Use)
```
竟然让 **全部 500 人都成功下单**，库存一路跌穿到 **`-490`**！

这就是并发编程中最臭名昭著的 **TOCTOU 竞态（Time-of-Check to Time-of-Use，检查条件与实际修改之间存在时间缝隙）**：第 1 个协程刚 `GET` 到 `10`，还没来得及 `DECR`，后面 499 个协程也在同一毫秒 `GET` 到了 `10`——所有人全都通过了 `cur > 0` 的检查，然后 500 次 `DECR` 齐刷刷砸下来！

### 2.2 Redis Lua 脚本为何是秒杀抗写神器？

Redis 内置了 **Lua 5.1 轻量化脚本引擎**，并且核心命令执行线程是**单线程事件循环**。当你把一段多步骤逻辑写成 Lua 脚本发给 Redis 执行时：
1. **天然绝对原子性**：整段 Lua 脚本就像一条单独的 Redis 命令，在它执行完之前，**Redis 绝不会插队执行其他 499 个客户端发来的任何命令**！
2. **仅需 1 次网络 RTT**：原本需要 `GET` → `SISMEMBER` → `DECRBY` → `SADD` 4 次网络往返，放进 Lua 后 **1 次网络往返全部搞定**，单机 Redis 轻松扛住每秒数万次原子扣减！
3. **脚本缓存提速（`EVALSHA`）**：使用 `rds.register_script(LUA_CODE)` 时，`redis-py` 会在首次执行后自动记住脚本的 SHA-1 摘要，后续请求只发 40 字节的哈希值（`EVALSHA`）而不用每次重传整段 Lua 文本！

> **Lua 脚本内 Redis 指令 5 秒速查**：`SISMEMBER` = 查询某用户是否已在集合里；`SADD` / `SREM` = 把用户加入 / 移出集合；`DECRBY` / `INCRBY` = 按指定数量原子扣减 / 归还库存。

### 2.3 既要防“超卖”，也要防“少卖”：下游落库失败必须 Lua 回滚！

很多新手写完 `FLASH_DEDUCT_LUA` 就觉得大功告成，却忽略了一个反方向隐患——**少卖（库存泄漏）**：
- 假设用户 A 在 Redis Lua 里成功预扣了 1 件库存并写入了已购集合 `p3:flash:buyers:1`；
- 紧接着去 PostgreSQL 插订单表时，PostgreSQL 突然网络抖动超时报错回滚了！
- 如果你不做补偿，Redis 里已经扣掉了这 1 件库存、且记录了用户 A 买过——结果 **商品实际还有 1 件却永远卖不出去，用户 A 没买到还被提示“限购 1 单”**！

因此在 **P3 MS-2（`OrderService.create_flash_sale_order`）** 中，我们在 `try ... except` 块内配齐了 **`FLASH_ROLLBACK_LUA` 原子回滚脚本**：只要下游 PostgreSQL 落单抛出任何异常，立刻原子执行 `SREM` 移除购买记录并 `INCRBY` 归还库存，实现**零超卖 + 零少卖**双闭环！

---

## 3. 接口幂等性（Idempotency）全方案选型矩阵（L3）

**幂等性（Idempotency，数学与分布式系统核心概念：同一个操作执行 1 次和重复执行 100 次，对系统最终产生的数据副作用完全一致）**。

在 HTTP 协议中：`GET`、`PUT`、`DELETE` 在语义上天然要求幂等；而 **`POST`（创建订单、发起扣款、支付回调）天生是非幂等的**！在真实的移动网络环境下，用户进电梯信号闪断触发前端自动重试、或手抖连点 3 下提交按钮、或微信/支付宝没收到你的 `200 OK` 间隔 15s/30s/180s 疯狂补发回调——**没有幂等设计的交易接口上线第一天就会造成真金白银的财务资损！**

### 3.1 资深后端必背：三大高频交易场景幂等选型矩阵

| 业务场景 | 重复触发诱因 | ❌ 错误天真做法 | ✅ 工业界标准幂等组合方案 |
| :--- | :--- | :--- | :--- |
| **1. 创建订单**<br>(`POST /api/v1/orders`) | 弱网连点提交按钮、网关超时自动重试 | 仅前端把按钮置灰（抓包/重试秒破） | **客户端生成全局唯一 `Idempotency-Key`（UUID）请求头 + 服务端按 `user_id + key` 维度用 Redis `SET NX` 占位 + 请求体 SHA-256 指纹校验 + 成功后缓存响应体 24h 原样重放**（P3 MS-2 已落地！） |
| **2. 扣减余额 / 积分**<br>(`POST /wallet/deduct`) | 扣款服务超时重试 | 直接执行 `balance = balance - 100`（重试一次多扣 100！） | **建立唯一账务流水表（`biz_tx_id UNIQUE`）与扣款 SQL 放在同一个数据库事务中**：`INSERT INTO wallet_ledger (biz_tx_id, ...) ON CONFLICT DO NOTHING` 成功才执行 `UPDATE wallets SET balance = balance - 100 WHERE id = ? AND balance >= 100`！ |
| **3. 第三方支付回调**<br>(`POST /pay/callback`) | 支付渠道未收到确认响应，并发/定时重发相同通知 | 先查 `SELECT status` 再 `UPDATE`（并发竞态必双倍入账！） | **双保险铁闸（实验 2A 已实证）**：同事务内 **① 唯一约束回调幂等表**（`payment_callbacks.tx_id UNIQUE` + **`ON CONFLICT DO NOTHING`——PostgreSQL 遇到唯一键冲突时不报错崩溃而是静默放弃插入**）+ **② 订单状态机条件更新**（`UPDATE orders SET status='paid' WHERE order_no=? AND status='pending'`），重复回调直接返回 `200 OK` 告知网关停止重试！ |

> **关键细节：为什么 `Idempotency-Key` 必须校验请求体 SHA-256 指纹（把整个请求 JSON 压缩成固定 64 位唯一“数字指纹”，哪怕改 1 个数字指纹都会彻底变化）？**  
> 假设客户端有 Bug，第 1 次用 `Idempotency-Key: abc-123` 买了 `1 件商品 A`，第 2 次忘了重新生成 UUID，又拿 `Idempotency-Key: abc-123` 来买 `5 件商品 B`！如果不做指纹比对，服务端直接把第 1 次买商品 A 的旧订单静默返回给用户，用户根本不知道自己的商品 B 没买成！校验 SHA-256 指纹后，发现同 Key 参数变了，立刻抛出 **`409 IDEMPOTENCY_CONFLICT`** 清晰报错！

---

## 4. 两大 L3 核心实验室（完整零省略源码 + 真实实测输出）

### 4.1 独立实验环境（PG 16 `15462` + Redis 7 `16402`）

> **文件路径**：`demos/M06/L02/docker-compose.yml`

```yaml
# ==============================================================================
# M06-L02 L3 实验室基础设施：分布式锁、Redis Lua 原子预扣与接口幂等性（PG 16 + Redis 7）
# 路径：demos/M06/L02/docker-compose.yml
#
# 端口规划（避免与 P2/P3 及 M06-L01 的 15461/16401 冲突）：
#   - PostgreSQL 16：宿主机 15462 -> 容器 5432
#   - Redis 7      ：宿主机 16402 -> 容器 6379
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动实验容器：docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait
#   2. 运行实验一  ：python .\demos\M06\L02\redis_lua_stock.py
#   3. 运行实验二  ：python .\demos\M06\L02\idempotency_lab.py
#   4. 停止彻底清理：docker compose -f .\demos\M06\L02\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m06-l02-lock-lua-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m06_l02_postgres
    ports:
      - "${M06_L02_PG_PORT:-15462}:5432"
    environment:
      POSTGRES_USER: "${M06_L02_PG_USER:-idem_user}"
      POSTGRES_PASSWORD: "${M06_L02_PG_PASS:-idem_pass}"
      POSTGRES_DB: "${M06_L02_PG_DB:-idem_shop_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${M06_L02_PG_USER:-idem_user} -d ${M06_L02_PG_DB:-idem_shop_db}"]
      interval: 3s
      timeout: 3s
      retries: 15

  redis:
    image: redis:7-alpine
    container_name: m06_l02_redis
    ports:
      - "${M06_L02_REDIS_PORT:-16402}:6379"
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

### 4.2 实验室一：500 并发秒杀零超卖 + Watchdog 分布式锁续期

> **文件路径**：`demos/M06/L02/redis_lua_stock.py`

```python
"""M06-L02 L3 核心实验一：500 并发秒杀零超卖（Redis Lua 原子预扣）+ 分布式锁 Watchdog 续期防误删。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait
    2. python .\demos\M06\L02\redis_lua_stock.py
    3. docker compose -f .\demos\M06\L02\docker-compose.yml down -v

你将亲眼看到两大震撼实证：
    1. 500 并发抢 10 件秒杀库存：
       - 天真 GET + DECR 两步非原子写法 -> 严重超卖（几十~上百人中签、库存跌成大负数）！
       - Redis Lua 原子预扣脚本（校验库存 + 一人一单 + 扣减一步原子执行）-> 严格恰好 10 人成功，剩余库存=0！
    2. 分布式锁误删事故 vs Watchdog 自动续期 + Lua 原子释放：
       - 慢任务超过锁 TTL 且直接 DEL -> 误删他人锁导致两个协程同时闯入临界区（互斥彻底失效）！
       - Watchdog 每 TTL/3 自动续期 + Lua 校验 token 释放 -> 全程严格互斥（最大同时进入临界区 = 1）！
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
import uuid

import redis.asyncio as aioredis

REDIS_URL = os.getenv("M06_L02_REDIS_URL", "redis://127.0.0.1:16402/0")

# ==============================================================================
# 1. 秒杀原子预扣库存 Lua 脚本（Redis 单线程内不可分割地执行完毕！）
#    KEYS[1] = 库存 Key（如 flash:stock:1）
#    KEYS[2] = 已中签用户集合 Key（如 flash:buyers:1，防同一用户刷多单）
#    ARGV[1] = 用户 ID
#    ARGV[2] = 购买数量
#    返回值：-1 未预热 | -2 重复购买 | -3 库存不足 | >=0 扣减后剩余库存
# ==============================================================================
FLASH_DEDUCT_LUA = """
local stock_raw = redis.call("GET", KEYS[1])
if not stock_raw then
    return -1
end
if redis.call("SISMEMBER", KEYS[2], ARGV[1]) == 1 then
    return -2
end
local stock = tonumber(stock_raw)
local qty = tonumber(ARGV[2])
if stock < qty then
    return -3
end
local remaining = redis.call("DECRBY", KEYS[1], qty)
redis.call("SADD", KEYS[2], ARGV[1])
return remaining
"""

# 2. 分布式锁 Lua 原子续期脚本（Watchdog 专用：仅当令牌仍归自己所有才延长过期时间）
RENEW_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("PEXPIRE", KEYS[1], ARGV[2])
else
    return 0
end
"""

# 3. 分布式锁 Lua 原子释放脚本（绝不误删别人刚抢到的新锁！）
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


async def exp1_seckill_500_concurrency(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验一（核心 L3）：500 并发抢购 10 件限量库存（非原子超卖 vs Redis Lua 零超卖）")
    print("=" * 78)

    # --- 1A. 反面教材：先 GET 判断库存 > 0，再 DECR（经典 TOCTOU 竞态超卖！）---
    await rds.flushdb()
    await rds.set("naive:stock:1", 10)

    async def naive_buy() -> bool:
        cur = int(await rds.get("naive:stock:1") or 0)
        if cur <= 0:
            return False
        # 模拟极短的业务处理/网络切换窗口，把真实高并发竞态彻底暴露出来
        await asyncio.sleep(0.005)
        await rds.decr("naive:stock:1")
        return True

    t0 = time.perf_counter()
    naive_results = await asyncio.gather(*(naive_buy() for _ in range(500)))
    naive_ms = (time.perf_counter() - t0) * 1000
    naive_wins = sum(1 for ok in naive_results if ok)
    naive_left = int(await rds.get("naive:stock:1") or 0)
    print(
        f"  [❌ 天真 GET+DECR 非原子] 500 并发抢 10 件 -> 成功下单={naive_wins:3d} 人 | "
        f"Redis最终库存={naive_left:4d} | 耗时 {naive_ms:5.1f} ms  <-- 灾难性超卖！"
    )

    # --- 1B. 工业标准：Redis Lua 原子预扣库存 + 一人一单防刷 ---
    await rds.flushdb()
    await rds.set("flash:stock:1", 10)
    deduct_script = rds.register_script(FLASH_DEDUCT_LUA)

    async def lua_buy(user_id: int) -> int:
        return int(await deduct_script(keys=["flash:stock:1", "flash:buyers:1"], args=[str(user_id), "1"]))

    t0 = time.perf_counter()
    lua_results = await asyncio.gather(*(lua_buy(uid) for uid in range(1, 501)))
    lua_ms = (time.perf_counter() - t0) * 1000
    lua_wins = sum(1 for r in lua_results if r >= 0)
    lua_out_of_stock = sum(1 for r in lua_results if r == -3)
    lua_left = int(await rds.get("flash:stock:1") or 0)
    buyers_cnt = await rds.scard("flash:buyers:1")
    print(
        f"  [✅ Redis Lua 原子预扣 ] 500 并发抢 10 件 -> 成功下单={lua_wins:3d} 人 | "
        f"优雅拒单={lua_out_of_stock:3d} 人 | Redis剩余库存={lua_left} | 已购集合={buyers_cnt} | 耗时 {lua_ms:5.1f} ms"
    )
    assert lua_wins == 10 and lua_out_of_stock == 490 and lua_left == 0 and buyers_cnt == 10

    # 追加验证：已中签用户再次抢购（即使补货后）也会被 Lua 一人一单拦截返回 -2
    await rds.set("flash:stock:1", 5)
    dup_code = await lua_buy(next(uid for uid, code in enumerate(lua_results, start=1) if code >= 0))
    print(f"  [✅ 一人一单防刷校验   ] 已中签用户二次抢购返回码 = {dup_code}（-2 表示已拦截重复抢购）\n")
    assert dup_code == -2


class WatchdogDistributedLock:
    """工业级 Redis 分布式锁：SET NX PX + 后台 Watchdog 自动续期 + Lua 原子释放。"""

    def __init__(self, rds: aioredis.Redis, key: str, ttl_ms: int = 250) -> None:
        self._rds = rds
        self._key = key
        self._ttl_ms = ttl_ms
        self._token = uuid.uuid4().hex
        self._watchdog_task: asyncio.Task[None] | None = None
        self.renew_count = 0

    async def _watchdog_loop(self) -> None:
        interval_s = max(0.03, (self._ttl_ms / 1000.0) / 3.0)
        while True:
            await asyncio.sleep(interval_s)
            renewed = int(
                await self._rds.eval(RENEW_LOCK_LUA, 1, self._key, self._token, str(self._ttl_ms))
            )
            if renewed == 1:
                self.renew_count += 1
            else:
                break

    async def acquire(self, *, wait_timeout_s: float = 3.0) -> bool:
        deadline = time.monotonic() + wait_timeout_s
        while time.monotonic() < deadline:
            if await self._rds.set(self._key, self._token, nx=True, px=self._ttl_ms):
                self._watchdog_task = asyncio.create_task(self._watchdog_loop())
                return True
            await asyncio.sleep(0.02)
        return False

    async def release(self) -> None:
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._watchdog_task
            self._watchdog_task = None
        await self._rds.eval(RELEASE_LOCK_LUA, 1, self._key, self._token)


async def exp2_distributed_lock_misdelete_vs_watchdog(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（L3/L2）：分布式锁超时误删事故 vs Watchdog 自动续期 + Lua 原子释放")
    print("=" * 78)

    # --- 2A. 反面教材：锁 TTL=200ms 但业务耗时 450ms，且释放直接 DEL（不校验 token）---
    await rds.flushdb()
    lock_key = "lock:bad:settlement"
    active_workers = 0
    max_concurrent = 0

    async def bad_worker(name: str, work_s: float, delay_start_s: float) -> None:
        nonlocal active_workers, max_concurrent
        await asyncio.sleep(delay_start_s)
        while not await rds.set(lock_key, name, nx=True, px=200):
            await asyncio.sleep(0.02)
        active_workers += 1
        max_concurrent = max(max_concurrent, active_workers)
        try:
            await asyncio.sleep(work_s)
        finally:
            active_workers -= 1
            # 致命错误：不校验 token 直接 DEL！若自己锁已超时，这里会删掉别人的新锁！
            await rds.delete(lock_key)

    await asyncio.gather(
        bad_worker("Worker-A", work_s=0.45, delay_start_s=0.0),
        bad_worker("Worker-B", work_s=0.35, delay_start_s=0.25),
        bad_worker("Worker-C", work_s=0.10, delay_start_s=0.48),
    )
    print(
        f"  [❌ 无续期 + 直接 DEL ] 临界区最大同时进入协程数 = {max_concurrent} "
        f"（>1 表示互斥彻底失效、发生并发穿透与误删他人锁！）"
    )
    assert max_concurrent >= 2

    # --- 2B. 工业标准：Watchdog 自动续期 + Lua 原子比对释放 ---
    await rds.flushdb()
    safe_key = "lock:safe:settlement"
    safe_active = 0
    safe_max = 0
    total_renews = 0

    async def safe_worker(work_s: float, delay_start_s: float) -> None:
        nonlocal safe_active, safe_max, total_renews
        await asyncio.sleep(delay_start_s)
        lock = WatchdogDistributedLock(rds, safe_key, ttl_ms=200)
        assert await lock.acquire(wait_timeout_s=5.0)
        safe_active += 1
        safe_max = max(safe_max, safe_active)
        try:
            await asyncio.sleep(work_s)
        finally:
            safe_active -= 1
            total_renews += lock.renew_count
            await lock.release()

    await asyncio.gather(
        safe_worker(work_s=0.45, delay_start_s=0.0),
        safe_worker(work_s=0.25, delay_start_s=0.10),
        safe_worker(work_s=0.10, delay_start_s=0.20),
    )
    print(
        f"  [✅ Watchdog + Lua释放] 临界区最大同时进入协程数 = {safe_max} "
        f"（严格互斥！Watchdog 后台自动续期次数 = {total_renews} 次）"
    )
    assert safe_max == 1 and total_renews >= 4


async def main() -> None:
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_seckill_500_concurrency(rds)
        await exp2_distributed_lock_misdelete_vs_watchdog(rds)
    finally:
        await rds.aclose()


if __name__ == "__main__":
    asyncio.run(main())
```

### 4.3 实验室二：支付回调 5 并发防御 + `Idempotency-Key` 幂等防重

> **文件路径**：`demos/M06/L02/idempotency_lab.py`

```python
"""M06-L02 L3 核心实验二：接口幂等性全方案实证（支付回调 5 并发防重入账 + Idempotency-Key 下单防重）。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait
    2. python .\demos\M06\L02\idempotency_lab.py
    3. docker compose -f .\demos\M06\L02\docker-compose.yml down -v

你将亲眼看到两组真实 PG 16 + Redis 7 幂等性攻防实验：
    1. 支付网关因超时重发 5 次相同回调（tx_id='PAY-2026-8888'，金额 ¥100.00）：
       - ❌ 无幂等保护：账户余额被重复入账 5 次（0 -> 500.00，严重财务资损！）
       - ✅ DB 唯一约束幂等表（payment_callbacks.tx_id UNIQUE）+ 状态机条件更新：
            5 次并发回调仅入账 1 次（0 -> 100.00），其余 4 次优雅幂等返回成功！
    2. 弱网用户连点 5 次下单携带同一请求头 Idempotency-Key：
       - 仅创建 1 笔订单，其余重放请求原样返回同一订单号；若篡改同 Key 的请求参数则直接拦截 409！
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from decimal import Decimal

import asyncpg
import redis.asyncio as aioredis

PG_DSN = os.getenv(
    "M06_L02_PG_DSN",
    "postgresql://idem_user:idem_pass@127.0.0.1:15462/idem_shop_db",
)
REDIS_URL = os.getenv("M06_L02_REDIS_URL", "redis://127.0.0.1:16402/0")


async def init_tables(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS merchant_wallets (
                merchant_id INTEGER PRIMARY KEY,
                balance NUMERIC(12, 2) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS payment_callbacks (
                id BIGSERIAL PRIMARY KEY,
                tx_id VARCHAR(64) NOT NULL UNIQUE,
                order_no VARCHAR(64) NOT NULL,
                amount NUMERIC(12, 2) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS demo_orders (
                order_no VARCHAR(64) PRIMARY KEY,
                status VARCHAR(20) NOT NULL,
                amount NUMERIC(12, 2) NOT NULL
            );
            TRUNCATE TABLE merchant_wallets, payment_callbacks, demo_orders RESTART IDENTITY;
            INSERT INTO merchant_wallets (merchant_id, balance) VALUES (1, 0.00);
            INSERT INTO demo_orders (order_no, status, amount) VALUES ('ORD-PAY-001', 'pending', 100.00);
            """
        )


async def exp1_payment_callback_idempotency(pool: asyncpg.Pool) -> None:
    print("=" * 78)
    print("实验一（核心 L3）：支付网关 5 次并发重复回调（无幂等资损 vs DB 唯一约束幂等表）")
    print("=" * 78)

    # --- 1A. 反面教材：无幂等表，直接读-改-写或直接叠加余额 ---
    await init_tables(pool)

    async def naive_callback(amount: Decimal) -> str:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE merchant_wallets SET balance = balance + $1 WHERE merchant_id = 1",
                amount,
            )
        return "credited"

    await asyncio.gather(*(naive_callback(Decimal("100.00")) for _ in range(5)))
    async with pool.acquire() as conn:
        bad_balance = await conn.fetchval("SELECT balance FROM merchant_wallets WHERE merchant_id = 1")
    print(f"  [❌ 无幂等保护  ] 支付网关连发 5 次 ¥100 回调 -> 商户余额 = ¥{bad_balance}  <-- 资损！多入账 ¥400！")
    assert bad_balance == Decimal("500.00")

    # --- 1B. 工业标准：同一事务内插入唯一约束幂等表 + 订单状态机条件更新 + 账务入账 ---
    await init_tables(pool)

    async def idempotent_callback(tx_id: str, order_no: str, amount: Decimal) -> str:
        async with pool.acquire() as conn:
            async with conn.transaction():
                # 核心防线 1：往唯一约束幂等表插流水（ON CONFLICT DO NOTHING 原子判重！）
                inserted = await conn.fetchval(
                    """
                    INSERT INTO payment_callbacks (tx_id, order_no, amount)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (tx_id) DO NOTHING
                    RETURNING id
                    """,
                    tx_id,
                    order_no,
                    amount,
                )
                if inserted is None:
                    # 已被其他并发请求处理过：直接幂等返回成功，告诉支付网关无需再重试！
                    return "duplicate_ignored_ok"

                # 核心防线 2：订单状态机条件更新（仅 pending 允许变为 paid）
                updated = await conn.execute(
                    "UPDATE demo_orders SET status = 'paid' WHERE order_no = $1 AND status = 'pending'",
                    order_no,
                )
                if updated == "UPDATE 1":
                    await conn.execute(
                        "UPDATE merchant_wallets SET balance = balance + $1 WHERE merchant_id = 1",
                        amount,
                    )
                return "credited_once"

    results = await asyncio.gather(
        *(idempotent_callback("PAY-2026-8888", "ORD-PAY-001", Decimal("100.00")) for _ in range(5))
    )
    async with pool.acquire() as conn:
        good_balance = await conn.fetchval("SELECT balance FROM merchant_wallets WHERE merchant_id = 1")
        order_status = await conn.fetchval("SELECT status FROM demo_orders WHERE order_no = 'ORD-PAY-001'")
    credited_cnt = results.count("credited_once")
    ignored_cnt = results.count("duplicate_ignored_ok")
    print(
        f"  [✅ 唯一约束幂等] 支付网关连发 5 次 ¥100 回调 -> 实际入账={credited_cnt} 次 | "
        f"幂等拦截={ignored_cnt} 次 | 商户余额=¥{good_balance} | 订单状态={order_status}\n"
    )
    assert good_balance == Decimal("100.00") and credited_cnt == 1 and ignored_cnt == 4


async def exp2_idempotency_key_api_replay(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（L3）：客户端 Idempotency-Key 请求头防弱网连点重复下单 + 指纹防篡改")
    print("=" * 78)
    await rds.flushdb()

    created_orders: list[dict[str, object]] = []

    def payload_fingerprint(payload: dict[str, object]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    async def create_order_with_idem_key(idem_key: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        redis_key = f"lab:idem:{idem_key}"
        fp = payload_fingerprint(payload)
        placeholder = json.dumps({"state": "processing", "fingerprint": fp})

        # 原子占位：首个请求抢到执行权，并发重复请求立刻感知
        claimed = await rds.set(redis_key, placeholder, nx=True, ex=3600)
        if not claimed:
            existing_raw = await rds.get(redis_key)
            existing = json.loads(existing_raw)
            if existing["fingerprint"] != fp:
                return 409, {"error": "IDEMPOTENCY_CONFLICT", "detail": "相同 Idempotency-Key 不允许复用在不同请求参数上！"}
            if existing["state"] == "processing":
                return 409, {"error": "IDEMPOTENCY_IN_PROGRESS", "detail": "请求正在处理中，请稍后重试"}
            return 201, existing["response"]

        # 模拟真正建单落库（耗时 40ms）
        await asyncio.sleep(0.04)
        order_resp: dict[str, object] = {
            "order_no": f"ORD-{uuid.uuid4().hex[:8].upper()}",
            "product_id": payload["product_id"],
            "quantity": payload["quantity"],
        }
        created_orders.append(order_resp)
        await rds.set(
            redis_key,
            json.dumps({"state": "completed", "fingerprint": fp, "response": order_resp}),
            ex=3600,
        )
        return 201, order_resp

    # 1. 弱网瞬间 3 并发连点同一个 Idempotency-Key
    req_body = {"product_id": 1, "quantity": 2}
    burst = await asyncio.gather(
        *(create_order_with_idem_key("idem-buyer-001", req_body) for _ in range(3))
    )
    ok_res = [body for status, body in burst if status == 201]
    in_prog = [body for status, body in burst if status == 409]
    print(f"  [1. 瞬间 3 并发连点] 建单成功={len(ok_res)} | 并发进行中拦截(409)={len(in_prog)} | 真实建单总数={len(created_orders)}")
    assert len(created_orders) == 1

    # 2. 网络恢复后客户端拿相同 Idempotency-Key 重试 -> 原样返回同一订单号，绝不重复建单！
    replay_status, replay_body = await create_order_with_idem_key("idem-buyer-001", req_body)
    print(f"  [2. 相同 Key 重放  ] HTTP {replay_status} -> 返回原订单号 {replay_body['order_no']}（真实建单总数仍为 {len(created_orders)}！）")
    assert replay_status == 201 and replay_body["order_no"] == created_orders[0]["order_no"] and len(created_orders) == 1

    # 3. 拿同一个 Idempotency-Key 偷偷把数量从 2 改成 99 -> 指纹不匹配直接 409 拒绝！
    tamper_status, tamper_body = await create_order_with_idem_key("idem-buyer-001", {"product_id": 1, "quantity": 99})
    print(f"  [3. 同 Key 篡改参数] HTTP {tamper_status} -> {tamper_body['error']}：{tamper_body['detail']}")
    assert tamper_status == 409 and tamper_body["error"] == "IDEMPOTENCY_CONFLICT"


async def main() -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=5, max_size=20)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_payment_callback_idempotency(pool)
        await exp2_idempotency_key_api_replay(rds)
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
```

### 4.4 运行命令与真实实测输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce

# 1. 启动 M06-L02 独立实验容器（PG 16: 15462 + Redis 7: 16402）
docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait

# 2. 运行实验室一（500 并发秒杀零超卖 + Watchdog 续期）与实验室二（支付回调 & Idempotency-Key 幂等）
python .\demos\M06\L02\redis_lua_stock.py
python .\demos\M06\L02\idempotency_lab.py

# 3. 实验完毕后彻底清理容器
docker compose -f .\demos\M06\L02\docker-compose.yml down -v
```

**预期终端输出（真实 PG 16 + Redis 7 实测）**：

```text
==============================================================================
实验一（核心 L3）：500 并发抢购 10 件限量库存（非原子超卖 vs Redis Lua 零超卖）
==============================================================================
  [❌ 天真 GET+DECR 非原子] 500 并发抢 10 件 -> 成功下单=500 人 | Redis最终库存=-490 | 耗时  83.9 ms  <-- 灾难性超卖！
  [✅ Redis Lua 原子预扣 ] 500 并发抢 10 件 -> 成功下单= 10 人 | 优雅拒单=490 人 | Redis剩余库存=0 | 已购集合=10 | 耗时 105.9 ms
  [✅ 一人一单防刷校验   ] 已中签用户二次抢购返回码 = -2（-2 表示已拦截重复抢购）

==============================================================================
实验二（L3/L2）：分布式锁超时误删事故 vs Watchdog 自动续期 + Lua 原子释放
==============================================================================
  [❌ 无续期 + 直接 DEL ] 临界区最大同时进入协程数 = 2 （>1 表示互斥彻底失效、发生并发穿透与误删他人锁！）
  [✅ Watchdog + Lua释放] 临界区最大同时进入协程数 = 1 （严格互斥！Watchdog 后台自动续期次数 = 9 次）

==============================================================================
实验一（核心 L3）：支付网关 5 次并发重复回调（无幂等资损 vs DB 唯一约束幂等表）
==============================================================================
  [❌ 无幂等保护  ] 支付网关连发 5 次 ¥100 回调 -> 商户余额 = ¥500.00  <-- 资损！多入账 ¥400！
  [✅ 唯一约束幂等] 支付网关连发 5 次 ¥100 回调 -> 实际入账=1 次 | 幂等拦截=4 次 | 商户余额=¥100.00 | 订单状态=paid

==============================================================================
实验二（L3）：客户端 Idempotency-Key 请求头防弱网连点重复下单 + 指纹防篡改
==============================================================================
  [1. 瞬间 3 并发连点] 建单成功=1 | 并发进行中拦截(409)=2 | 真实建单总数=1
  [2. 相同 Key 重放  ] HTTP 201 -> 返回原订单号 ORD-2BA9E18F（真实建单总数仍为 1！）
  [3. 同 Key 篡改参数] HTTP 409 -> IDEMPOTENCY_CONFLICT：相同 Idempotency-Key 不允许复用在不同请求参数上！
```

---

## 5. 推进旗舰项目 P3 Milestone 2（v1.2.0）：秒杀 Lua 预扣与幂等下单

现在，我们把上述两把核武器正式装配进 `projects/p3_flash_commerce/`（升级至 **v1.2.0**），新增 2 个核心接口并增强普通下单接口：
- `POST /api/v1/products/{product_id}/flash-sale/preload`（RBAC `operator`/`admin`）：将商品 DB 实时库存预热灌入 Redis 秒杀池；
- `POST /api/v1/orders/flash-sale`（登录买家，支持可选 `Idempotency-Key`）：Redis Lua 原子预扣 + 一人一单 + 中签落库 + 异常 Lua 回滚；
- `POST /api/v1/orders`（普通下单）：原生支持可选 `Idempotency-Key` 请求头，杜绝弱网重复建单！

### 5.1 Redis Lua 秒杀预扣与异常回滚引擎

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/repositories/flash_sale_store.py`

```python
"""P3 MS-2 秒杀 Redis Lua 原子预扣库存存储（绝对零超卖 + 一人一单防刷 + 异常回滚）。"""

from __future__ import annotations

from typing import Any

from flash_commerce.repositories.base import FlashDeductResult, FlashDeductStatus

# Redis Lua 原子预扣脚本：单线程内不可分割地完成「查预热 + 一人一单 + 扣库存 + 记买家」
FLASH_DEDUCT_LUA = """
local stock_raw = redis.call("GET", KEYS[1])
if not stock_raw then
    return -1
end
if redis.call("SISMEMBER", KEYS[2], ARGV[1]) == 1 then
    return -2
end
local stock = tonumber(stock_raw)
local qty = tonumber(ARGV[2])
if stock < qty then
    return -3
end
local remaining = redis.call("DECRBY", KEYS[1], qty)
redis.call("SADD", KEYS[2], ARGV[1])
return remaining
"""

# Redis Lua 原子回滚脚本：当下游 DB 落单异常时归还预扣库存并移除中签记录，绝不少卖！
FLASH_ROLLBACK_LUA = """
if redis.call("SREM", KEYS[2], ARGV[1]) == 1 then
    if redis.call("EXISTS", KEYS[1]) == 1 then
        return redis.call("INCRBY", KEYS[1], tonumber(ARGV[2]))
    end
end
return -1
"""


class RedisFlashSaleStore:
    """生产级 Redis 7 秒杀原子预扣存储。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _stock_key(product_id: int) -> str:
        return f"p3:flash:stock:{product_id}"

    @staticmethod
    def _buyers_key(product_id: int) -> str:
        return f"p3:flash:buyers:{product_id}"

    async def preload_stock(
        self, product_id: int, *, stock: int, ttl_sec: int = 86400
    ) -> None:
        pipe = self._redis.pipeline()
        pipe.set(self._stock_key(product_id), str(stock), ex=max(60, ttl_sec))
        pipe.delete(self._buyers_key(product_id))
        await pipe.execute()

    async def try_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> FlashDeductResult:
        code = int(
            await self._redis.eval(
                FLASH_DEDUCT_LUA,
                2,
                self._stock_key(product_id),
                self._buyers_key(product_id),
                str(user_id),
                str(quantity),
            )
        )
        if code == -1:
            return FlashDeductResult(status=FlashDeductStatus.NOT_ACTIVE)
        if code == -2:
            return FlashDeductResult(status=FlashDeductStatus.DUPLICATE_BUYER)
        if code == -3:
            return FlashDeductResult(status=FlashDeductStatus.INSUFFICIENT_STOCK)
        return FlashDeductResult(status=FlashDeductStatus.OK, remaining_stock=code)

    async def rollback_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> None:
        await self._redis.eval(
            FLASH_ROLLBACK_LUA,
            2,
            self._stock_key(product_id),
            self._buyers_key(product_id),
            str(user_id),
            str(quantity),
        )

    async def get_remaining_stock(self, product_id: int) -> int | None:
        raw = await self._redis.get(self._stock_key(product_id))
        return int(raw) if raw is not None else None


class InMemoryFlashSaleStore:
    """毫秒级单元测试与高并发零超卖验证专用纯内存秒杀库存池。"""

    def __init__(self) -> None:
        self._stocks: dict[int, int] = {}
        self._buyers: dict[int, set[int]] = {}

    async def preload_stock(
        self, product_id: int, *, stock: int, ttl_sec: int = 86400
    ) -> None:
        _ = ttl_sec
        self._stocks[product_id] = stock
        self._buyers[product_id] = set()

    async def try_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> FlashDeductResult:
        if product_id not in self._stocks:
            return FlashDeductResult(status=FlashDeductStatus.NOT_ACTIVE)
        buyers = self._buyers.setdefault(product_id, set())
        if user_id in buyers:
            return FlashDeductResult(status=FlashDeductStatus.DUPLICATE_BUYER)
        if self._stocks[product_id] < quantity:
            return FlashDeductResult(status=FlashDeductStatus.INSUFFICIENT_STOCK)
        # asyncio 单线程内无 await，以下两行天然原子执行
        self._stocks[product_id] -= quantity
        buyers.add(user_id)
        return FlashDeductResult(
            status=FlashDeductStatus.OK,
            remaining_stock=self._stocks[product_id],
        )

    async def rollback_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> None:
        buyers = self._buyers.get(product_id)
        if buyers is not None and user_id in buyers:
            buyers.remove(user_id)
            if product_id in self._stocks:
                self._stocks[product_id] += quantity

    async def get_remaining_stock(self, product_id: int) -> int | None:
        return self._stocks.get(product_id)
```

### 5.2 接口幂等键存储（`Idempotency-Key`）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/repositories/idempotency_store.py`

```python
"""P3 MS-2 接口幂等键（Idempotency-Key）存储：防弱网连点重复下单 + SHA-256 指纹防篡改。"""

from __future__ import annotations

import json
import time
from typing import Any

from flash_commerce.repositories.base import IdempotencyClaimResult, IdempotencyClaimStatus


class RedisIdempotencyStore:
    """生产级 Redis 7 幂等键存储（SET NX EX 原子抢占 + 缓存最终响应体）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _key(scope_key: str) -> str:
        return f"p3:idem:{scope_key}"

    async def claim(
        self, *, scope_key: str, fingerprint: str, ttl_sec: int = 86400
    ) -> IdempotencyClaimResult:
        key = self._key(scope_key)
        placeholder = json.dumps(
            {"state": "processing", "fingerprint": fingerprint},
            separators=(",", ":"),
        )
        claimed = await self._redis.set(key, placeholder, nx=True, ex=max(60, ttl_sec))
        if claimed:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.ACQUIRED)

        existing_raw = await self._redis.get(key)
        if existing_raw is None:
            # 极罕见竞态：刚过期被清，保守按进行中提示客户端重试
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

        existing = json.loads(existing_raw)
        if existing.get("fingerprint") != fingerprint:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.FINGERPRINT_MISMATCH)
        if existing.get("state") == "completed":
            return IdempotencyClaimResult(
                status=IdempotencyClaimStatus.REPLAY,
                cached_body=existing.get("response"),
            )
        return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

    async def complete(
        self,
        *,
        scope_key: str,
        fingerprint: str,
        response_body: dict[str, Any],
        ttl_sec: int = 86400,
    ) -> None:
        record = json.dumps(
            {
                "state": "completed",
                "fingerprint": fingerprint,
                "response": response_body,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        await self._redis.set(self._key(scope_key), record, ex=max(60, ttl_sec))

    async def release(self, *, scope_key: str) -> None:
        await self._redis.delete(self._key(scope_key))


class InMemoryIdempotencyStore:
    """毫秒级单元测试专用纯内存幂等键存储。"""

    def __init__(self) -> None:
        self._records: dict[str, tuple[dict[str, Any], float]] = {}

    async def claim(
        self, *, scope_key: str, fingerprint: str, ttl_sec: int = 86400
    ) -> IdempotencyClaimResult:
        now = time.monotonic()
        existing = self._records.get(scope_key)
        if existing is not None and now >= existing[1]:
            del self._records[scope_key]
            existing = None

        if existing is None:
            self._records[scope_key] = (
                {"state": "processing", "fingerprint": fingerprint},
                now + max(60, ttl_sec),
            )
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.ACQUIRED)

        rec = existing[0]
        if rec["fingerprint"] != fingerprint:
            return IdempotencyClaimResult(status=IdempotencyClaimStatus.FINGERPRINT_MISMATCH)
        if rec["state"] == "completed":
            return IdempotencyClaimResult(
                status=IdempotencyClaimStatus.REPLAY,
                cached_body=rec["response"],
            )
        return IdempotencyClaimResult(status=IdempotencyClaimStatus.IN_PROGRESS)

    async def complete(
        self,
        *,
        scope_key: str,
        fingerprint: str,
        response_body: dict[str, Any],
        ttl_sec: int = 86400,
    ) -> None:
        self._records[scope_key] = (
            {
                "state": "completed",
                "fingerprint": fingerprint,
                "response": response_body,
            },
            time.monotonic() + max(60, ttl_sec),
        )

    async def release(self, *, scope_key: str) -> None:
        self._records.pop(scope_key, None)
```

### 5.3 运行 P3 MS-2 v1.2.0 全套 21 条测试（真实 PG 16 + Redis 7 联调）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 启动 PG 16 (15443) + Redis 7 (16393) 并校验 Alembic 零漂移
docker compose up -d --wait
alembic upgrade head
alembic check

# 2. 运行全套 21 条异步测试（含 50 并发秒杀零超卖、一人一单、Idempotency-Key 重放与真 Redis 7 Lua 联调！）
pytest -v

# 3. 停容器清理（无 Docker 环境下执行 pytest -v 会优雅输出 15 passed, 6 skipped）
docker compose down -v
```

**预期终端输出（真实 PG 16 + Redis 7 实测）**：

```text
============================= test session starts =============================
collected 21 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [  4%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [  9%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 14%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [ 19%]
tests/test_flash_sale_and_idempotency.py::test_50_buyers_concurrent_flash_sale_for_10_items_zero_oversell PASSED [ 23%]
tests/test_flash_sale_and_idempotency.py::test_idempotency_key_replay_and_fingerprint_conflict PASSED [ 28%]
tests/test_observability_and_errors.py::test_request_id_generation_and_passthrough PASSED [ 33%]
tests/test_observability_and_errors.py::test_rfc7807_domain_and_validation_errors PASSED [ 38%]
tests/test_observability_and_errors.py::test_unhandled_500_hides_traceback_and_keeps_request_id PASSED [ 42%]
tests/test_pg_integration.py::test_pg_register_duplicate_and_rollback PASSED [ 47%]
tests/test_pg_integration.py::test_pg_repeat_same_username_zero_dirty_data PASSED [ 52%]
tests/test_pg_integration.py::test_pg_full_auth_and_refresh_lifecycle PASSED [ 57%]
tests/test_pg_integration.py::test_pg_ms1_end_to_end_products_orders_and_cancel_restore PASSED [ 61%]
tests/test_pg_integration.py::test_pg_and_real_redis7_product_cache_invalidation PASSED [ 66%]
tests/test_pg_integration.py::test_pg_tables_clean_after_rollbacks PASSED [ 71%]
tests/test_product_cache_protection.py::test_200_concurrent_requests_single_db_fallback_anti_stampede PASSED [ 76%]
tests/test_product_cache_protection.py::test_penetration_protection_negative_id_and_null_sentinel PASSED [ 80%]
tests/test_product_cache_protection.py::test_dual_write_invalidation_on_stock_adjust_and_order_lifecycle PASSED [ 85%]
tests/test_products_and_orders.py::test_product_rbac_and_cursor_pagination PASSED [ 90%]
tests/test_products_and_orders.py::test_order_creation_stock_deduction_and_atomic_insufficient_rollback PASSED [ 95%]
tests/test_products_and_orders.py::test_order_fsm_lifecycle_cancel_restore_and_idor_protection PASSED [100%]

============================= 21 passed in 7.19s ==============================
```

> **顺手解惑**：你可能注意到全套测试耗时从上一课的 `3.10s` 变为 `7.19s`——这并非代码变慢，而是因为新增的 `test_50_buyers_concurrent_flash_sale_for_10_items_zero_oversell` 里真实模拟了 **50 名独立买家依次登录**，触发了 50 次 `M05-L04` 的内存困难慢哈希校验（每次 ~80ms），恰恰证明密码安全防线正在真实工作！

---

## 6. Windows 11 与分布式锁 / Lua / 幂等常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 上线 Redis Cluster（集群分片模式）后，本机跑得好好的秒杀 Lua 脚本突然报 `CROSSSLOT Keys in request don't hash to the same slot`！ | 集群模式下，单次 Lua 脚本操作的多个 `KEYS` 必须落在同一个**哈希槽（Hash Slot，Redis 集群把全量数据划分成的 16,384 个分桶）**！而 `p3:flash:stock:1` 与 `p3:flash:buyers:1` 哈希结果不同！ | 使用 Redis **Hash Tag（大括号语法）**：写成 `p3:flash:stock:{1}` 和 `p3:flash:buyers:{1}`——Redis Cluster 只对 `{}` 里的 `1` 做哈希，确保两个 Key 100% 落在同一分片！ |
| **坑 2** | 在 Redis Lua 脚本里写了硬编码 Key 名（没通过 `KEYS[1]` 传参），或写了复杂循环耗时 500ms！ | ① 不通过 `KEYS[]` 传参会破坏集群路由与代理识别；② Redis 单线程执行 Lua，脚本卡 500ms 就等于全站 Redis 死机 500ms！ | 铁律：所有 Key 必须通过 `KEYS[]` 传入、非 Key 参数通过 `ARGV[]` 传入，且每段 Lua 脚本执行时间必须控制在 **亚毫秒级（无重循环、无外部 I/O）**！ |
| **坑 3** | `Idempotency-Key` 没把 `user_id` 拼进 Redis 键前缀（直接存 `p3:idem:<key>`），导致恶意用户 B 猜到用户 A 的简单 Key（如 `order-001`），直接白嫖看到了用户 A 的完整订单响应！ | 跨用户共享了同一个幂等命名空间（隐蔽的 **IDOR 越权漏洞**）！ | 像 `OrderService` 一样强制拼接 **`f"order:{user_id}:{idempotency_key}"`**，把幂等作用域严格隔离在单个用户与单个接口内！ |
| **坑 4** | 下单因库存不足抛出 409 失败后，客户端没有释放 `Idempotency-Key` 的 `processing` 占位，导致用户补货后拿同一 Key 重试 24 小时一直被挡在门外！ | 异常分支漏调用 `await self._idempotency.release(scope_key)`！ | 像 `OrderService._run_with_idempotency` 一样在 `except Exception:` 中果断释放占位键，**仅对真正成功的响应缓存 24h 重放**！ |
| **坑 5** | 支付回调把“写幂等表”和“给钱包加余额”拆成了两个独立事务，结果写完幂等表进程崩溃，重试时被幂等表拦截，钱却永远没入账！ | 幂等记录与业务写操作未绑定在**同一个数据库事务**中！ | 幂等表 `INSERT ... ON CONFLICT DO NOTHING` 与余额/订单状态 `UPDATE` **必须在同一个 `async with conn.transaction():` 中同生共死**！ |
| **坑 6** | 在 Windows PowerShell 中测试带 `Idempotency-Key` 请求头和 JSON 体时，用 `curl` 别名报错！ | PowerShell 默认把 `curl` 映射到 `Invoke-WebRequest`，参数语法与 Linux `curl` 不同！ | 在 Windows 11 PowerShell 显式调用系统自带的 **`curl.exe`**，并用反斜杠转义双引号或用 `Invoke-RestMethod -Headers @{"Idempotency-Key"="req-12345678"}`！ |

---

## 7. 分层练习、参考答案与自测验收清单（DoD）

### 7.1 基础巩固题（3 题）

**题 1（灵魂拷问：分布式锁释放为什么不能拆成“Python `GET` 比较 + `DEL`”？）**：  
某同学说：“我知道不能直接 `DEL`，那我在 Python 里先 `if await rds.get(lock) == token:`，相等了再 `await rds.delete(lock)`，不用写 Lua 脚本不也一样吗？”请精准指出这个写法在哪一个微秒依然会误删别人的锁！

**题 2（Redis Lua 异常处理：为什么必须配 `FLASH_ROLLBACK_LUA`？）**：  
在 P3 MS-2 的秒杀链路 `create_flash_sale_order` 中，Redis Lua 预扣成功后去 PostgreSQL 落单时，假设 PostgreSQL 连接池瞬间超时报错。如果不执行 `FLASH_ROLLBACK_LUA` 会引发什么业务后果？为什么回滚脚本里要先判断 `redis.call("SREM", KEYS[2], ARGV[1]) == 1` 才敢 `INCRBY`？

**题 3（幂等方案精准选型）**：  
请为下面 3 个真实接口分别设计最优幂等方案：
- 接口 A：`POST /api/v1/orders`（用户提交新订单）
- 接口 B：`POST /api/v1/wallets/transfer`（给好友转账 ¥50）
- 接口 C：`POST /api/v1/webhooks/alipay`（支付宝异步通知订单支付成功）

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 MS-2：模拟下游 PG 故障，验证秒杀 Lua 精准回滚防少卖！）**：  
在 `projects/p3_flash_commerce/tests/test_flash_sale_and_idempotency.py` 中新增一条测试用例：
1. 构造一个故意在 `create_order_with_stock_deduction` 时抛出 `RuntimeError("PG down")` 的假 `BrokenOrderRepo`；
2. 预热商品库存 `stock = 3`，发起 `POST /api/v1/orders/flash-sale`（`quantity = 1`），捕获 `500` 异常；
3. 断言异常结束后，**Redis 秒杀池剩余库存仍精准恢复为 `3`**，且该用户从已购集合中被安全移除（恢复正常仓储后该用户可重新秒杀成功）！

**题 5（架构深思：秒杀取消订单后，Redis 库存要不要回补？怎么防“恶意刷退再抢”？）**：  
当前 P3 MS-2 中，如果一名中签用户调用 `POST /api/v1/orders/{id}/cancel` 取消了秒杀订单（或下一阶段 `M06-L04` 的 15 分钟超时自动关单触发取消），数据库库存会回补 `+1`。请思考：此时是否应该同步调用 `FLASH_ROLLBACK_LUA` 回补 Redis 秒杀池？如果一个黄牛故意不停“抢到 → 取消 → 再抢”霸占库存 1 小时，系统应该怎么防？

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **依然存在 TOCTOU 致命竞态窗口**：
  1. Python 协程 A 执行 `await rds.get(lock)` 拿到自己的 `token_A`，判断相等（`True`）；
  2. 就在执行下一行 `await rds.delete(lock)` 之前的 1 毫秒，协程 A 遇到网络抖动或 CPU 切换，恰好此时锁的 TTL 到期，Redis 自动删除了锁，**协程 B 趁机加锁成功写入了 `token_B`**；
  3. 协程 A 恢复执行 `await rds.delete(lock)`，**照样一把删掉了协程 B 的新锁！**
- 只有把“读取比较 + 删除”放进 **Redis Lua 脚本** 才能做到单线程绝对原子不可打断！

#### 题 2 参考答案
- **不回滚的后果（少卖 + 误伤用户）**：Redis 库存凭空永久少 1 件（明明库房有货却提前提示售罄），而且该用户 ID 永远留在 `buyers` 集合里，下次再抢会被误拦为“您已抢购过”！
- **为什么要先判断 `SREM == 1` 才 `INCRBY`？** 为了让**回滚脚本本身也具备幂等性**！万一补偿代码因为重试意外被调用了 2 次，第 1 次 `SREM` 返回 `1` 并归还 `+qty`，第 2 次 `SREM` 返回 `0` 直接跳过，绝不会把库存凭空多加回去！

#### 题 3 参考答案
- **接口 A（创建订单）**：客户端生成 `Idempotency-Key` + 服务端按 `user_id + key` 用 Redis `SET NX` 占位 + SHA-256 请求体指纹校验 + 缓存 201 响应体原样重放；
- **接口 B（转账）**：强制要求调用方传唯一转账流水号 `transfer_tx_id`，在 PostgreSQL 同事务内先插唯一约束流水表（`UNIQUE(transfer_tx_id)` `ON CONFLICT DO NOTHING`），成功后再按账户 ID 升序锁双方账户执行余额划转（绝不直接对 `balance = balance - 50` 裸重试！）；
- **接口 C（支付宝异步回调）**：同事务内 **唯一约束回调表（`alipay_trade_no UNIQUE`）+ 订单状态机条件更新（`WHERE status = 'pending'`）**，重复回调直接返回 `200 OK` 让支付宝停止重发！

#### 题 4 参考答案
```python
class BrokenOrderRepo:
    async def create_order_with_stock_deduction(self, **_kwargs):
        raise RuntimeError("simulated PG outage")


async def test_flash_sale_rolls_back_redis_stock_on_db_failure() -> None:
    from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
    from flash_commerce.schemas.order import FlashSaleOrderRequest
    from flash_commerce.services.order_service import OrderService

    flash_store = InMemoryFlashSaleStore()
    await flash_store.preload_stock(1, stock=3)
    svc = OrderService(order_repo=BrokenOrderRepo(), flash_sale_store=flash_store)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="simulated PG outage"):
        await svc.create_flash_sale_order(
            user_id=42,
            payload=FlashSaleOrderRequest(product_id=1, quantity=1),
        )

    # 验证 Redis 库存精准回滚回 3，且用户 42 已被移出 buyers 集合可再次抢购！
    assert await flash_store.get_remaining_stock(1) == 3
    retry = await flash_store.try_deduct(product_id=1, user_id=42, quantity=1)
    assert retry.remaining_stock == 2
```

#### 题 5 参考答案
- **库存回补策略**：秒杀活动仍在进行时，超时关单或取消订单应当在 DB 事务提交成功后，通过 **仅回补库存但不移除已购记录（或单独计次）** 的 Lua 脚本把库存 `INCRBY` 放回秒杀池，让真正想买的候补用户捡漏，避免少卖；
- **防黄牛恶意“抢了退、退了抢”占库存**：
  1. **保留 `buyers` 黑名单 / 限制单用户取消重抢次数**（如同一场秒杀活动，取消订单只回补库存，**不把该用户从 `buyers` 集合里移出**，取消就视同放弃本场资格！）；
  2. 叠加下一课 `M06-L03` 的**用户级令牌桶限流**与风控短时封禁！

</details>

---

### 7.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L02` 验收标准，全部打勾即可迈向 **`M06-L03`**：

- [ ] 启动 `15462`/`16402` 实验容器并跑通 `redis_lua_stock.py`（亲眼验证 500 并发抢 10 件：无原子超卖至 `-490` vs Lua 精准中签 `10` 人库存 `0`，以及 Watchdog 自动续期严格互斥 `1`）。
- [ ] 跑通 `idempotency_lab.py`（验证 5 并发支付回调仅入账 `1` 次 `¥100.00`，以及 `Idempotency-Key` 并发拦截、重放原订单号与篡改参数 `409`）。
- [ ] 在 `projects/p3_flash_commerce` 跑通 **P3 MS-2 v1.2.0 全套 21 条测试**（含 50 名并发买家秒杀 10 件零超卖与真 PG 16 + Redis 7 联调）。
- [ ] 能脱稿写出不误删他人锁的 Redis 分布式锁代码，并针对“创建订单”“扣减余额”“支付回调”准确说出工业界幂等方案。

> **下一单元预告（`M06-L03` · 系统自保与抗压验证：限流算法与 Locust 压测实战 + 收官 P3 MS-2！）**：  
> 防击穿缓存、Redis Lua 零超卖与 `Idempotency-Key` 幂等防线全部就位！下一课我们将给 P3 装上最后一块 MS-2 盾牌——**Redis + Lua 分布式滑动窗口 / 令牌桶限流中间件（超限优雅返回 `429 Too Many Requests`）**，并用 **Locust** 发起真实阶梯并发压测，用硬核的 QPS、P95/P99 长尾延迟对比报告正式收官 **P3 Milestone 2**！
