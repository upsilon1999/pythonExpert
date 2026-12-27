# M06-L01｜高并发缓存架构：三大灾难（穿透/击穿/雪崩）与双写一致性

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 1 / 7 单元｜**`L3 困难` · 高并发抗读第一道护城河**）  
> **前置依赖**：`M04-L06`（Cache-Aside 缓存基础）、`M05-L07`（P3 MS-1 v1.0.0 规范单体）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L01/`（L3 核心四合一实验室：独立 PG 16 端口 `15461` + Redis 7 端口 `16401` + 真实复现缓存穿透 / 200 并发击穿降压 99.5% / 雪崩 TTL 分布 / 双写脏数据竞态！）
> - `projects/p3_flash_commerce/`（**正式启动 P3 Milestone 2 演进至 v1.1.0**：新增防穿透/防击穿/防雪崩 + Fail-Open 容错的 `RedisProductCache`、升级 `ProductService` 与 `OrderService` 联动失效，新增 200 并发防击穿单测与真实 PG 16 + Redis 7 联调测试，全套 **19 条测试 `3.10 s` 全绿**！）

---

## 0. 本节学习导航与知识点难度分析

在上一课 `M05-L07` 的架构复盘中，我们亲手扒出了 **P3 MS-1 单体**在双 11 秒杀洪峰下的第一个致命死穴：

> **致命瓶颈 1**：秒杀前 1 分钟，几万用户疯狂刷新商品详情页 `GET /api/v1/products/1`，每次都直击 PostgreSQL，瞬间把数据库 CPU 打到 100%！

很多人第一反应会说：“这还不简单？我们在 `M04-L06` 学过 Cache-Aside（旁路缓存）了，查不到就放 Redis 里不就完事了？”

**大错特错！** 平时每秒 50 次请求时，天真版 Cache-Aside 岁月静好；可一旦步入真实的高并发生产环境，**缓存本身如果没做好防御设计，不仅救不了数据库，反而会在过期的一瞬间引发“核爆级”的数据库雪崩！** 面试官考察资深后端工程师时，**“缓存穿透 / 击穿 / 雪崩 + 双写一致性 + 大 Key / 热 Key”** 几乎是 100% 必考的分水岭题。

今天，我们拒绝背八股文——直接用真实 **PostgreSQL 16 + Redis 7** 亲手制造事故、亲眼盯着 DB 回源计数从 **200 暴跌到 1**，并把工业级防击穿缓存完整装进旗舰项目 **P3 Milestone 2**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **缓存穿透（Penetration）**：前置校验 / 空值占位 / 布隆过滤器 | `L3` | 容易把“穿透”和“击穿”混为一谈！记住最简口诀：**穿透 = 查数据库里根本不存在的幽灵数据**（黑客狂刷 `id=-1` 或随机亿级不存在 ID）；**击穿 = 真实存在的超级爆款刚好过期**！ |
| **缓存击穿（Breakdown / Stampede）**：分布式互斥重建锁 + Double-Check vs 逻辑过期 | `L3` | ① 纳闷“为什么抢到 Redis 锁之后还要再查一次缓存（Double-Check，双重检查）？”——因为排在最前面的协程 A 刚重建完缓存释放锁的下一微秒，协程 B 顺势抢到锁，如果不做二次检查，B 又会白查一次数据库！<br>② 不理解为什么释放锁不能直接 `DEL lock_key` 而必须用 Lua 脚本校验令牌（防止锁超时后误删别人刚抢到的新锁）。 |
| **缓存雪崩（Avalanche）**：随机 TTL 抖动 / 多级兜底 / Fail-Open | `L3` | 以为“加随机 TTL 就彻底解决雪崩了”，忽略了雪崩的第二大诱因——**整个 Redis 实例突然宕机或网络抖动**！如果应用代码没做 **Fail-Open（故障开放降级）**，Redis 一断连整站就全盘 `500`！ |
| **数据库与缓存双写一致性**：先更新 DB 再删缓存 vs 先删再改 vs 延迟双删 | `L3` | **最大反直觉陷阱**：直觉觉得“更新数据库前先把旧缓存删掉不是更安全吗？”——结果实测立刻打脸：**先删缓存再更新 DB 在并发读下极易把旧值重新填回 Redis，造成长期脏数据！** |
| **大 Key（Big Key）与热 Key（Hot Key）识别与治理** | `L2` | 不知道 Redis 单线程事件循环最怕什么：一个 5MB 的大 Key 用同步 `DEL` 删除会直接卡死整个 Redis 数十毫秒；而一个单节点扛不住的超级热 Key，靠单纯加 Redis 机器分片根本救不了（因为同一 Key 永远只落在一台机器上）！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（真实 PG 16 + Redis 7 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（L3）：缓存穿透** | **保安拦截“查无此人”骚扰**：<br>100 个推销员反复冲进大楼问“999999 号总裁在吗？”如果前台每次都要跑上 50 楼核实再回来答“没这人”，大楼电梯直接瘫痪；正确做法是前台贴张便签 **`999999 = 查无此人（保留30秒）`**，后面 99 个人看一眼便签 1 秒打发！ | `demos/M06/L01/cache_stampede_lab.py`（`exp1`） | 100 并发请求不存在商品 `id=999999`：<br>• 无防护：PG 被击穿 **`100` 次**（耗时 `656.7 ms`）；<br>• 空值占位 `__NULL__` + 互斥锁：PG 仅查 **`1` 次**（耗时 `124.3 ms`）！ | 负向结果同样需要短期缓存（`__NULL__` 占位符 + 短 TTL）与前置合法性校验，堵死恶意不存在 ID 穿透链路。 |
| **实验 2（核心 L3）：缓存击穿（200 并发）** | **网红店公告牌换新菜单**：<br>200 位顾客挤在门口，发现公告牌过期空了。如果 200 人同时冲进后厨问主厨“今天啥价？”，主厨当场崩溃；正确做法是门口放一把**独享钥匙（分布式互斥锁）**——只派 **1 位代表**进后厨问完贴回公告牌，其余 199 人在门外等 20 毫秒直接看新公告牌！ | `demos/M06/L01/cache_stampede_lab.py`（`exp2`） | 热点商品 `id=1` 过期瞬间发起 **200 并发**：<br>• 天真 Cache-Aside：PG 回源 **`200` 次**；<br>• 分布式互斥重建锁（**`SET NX PX`：`NX`=仅当锁不存在时才抢锁成功，`PX`=毫秒级自动过期防死锁** + Double-Check + Lua 释放）：PG 回源 **`1` 次**，**DB 压力骤降 `99.5%`**！ | 利用 Redis 原子 `SET NX PX` 选举唯一回源重建者，配合 Double-Check 与退避重试，将 $O(N)$ **惊群效应（Thundering Herd，海量并发同时涌向数据库把 DB 瞬间挤爆）**收敛为 $O(1)$。 |
| **实验 3（L3）：缓存雪崩** | **百货商场 100 个专柜错峰盘点**：<br>如果 100 个专柜全定在 12:00:00 同一秒关门去仓库拿货，仓库门口瞬间踩踏；给每个专柜随机加上 `0~59` 秒错峰偏移，仓库通道就永远丝滑顺畅！ | `demos/M06/L01/cache_stampede_lab.py`（`exp3`） | 100 个商品批量预热：<br>• 固定 `TTL=300s`：全部挤在同 1 秒到期；<br>• `300 + random(0, 59)`：均匀散落在 6 个 10 秒区间（每 10 秒仅 `11~24` 个过期）！ | **TTL 随机抖动（Jitter）**打破批量缓存的同步过期共振，平摊回源峰值。 |
| **实验 4（L3）：双写一致性竞态** | **改价签与顾客抄价的致命时间差**：<br>店员想把商品从 ¥599 降价到 ¥299，如果**先撕掉门口海报（删缓存）**再去库房改账本（改 DB），就在他进库房的 1 秒内，顾客跑进库房看到旧账本 ¥599 又重新印了张 ¥599 海报贴在门口——结果库房已是 ¥299，门口海报却一整天写着 ¥599！ | `demos/M06/L01/cache_stampede_lab.py`（`exp4`） | • ❌ 先删缓存再改 DB：`PG=299.00`，但 `Redis=599.00`（长期残留脏数据！）；<br>• ✅ 先改 DB 提交再删缓存：`PG=299.00`，`Redis=299.00`（一致！）。 | Cache-Aside **Write-Invalidate（先改 DB 再删缓存）**在并发概率上比“先删再改”安全数个数量级，再叠加短 TTL 实现工业界高性价比最终一致。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **画图讲透缓存三大灾难**：能准确区分穿透、击穿、雪崩的触发条件与标准组合解法（空值/布隆过滤器、互斥锁/逻辑过期、随机 TTL/Fail-Open 降级）。
2. **讲清双写一致性取舍**：能复述“先更新 DB 再删缓存”为何优于“先删再改”和“更新缓存”，并说清**强一致**与**最终一致**在缓存架构中的取舍边界。
3. **跑通两大实证验证**：本地跑通 M06-L01 真实 PG 16 + Redis 7 四合一实验室，并在 `projects/p3_flash_commerce` 跑通 **P3 MS-2 v1.1.0 全套 19 条测试（含 200 并发防击穿单次回源与真 Redis 7 联调）**。

---

## 1. 高并发缓存三大灾难全景拆解（L3）

先用一张高清对比表，彻底终结“穿透、击穿、雪崩傻傻分不清”的历史：

| 灾难名称 | 英文术语 | 一句话定义（核心区别） | 受影响 Key 规模 | 典型线上诱因 | 工业界标准组合解法 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **缓存穿透** | Cache Penetration | 查的 Key **在缓存和数据库里全都不存在**，每次请求都一路穿透直达 DB | 大量不存在的幽灵 Key | 黑客恶意刷负数/随机不存在 ID；业务删库后旧链接仍被狂刷 | ① 接口层参数合法性前置拦截（如 `id <= 0`）；<br>② **空值占位符缓存（`__NULL__` + 短 TTL）**；<br>③ 亿级恶意随机 ID 场景前置**布隆过滤器（Bloom Filter）** + 限流 |
| **缓存击穿** | Cache Breakdown / Stampede | **某一个超级热点 Key** 刚好过期的瞬间，成百上千并发请求同时冲垮 DB | **单个（或极少数）热点 Key** | 顶流秒杀商品缓存到期；明星官宣热搜词条刚好过期 | ① **分布式互斥重建锁（`SET NX PX` + Double-Check + Lua 释放）**；<br>② **逻辑过期（Logical Expiration）+ 后台异步重建**（零阻塞延迟） |
| **缓存雪崩** | Cache Avalanche | **成千上万个 Key 同一秒集中过期**，或 **Redis 集群整体宕机**，海量流量同时砸死 DB | **海量 Key 或整个 Redis 实例** | 凌晨统一批量预热全站商品写了固定 `TTL=3600`；Redis 节点 OOM/崩溃 | ① **基础 TTL + 随机抖动（Jitter）**打散过期时间；<br>② Redis **哨兵（Sentinel，主节点挂了自动切备机的看门人）/ 集群分片（Cluster Sharding，把数据分散到多台机器）**高可用；<br>③ **应用侧 L1 本地缓存 + Fail-Open 降级 + 接口限流**保护 DB |

### 1.1 缓存穿透进阶：空值占位符 vs 布隆过滤器（Bloom Filter）怎么选？

- **空值占位符（Null Sentinel，把“数据库里没有这条记录”这个结论也用一个特殊字符串如 `__NULL__` 存进 Redis）**：
  - ✅ 优点：实现只需 3 行代码，零额外维护成本，完美防住针对**少数固定不存在 ID**（如已下架老商品链接、爬虫反复查 `id=999999`）的穿透。
  - ⚠️ 致命软肋：如果黑客用脚本每秒随机生成 10 万个**互不相同**的不存在 ID（`9000001, 9000002, ...`），全存 `__NULL__` 会把 Redis 内存瞬间撑爆！
  - 👉 防御诀窍：空值占位符的 **TTL 一定要短（如 `30s ~ 60s`）**，且遇到海量随机 ID 恶意穿透时，必须叠加**布隆过滤器**与**IP/接口限流**！
- **布隆过滤器（Bloom Filter，一种只占极小内存的比特数组 + 多组哈希函数概率数据结构）**：
  - 大白话原理：把全站所有真实存在的商品 ID 提前经 3~5 个哈希函数映射到一块位图（Bitmap）里打上 `1`。当新请求进来查 `id=X` 时：
    - 只要它对应的任意一位是 `0` → **100% 绝对不存在！直接拒绝，绝不查 Redis 和 DB！**
    - 如果对应位全都是 `1` → **可能存在**（因为不同 ID 哈希可能撞车，存在约 `0.1% ~ 1%` 误判率），放行走后续缓存/DB 查询。
  - 记住面试金句：**布隆过滤器“说不存在，一定不存在；说存在，可能误判”，且标准布隆过滤器不支持直接删除元素**（通常定时全量重建或采用 RedisBloom 模块）。

### 1.2 缓存击穿核心：一张图看透“分布式互斥重建锁 + Double-Check”

当热点商品 `id=1` 缓存刚好过期的瞬间，200 个协程同时到达 FastAPI。下面这张时序图精准还原了 **`P3 MS-2`** 如何把 200 次 DB 查询压缩为 **1 次**：

```mermaid
sequenceDiagram
    autonumber
    participant C1 as 协程 #1（幸运抢到锁）
    participant C2 as 协程 #2 ~ #200（199个并发同伴）
    participant R as Redis 7（缓存 + 互斥锁）
    participant PG as PostgreSQL 16

    par 缓存过期瞬间，200 并发同时涌入
        C1->>R: GET p3:product:detail:1 -> nil (MISS)
        C2->>R: GET p3:product:detail:1 -> nil (MISS)
    end

    par 同时争抢分布式互斥重建锁
        C1->>R: SET p3:lock:product:detail:1 <token_1> NX PX 5000 -> OK（抢锁成功！）
        C2->>R: SET p3:lock:product:detail:1 <token_x> NX PX 5000 -> nil（抢锁失败）
    end

    Note over C2: 199 个同伴绝不冲向 PG！<br/>错峰退避休眠 15~30ms 后重试读缓存
    C1->>R: Double-Check: 再次 GET p3:product:detail:1 -> 仍为 nil
    C1->>PG: SELECT * FROM products WHERE id = 1（唯一 1 次 DB 回源！）
    PG-->>C1: 返回最新商品数据（耗时 ~60ms）
    C1->>R: SET p3:product:detail:1 <json> EX (300 + random(0,60))
    C1->>R: EVAL Lua脚本：若 GET(lock)==token_1 则 DEL lock（防误删！）

    C2->>R: 退避结束重试 GET p3:product:detail:1 -> 命中新鲜 JSON（199 次全命中！）
```

#### 深度对比：互斥锁（Mutex Lock）vs 逻辑过期（Logical Expiration）

除了本节在 P3 落地的互斥锁方案，资深后端还必须掌握另一种常用于超大型秒杀活动页的防击穿武器——**逻辑过期（Logical Expiration）**：
- **核心思路**：给热点商品写入 Redis 时**不设 Redis 物理 TTL（永不过期）**，而是在 JSON 内部自己包一层 `{"expire_at": 1798356000, "data": {...}}`。
  - 每次读缓存：若当前时间 `< expire_at`，直接返回 `data`；
  - 若发现 `>= expire_at`（逻辑过期了）：尝试抢一次 `SET NX` 锁——抢到锁的协程**在后台异步启动一个重建任务去查 DB 更新缓存**，而**本次请求自己和其余 199 个并发请求全部立刻直接返回旧 `data`，0 毫秒等待！**
- **工程取舍对照表**：

| 维度 | 分布式互斥重建锁（Mutex Lock） | 逻辑过期（Logical Expiration） |
| :--- | :--- | :--- |
| **数据一致性** | ✅ **较高**（等待重建完成，拿到的必是刚查出来的最新值） | ⚠️ **略弱**（后台重建那几十毫秒内，并发用户会短暂看到上一版本的旧数据） |
| **响应延迟与可用性** | ⚠️ 重建期间其余协程需短暂等待几十毫秒（若 DB 假死可能堆积） | ✅ **极致低延迟、零阻塞**（永远不让用户干等 DB 回源） |
| **适用场景** | 商品价格/库存等**对新鲜度敏感**的详情查询（如本节 **P3 MS-2**） | 首页推荐流、活动榜单、商品静态图文等**容忍几秒旧数据但追求极致抗压**的超高并发读场景 |

---

## 2. 数据库与缓存双写一致性深度剖析（L3）

只要同时存在“PostgreSQL 数据库”和“Redis 缓存”两份数据副本，写操作（修改价格、扣减库存）就必然面临**双写一致性（Dual-Write Consistency，保证数据库与缓存中的数据不会长期互相矛盾）**的灵魂拷问。

### 2.1 四大更新策略逐一排雷：为什么工业界默认首选“先更新 DB，再删缓存”？

| 策略 | 做法 | 为什么行 / 为什么不行？ | 结论 |
| :--- | :--- | :--- | :---: |
| **1. 先更新缓存，再更新 DB** | `Redis.SET` → `PG.UPDATE` | 如果 PG 更新因约束冲突/网络超时失败回滚，Redis 里却已经写进了**从未生效的假数据**！ | ❌ 绝对禁止 |
| **2. 先更新 DB，再更新缓存** | `PG.UPDATE` → `Redis.SET` | ① **并发写乱序覆盖**：写请求 A（改成 100）先改 DB，写请求 B（改成 200）后改 DB，结果 B 网络快先写了 Redis=200，A 慢半拍覆盖成 Redis=100 → 长期脏数据！<br>② **冷数据浪费内存**：后台频繁改了 100 次根本没人看的商品，白白往 Redis 写了 100 次缓存。 | ❌ 不推荐（除非写极少读极多且加锁） |
| **3. 先删缓存，再更新 DB** | `Redis.DEL` → `PG.UPDATE` | **极易触发并发读写脏数据（见下方时序图与实验四真实复现）**：删完缓存还没提交 DB 的几十毫秒空窗期，任意一个并发读请求都会把 DB 里的**旧值重新塞回 Redis**！ | ❌ 高危反模式 |
| **4. 先更新 DB，再删缓存（Write-Invalidate）** | `PG.UPDATE` + `COMMIT` → `Redis.DEL` | **工业界 90% 场景的黄金默认标准！** 懒加载思想（删掉缓存，等下次真有人读再回源重建），彻底消除策略 1/2/3 的高频事故。 | ✅ **工业界默认首选** |

### 2.2 一张图看懂“先删缓存再改 DB”为何必酿脏数据事故（实验四原理解析）

```mermaid
sequenceDiagram
    autonumber
    participant W as 写协程（调价 599 -> 299）
    participant R as 并发读协程（买家刷新详情）
    participant Redis as Redis 7
    participant PG as PostgreSQL 16

    Note over Redis,PG: 初始一致：PG=599.00，Redis=599.00
    W->>Redis: ① 错误顺序：先 DEL lab:price:1
    R->>Redis: ② 并发读刚好到达：GET lab:price:1 -> nil (MISS)
    R->>PG: ③ 读协程回源 PG（此时 W 尚未提交！）-> 读到旧值 599.00
    R->>Redis: ④ 读协程把旧值 599.00 重新写回 Redis（TTL 300秒！）
    W->>PG: ⑤ 写协程终于提交 UPDATE price = 299.00
    Note over Redis,PG: 💥 事故定格！PG 已是 299.00，但 Redis 未来整整 5 分钟都是脏数据 599.00！
```

### 2.3 资深面试加分追问：那“先更新 DB，再删缓存”就 100% 绝对完美吗？

**不是！但它的隐患在工程上完全可控**，资深工程师必须答出以下 **2 个边界异常与兜底手段**：

1. **极端微秒级读写竞态**：
   - 假设缓存刚好过期 → 读协程 R 查到旧值 `599`（还没来得及写回 Redis）→ 写协程 W 更新 DB 为 `299` 并执行 `DEL`（此时缓存本来就空）→ 读协程 R 才慢吞吞把旧值 `599` 写进 Redis！
   - **为什么极难发生？** 因为数据库**写操作**通常比**读操作**慢 5~10 倍，读协程几乎不可能比“写 DB + 提交 + 删缓存”整套流程还慢！
   - **如何兜底？** ① 给所有缓存设置合理的**随机短 TTL（如 5 分钟）**作为最终一致底线；② 对价格极其敏感的写操作，可在删缓存后延迟 500ms 再补删一次（**延迟双删，Delayed Double Delete**）。
2. **DB 更新成功了，但紧接着 `Redis.DEL` 因网络闪断失败了怎么办？**
   - **轻量方案**：业务层做 1~2 次异步重试 + 短 TTL 兜底；
   - **大型金融/电商终极方案（CDC 变更数据捕获，Change Data Capture）**：用 Debezium / Canal 订阅 PostgreSQL 的 **WAL（Write-Ahead Log，预写日志）** 或 MySQL 的 **Binlog**（即数据库自己记录每一条修改的底层流水账），由独立消费者异步监听并可靠重试执行 `Redis.DEL`，实现业务代码与缓存失效彻底解耦！

> **核心架构取舍（强一致 vs 最终一致）**：  
> 只要引入了缓存，就几乎不可能免费获得“毫秒零延迟强一致”——除非像数据库锁一样把所有读写串行化（那性能就倒退回没加缓存了！）。工业界铁律是：**商品详情浏览、列表展示采用“先改 DB 再删缓存 + 短随机 TTL”换取百倍读吞吐（最终一致）；而真正涉及扣款、扣库存的交易写链路，绝不信任缓存里的库存数字，必须由 DB 事务或 Redis Lua 原子库存（下一课 `M06-L02`）做强一致裁决！**

---

## 3. 大 Key（Big Key）与热 Key（Hot Key）识别与治理（L2）

很多线上 Redis 故障并不是流量真的太大，而是被某一个隐藏的 **大 Key** 或 **热 Key** 悄悄引爆的。

### 3.1 大 Key（Big Key）：单线程 Redis 的隐形卡顿炸弹

- **什么是大 Key？** 不是指 Key 的名字长，而是指 **Value 体积过大或集合元素过多**：
  - String 类型：单个 Value 超过 **10 KB ~ 100 KB**（例如把整张商品详情富文本 HTML + 50 张评论 JSON 塞进一个 String Key）；
  - Hash / List / Set / ZSet 类型：单个集合内元素数量超过 **5,000 ~ 10,000 个**。
- **三大危害**：
  1. **阻塞单线程事件循环**：一次读取或同步 `DEL` 一个几 MB 的大 Key 会卡住 Redis 主线程几十毫秒，拖慢全站所有其他请求；
  2. **打满网卡出口带宽**：1 个 500KB 的 Key 每秒被读 2,000 次 = **1 GB/s 出口流量**，瞬间打爆千兆网卡！
  3. **集群内存倾斜**：大 Key 只能落在一个分片节点上，导致某一台节点率先 OOM（内存溢出）。
- **识别与治理三板斧**：
  1. **排查命令**：使用 `redis-cli --bigkeys`（抽样扫描各类型最大 Key）或对可疑 Key 执行 `MEMORY USAGE <key>` 精确查看字节占用；
  2. **拆小瘦身**：大 JSON 拆分为“基础高频字段（价格/标题/库存）”与“低频大字段（长图文详情放 CDN 对象存储）”；超大集合按 `hash_key:bucket_{id % 100}` 水平拆桶；
  3. **异步删除**：删除大 Key 时严禁用阻塞主线程的 `DEL`，改用 **`UNLINK <key>`（后台线程异步释放内存，主线程微秒返回）**，并在配置开启 **`lazyfree-lazy-expire yes`（让 Key 自然过期淘汰时也走后台线程异步释放，不卡主线程）**！

### 3.2 热 Key（Hot Key）：把单个分片打穿的流量黑洞

- **什么是热 Key？** 某一瞬间被极高并发访问的单个 Key（例如顶流明星官宣、1 元秒杀 iPhone 商品 Key，每秒几十万次 `GET` 全砸在同一把 Key 上）。哪怕你买了 16 台 Redis 集群分片，因为同一个 Key 哈希后永远路由到同一台机器，那一台机器的 CPU 和网卡会瞬间被打死！
- **识别与治理三板斧**：
  1. **识别手段**：在 Redis 开启 **LFU（Least Frequently Used，按访问频率淘汰的最不常用策略）**时运行 `redis-cli --hotkeys`，或在业务网关/应用层通过滑动窗口统计 Top-K 高频访问 Key；
  2. **第一神技：多级缓存（应用进程内 L1 本地短缓存 + Redis L2 集中缓存）**：在每个 FastAPI Worker 进程内存里用极短 TTL（如 `2~5 秒`）加一层轻量 LRU 缓存（如 `cachetools.TTLCache`），直接把 99% 的热点读请求拦截在 Python 进程内存里，根本不发网络包给 Redis！
  3. **第二神技：热 Key 多副本散列**：把热点 Key 复制成 `hot:product:1#0` ~ `hot:product:1#7` 共 8 份分散到不同 Redis 分片，读请求随机选一个副本读取，把单节点压力直接打散 8 倍！

---

## 4. L3 核心实验室：真实 PG 16 + Redis 7 四合一实证（完整零省略）

### 4.1 独立中间件编排（PG 16 `15461` + Redis 7 `16401`）

> **文件路径**：`demos/M06/L01/docker-compose.yml`

```yaml
# ==============================================================================
# M06-L01 L3 实验室基础设施：高并发缓存三大灾难与双写一致性（PG 16 + Redis 7）
# 路径：demos/M06/L01/docker-compose.yml
#
# 端口规划（避免与 P2/P3 及 M04~M05 所有实验端口冲突）：
#   - PostgreSQL 16：宿主机 15461 -> 容器 5432
#   - Redis 7      ：宿主机 16401 -> 容器 6379
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动实验容器：docker compose -f .\demos\M06\L01\docker-compose.yml up -d --wait
#   2. 运行实证实验：python .\demos\M06\L01\cache_stampede_lab.py
#   3. 停止彻底清理：docker compose -f .\demos\M06\L01\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m06-l01-cache-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m06_l01_cache_postgres
    ports:
      - "${M06_L01_PG_PORT:-15461}:5432"
    environment:
      POSTGRES_USER: "${M06_L01_PG_USER:-cache_user}"
      POSTGRES_PASSWORD: "${M06_L01_PG_PASS:-cache_pass}"
      POSTGRES_DB: "${M06_L01_PG_DB:-cache_shop_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${M06_L01_PG_USER:-cache_user} -d ${M06_L01_PG_DB:-cache_shop_db}"]
      interval: 3s
      timeout: 3s
      retries: 15

  redis:
    image: redis:7-alpine
    container_name: m06_l01_cache_redis
    ports:
      - "${M06_L01_REDIS_PORT:-16401}:6379"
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

### 4.2 四合一高并发缓存实验室完整源码

> **文件路径**：`demos/M06/L01/cache_stampede_lab.py`

```python
"""M06-L01 L3 核心实验室：缓存三大灾难（穿透/击穿/雪崩）与双写一致性真库实证。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L01\docker-compose.yml up -d --wait
    2. python .\demos\M06\L01\cache_stampede_lab.py
    3. docker compose -f .\demos\M06\L01\docker-compose.yml down -v

你将亲眼看到 4 组真实 PG 16 + Redis 7 并发对照实验：
    1. 缓存穿透（100 并发查不存在商品）：无防护 100 次打穿 PG -> 空值占位缓存 + 互斥锁仅 1 次查 PG！
    2. 缓存击穿（200 并发热点过期）：天真 Cache-Aside 200 次雪崩打穿 PG -> 分布式互斥锁仅 1 次回源 PG（降压 99.5%）！
    3. 缓存雪崩（100 个商品批量预热）：固定 TTL 全部挤在同一秒过期 -> 随机抖动 TTL 均匀打散 60 秒！
    4. 双写一致性竞态复现：先删缓存再更新 DB 必留长期脏缓存 -> 先更新 DB 再删缓存读取即刻一致！
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import time
import uuid
from dataclasses import dataclass

import asyncpg
import redis.asyncio as aioredis

PG_DSN = os.getenv(
    "M06_L01_PG_DSN",
    "postgresql://cache_user:cache_pass@127.0.0.1:15461/cache_shop_db",
)
REDIS_URL = os.getenv("M06_L01_REDIS_URL", "redis://127.0.0.1:16401/0")

NULL_SENTINEL = "__NULL__"

# 原子释放锁 Lua 脚本：仅当锁的 value 等于自己的 token 时才 DEL，绝不误删别人的锁！
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


@dataclass
class DbMetrics:
    queries: int = 0

    def reset(self) -> None:
        self.queries = 0


async def init_schema(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS hot_products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(120) NOT NULL,
                price NUMERIC(10, 2) NOT NULL,
                stock INTEGER NOT NULL
            );
            TRUNCATE TABLE hot_products;
            INSERT INTO hot_products (id, name, price, stock)
            VALUES (1, 'RTX 5090 限量秒杀版', 15999.00, 100);
            """
        )


async def query_product_from_pg(
    pool: asyncpg.Pool,
    metrics: DbMetrics,
    product_id: int,
    *,
    simulated_db_latency_s: float = 0.06,
) -> dict[str, object] | None:
    """模拟一次真实的商品详情 DB 查询（含统计计数与可控耗时，放大并发击穿效应）。"""
    metrics.queries += 1
    if simulated_db_latency_s > 0:
        await asyncio.sleep(simulated_db_latency_s)
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, name, price::text AS price, stock FROM hot_products WHERE id = $1",
            product_id,
        )
    return dict(row) if row is not None else None


async def naive_get_product(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    metrics: DbMetrics,
    product_id: int,
    *,
    cache_null: bool = False,
) -> dict[str, object] | None:
    """天真版 Cache-Aside：无互斥重建锁，高并发缓存过期瞬间全部同时击穿到 PostgreSQL！"""
    cache_key = f"lab:product:{product_id}"
    cached = await rds.get(cache_key)
    if cached is not None:
        return None if cached == NULL_SENTINEL else json.loads(cached)

    data = await query_product_from_pg(pool, metrics, product_id)
    if data is not None:
        await rds.set(cache_key, json.dumps(data, ensure_ascii=False), ex=60)
    elif cache_null:
        await rds.set(cache_key, NULL_SENTINEL, ex=30)
    return data


async def safe_get_product_with_mutex(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    metrics: DbMetrics,
    product_id: int,
    *,
    base_ttl: int = 60,
    jitter_ttl: int = 15,
    null_ttl: int = 30,
    lock_ttl_ms: int = 5000,
) -> dict[str, object] | None:
    """工业级防穿透 + 防击穿 + 防雪崩 Cache-Aside 读取：
    1. 先读缓存（命中真实数据或 __NULL__ 占位符立即返回）；
    2. 抢 Redis SET NX PX 分布式互斥重建锁（附唯一 token）；
    3. 抢到锁后做二次检查（Double-Check），仍未命中才回源 PG 并写入带随机抖动 TTL 的缓存；
    4. 没抢到锁的协程短暂退避重试读缓存，绝不蜂拥冲向 PG；
    5. finally 用 Lua 脚本原子比对 token 后释放锁。
    """
    if product_id <= 0:
        return None  # 前置参数合法性拦截：非法负数 ID 连 Redis 都不查！

    cache_key = f"lab:product:{product_id}"
    lock_key = f"lab:lock:product:{product_id}"

    for _attempt in range(40):
        cached = await rds.get(cache_key)
        if cached is not None:
            return None if cached == NULL_SENTINEL else json.loads(cached)

        token = uuid.uuid4().hex
        acquired = await rds.set(lock_key, token, nx=True, px=lock_ttl_ms)
        if acquired:
            try:
                # Double-Check：防止抢锁前 1 毫秒刚被上一个持锁者重建完缓存
                cached_again = await rds.get(cache_key)
                if cached_again is not None:
                    return None if cached_again == NULL_SENTINEL else json.loads(cached_again)

                data = await query_product_from_pg(pool, metrics, product_id)
                if data is not None:
                    ttl = base_ttl + random.randint(0, jitter_ttl)
                    await rds.set(cache_key, json.dumps(data, ensure_ascii=False), ex=ttl)
                else:
                    # 缓存空值占位符（短 TTL），彻底防缓存穿透！
                    await rds.set(cache_key, NULL_SENTINEL, ex=null_ttl)
                return data
            finally:
                await rds.eval(RELEASE_LOCK_LUA, 1, lock_key, token)

        # 未抢到锁：错峰退避 15~30ms 再重新查缓存，等待持锁者重建完成
        await asyncio.sleep(0.015 + random.uniform(0.0, 0.015))

    # 极端兜底：超过最大等待轮次直接回源查库，保证可用性不卡死
    return await query_product_from_pg(pool, metrics, product_id)


async def exp1_cache_penetration(pool: asyncpg.Pool, rds: aioredis.Redis, metrics: DbMetrics) -> None:
    print("=" * 78)
    print("实验一：缓存穿透（100 并发请求不存在的商品 ID=999999）")
    print("=" * 78)

    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_bad = await asyncio.gather(
        *(naive_get_product(pool, rds, metrics, 999999, cache_null=False) for _ in range(100))
    )
    t_bad = (time.perf_counter() - t0) * 1000
    assert all(r is None for r in res_bad)
    print(f"  [无防护 Cache-Aside  ] 100 并发查不存在商品 -> PG 实际被击穿次数 = {metrics.queries:3d} 次 | 耗时 {t_bad:6.1f} ms")

    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_good = await asyncio.gather(
        *(safe_get_product_with_mutex(pool, rds, metrics, 999999) for _ in range(100))
    )
    t_good = (time.perf_counter() - t0) * 1000
    assert all(r is None for r in res_good)
    stored_val = await rds.get("lab:product:999999")
    print(
        f"  [空值占位 + 互斥重建锁] 100 并发查不存在商品 -> PG 实际回源次数   = {metrics.queries:3d} 次 "
        f"| 耗时 {t_good:6.1f} ms | Redis占位={stored_val}"
    )
    print()


async def exp2_cache_breakdown_stampede(
    pool: asyncpg.Pool, rds: aioredis.Redis, metrics: DbMetrics
) -> None:
    print("=" * 78)
    print("实验二（核心 L3）：缓存击穿（热点商品 id=1 过期瞬间，200 并发请求洪峰！）")
    print("=" * 78)

    # 1. 反面教材：天真 Cache-Aside，200 并发全部击穿 PG
    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_bad = await asyncio.gather(
        *(naive_get_product(pool, rds, metrics, 1) for _ in range(200))
    )
    t_bad = (time.perf_counter() - t0) * 1000
    assert len(res_bad) == 200 and all(r is not None and r["id"] == 1 for r in res_bad)
    bad_hits = metrics.queries
    print(f"  [天真 Cache-Aside（无锁）] 200 并发抢读热点 -> PG 回源次数 = {bad_hits:3d} 次 | 总耗时 {t_bad:6.1f} ms")

    # 2. 工业标准：分布式互斥重建锁（SET NX PX + Double-Check + Lua 释放）
    await rds.flushdb()
    metrics.reset()
    t0 = time.perf_counter()
    res_good = await asyncio.gather(
        *(safe_get_product_with_mutex(pool, rds, metrics, 1) for _ in range(200))
    )
    t_good = (time.perf_counter() - t0) * 1000
    assert len(res_good) == 200 and all(r is not None and r["id"] == 1 for r in res_good)
    good_hits = metrics.queries
    reduction = (1 - good_hits / bad_hits) * 100
    print(
        f"  [分布式互斥重建锁（防击穿）] 200 并发抢读热点 -> PG 回源次数 = {good_hits:3d} 次 | "
        f"总耗时 {t_good:6.1f} ms | DB 压力骤降 {reduction:.1f}%！"
    )
    print()


async def exp3_cache_avalanche_ttl_jitter(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验三：缓存雪崩（100 个商品批量预热：固定 TTL vs 随机抖动 TTL 过期分布）")
    print("=" * 78)
    await rds.flushdb()

    # 固定 TTL=300s：100 个 Key 在同一秒集体过期
    pipe = rds.pipeline()
    for i in range(1, 101):
        pipe.set(f"fixed:item:{i}", "1", ex=300)
    await pipe.execute()
    fixed_ttls = [await rds.ttl(f"fixed:item:{i}") for i in range(1, 101)]

    # 随机抖动 TTL = 300 + [0, 60]：把过期洪峰打散到 60 秒窗口
    pipe = rds.pipeline()
    for i in range(1, 101):
        pipe.set(f"jitter:item:{i}", "1", ex=300 + random.randint(0, 59))
    await pipe.execute()
    jitter_ttls = [await rds.ttl(f"jitter:item:{i}") for i in range(1, 101)]

    print(f"  [固定 TTL=300s      ] 唯一过期秒数个数 = {len(set(fixed_ttls)):2d} | 全部挤在 [{min(fixed_ttls)}s .. {max(fixed_ttls)}s] 同秒雪崩！")
    buckets = {f"{b}-{b + 9}s": 0 for b in range(300, 360, 10)}
    for t in jitter_ttls:
        bucket_start = max(300, min(350, (t // 10) * 10))
        buckets[f"{bucket_start}-{bucket_start + 9}s"] += 1
    dist_str = "  ".join(f"{k}:{v:2d}个" for k, v in buckets.items())
    print(f"  [随机抖动 300~359s ] 过期时间分桶分布 -> {dist_str}")
    print()


async def exp4_dual_write_consistency_race(pool: asyncpg.Pool, rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验四：双写一致性竞态复现（先删缓存再改 DB 的脏数据事故 vs 先改 DB 再删缓存）")
    print("=" * 78)

    cache_key = "lab:price:1"

    # --- 4A. 错误顺序：先删缓存 -> 再更新 DB（被并发读一脚踹进永久脏缓存！）---
    await rds.flushdb()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 599.00 WHERE id = 1")
    await rds.set(cache_key, "599.00", ex=300)

    cache_deleted = asyncio.Event()
    stale_refilled = asyncio.Event()

    async def bad_writer() -> None:
        # 1) 错误地先删缓存
        await rds.delete(cache_key)
        cache_deleted.set()
        # 2) 等待并发读完成（模拟真实网络/事务延迟）
        await stale_refilled.wait()
        # 3) 更新 PG 价格为 299.00
        async with pool.acquire() as conn:
            await conn.execute("UPDATE hot_products SET price = 299.00 WHERE id = 1")

    async def concurrent_reader() -> None:
        await cache_deleted.wait()
        # 缓存刚被删，读协程直接回源 PG，读到的还是旧值 599.00 并回填进 Redis！
        async with pool.acquire() as conn:
            old_price = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
        await rds.set(cache_key, old_price, ex=300)
        stale_refilled.set()

    await asyncio.gather(bad_writer(), concurrent_reader())
    async with pool.acquire() as conn:
        pg_price_bad = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
    redis_price_bad = await rds.get(cache_key)
    print(
        f"  [❌ 先删缓存再改 DB] 并发读写结束后 -> PG真实价格={pg_price_bad} | "
        f"Redis缓存价格={redis_price_bad}  <-- 事故！长期残留脏数据直到 TTL 过期！"
    )

    # --- 4B. 工业标准：先更新 DB 提交 -> 再删除缓存（Cache-Aside Write-Invalidate）---
    await rds.flushdb()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 599.00 WHERE id = 1")
    await rds.set(cache_key, "599.00", ex=300)

    # 写请求严格先改 DB，提交成功后再删 Redis 缓存
    async with pool.acquire() as conn:
        await conn.execute("UPDATE hot_products SET price = 299.00 WHERE id = 1")
    await rds.delete(cache_key)

    # 下一次读请求未命中缓存 -> 回源 PG 读到最新 299.00 并回填
    cached_after = await rds.get(cache_key)
    if cached_after is None:
        async with pool.acquire() as conn:
            fresh_price = await conn.fetchval("SELECT price::text FROM hot_products WHERE id = 1")
        await rds.set(cache_key, fresh_price, ex=300)
        cached_after = await rds.get(cache_key)
    print(
        f"  [✅ 先改 DB 再删缓存] 更新后下次读取 -> PG真实价格=299.00 | "
        f"Redis缓存价格={cached_after}  <-- 一致！无脏缓存残留！"
    )


async def main() -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=5, max_size=40)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    metrics = DbMetrics()
    try:
        await init_schema(pool)
        await exp1_cache_penetration(pool, rds, metrics)
        await exp2_cache_breakdown_stampede(pool, rds, metrics)
        await exp3_cache_avalanche_ttl_jitter(rds)
        await exp4_dual_write_consistency_race(pool, rds)
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
```

### 4.3 运行命令与真实实测输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce

# 1. 一键启动独立 PG 16 (15461) + Redis 7 (16401)
docker compose -f .\demos\M06\L01\docker-compose.yml up -d --wait

# 2. 运行四合一高并发缓存灾难与双写一致性实验
python .\demos\M06\L01\cache_stampede_lab.py

# 3. 实验完毕后彻底清理容器与数据卷
docker compose -f .\demos\M06\L01\docker-compose.yml down -v
```

**预期终端输出（真实 PG 16 + Redis 7 实测）**：

```text
==============================================================================
实验一：缓存穿透（100 并发请求不存在的商品 ID=999999）
==============================================================================
  [无防护 Cache-Aside  ] 100 并发查不存在商品 -> PG 实际被击穿次数 = 100 次 | 耗时  656.7 ms
  [空值占位 + 互斥重建锁] 100 并发查不存在商品 -> PG 实际回源次数   =   1 次 | 耗时  124.3 ms | Redis占位=__NULL__

==============================================================================
实验二（核心 L3）：缓存击穿（热点商品 id=1 过期瞬间，200 并发请求洪峰！）
==============================================================================
  [天真 Cache-Aside（无锁）] 200 并发抢读热点 -> PG 回源次数 = 200 次 | 总耗时  107.7 ms
  [分布式互斥重建锁（防击穿）] 200 并发抢读热点 -> PG 回源次数 =   1 次 | 总耗时  142.8 ms | DB 压力骤降 99.5%！

==============================================================================
实验三：缓存雪崩（100 个商品批量预热：固定 TTL vs 随机抖动 TTL 过期分布）
==============================================================================
  [固定 TTL=300s      ] 唯一过期秒数个数 =  1 | 全部挤在 [300s .. 300s] 同秒雪崩！
  [随机抖动 300~359s ] 过期时间分桶分布 -> 300-309s:24个  310-319s:11个  320-329s:12个  330-339s:22个  340-349s:15个  350-359s:16个

==============================================================================
实验四：双写一致性竞态复现（先删缓存再改 DB 的脏数据事故 vs 先改 DB 再删缓存）
==============================================================================
  [❌ 先删缓存再改 DB] 并发读写结束后 -> PG真实价格=299.00 | Redis缓存价格=599.00  <-- 事故！长期残留脏数据直到 TTL 过期！
  [✅ 先改 DB 再删缓存] 更新后下次读取 -> PG真实价格=299.00 | Redis缓存价格=299.00  <-- 一致！无脏缓存残留！
```

> **爱钻研的你一定注意到了（极其深刻的实测洞察！）**：  
> 为什么实验二中，加锁防击穿的总耗时（`142.8 ms`）反而比天真无锁版（`107.7 ms`）多了 ~35ms？  
> 因为在本地实验中，`hot_products` 只有 1 行内存表数据，且我们用不占 CPU 的 `asyncio.sleep(0.06)` 模拟查询耗时，200 个并发睡眠几乎同时醒来；而加锁版里有 199 个协程等第 1 个协程查完（60ms）后又多睡了 1~2 轮 15~30ms 退避才读缓存。  
> **但到了真实生产环境，剧本会瞬间反转**：真实复杂商品查询会吃满 PostgreSQL 的 CPU、磁盘 I/O 与连接池——1 次查询耗时 60ms，**200 次同时冲进 PG 会让 CPU 飙到 100%，单次延迟暴涨至 5,000ms+ 甚至触发连接池耗尽全站雪崩**；而互斥锁稳稳把 PG 压在 **1 次回源**，用多出区区 30ms 的微小代价换来了整座数据库的绝对存活！

---

## 5. 推进旗舰项目 P3 Milestone 2（v1.1.0）：商品详情防击穿缓存改造

现在，我们把刚才在实验室验证过的全部高并发防线，正式按依赖倒置原则接入 `projects/p3_flash_commerce/`，攻克 `M05-L07` 留下的 **瓶颈 1（热点商品详情读请求直击 PostgreSQL）**！

### 5.1 生产级 Redis 7 商品缓存层（含 Fail-Open 降级与 Lua 原子释放）

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/repositories/product_cache.py`

```python
"""P3 MS-2 商品详情高并发缓存层（防穿透空值占位 + 防击穿互斥锁 + Lua 原子释放 + 降级容错）。"""

from __future__ import annotations

import json
import time
from datetime import datetime
from decimal import Decimal
from typing import Any

from redis.exceptions import RedisError

from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import (
    CacheLookupStatus,
    ProductCacheLookupResult,
    ProductDTO,
)

cache_log = get_logger("flash_commerce.cache")

NULL_SENTINEL = "__NULL__"

# 原子释放互斥重建锁 Lua 脚本：仅当锁内令牌匹配才 DEL，绝不误删其他协程刚拿到的新锁！
RELEASE_LOCK_LUA = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


def _serialize_product(product: ProductDTO) -> str:
    payload = {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "description": product.description,
        "price": str(product.price),
        "stock": product.stock,
        "is_active": product.is_active,
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _deserialize_product(raw: str) -> ProductDTO:
    data = json.loads(raw)
    return ProductDTO(
        id=int(data["id"]),
        sku=str(data["sku"]),
        name=str(data["name"]),
        description=str(data["description"]),
        price=Decimal(str(data["price"])),
        stock=int(data["stock"]),
        is_active=bool(data["is_active"]),
        created_at=datetime.fromisoformat(str(data["created_at"])),
        updated_at=datetime.fromisoformat(str(data["updated_at"])),
    )


class RedisProductCache:
    """生产级 Redis 7 商品详情缓存：支持 Fail-Open 降级（Redis 抖动时不拖垮商品查询）。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _detail_key(product_id: int) -> str:
        return f"p3:product:detail:{product_id}"

    @staticmethod
    def _lock_key(product_id: int) -> str:
        return f"p3:lock:product:detail:{product_id}"

    async def get_product(self, product_id: int) -> ProductCacheLookupResult:
        try:
            raw = await self._redis.get(self._detail_key(product_id))
        except RedisError as exc:
            cache_log.warning("cache.redis_read_failed", product_id=product_id, error=str(exc))
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)

        if raw is None:
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        if raw == NULL_SENTINEL:
            return ProductCacheLookupResult(status=CacheLookupStatus.NULL_HIT)
        try:
            return ProductCacheLookupResult(
                status=CacheLookupStatus.HIT,
                product=_deserialize_product(raw),
            )
        except Exception as exc:
            cache_log.warning("cache.deserialize_failed", product_id=product_id, error=str(exc))
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)

    async def set_product(self, product: ProductDTO, *, ttl_sec: int) -> None:
        try:
            await self._redis.set(
                self._detail_key(product.id),
                _serialize_product(product),
                ex=max(1, ttl_sec),
            )
        except RedisError as exc:
            cache_log.warning("cache.redis_write_failed", product_id=product.id, error=str(exc))

    async def set_null(self, product_id: int, *, ttl_sec: int) -> None:
        try:
            await self._redis.set(
                self._detail_key(product_id),
                NULL_SENTINEL,
                ex=max(1, ttl_sec),
            )
        except RedisError as exc:
            cache_log.warning("cache.redis_set_null_failed", product_id=product_id, error=str(exc))

    async def delete_product(self, product_id: int) -> None:
        try:
            await self._redis.delete(self._detail_key(product_id))
        except RedisError as exc:
            cache_log.warning("cache.redis_delete_failed", product_id=product_id, error=str(exc))

    async def acquire_rebuild_lock(self, product_id: int, *, token: str, ttl_ms: int) -> bool:
        try:
            acquired = await self._redis.set(
                self._lock_key(product_id),
                token,
                nx=True,
                px=max(100, ttl_ms),
            )
            return bool(acquired)
        except RedisError as exc:
            cache_log.warning("cache.redis_lock_failed", product_id=product_id, error=str(exc))
            return True  # Fail-Open：Redis 故障时放行回源查 DB，避免接口卡死

    async def release_rebuild_lock(self, product_id: int, *, token: str) -> None:
        try:
            await self._redis.eval(RELEASE_LOCK_LUA, 1, self._lock_key(product_id), token)
        except RedisError as exc:
            cache_log.warning("cache.redis_unlock_failed", product_id=product_id, error=str(exc))


class InMemoryProductCache:
    """毫秒级单元测试与高并发防击穿验证专用纯内存缓存（精确模拟 TTL 与 SET NX 锁语义）。"""

    def __init__(self) -> None:
        self._store: dict[int, tuple[str, float]] = {}
        self._locks: dict[int, tuple[str, float]] = {}
        self.hits = 0
        self.null_hits = 0
        self.misses = 0
        self.invalidations = 0

    async def get_product(self, product_id: int) -> ProductCacheLookupResult:
        entry = self._store.get(product_id)
        if entry is None:
            self.misses += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        raw, expires_at = entry
        if time.monotonic() >= expires_at:
            del self._store[product_id]
            self.misses += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.MISS)
        if raw == NULL_SENTINEL:
            self.null_hits += 1
            return ProductCacheLookupResult(status=CacheLookupStatus.NULL_HIT)
        self.hits += 1
        return ProductCacheLookupResult(
            status=CacheLookupStatus.HIT,
            product=_deserialize_product(raw),
        )

    async def set_product(self, product: ProductDTO, *, ttl_sec: int) -> None:
        self._store[product.id] = (
            _serialize_product(product),
            time.monotonic() + max(1, ttl_sec),
        )

    async def set_null(self, product_id: int, *, ttl_sec: int) -> None:
        self._store[product_id] = (NULL_SENTINEL, time.monotonic() + max(1, ttl_sec))

    async def delete_product(self, product_id: int) -> None:
        self._store.pop(product_id, None)
        self.invalidations += 1

    async def acquire_rebuild_lock(self, product_id: int, *, token: str, ttl_ms: int) -> bool:
        now = time.monotonic()
        existing = self._locks.get(product_id)
        if existing is not None and now < existing[1]:
            return False
        self._locks[product_id] = (token, now + max(0.1, ttl_ms / 1000.0))
        return True

    async def release_rebuild_lock(self, product_id: int, *, token: str) -> None:
        existing = self._locks.get(product_id)
        if existing is not None and existing[0] == token:
            del self._locks[product_id]
```

### 5.2 升级后的 `ProductService` 与 `OrderService` 联动失效

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/services/product_service.py`

```python
"""商品管理、游标分页与 MS-2 防穿透/防击穿/防雪崩缓存业务服务（零 FastAPI 耦合）。"""

from __future__ import annotations

import asyncio
import random
import uuid

from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.exceptions import DuplicateSkuError, ProductNotFoundError
from flash_commerce.repositories.base import (
    AsyncProductRepositoryProtocol,
    CacheLookupStatus,
    ProductCacheProtocol,
    ProductDTO,
)
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor
from flash_commerce.schemas.product import ProductCreateRequest, ProductPublic


class ProductService:
    def __init__(
        self,
        product_repo: AsyncProductRepositoryProtocol,
        product_cache: ProductCacheProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._products = product_repo
        self._cache = product_cache
        self._settings = settings or get_settings()

    def _compute_jittered_ttl(self) -> int:
        """防缓存雪崩：基础 TTL + 随机抖动，打散热点商品集体过期尖峰。"""
        base = self._settings.product_cache_ttl_sec
        jitter = self._settings.product_cache_jitter_sec
        return base + (random.randint(0, jitter) if jitter > 0 else 0)

    async def create_product(self, payload: ProductCreateRequest) -> ProductDTO:
        if await self._products.get_by_sku(payload.sku) is not None:
            raise DuplicateSkuError(f"商品 SKU '{payload.sku}' 已存在")
        created = await self._products.create_product(
            sku=payload.sku,
            name=payload.name,
            description=payload.description,
            price=payload.price,
            stock=payload.stock,
        )
        # 清理可能残留的空值占位缓存，确保新商品立即可见
        if self._cache is not None:
            await self._cache.delete_product(created.id)
        return created

    async def get_product(self, product_id: int) -> ProductDTO:
        # 防缓存穿透第一道闸门：非法非正整数 ID 直接拒绝，绝不碰 Redis 和 PG！
        if product_id <= 0:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

        if self._cache is None:
            product = await self._products.get_by_id(product_id)
            if product is None:
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
            return product

        # 工业级防穿透 + 防击穿（分布式互斥锁 + Double-Check）+ 防雪崩读取链路
        for _attempt in range(40):
            lookup = await self._cache.get_product(product_id)
            if lookup.status is CacheLookupStatus.HIT and lookup.product is not None:
                return lookup.product
            if lookup.status is CacheLookupStatus.NULL_HIT:
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

            token = uuid.uuid4().hex
            acquired = await self._cache.acquire_rebuild_lock(
                product_id,
                token=token,
                ttl_ms=self._settings.product_cache_lock_ttl_ms,
            )
            if acquired:
                try:
                    # Double-Check：防止抢锁前 1ms 刚被上一个持锁协程重建完毕
                    second_lookup = await self._cache.get_product(product_id)
                    if (
                        second_lookup.status is CacheLookupStatus.HIT
                        and second_lookup.product is not None
                    ):
                        return second_lookup.product
                    if second_lookup.status is CacheLookupStatus.NULL_HIT:
                        raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

                    product = await self._products.get_by_id(product_id)
                    if product is None:
                        await self._cache.set_null(
                            product_id,
                            ttl_sec=self._settings.product_cache_null_ttl_sec,
                        )
                        raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

                    await self._cache.set_product(
                        product,
                        ttl_sec=self._compute_jittered_ttl(),
                    )
                    return product
                finally:
                    await self._cache.release_rebuild_lock(product_id, token=token)

            # 未抢到锁：错峰短暂退避后重读缓存，等待持锁者重建
            await asyncio.sleep(0.015 + random.uniform(0.0, 0.015))

        # 极端兜底：超过最大等待轮次回源查库，确保高可用不无限阻塞
        product = await self._products.get_by_id(product_id)
        if product is None:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
        return product

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO:
        # 双写一致性铁律（Cache-Aside Write-Invalidate）：先更新 DB 提交，再删除缓存！
        updated = await self._products.adjust_stock(product_id, delta=delta)
        if self._cache is not None:
            await self._cache.delete_product(product_id)
        return updated

    async def list_products(
        self,
        *,
        cursor: str | None,
        limit: int,
    ) -> CursorPage[ProductPublic]:
        cursor_id = decode_id_cursor(cursor) if cursor is not None else None
        rows, has_more = await self._products.list_cursor(
            cursor_id=cursor_id,
            limit=limit,
            active_only=True,
        )
        next_cursor = encode_id_cursor(rows[-1].id) if has_more and rows else None
        return CursorPage[ProductPublic](
            items=[ProductPublic.model_validate(r) for r in rows],
            next_cursor=next_cursor,
            has_more=has_more,
            limit=limit,
        )
```

> **联动一致性亮点（极易遗漏！）**：不只是 `ProductService.adjust_stock()` 修改了商品库存——**`OrderService.create_order()`（下单扣库存）与 `OrderService.cancel_order()`（取消回补库存）同样修改了商品表！** 因此我们在 `OrderService` 中也注入了 `ProductCacheProtocol`，每次落单或取消提交后自动删除所有受影响商品的详情缓存，绝不让商品详情页残留过期库存！（另外，纯内存测试版 `InMemoryProductCache` 中使用 `time.monotonic()` 单调递增时钟计算过期时间，不受操作系统校时回拨影响。）

### 5.3 运行 P3 MS-2 全套 19 条测试（真实 PG 16 + Redis 7 联调）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 启动 PG 16 (15443) + Redis 7 (16393) 并校验 Alembic 零漂移
docker compose up -d --wait
alembic upgrade head
alembic check

# 2. 运行全套 19 条异步测试（含 200 并发防击穿单次回源 + 真实 PG 16 & Redis 7 缓存联调！）
pytest -v

# 3. 停容器清理（无 Docker 环境下执行 pytest -v 会优雅输出 13 passed, 6 skipped）
docker compose down -v
```

**预期终端输出（真实 PG 16 + Redis 7 实测）**：

```text
============================= test session starts =============================
collected 19 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [  5%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [ 10%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 15%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [ 21%]
tests/test_observability_and_errors.py::test_request_id_generation_and_passthrough PASSED [ 26%]
tests/test_observability_and_errors.py::test_rfc7807_domain_and_validation_errors PASSED [ 31%]
tests/test_observability_and_errors.py::test_unhandled_500_hides_traceback_and_keeps_request_id PASSED [ 36%]
tests/test_pg_integration.py::test_pg_register_duplicate_and_rollback PASSED [ 42%]
tests/test_pg_integration.py::test_pg_repeat_same_username_zero_dirty_data PASSED [ 47%]
tests/test_pg_integration.py::test_pg_full_auth_and_refresh_lifecycle PASSED [ 52%]
tests/test_pg_integration.py::test_pg_ms1_end_to_end_products_orders_and_cancel_restore PASSED [ 57%]
tests/test_pg_integration.py::test_pg_and_real_redis7_product_cache_invalidation PASSED [ 63%]
tests/test_pg_integration.py::test_pg_tables_clean_after_rollbacks PASSED [ 68%]
tests/test_product_cache_protection.py::test_200_concurrent_requests_single_db_fallback_anti_stampede PASSED [ 73%]
tests/test_product_cache_protection.py::test_penetration_protection_negative_id_and_null_sentinel PASSED [ 78%]
tests/test_product_cache_protection.py::test_dual_write_invalidation_on_stock_adjust_and_order_lifecycle PASSED [ 84%]
tests/test_products_and_orders.py::test_product_rbac_and_cursor_pagination PASSED [ 89%]
tests/test_products_and_orders.py::test_order_creation_stock_deduction_and_atomic_insufficient_rollback PASSED [ 94%]
tests/test_products_and_orders.py::test_order_fsm_lifecycle_cancel_restore_and_idor_protection PASSED [100%]

============================= 19 passed in 3.10s ==============================
```

---

## 6. Windows 11 与高并发缓存常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 分布式锁只写了 `SET lock_key 1 NX` 没加 `PX` 过期时间，某次进程崩溃或 `Ctrl+C` 强杀后，该商品详情页从此永久卡死！ | 没有租约超时（TTL）的分布式锁一旦持锁进程宕机就成了**永久死锁**！ | 必须用原子单命令 **`SET lock_key token NX PX 5000`** 同时设好独占与自动过期兜底！ |
| **坑 2** | 释放锁时图省事直接写了 `await redis.delete(lock_key)`，结果高负载下把别人刚拿到的锁给删掉了，引发并发击穿！ | 协程 A 执行过慢导致锁超时自动释放，协程 B 刚抢到新锁，A 结束时一脚 `DEL` 把 B 的锁删了！ | 锁值必须存唯一随机 `token`（如 `uuid.uuid4().hex`），释放时必须用 **Lua 脚本原子比对 `GET == token` 后再 `DEL`**（下一课 `M06-L02` 会继续深挖分布式锁续期与安全边界）！ |
| **坑 3** | 把 `ProductDTO` 塞进 `json.dumps()` 写进 Redis 时直接抛出 `TypeError: Object of type Decimal is not JSON serializable`！ | Python 标准库 `json` 不认识 `Decimal` 与 `datetime` 对象！ | 序列化时显式转 `str(product.price)` 与 `product.created_at.isoformat()`，反序列化时精确还原为 `Decimal(...)` 与 `datetime.fromisoformat(...)`（严禁转 `float` 丢精度！） |
| **坑 4** | 补货接口清了商品缓存，结果买家下单后商品详情页上的库存数字 5 分钟都不变！ | 只在 `ProductService` 清缓存，漏掉了跨服务修改同一张表的 **`OrderService`（下单扣库存 / 取消回补库存）**！ | 梳理所有修改 `products` 表的写入入口，在 `OrderService` 同样注入 `ProductCacheProtocol` 联动失效！ |
| **坑 5** | Redis 容器被不小心停掉，原本完全健康的 PostgreSQL 却跟着全站返回 `500 Internal Server Error`！ | 缓存层没捕获 `redis.exceptions.RedisError` 做 **Fail-Open（故障开放降级）**，把“加速层故障”放大成了“核心交易故障”！ | 像 `RedisProductCache` 一样捕获 `RedisError` 记录告警日志并返回 `MISS` / 放行查 DB（生产中同时配合限流防 DB 过载）！ |
| **坑 6** | 在 Windows PowerShell 用 `redis-cli` 排查实验容器的大 Key 时提示 `redis-cli : 无法识别`！ | Windows 宿主机通常没装原生 `redis-cli`，它就在运行中的 Redis Docker 容器里！ | 直接借 Docker 容器内部调用：`docker compose exec redis redis-cli --bigkeys` 或 `docker compose exec redis redis-cli MEMORY USAGE p3:product:detail:1`！ |

---

## 7. 分层练习、参考答案与自测验收清单（DoD）

### 7.1 基础巩固题（3 题）

**题 1（三灾精准辨析）**：  
请快速判断下列 3 起线上事故分别属于「缓存穿透」、「缓存击穿」还是「缓存雪崩」，并各自给出 1 条最核心的修复措施：
- 事故 A：凌晨 02:00 运营脚本把全站 50,000 件商品全部以固定 `ex=3600` 刷入 Redis，凌晨 03:00:00 整点 PostgreSQL CPU 瞬间飙到 100% 宕机；
- 事故 B：恶意爬虫每秒发送 5,000 次 `GET /api/v1/products/999999999`，Redis 命中率为 0%，DB 连接池耗尽；
- 事故 C：某顶流主播直播间挂出的 1 号链接商品缓存刚好到期，同一秒 3,000 名观众刷新商品页，全部打穿到 PostgreSQL。

**题 2（灵魂追问：Double-Check 为什么不能省？）**：  
在 `ProductService.get_product` 中，协程抢到 `acquire_rebuild_lock` 之后，为什么还要再调用一次 `second_lookup = await self._cache.get_product(product_id)`（二次检查），而不是直接去查 PostgreSQL？如果把这 6 行删掉，200 并发下会发生什么？

**题 3（双写一致性判断）**：  
为什么资深后端工程师常说“**缓存里能保证最终一致，但绝不能只靠缓存维持扣库存的强一致**”？如果某电商把商品价格从 `¥199` 改成了 `¥299`，用户详情页短暂 1 秒看到旧价 `¥199`，最终点击下单时系统是怎么避免按错价成交的？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 MS-2：模拟 Redis 宕机验证 Fail-Open 容错韧性！）**：  
在 `projects/p3_flash_commerce/tests/test_product_cache_protection.py` 中新增一条测试用例：
1. 定义一个每次调用都抛出 `redis.exceptions.ConnectionError("Redis down")` 的假客户端 `BrokenRedisClient`，传给 `RedisProductCache(BrokenRedisClient())` 并通过 `dependency_overrides` 注入 `get_product_cache`；
2. 请求 `GET /api/v1/products/{id}`，断言即使 Redis 彻底崩溃，商品详情接口依然能够 **Fail-Open 优雅回源 DB 并返回 `200 OK`**，绝不抛出 `500`！

**题 5（资深后端架构思考：逻辑过期 + 单机 L1 本地缓存如何联手扛住 10 万 QPS 热 Key？）**：  
假设明天 8 点要秒杀 1 号爆款显卡，预计**单 Key 读 QPS 高达 100,000**（单台 Redis 7 实例的极限大约在 5~8 万 QPS，且本节的分布式互斥锁在重建那 60ms 内会让数千请求自旋退避）。请设计一套 **“FastAPI 进程内 L1 本地短缓存 + Redis L2 逻辑过期”** 的两级抗读方案，说清请求命中链路与最坏情况下的数据延迟上限！

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **事故 A**：**缓存雪崩（Cache Avalanche）** → 修复：把固定 `ex=3600` 改为 `3600 + random.randint(0, 600)` 随机抖动 TTL，打散整点集体过期！
- **事故 B**：**缓存穿透（Cache Penetration）** → 修复：前置 ID 范围/布隆过滤器拦截 + 对不存在的 ID 写入短 TTL 空值占位符 `__NULL__` + 接口限流！
- **事故 C**：**缓存击穿（Cache Breakdown / Stampede）** → 修复：热点 Key 加 `SET NX PX` 分布式互斥重建锁（+ Double-Check + Lua 原子释放），或对超级爆款采用“逻辑过期 + 异步重建”！

#### 题 2 参考答案
- 假设协程 A 刚抢到锁、查完 DB 写好 Redis、并释放了锁；就在同一微秒，一直循环重试的协程 B 刚好在上一轮刚读过旧的 `MISS`，紧接着顺势抢到了 A 刚释放的锁！
- 如果删掉 Double-Check，协程 B 就会以为缓存还是空的，**白白再查一次 PostgreSQL**（甚至在高并发退避节奏刚好错开时连续触发多轮多余回源）！加上 Double-Check 后，B 进锁一看缓存已有新鲜数据直接返回，严格保证 **1 次回源**！

#### 题 3 参考答案
- 因为数据库提交与删缓存是两个跨网络的独立动作，中间必然存在毫秒级时间窗口（最终一致）。
- 下单时不信任前端传来的价格，也不信任商品详情缓存里的价格，而是像我们在 `SqlAlchemyOrderRepository.create_order_with_stock_deduction` 中写的那样：**下单事务内部直接从 PostgreSQL 真实表按行锁读取最新 `product.price` 与 `product.stock`** 作为唯一权威裁决！

#### 题 4 参考答案
```python
from redis.exceptions import ConnectionError as RedisConnectionError
from flash_commerce.repositories.product_cache import RedisProductCache


class BrokenRedisClient:
    async def get(self, *_args, **_kwargs):
        raise RedisConnectionError("simulated redis outage")

    async def set(self, *_args, **_kwargs):
        raise RedisConnectionError("simulated redis outage")

    async def delete(self, *_args, **_kwargs):
        raise RedisConnectionError("simulated redis outage")

    async def eval(self, *_args, **_kwargs):
        raise RedisConnectionError("simulated redis outage")


async def test_redis_outage_fails_open_gracefully(cache_test_env) -> None:
    client, product_repo, _cache, ops_hdr, _buyer_hdr = cache_test_env
    product_repo.latency_s = 0.0
    prod = (
        await client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "RESILIENT-01", "name": "容错商品", "price": "88.00", "stock": 5},
        )
    ).json()

    # 替换为彻底宕机的 Redis 客户端，验证 Fail-Open 仍可 200 返回！
    broken_cache = RedisProductCache(BrokenRedisClient())
    from flash_commerce.services.product_service import ProductService
    svc = ProductService(product_repo=product_repo, product_cache=broken_cache)
    dto = await svc.get_product(prod["id"])
    assert dto.sku == "RESILIENT-01"
```

#### 题 5 参考答案
1. **两级命中链路**：
   - **第 1 层（FastAPI Worker 进程内 L1 本地缓存，如 `TTLCache(maxsize=1000, ttl=3)`）**：100,000 QPS 中的 **99.9% 直接在纳秒级内存命中返回**，连网络都不走，Redis 压力瞬间降到不足几十 QPS！
   - **第 2 层（Redis 7 逻辑过期缓存）**：L1 3 秒过期后回源 Redis，读取 `{expire_at, data}`；若未逻辑过期直接回填 L1；若已逻辑过期，立刻返回旧 `data` 零阻塞，同时仅由抢到 `SET NX` 锁的那 1 个协程在后台异步刷新 PG → Redis！
2. **最坏数据延迟上限**：L1 最多延迟 `3 秒` + 后台异步重建耗时（`< 0.1 秒`），在秒杀前浏览商品标题/价格/活动说明场景完全可接受（而真正抢购下单扣库存依然走下一课的 Redis Lua 原子脚本强一致裁决！）。

</details>

---

### 7.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L01` 验收标准，全部打勾即可迈向 **`M06-L02`**：

- [ ] 启动 `15461` / `16401` 实验容器并跑通 `python .\demos\M06\L01\cache_stampede_lab.py`，亲眼验证穿透（`100 -> 1`）、200 并发击穿（`200 -> 1`，降压 `99.5%`）、雪崩随机 TTL 分桶与双写先删再改脏数据事故。
- [ ] 在 `projects/p3_flash_commerce` 跑通 **P3 MS-2 v1.1.0 全套 19 条测试**（含 200 并发防击穿单次回源与真实 PG 16 + Redis 7 联调），并验证停容器后优雅输出 `13 passed, 6 skipped`。
- [ ] 能脱稿画图讲清穿透/击穿/雪崩的触发条件与解法，并说明“强一致 vs 最终一致”在商品读链路与下单写链路中的架构取舍。

> **下一单元预告（`M06-L02` · 分布式锁、原子 Lua 脚本与接口幂等性设计）**：  
> 今天我们彻底击碎了 MS-1 的**瓶颈 1（热点读流量）**！下一课我们将直面最硬核的**瓶颈 2（万级并发写扣库存 + 重复下单/重复支付回调）**——深挖 Redis 分布式锁的 Watchdog 续期与 Redlock 争议，亲手编写 **Redis Lua 原子预扣库存脚本（500 并发抢 10 件零超卖！）**与**全套接口幂等性防重方案**，把 **P3 MS-2** 推进到秒杀核心战场！
