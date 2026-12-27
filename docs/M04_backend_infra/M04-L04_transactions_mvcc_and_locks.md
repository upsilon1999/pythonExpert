# M04-L04｜并发数据一致性：事务 ACID、隔离级别与锁机制

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 4 / 7 单元｜**`L3 困难` · 后端高并发一致性核心课**）  
> **前置依赖**：`M03-L05`（竞态条件与线程锁）、`M04-L03`（B+Tree 索引与 `VACUUM`）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L04/docker-compose.yml`（本节独立 PostgreSQL 16 事务与锁实验室，端口 `15434`，开启 `deadlock_timeout=500ms` 与 `log_lock_waits=on`）
> - `demos/M04/L04/oversell_reproduce.py`（L3 核心 Demo 1：双并发连接复现库存超卖至 **`-1`**、悲观行锁 `FOR UPDATE` 修复、乐观锁版本号 CAS 修复、以及 `READ COMMITTED` vs `REPEATABLE READ` MVCC 快照差异实证）
> - `demos/M04/L04/deadlock_lab.py`（L3 核心 Demo 2：交叉加锁真实触发 PostgreSQL `DeadlockDetected` / `SQLSTATE 40P01`，并用“按主键升序统一加锁”彻底根治死锁）

---

## 0. 本节学习导航与知识点难度分析

还记得 `M03-L05` 里我们在 Python 内存里复现过的“多线程扣余额错账”吗？  
当时我们用了一把 `threading.Lock()` 就轻松搞定——可是在真实后端生产环境里，你的 FastAPI 往往部署了 **4 个、10 个甚至 100 个独立服务器进程**，单机 Python 内存里的 `threading.Lock()` 跨进程完全无效！

真正守护全站账目不错乱、库存不超卖的最后一道铜墙铁壁，就是**关系型数据库的事务（Transaction）、MVCC 与锁机制（Locks）**！这也是大厂后端面试官最爱连环追问的深水区。今天我们直接在真实 PostgreSQL 16 上亲手制造**超卖至 `-1`** 和**真实死锁**，再把每一种解法打透！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 事务 ACID 与 `COMMIT / ROLLBACK` | `L1` | 以为“包在 `BEGIN ... COMMIT` 事务里就万无一失，绝对不会超卖”（大错！普通 `READ COMMITTED` 事务里做“先查后改”照样会超卖至 `-1`！）。 |
| **脏读 / 不可重复读 / 幻读与 MVCC 多版本并发控制** | `L3` | ① 死背概念却搞混“不可重复读（同一行值变了）”与“幻读（满足条件的行数变了）”；② 难以理解**为什么数据库可以在“有人正在改表”的同时，让其他成千上万个用户照常高速读取而不互相卡死**（秘诀就在 MVCC 多版本快照！）；③ 把 MySQL InnoDB 的默认隔离级别（`REPEATABLE READ`）误套到 PostgreSQL 上（PostgreSQL 默认是 **`READ COMMITTED`**！）。 |
| **行锁（`SELECT ... FOR UPDATE`）与乐观锁（版本号 CAS）** | `L3` | ① 以为悲观锁总是比乐观锁慢，或者乐观锁总是更好（错！高冲突秒杀下乐观锁会疯狂失败重试反而拖死 DB，必须看**冲突概率**选型！）；② 不知道 PostgreSQL 里的 `UPDATE` 本身会自动加行锁，单条原子 `UPDATE ... WHERE stock >= 1` 往往比“查+锁+改”更简洁高效。 |
| **死锁成因、复现与规避原则** | `L3` | 以为死锁是数据库 Bug 或罕见玄学——其实只要“事务 A 先锁 1 再锁 2、事务 B 先锁 2 再锁 1”，100% 必然触发死锁！且很多人忘了**绝不能在持有数据库锁的事务里调用外部 HTTP 接口**，否则分分钟拖垮整个连接池！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（真实 PG 16 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L3）：并发超卖至 `-1` + 悲观锁/乐观锁修复 + MVCC 快照对比** | **两家收银台同时卖最后 1 张演唱会门票**：如果不锁座位，收银员 A 和 B 同时抬头看大屏都显示“余票 1 张”，同时出票后变成 `-1` 张！<br>• **悲观锁**：A 先举牌“1 号座我占了”，B 必须站队等 A 结完账再看大屏（此时变 0 张）；<br>• **乐观锁**：都不占座，直接去打印“第 1 版票”，先按回车的人把版本号改成了第 2 版，慢半拍的人提交“改第 1 版”立刻被拒！ | `demos/M04/L04/oversell_reproduce.py` | ① 无锁先查后改：双买家都提示抢购成功，最终 `stock = -1`；<br>② `FOR UPDATE`：A 锁行扣完变 `0`，B 唤醒看到 `stock = 0` 优雅失败；<br>③ 乐观锁 `WHERE version=1`：1 人 `rowcount=1` 升至 `version=2`，另 1 人 `rowcount=0` 冲突失败；<br>④ MVCC：`READ COMMITTED` 读到 `100 -> 80`，`REPEATABLE READ` 始终读到 `100 -> 100`！ | 竞态更新丢失（Lost Update）；行级排他锁串行化；CAS 原子条件校验；语句级快照 vs 事务级 MVCC 快照。 |
| **Demo 2（核心 L3）：交叉加锁触发真实死锁与升序加锁根治** | **窄桥相逢谁也不退**：两个人同时从独木桥两头走到中间，A 占着左半桥等右半桥，B 占着右半桥等左半桥，谁也不退一步！交警（PG 死锁检测器）等了 500ms 忍无可忍，直接把 B 强制请下桥回滚重来！而如果规定**所有人都必须按“从东向西（先 #1 后 #2）”排队上桥**，永远不可能迎头卡死！ | `demos/M04/L04/deadlock_lab.py` | ① 交叉加锁（`#1->#2` vs `#2->#1`）：约 0.5~1s 真实抛出 **`ERROR: deadlock detected`（`SQLSTATE 40P01`）**，一方自动回滚、另一方提交；<br>② 统一按 `ORDER BY id ASC FOR UPDATE` 升序加锁：0 死锁，双转账全成功，余额精准守恒 `1100 + 900 = 2000`！ | 死锁四大必要条件（尤其是循环等待）；PG 死锁等待图检测与自动牺牲回滚机制；全局固定加锁顺序破环铁律。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **讲透 ACID 与 MVCC**：能清晰对比 PostgreSQL `READ COMMITTED` 与 `REPEATABLE READ` 行为差异，解释为什么 MVCC 能做到“读写互不阻塞”。
2. **精准选型并发控制手段**：说清悲观行锁（`SELECT ... FOR UPDATE`）、乐观锁（版本号 CAS）与单条原子更新分别适用于高冲突还是低冲突场景。
3. **预防与排查真实死锁**：能亲手复现并读懂 PostgreSQL `deadlock detected` 日志，并在业务代码中严格落实“固定升序加锁 + 事务内不调外部接口”铁律。

---

## 1. 环境准备：启动 PostgreSQL 16 事务与锁实验室

先查看本节自包含的 `demos/M04/L04/docker-compose.yml`（端口 `15434`，特别设置了 `deadlock_timeout=500ms` 加快死锁检测演示，并打开 `log_lock_waits=on` 方便用 `docker compose logs` 观察锁等待详情）：

```yaml
# ==============================================================================
# M04-L04 配套基础设施：PostgreSQL 16（事务、MVCC 隔离级别与并发锁实验室）
# 路径：demos/M04/L04/docker-compose.yml
#
# 端口规划（避免与本机 5432、M04-L02 的 15432、M04-L03 的 15433 冲突）：
#   - PostgreSQL 16：宿主机 15434 -> 容器 5432
#
# 使用方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L04\docker-compose.yml up -d
#   2. 复现超卖与锁：python .\demos\M04\L04\oversell_reproduce.py
#   3. 复现死锁与规避：python .\demos\M04\L04\deadlock_lab.py
#   4. 查看死锁日志：docker compose -f .\demos\M04\L04\docker-compose.yml logs postgres
#   5. 停止清理：docker compose -f .\demos\M04\L04\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l04

services:
  postgres:
    image: postgres:16-alpine
    container_name: m04_l04_postgres
    ports:
      - "${PG_PORT:-15434}:5432"
    environment:
      POSTGRES_USER: "${PG_USER:-pyexpert}"
      POSTGRES_PASSWORD: "${PG_PASSWORD:-pyexpert_dev_pass}"
      POSTGRES_DB: "${PG_DB:-tx_lab}"
      TZ: "Asia/Shanghai"
    # 将死锁检测等待时间调为 500ms（默认 1s），并开启锁等待日志，便于观察真实死锁堆栈
    command:
      - "postgres"
      - "-c"
      - "deadlock_timeout=500ms"
      - "-c"
      - "log_lock_waits=on"
    volumes:
      - m04_l04_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER:-pyexpert} -d ${PG_DB:-tx_lab}"]
      interval: 3s
      timeout: 3s
      retries: 10

volumes:
  m04_l04_pgdata:
    name: pyexpert_m04_l04_pgdata
```

在 Windows 11 PowerShell 进入工作区根目录，激活环境并启动本节容器：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
docker compose -f .\demos\M04\L04\docker-compose.yml up -d
docker compose -f .\demos\M04\L04\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME               IMAGE                COMMAND                  SERVICE    STATUS                    PORTS
m04_l04_postgres   postgres:16-alpine   "docker-entrypoint.s…"   postgres   Up 5 seconds (healthy)    0.0.0.0:15434->5432/tcp
```

---

## 2. 事务（Transaction）与 ACID 基石（L1）

**事务（Transaction）** 就是把一组必须同生共死的数据库操作（如转账 = “Alice 扣 100” + “Bob 加 100”）打包成一个**不可分割的工作单元**：
- `BEGIN;`：开启事务；
- `COMMIT;`：全部成功，永久确认生效；
- `ROLLBACK;`：中途任何一步出错（或断电崩溃），全部撤销，数据干干净净退回 `BEGIN` 之前的状态！
- `SAVEPOINT sp1;` / `ROLLBACK TO sp1;`：事务内的“阶段存档点”，允许只撤销局部失败步骤而不回滚整个外层事务（`M05-L06` 高速集成测试隔离就靠它！）。

### 大白话拆解 ACID 四大特性

| 字母 | 英文与中文 | 通俗大白话解释 | 数据库底层靠什么实现？ |
| :---: | :--- | :--- | :--- |
| **A** | **Atomicity（原子性）** | **要么全做完，要么全不做**——绝不会出现“Alice 扣了 100，但 Bob 没收到 100”的半拉子转账！ | 事务回滚机制与多版本状态标记（未提交事务写入的行对他人不可见）。 |
| **C** | **Consistency（一致性）** | 事务前后，数据永远满足所有业务守恒律与约束（如转账前后总金额恒为 `2000`、`CHECK (balance >= 0)` 不被破坏）。 | 由数据库约束（PK/FK/UNIQUE/CHECK）+ 原子性 + 隔离性 + 应用层正确业务逻辑共同保证。 |
| **I** | **Isolation（隔离性）** | 多个并发事务同时读写时，互相不能把对方搅成一锅粥。 | **MVCC 多版本快照 + 锁机制**（本节核心！）。 |
| **D** | **Durability（持久性）** | 一旦 `COMMIT` 返回成功，**哪怕下一毫秒机房拔电源停电，这笔订单也绝不会丢！** | **WAL（Write-Ahead Logging，预写日志）**：提交前必须先把变更顺序写入磁盘日志并刷盘，重启后按 WAL 自动重放恢复！ |

---

## 3. 隔离级别与 MVCC 多版本并发控制（L3）

### 3.1 并发读写会出现哪 3 种“见鬼”现象？

当成百上千个事务同时读写同一张表，如果不加隔离控制，就会出现 3 种由浅入深的读异常：
1. **脏读（Dirty Read）**：事务 A 改了余额但**还没 `COMMIT`**（随后还可能 `ROLLBACK` 撤销），事务 B 居然读到了这个未提交的“幽灵临时值”！（**极度危险，PostgreSQL 彻底禁止！**）
2. **不可重复读（Non-Repeatable Read）**：事务 A 先读 `stock = 100`，接着事务 B 把 `stock` 改成 `80` 并 **`COMMIT`**；事务 A 在**同一个事务内**再读一次，发现同一行数据居然变成了 `80`！
3. **幻读（Phantom Read）**：事务 A 查“今天金额 > 1000 的订单”看到 5 条；此时事务 B 新 `INSERT` 了一条 1500 元订单并 `COMMIT`；事务 A 再查一遍，凭空多出 1 条“幽灵新行”变成了 6 条！

### 3.2 SQL 标准 4 大隔离级别与 PostgreSQL 16 真实行为表

| 隔离级别 | 脏读 | 不可重复读 | 幻读 | PostgreSQL 16 真实特点与适用场景 |
| :--- | :---: | :---: | :---: | :--- |
| `READ UNCOMMITTED`（读未提交） | 标准允许 | 允许 | 允许 | **PostgreSQL 中直接等价于 `READ COMMITTED`，绝不会脏读！** |
| **`READ COMMITTED`（读已提交｜PG 默认）** | **绝不允许** | **可能发生** | **可能发生** | **每执行一条 SQL 语句**，都会重新拍一张最新已提交快照。吞吐极高，满足 95% 日常 Web 业务（配合行锁/原子更新防超卖）。 |
| **`REPEATABLE READ`（可重复读）** | **绝不允许** | **绝不允许** | **PG 也绝不允许！** | **整个事务开始（第一条查询）时拍一张冻结快照**，全程只认这张快照！适合财务对账、导出多表一致报表。若与另一事务同时改同一行，后者会收到标准错误码 **`SQLSTATE 40001`**（`SQLSTATE` 是 SQL 标准的 5 位机器错误码，比匹配英文报错文字更可靠）冲突报错，需应用层重试！ |
| `SERIALIZABLE`（可串行化） | **绝不允许** | **绝不允许** | **绝不允许** | 最高级别（通过 **SSI 可串行化快照隔离** 检测**写偏斜 Write Skew**——例如规定至少留 1 名值班医生，但两位医生同时看到有 2 人在岗并各自修改自己的排班表请假，合起来导致无人值班！），并发冲突重试率最高，仅用于极端金融核账。 |

### 3.3 MVCC（Multi-Version Concurrency Control，多版本并发控制）为什么这么神？

**0 基础核心疑问**：如果没有 MVCC，事务 A 在读一份 10 万行的报表（耗时 5 秒），难道这 5 秒内整个电商网站都不准新用户修改订单吗？太可怕了！

PostgreSQL 的 **MVCC（多版本并发控制）** 用一个极其优雅的思路实现了**“读不阻塞写，写不阻塞读”**：
- PostgreSQL 表的每一行数据背后，都藏着两个隐形系统列：**`xmin`**（创建这行数据的事务 ID）和 **`xmax`**（删除或更新这行数据的事务 ID，未删为 0）。
- 当事务 `#102` 执行 `UPDATE flash_products SET stock = 80 WHERE id = 1` 时，**PostgreSQL 根本不会原地把旧的 `100` 抹掉！** 而是：
  1. 给旧行（`stock=100`）盖上“过期戳” `xmax = 102`；
  2. 在堆表里**追加插入一行新版本**（`stock=80`，出生戳 `xmin = 102`）！
- 这时，如果事务 `#101`（`REPEATABLE READ`）在 `#102` 提交之前就已经拍好了快照，它看到旧行 `xmin <= 101` 且 `xmax = 102`（晚于自己），于是直接安心读旧版本 **`100`**，全程**完全不需要等 `#102` 释放锁**！

```mermaid
flowchart LR
    subgraph Heap["PostgreSQL 堆表同一逻辑行（id=1）的多版本共存"]
        V1["旧版本行 (Tuple v1)<br/>stock = 100<br/>xmin = 100 | xmax = 102 (已被 tx#102 标记过期)"]
        V2["新版本行 (Tuple v2)<br/>stock = 80<br/>xmin = 102 | xmax = 0 (最新生效版本)"]
    end
    T1["事务 #101 (REPEATABLE READ)<br/>快照截止于 tx#101"] -->|"忽略 tx#102 的改动，读旧版本！"| V1
    T3["事务 #103 (新启动的查询)<br/>快照包含已提交的 tx#102"] -->|"跳过已过期旧行，读新版本！"| V2
```

> **知识点完美闭环串联 `M04-L03`！**  
> 既然 PostgreSQL 每次 `UPDATE` 都在追加新行、留下一堆旧版本“死行（Dead Tuples）”，那磁盘岂不是越用越大？  
> **没错！** 这就是上一课 `M04-L03` 里反复出现的 **`VACUUM`（以及后台自动运行的 `Autovacuum`）**存在的根本原因——专门定期把“再也没有任何活跃事务需要看到的死行”清理回收，并更新可见性映射（VM）！

#### 双生态必考对照：PostgreSQL 16 vs MySQL 8.0（InnoDB）

| 对比维度 | PostgreSQL 16 | MySQL 8.0（InnoDB） |
| :--- | :--- | :--- |
| **默认隔离级别** | **`READ COMMITTED`** | **`REPEATABLE READ`** |
| **MVCC 历史版本存放处** | 直接存在主表堆页（Heap）中，靠 **`Autovacuum`** 回收死行 | 存放在独立的 **`Undo Log`（回滚日志）** 链中，靠 Purge 线程清理 |
| **`REPEATABLE READ` 下防幻读机制** | 基于纯 MVCC 快照隔离（Snapshot Isolation），无间隙锁；并发写冲突直接抛 `40001` 序列化错误 | 靠 **临键锁（Next-Key Lock = 行锁 + 间隙锁 Gap Lock）** 锁住索引区间防插入，死锁形态更复杂 |

---

## 4. 并发超卖复现与悲观锁 vs 乐观锁选型（L3）

### 4.1 为什么“先查后改”必超卖？三大修复武器怎么选？

当最后仅剩 `1` 件商品，买家 A 和买家 B 在同一毫秒并发执行 `SELECT stock`（都读到 `1`），接着各自在 Python 代码里判断 `if stock >= 1:` 然后发 `UPDATE stock = stock - 1`——两次扣减都会成功，最终库存变成 **`-1`**！这在并发理论里叫**更新丢失 / 检查与使用竞态（TOCTOU，Time-of-Check to Time-of-Use——检查库存的那一刻和扣减库存的那一刻之间存在时间缝隙，被别人插队改掉了数据）**。

工业界有 **3 种标准防超卖武器**，记住各自的战场定位：

| 武器 | SQL 核心写法 | 适用场景 | 优点与代价 |
| :--- | :--- | :--- | :--- |
| **1. 悲观行锁（Pessimistic Lock）** | `SELECT stock FROM t WHERE id = 1 FOR UPDATE;` | **高冲突热点写**（如限量秒杀、扣减同一账户余额、多步复杂校验后再更新） | 先锁住该行强制排队，绝不白干活重试；代价是持有锁期间其他请求需等待（**事务必须极短！**）。<br>*衍生利器*：`FOR UPDATE NOWAIT`（抢不到锁立刻报错不干等）、`FOR UPDATE SKIP LOCKED`（跳过已被别人锁住的行，做数据库任务队列的神器！）。 |
| **2. 乐观锁（Optimistic Lock / CAS，Compare-And-Swap 比较并交换）** | `UPDATE t SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = %s AND stock >= 1;` | **读多写少、低冲突场景**（如后台编辑商品资料、修改文章防覆盖） | 读取完全不加锁，更新时把旧版本号作为“比较条件”原子交换新版本，并发读吞吐极高；若 `rowcount == 0` 说明别人先改过了，可提醒刷新或有限次重试。**高冲突秒杀下大量请求反复碰撞失败，效率反而低于悲观锁！** |
| **3. 单条原子条件更新（最简洁！）** | `UPDATE t SET stock = stock - 1 WHERE id = 1 AND stock >= 1 RETURNING stock;` | **纯扣减库存/余额、无需复杂多表前置读取** | 一条 SQL 直接在数据库引擎行锁内完成“检查 + 扣减”，零额外往返 RTT、无长锁等待，极速且零超卖！ |

### 4.2 Demo 1 实战：双连接超卖至 `-1`、悲观锁/乐观锁修复与 MVCC 对比

完整阅读 `demos/M04/L04/oversell_reproduce.py`（无任何省略）：

```python
# 文件路径：demos/M04/L04/oversell_reproduce.py
"""
M04-L04 核心 L3 Demo 1：双连接并发超卖复现、悲观锁/乐观锁修复与 MVCC 隔离级别对比

实验设计（4 个硬核并发一致性实验，全部直连真实 PostgreSQL 16 执行）：
  1. 实验 1（触目惊心：无锁“先查后改”并发超卖至 -1！）：
     最后仅剩 1 件限量显卡，买家 A 和买家 B 并发读到 stock=1 后各自扣减 1，
     双方都以为抢购成功，数据库库存跌穿成 -1！
  2. 实验 2（解法一：悲观行锁 `SELECT ... FOR UPDATE`）：
     买家 A 先抢到排他行锁，买家 B 被阻塞等待；A 提交后库存变为 0，
     B 被唤醒并读到最新已提交值 stock=0，优雅失败，最终库存精准停在 0！
  3. 实验 3（解法二：乐观锁版本号 CAS `WHERE id=1 AND version=1 AND stock>=1`）：
     不加读锁，双方同时读到 version=1 后各自发起原子条件更新；
     只有先到的 1 人影响行数 rowcount=1 成功，另 1 人影响行数 rowcount=0 检测到冲突失败！
  4. 实验 4（MVCC 快照透视：`READ COMMITTED` vs `REPEATABLE READ`）：
     同一事务内连续读两次库存，中途由另一事务提交修改：
     - READ COMMITTED（PG 默认）：两次读到不同值（100 -> 80，不可重复读）；
     - REPEATABLE READ：两次始终读到同一事务快照值（100 -> 100，可重复读）。

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节数据库：
      docker compose -f .\\demos\\M04\\L04\\docker-compose.yml up -d
  运行全部 4 组并发实验（已装 psycopg 自动直连；未装时自动切 Docker psql 双会话模式）：
      python .\\demos\\M04\\L04\\oversell_reproduce.py
"""

from __future__ import annotations

import argparse
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

DEFAULT_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15434/tx_lab"
COMPOSE_FILE = Path("demos") / "M04" / "L04" / "docker-compose.yml"

SCHEMA_SQL = """
DROP TABLE IF EXISTS flash_products CASCADE;
CREATE TABLE flash_products (
    id      INTEGER PRIMARY KEY,
    name    VARCHAR(60) NOT NULL,
    stock   INTEGER     NOT NULL,
    version INTEGER     NOT NULL DEFAULT 1
);
INSERT INTO flash_products (id, name, stock, version)
VALUES (1, '限量版 RTX 显卡', 1, 1);
"""


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


def _try_import_psycopg() -> Any | None:
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 psycopg v3 多线程双连接实现（强烈推荐阅读！）
# ==============================================================================


def _pg_reset(psycopg: Any, dsn: str, stock: int = 1) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
            cur.execute("UPDATE flash_products SET stock = %s, version = 1 WHERE id = 1", (stock,))


def _pg_read_state(psycopg: Any, dsn: str) -> tuple[int, int]:
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT stock, version FROM flash_products WHERE id = 1")
            row = cur.fetchone()
            return int(row[0]), int(row[1])


def run_psycopg_demos(psycopg: Any, dsn: str) -> None:
    # ------------------------------------------------------------------
    # 实验 1：无锁并发超卖至 -1
    # ------------------------------------------------------------------
    section("实验 1（触目惊心）：无锁“先查后改” —— 双连接同时抢最后 1 件库存，超卖至 -1！")
    _pg_reset(psycopg, dsn, stock=1)
    barrier = threading.Barrier(2)

    def naive_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT stock FROM flash_products WHERE id = 1")
                stock = int(cur.fetchone()[0])
                print(f"  [{buyer}] 读到库存 stock = {stock}")
                # 等待两位买家都读完 stock=1，精准放大并发竞态窗口！
                barrier.wait()
                if stock >= 1:
                    time.sleep(0.15)
                    cur.execute("UPDATE flash_products SET stock = stock - 1 WHERE id = 1")
                    conn.commit()
                    return f"[{buyer}] 抢购成功！(扣减了 1 件)"
                conn.rollback()
                return f"[{buyer}] 库存不足，抢购失败。"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(naive_buy, "买家 A")
        f2 = pool.submit(naive_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, _ = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终库存 stock = {final_stock}  <-- [严重事故！仅 1 件库存卖出了 2 件，跌穿为 -1！]")

    # ------------------------------------------------------------------
    # 实验 2：悲观行锁 SELECT ... FOR UPDATE 修复超卖
    # ------------------------------------------------------------------
    section("实验 2（解法一：悲观行锁）：SELECT ... FOR UPDATE 排队串行扣减，彻底零超卖！")
    _pg_reset(psycopg, dsn, stock=1)
    start_gate = threading.Barrier(2)

    def pessimistic_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                start_gate.wait()
                t0 = time.perf_counter()
                # FOR UPDATE 对 id=1 这一行加上排他行锁，另一连接必须阻塞等待直到本事务提交/回滚！
                cur.execute("SELECT stock FROM flash_products WHERE id = 1 FOR UPDATE")
                wait_ms = (time.perf_counter() - t0) * 1000
                stock = int(cur.fetchone()[0])
                print(f"  [{buyer}] 拿到行锁（等待 {wait_ms:.0f} ms），看到最新库存 stock = {stock}")
                if stock >= 1:
                    time.sleep(0.25)  # 模拟扣款与创建订单耗时
                    cur.execute("UPDATE flash_products SET stock = stock - 1 WHERE id = 1")
                    conn.commit()
                    return f"[{buyer}] 抢购成功并释放行锁！"
                conn.rollback()
                return f"[{buyer}] 看到 stock=0，优雅失败（无超卖）。"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(pessimistic_buy, "买家 A")
        f2 = pool.submit(pessimistic_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, _ = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终库存 stock = {final_stock}（精准为 0，1 胜 1 败，绝对零超卖！）")

    # ------------------------------------------------------------------
    # 实验 3：乐观锁（版本号 CAS）无读锁防超卖
    # ------------------------------------------------------------------
    section("实验 3（解法二：乐观锁 CAS）：不加读锁，靠 WHERE version = old_ver 原子比对防超卖！")
    _pg_reset(psycopg, dsn, stock=1)
    read_barrier = threading.Barrier(2)

    def optimistic_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT stock, version FROM flash_products WHERE id = 1")
                stock, ver = cur.fetchone()
                print(f"  [{buyer}] 无锁读到 stock = {stock}, version = {ver}")
                read_barrier.wait()
                if stock < 1:
                    conn.rollback()
                    return f"[{buyer}] 库存不足。"

                cur.execute(
                    """
                    UPDATE flash_products
                    SET stock = stock - 1, version = version + 1
                    WHERE id = 1 AND version = %s AND stock >= 1
                    """,
                    (ver,),
                )
                affected = cur.rowcount
                conn.commit()
                if affected == 1:
                    return f"[{buyer}] CAS 更新成功（rowcount=1，版本号升至 {ver + 1}）！"
                return f"[{buyer}] 乐观锁冲突失败（rowcount=0，数据已被他人抢先改写）！"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(optimistic_buy, "买家 A")
        f2 = pool.submit(optimistic_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, final_ver = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终状态：stock = {final_stock}, version = {final_ver}（精准防超卖！）")

    # ------------------------------------------------------------------
    # 实验 4：MVCC 快照对比（READ COMMITTED vs REPEATABLE READ）
    # ------------------------------------------------------------------
    section("实验 4（L3 底层透视）：PostgreSQL READ COMMITTED vs REPEATABLE READ MVCC 行为对比")
    for iso_level in ("READ COMMITTED", "REPEATABLE READ"):
        _pg_reset(psycopg, dsn, stock=100)
        tx1 = psycopg.connect(dsn)
        tx2 = psycopg.connect(dsn)
        try:
            with tx1.cursor() as c1, tx2.cursor() as c2:
                c1.execute(f"SET TRANSACTION ISOLATION LEVEL {iso_level}")
                c1.execute("SELECT stock FROM flash_products WHERE id = 1")
                first_read = int(c1.fetchone()[0])

                # 事务 2 并发将库存从 100 改为 80 并立即提交！
                c2.execute("UPDATE flash_products SET stock = 80 WHERE id = 1")
                tx2.commit()

                # 事务 1 在【同一个事务内】再次读取库存
                c1.execute("SELECT stock FROM flash_products WHERE id = 1")
                second_read = int(c1.fetchone()[0])
                tx1.commit()

            phenomenon = (
                "发生【不可重复读】（每条语句取新快照）"
                if first_read != second_read
                else "实现【可重复读】（全程锁定事务启动瞬间的一致 MVCC 快照！）"
            )
            print(
                f"  [{iso_level:<15}] 事务 1 第 1 次读 = {first_read} -> 事务 2 提交改为 80 -> "
                f"事务 1 第 2 次读 = {second_read} | {phenomenon}"
            )
        finally:
            tx1.close()
            tx2.close()


# ==============================================================================
# 模式 B：零 Python 第三方依赖兜底 —— 编排两个真实容器内 psql 并发连接执行完全相同 SQL！
# ==============================================================================


def _run_psql(sql: str) -> str:
    cmd = [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "exec",
        "-T",
        "postgres",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-At",
        "-U",
        "pyexpert",
        "-d",
        "tx_lab",
    ]
    res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "psql 执行失败")
    return res.stdout.strip()


def run_docker_psql_demos() -> None:
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请在仓库根目录执行。")

    # 实验 1：无锁并发超卖至 -1
    section("实验 1（触目惊心）：无锁“先查后改” —— 双连接同时抢最后 1 件库存，超卖至 -1！")
    _run_psql(SCHEMA_SQL)
    naive_sql = """
    BEGIN;
    DO $$
    DECLARE v_stock INT;
    BEGIN
        SELECT stock INTO v_stock FROM flash_products WHERE id = 1;
        RAISE NOTICE '读到库存 stock = %', v_stock;
        PERFORM pg_sleep(0.35);
        IF v_stock >= 1 THEN
            UPDATE flash_products SET stock = stock - 1 WHERE id = 1;
            RAISE NOTICE '抢购成功！(扣减了 1 件)';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", naive_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", naive_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终库存 stock = {final_state}  <-- [严重事故！仅 1 件库存卖出了 2 件，跌穿为 -1！]")

    # 实验 2：悲观行锁 SELECT ... FOR UPDATE
    section("实验 2（解法一：悲观行锁）：SELECT ... FOR UPDATE 排队串行扣减，彻底零超卖！")
    _run_psql(SCHEMA_SQL)
    pess_sql = """
    BEGIN;
    DO $$
    DECLARE v_stock INT;
    BEGIN
        SELECT stock INTO v_stock FROM flash_products WHERE id = 1 FOR UPDATE;
        RAISE NOTICE '拿到行锁，看到最新库存 stock = %', v_stock;
        IF v_stock >= 1 THEN
            PERFORM pg_sleep(0.35);
            UPDATE flash_products SET stock = stock - 1 WHERE id = 1;
            RAISE NOTICE '抢购成功并即将释放行锁！';
        ELSE
            RAISE NOTICE '看到 stock=0，优雅失败（无超卖）。';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", pess_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", pess_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终库存 stock = {final_state}（精准为 0，1 胜 1 败，绝对零超卖！）")

    # 实验 3：乐观锁版本号 CAS
    section("实验 3（解法二：乐观锁 CAS）：不加读锁，靠 WHERE version = old_ver 原子比对防超卖！")
    _run_psql(SCHEMA_SQL)
    opt_sql = """
    BEGIN;
    DO $$
    DECLARE
        v_stock INT;
        v_ver   INT;
        v_rows  INT;
    BEGIN
        SELECT stock, version INTO v_stock, v_ver FROM flash_products WHERE id = 1;
        RAISE NOTICE '无锁读到 stock = %, version = %', v_stock, v_ver;
        PERFORM pg_sleep(0.35);
        UPDATE flash_products
        SET stock = stock - 1, version = version + 1
        WHERE id = 1 AND version = v_ver AND stock >= 1;
        GET DIAGNOSTICS v_rows = ROW_COUNT;
        IF v_rows = 1 THEN
            RAISE NOTICE 'CAS 更新成功（rowcount=1，版本号升至 %）！', v_ver + 1;
        ELSE
            RAISE NOTICE '乐观锁冲突失败（rowcount=0，数据已被他人抢先改写）！';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", opt_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", opt_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock || ', version=' || version FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终状态：stock = {final_state}（精准防超卖！）")

    # 实验 4：MVCC 快照对比（READ COMMITTED vs REPEATABLE READ）
    section("实验 4（L3 底层透视）：PostgreSQL READ COMMITTED vs REPEATABLE READ MVCC 行为对比")
    for iso_level in ("READ COMMITTED", "REPEATABLE READ"):
        _run_psql(SCHEMA_SQL + "UPDATE flash_products SET stock = 100 WHERE id = 1;")
        tx1_sql = f"""
        BEGIN TRANSACTION ISOLATION LEVEL {iso_level};
        SELECT stock FROM flash_products WHERE id = 1;
        SELECT pg_sleep(0.5);
        SELECT stock FROM flash_products WHERE id = 1;
        COMMIT;
        """
        tx2_sql = """
        SELECT pg_sleep(0.2);
        UPDATE flash_products SET stock = 80 WHERE id = 1;
        """
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_run_psql, tx1_sql)
            f2 = pool.submit(_run_psql, tx2_sql)
            out1 = f1.result()
            f2.result()
        nums = [line for line in out1.splitlines() if line.isdigit()]
        first_read, second_read = int(nums[0]), int(nums[-1])
        phenomenon = (
            "发生【不可重复读】（每条语句取新快照）"
            if first_read != second_read
            else "实现【可重复读】（全程锁定事务启动瞬间的一致 MVCC 快照！）"
        )
        print(
            f"  [{iso_level:<15}] 事务 1 第 1 次读 = {first_read} -> 事务 2 提交改为 80 -> "
            f"事务 1 第 2 次读 = {second_read} | {phenomenon}"
        )


def _run_psql_with_notices(label: str, sql: str) -> str:
    cmd = [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "exec",
        "-T",
        "postgres",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-q",
        "-U",
        "pyexpert",
        "-d",
        "tx_lab",
    ]
    res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
    lines = []
    for line in res.stderr.splitlines():
        if "NOTICE:" in line:
            msg = line.split("NOTICE:", 1)[1].strip()
            lines.append(f"  [{label}] {msg}")
    return "\n".join(lines) if lines else f"  [{label}] {res.stderr.strip()}"


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L04 并发超卖、悲观锁/乐观锁与 MVCC 实证")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument("--via-docker", action="store_true", help="强制使用容器内双 psql 会话执行")
    args = parser.parse_args()

    psycopg = None if args.via_docker else _try_import_psycopg()
    if psycopg is not None:
        print("[连接模式] 使用 psycopg v3 直连真实 Docker PostgreSQL 16")
        run_psycopg_demos(psycopg, args.dsn)
    else:
        print("[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）")
        run_docker_psql_demos()

    print("\n[全部 4 组并发一致性实证实验完成]")


if __name__ == "__main__":
    main()
```

> **代码细节顺手科普（拆掉并发测试的“同步器”）**：
> - **`threading.Barrier(2)`（线程栅栏 / 发令枪）**：当 2 个并发线程都调用 `barrier.wait()` 抵达集合点后，栅栏才瞬间同时放行——专门用来 100% 稳定复现竞态条件与死锁，不靠碰运气！
> - **模式 B 中的 `DO $$ ... END $$;` 与 `pg_sleep()`**：PostgreSQL 内置的过程语言（PL/pgSQL）匿名代码块，允许在单个 SQL 脚本里写局部变量（`DECLARE v_stock INT`）、`IF` 判断、`RAISE NOTICE` 打印提示与 `pg_sleep(0.35)` 人为拉长并发窗口，从而在不装任何第三方 Python 包的情况下也能在真实 PostgreSQL 16 里 100% 复现全部实验！

#### 运行 Demo 1

```powershell
python .\demos\M04\L04\oversell_reproduce.py
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）

==========================================================================
 实验 1（触目惊心）：无锁“先查后改” —— 双连接同时抢最后 1 件库存，超卖至 -1！
==========================================================================
  [买家 A] 读到库存 stock = 1
  [买家 A] 抢购成功！(扣减了 1 件)
  [买家 B] 读到库存 stock = 1
  [买家 B] 抢购成功！(扣减了 1 件)
  >>> 数据库最终库存 stock = -1  <-- [严重事故！仅 1 件库存卖出了 2 件，跌穿为 -1！]

==========================================================================
 实验 2（解法一：悲观行锁）：SELECT ... FOR UPDATE 排队串行扣减，彻底零超卖！
==========================================================================
  [买家 A] 拿到行锁，看到最新库存 stock = 1
  [买家 A] 抢购成功并即将释放行锁！
  [买家 B] 拿到行锁，看到最新库存 stock = 0
  [买家 B] 看到 stock=0，优雅失败（无超卖）。
  >>> 数据库最终库存 stock = 0（精准为 0，1 胜 1 败，绝对零超卖！）

==========================================================================
 实验 3（解法二：乐观锁 CAS）：不加读锁，靠 WHERE version = old_ver 原子比对防超卖！
==========================================================================
  [买家 A] 无锁读到 stock = 1, version = 1
  [买家 A] 乐观锁冲突失败（rowcount=0，数据已被他人抢先改写）！
  [买家 B] 无锁读到 stock = 1, version = 1
  [买家 B] CAS 更新成功（rowcount=1，版本号升至 2）！
  >>> 数据库最终状态：stock = 0, version=2（精准防超卖！）

==========================================================================
 实验 4（L3 底层透视）：PostgreSQL READ COMMITTED vs REPEATABLE READ MVCC 行为对比
==========================================================================
  [READ COMMITTED ] 事务 1 第 1 次读 = 100 -> 事务 2 提交改为 80 -> 事务 1 第 2 次读 = 80 | 发生【不可重复读】（每条语句取新快照）
  [REPEATABLE READ] 事务 1 第 1 次读 = 100 -> 事务 2 提交改为 80 -> 事务 1 第 2 次读 = 100 | 实现【可重复读】（全程锁定事务启动瞬间的一致 MVCC 快照！）

[全部 4 组并发一致性实证实验完成]
```

---

## 5. 死锁（Deadlock）的成因、实测复现与 4 条根治铁律（L3）

### 5.1 死锁到底是怎么发生的？

**死锁（Deadlock）** 是两个（或多个）并发事务互相握着对方想要的锁、谁也不肯放手而形成的**永久僵局**。计算机科学中产生死锁必须同时满足 **4 个必要条件**：① 资源**互斥**；② **占有且等待**；③ 锁**不可强行剥夺**；④ **循环等待（成环）**——只要打破其中任意 1 条，死锁在数学上就绝不可能发生！

```mermaid
flowchart LR
    TxA["事务 A (Alice -> Bob)"] -->|"已持有排他行锁"| Row1["账户 #1 (Alice)"]
    TxB["事务 B (Bob -> Alice)"] -->|"已持有排他行锁"| Row2["账户 #2 (Bob)"]
    TxA -.->|"正在苦等锁 #2 ..."| Row2
    TxB -.->|"正在苦等锁 #1 ..."| Row1
```

PostgreSQL 内部有一位“死锁检测交警”：每当某个事务等锁超过 **`deadlock_timeout`**（生产默认 `1 秒`，本节调为 `500 ms`），交警就会把所有等待关系画成一张图——一旦发现成环（`A 等 B、B 等 A`），就**果断牺牲并自动回滚其中一方**，抛出 **`DeadlockDetected`（标准错误码 `SQLSTATE 40P01`）**，从而让另一方顺利逃生！

### 5.2 资深后端防死锁 4 条铁律

1. **铁律 1（最根本！打破循环等待）：按固定全局顺序加锁！**  
   只要事务涉及多行加锁（例如双向转账、批量扣减购物车里多个商品库存），**永远先对所有目标主键 ID 升序排序（`ORDER BY id ASC FOR UPDATE`）**！所有人都按 `#1 → #2 → #5` 的顺序依次拿锁，数学上**绝对不可能成环**！
2. **铁律 2（最常踩！）：事务粒度极短，绝不在数据库事务内调用外部 HTTP / 发邮件 / 调支付网关！**  
   如果你锁住了商品库存行，然后在 `COMMIT` 之前发了一个耗时 3 秒的第三方 HTTP 请求——这 3 秒内成百上千个用户全堵在这把行锁后面，不仅死锁概率暴增，还会瞬间耗光数据库连接池！
3. **铁律 3：给锁等待和查询设超时护栏**：  
   配置 `SET LOCAL lock_timeout = '3s'` 与 `statement_timeout`，宁可快速失败提示重试，绝不无限死等拖垮进程。
4. **铁律 4：应用层做好 `40P01` / `40001` 幂等重试**：  
   在极其复杂的并发场景下，即使尽量有序加锁，偶发死锁或 `REPEATABLE READ` 序列化冲突（`SQLSTATE 40001`）仍可能发生——对纯事务块捕获这两类可重试错误码，做 2~3 次带随机退避（抖动）的自动重试即可优雅自愈！

### 5.3 Demo 2 实战：亲手触发 PostgreSQL 真实死锁并用升序锁根治

完整阅读 `demos/M04/L04/deadlock_lab.py`（无任何省略）：

```python
# 文件路径：demos/M04/L04/deadlock_lab.py
"""
M04-L04 核心 L3 Demo 2：交叉加锁制造 PostgreSQL 真实死锁（DeadlockDetected）与有序加锁根治方案

实验设计（2 组直击并发灵魂的真实 PostgreSQL 16 实证）：
  1. 实验 1（死锁复现 -> 真实触发 `SQLSTATE 40P01: deadlock detected`）：
     账户 #1（Alice，余额 1000）与账户 #2（Bob，余额 1000）同时互相转账：
     - 事务 A（Alice -> Bob 转 100）：先锁 #1，停 0.25s，再请求锁 #2；
     - 事务 B（Bob -> Alice 转 200）：先锁 #2，停 0.25s，再请求锁 #1；
     双方互不相让陷入循环等待！约 500ms（deadlock_timeout）后，PostgreSQL 死锁检测器精准介入，
     强行回滚其中一方并抛出 `DeadlockDetected`（SQLSTATE 40P01），另一方解除阻塞顺利提交！
  2. 实验 2（死锁根治铁律：按资源主键 ID 升序统一加锁顺序）：
     无论谁给谁转账，所有事务永远先锁 `min(from_id, to_id)`（#1），再锁 `max(from_id, to_id)`（#2）！
     彻底打破“循环等待”必要条件，双并发转账 0 死锁，最终余额精确守恒（Alice=1100, Bob=900, 总额=2000）！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 PostgreSQL 16：
      docker compose -f .\\demos\\M04\\L04\\docker-compose.yml up -d
  运行死锁复现与规避实验：
      python .\\demos\\M04\\L04\\deadlock_lab.py
"""

from __future__ import annotations

import argparse
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

DEFAULT_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15434/tx_lab"
COMPOSE_FILE = Path("demos") / "M04" / "L04" / "docker-compose.yml"

SCHEMA_SQL = """
DROP TABLE IF EXISTS bank_accounts CASCADE;
CREATE TABLE bank_accounts (
    id      INTEGER PRIMARY KEY,
    owner   VARCHAR(40)    NOT NULL,
    balance NUMERIC(10, 2) NOT NULL CHECK (balance >= 0)
);
INSERT INTO bank_accounts (id, owner, balance) VALUES
    (1, 'Alice', 1000.00),
    (2, 'Bob',   1000.00);
"""


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


def _try_import_psycopg() -> Any | None:
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 psycopg v3 实现
# ==============================================================================


def run_psycopg_deadlock_lab(psycopg: Any, dsn: str) -> None:
    def reset_accounts() -> None:
        with psycopg.connect(dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)

    def read_balances() -> list[tuple[int, str, str]]:
        with psycopg.connect(dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, owner, balance::text FROM bank_accounts ORDER BY id")
                return [(int(r[0]), str(r[1]), str(r[2])) for r in cur.fetchall()]

    # 实验 1：交叉加锁 -> 必现真实死锁！
    section("实验 1（制造真实死锁）：Tx A 锁 #1->#2 与 Tx B 锁 #2->#1 交叉等待触发 DeadlockDetected！")
    reset_accounts()
    barrier = threading.Barrier(2)

    def unsafe_transfer(name: str, from_id: int, to_id: int, amount: float) -> str:
        with psycopg.connect(dsn) as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT balance FROM bank_accounts WHERE id = %s FOR UPDATE", (from_id,))
                    print(f"  [{name}] 已锁住转出账户 #{from_id}")
                    barrier.wait()  # 确保双方都已拿住第一把锁，再同时去抢对方的锁！
                    cur.execute("SELECT balance FROM bank_accounts WHERE id = %s FOR UPDATE", (to_id,))
                    cur.execute("UPDATE bank_accounts SET balance = balance - %s WHERE id = %s", (amount, from_id))
                    cur.execute("UPDATE bank_accounts SET balance = balance + %s WHERE id = %s", (amount, to_id))
                conn.commit()
                return f"  [{name}] 幸运逃生！转账 {amount:.0f} 元提交成功。"
            except psycopg.errors.DeadlockDetected as exc:
                conn.rollback()
                first_line = str(exc).splitlines()[0]
                return f"  [{name}] 触发 PostgreSQL 真实死锁并自动回滚 -> DeadlockDetected: {first_line}"

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(unsafe_transfer, "事务 A (Alice->Bob)", 1, 2, 100.0)
        f2 = pool.submit(unsafe_transfer, "事务 B (Bob->Alice)", 2, 1, 200.0)
        print(f1.result())
        print(f2.result())
    print(f"  >>> 死锁检测与仲裁耗时：{(time.perf_counter() - t0) * 1000:.0f} ms | 当前余额：{read_balances()}")

    # 实验 2：统一按主键 ID 升序加锁 -> 彻底根治死锁！
    section("实验 2（根治死锁铁律）：所有事务统一按主键 ID 升序（先 #1 后 #2）加锁，零死锁！")
    reset_accounts()
    start_gate = threading.Barrier(2)

    def safe_transfer(name: str, from_id: int, to_id: int, amount: float) -> str:
        # 铁律：永远按固定全局顺序（主键升序）依次加锁，彻底消灭循环等待环！
        first_lock, second_lock = sorted((from_id, to_id))
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                start_gate.wait()
                cur.execute(
                    "SELECT id, balance FROM bank_accounts WHERE id IN (%s, %s) ORDER BY id ASC FOR UPDATE",
                    (first_lock, second_lock),
                )
                cur.execute("UPDATE bank_accounts SET balance = balance - %s WHERE id = %s", (amount, from_id))
                cur.execute("UPDATE bank_accounts SET balance = balance + %s WHERE id = %s", (amount, to_id))
            conn.commit()
        return f"  [{name}] 按升序锁 (#{first_lock} -> #{second_lock}) 转账 {amount:.0f} 元成功！"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(safe_transfer, "事务 A (Alice->Bob)", 1, 2, 100.0)
        f2 = pool.submit(safe_transfer, "事务 B (Bob->Alice)", 2, 1, 200.0)
        print(f1.result())
        print(f2.result())
    print(f"  >>> 最终账户余额（Alice 应为 1100.00，Bob 应为 900.00，总额守恒 2000.00）：{read_balances()}")


# ==============================================================================
# 模式 B：零 Python 第三方依赖兜底 —— 容器内双 psql 会话触发真实 PostgreSQL 死锁！
# ==============================================================================


def _run_psql(sql: str) -> tuple[int, str, str]:
    cmd = [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "exec",
        "-T",
        "postgres",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-At",
        "-U",
        "pyexpert",
        "-d",
        "tx_lab",
    ]
    res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def run_docker_psql_deadlock_lab() -> None:
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请在仓库根目录执行。")

    # 实验 1：交叉加锁 -> 真实触发 PostgreSQL ERROR: deadlock detected
    section("实验 1（制造真实死锁）：Tx A 锁 #1->#2 与 Tx B 锁 #2->#1 交叉等待触发 DeadlockDetected！")
    _run_psql(SCHEMA_SQL)

    def run_unsafe(name: str, from_id: int, to_id: int, amount: int) -> str:
        sql = f"""
        BEGIN;
        SELECT balance FROM bank_accounts WHERE id = {from_id} FOR UPDATE;
        SELECT pg_sleep(0.3);
        SELECT balance FROM bank_accounts WHERE id = {to_id} FOR UPDATE;
        UPDATE bank_accounts SET balance = balance - {amount} WHERE id = {from_id};
        UPDATE bank_accounts SET balance = balance + {amount} WHERE id = {to_id};
        COMMIT;
        """
        rc, _, err = _run_psql(sql)
        if rc == 0:
            return f"  [{name}] 幸运逃生！转账 {amount} 元提交成功。"
        err_lines = [line.strip() for line in err.splitlines() if "ERROR:" in line or "DETAIL:" in line]
        return f"  [{name}] 触发 PostgreSQL 真实死锁并自动回滚 ->\n      " + "\n      ".join(err_lines)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_unsafe, "事务 A (Alice->Bob)", 1, 2, 100)
        f2 = pool.submit(run_unsafe, "事务 B (Bob->Alice)", 2, 1, 200)
        print(f1.result())
        print(f2.result())
    _, balances, _ = _run_psql("SELECT id || ':' || owner || '=' || balance FROM bank_accounts ORDER BY id;")
    print(f"  >>> 死锁检测与仲裁耗时：{(time.perf_counter() - t0) * 1000:.0f} ms | 当前余额：{balances.splitlines()}")

    # 实验 2：统一按主键升序加锁 -> 零死锁
    section("实验 2（根治死锁铁律）：所有事务统一按主键 ID 升序（先 #1 后 #2）加锁，零死锁！")
    _run_psql(SCHEMA_SQL)

    def run_safe(name: str, from_id: int, to_id: int, amount: int) -> str:
        first_id, second_id = sorted((from_id, to_id))
        sql = f"""
        BEGIN;
        SELECT id, balance FROM bank_accounts WHERE id IN ({first_id}, {second_id}) ORDER BY id ASC FOR UPDATE;
        SELECT pg_sleep(0.15);
        UPDATE bank_accounts SET balance = balance - {amount} WHERE id = {from_id};
        UPDATE bank_accounts SET balance = balance + {amount} WHERE id = {to_id};
        COMMIT;
        """
        rc, _, err = _run_psql(sql)
        if rc == 0:
            return f"  [{name}] 按升序锁 (#{first_id} -> #{second_id}) 转账 {amount} 元成功！"
        return f"  [{name}] 意外失败：{err}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_safe, "事务 A (Alice->Bob)", 1, 2, 100)
        f2 = pool.submit(run_safe, "事务 B (Bob->Alice)", 2, 1, 200)
        print(f1.result())
        print(f2.result())
    _, balances, _ = _run_psql("SELECT id || ':' || owner || '=' || balance FROM bank_accounts ORDER BY id;")
    print(f"  >>> 最终账户余额（Alice=1100.00, Bob=900.00，总额守恒 2000.00）：{balances.splitlines()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L04 PostgreSQL 真实死锁制造与有序加锁规避实验")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument("--via-docker", action="store_true", help="强制使用容器内双 psql 会话执行")
    args = parser.parse_args()

    psycopg = None if args.via_docker else _try_import_psycopg()
    if psycopg is not None:
        print("[连接模式] 使用 psycopg v3 直连真实 Docker PostgreSQL 16")
        run_psycopg_deadlock_lab(psycopg, args.dsn)
    else:
        print("[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）")
        run_docker_psql_deadlock_lab()

    print("\n[全部 2 组死锁复现与规避实验完成]")


if __name__ == "__main__":
    main()
```

#### 运行 Demo 2

```powershell
python .\demos\M04\L04\deadlock_lab.py
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）

==========================================================================
 实验 1（制造真实死锁）：Tx A 锁 #1->#2 与 Tx B 锁 #2->#1 交叉等待触发 DeadlockDetected！
==========================================================================
  [事务 A (Alice->Bob)] 幸运逃生！转账 100 元提交成功。
  [事务 B (Bob->Alice)] 触发 PostgreSQL 真实死锁并自动回滚 ->
      ERROR:  deadlock detected
      DETAIL:  Process 327 waits for ShareLock on transaction 759; blocked by process 326.
  >>> 死锁检测与仲裁耗时：1148 ms | 当前余额：['1:Alice=900.00', '2:Bob=1100.00']

==========================================================================
 实验 2（根治死锁铁律）：所有事务统一按主键 ID 升序（先 #1 后 #2）加锁，零死锁！
==========================================================================
  [事务 A (Alice->Bob)] 按升序锁 (#1 -> #2) 转账 100 元成功！
  [事务 B (Bob->Alice)] 按升序锁 (#1 -> #2) 转账 200 元成功！
  >>> 最终账户余额（Alice=1100.00, Bob=900.00，总额守恒 2000.00）：['1:Alice=1100.00', '2:Bob=900.00']

[全部 2 组死锁复现与规避实验完成]
```

> **顺手学会看线上锁排查神器 & 读懂 `ShareLock on transaction`**：
> - 为什么死锁日志里写的是 `waits for ShareLock on transaction 759` 而不是“等待行锁”？因为在 PostgreSQL 底层，事务 B 请求已被事务 A 锁住的行时，实际做法是**挂在事务 A 的事务 ID（`transaction 759`）上等待它结束（提交或回滚）**，这是 PostgreSQL 极有特色的锁等待机制！
> - 查看服务端完整死锁取证日志：
>   ```powershell
>   docker compose -f .\demos\M04\L04\docker-compose.yml logs --tail 30 postgres
>   ```
> - 生产环境实时揪出“是谁占着锁把别人卡死了”，直接查系统视图 **`pg_stat_activity`**：
>   ```sql
>   SELECT pid, state, wait_event_type, wait_event, query
>   FROM pg_stat_activity
>   WHERE datname = 'tx_lab' AND state <> 'idle';
>   ```

---

## 6. Windows 11 与 PostgreSQL 生产并发踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 线上接口突然大批超时，查 `pg_stat_activity` 满屏 **`idle in transaction`**（事务中空闲）！ | 某段代码 `BEGIN` 锁了行之后，在事务里调用了一个外部慢 HTTP 接口（或忘记 `commit()/rollback()` 直接挂着连接）！ | ① 严禁在数据库事务内做任何网络 I/O（外部 HTTP/发 MQ）；② 用 `with conn:` 上下文管理器保证离开自动提交或回滚；③ PG 参数配置 `idle_in_transaction_session_timeout = '30s'` 自动强杀幽灵长事务！ |
| **坑 2** | 切到 `REPEATABLE READ` 后，两个并发事务同时修改同一行，第二个事务突然报错：`ERROR: could not serialize access due to concurrent update`（`SQLSTATE 40001`）！ | 这是 PostgreSQL `REPEATABLE READ` 的**刻意防更新丢失保护机制**（First-Committer-Wins：既然你基于旧快照做决策，而别人已经先提交改掉了该行，PG 直接拒绝覆盖！）。 | 绝不是 Bug！凡是使用 `REPEATABLE READ` / `SERIALIZABLE` 做写操作，**必须在应用层捕获 `40001` 并重试整个事务块**！ |
| **坑 3** | 查明明只改了一行，为什么却锁了一大片甚至整张表？ | `SELECT ... FOR UPDATE` 或 `UPDATE` 的 `WHERE` 条件列**没有建索引**，PostgreSQL 走全表扫描逐行加锁检查，导致锁冲突范围急剧扩大！ | **铁律**：所有加行锁的 `WHERE` 过滤列，必须配合 `M04-L03` 建立高效索引！ |
| **坑 4** | 运行 `oversell_reproduce.py` 报错无法连接 `15434` 或 `docker compose exec` 失败 | 本节独立容器未启动，或还在跑着上一课的容器。 | 先运行 `docker compose -f .\demos\M04\L04\docker-compose.yml up -d` 并确认 `ps` 显示 `(healthy)`。 |

#### 学完后清理实验容器

```powershell
docker compose -f .\demos\M04\L04\docker-compose.yml down -v
```

---

## 7. 分层练习、参考答案与自测 DoD

### 7.1 基础巩固题（3 题）

**题 1（隔离级别行为预测）**：  
账户余额初始为 `500`。事务 A 开启事务并执行第 1 次 `SELECT balance` 得到 `500`；此时事务 B 将余额更新为 `800` 并 `COMMIT`；随后事务 A 在同一事务内执行第 2 次 `SELECT balance`：
1. 若事务 A 是 PostgreSQL 默认隔离级别（`READ COMMITTED`），第 2 次读到多少？这叫什么现象？
2. 若事务 A 显式指定了 `REPEATABLE READ`，第 2 次读到多少？此时如果事务 A 接着尝试执行 `UPDATE accounts SET balance = balance - 100`，PostgreSQL 会怎么做？

**题 2（悲观锁 vs 乐观锁架构选型）**：  
请为下面 3 个业务场景选出最合适的并发控制策略（从“悲观行锁 `FOR UPDATE` / 乐观锁版本号 CAS / 单条原子条件 `UPDATE`”中选择并说明理由）：
1. 后台运营人员编辑同一篇商品图文详情（一小时最多 2 个人同时改，防后保存的人把先保存的文案覆盖掉）；
2. 限量 50 件的热门秒杀商品，同一秒涌入 300 个请求直接扣减数据库库存；
3. 银行核心系统执行“读取余额 + 查日限额表 + 写流水表 + 扣减账户余额”多步强一致事务。

**题 3（批量扣减购物车库存防死锁）**：  
用户 A 的购物车里买了商品 `[105, 101, 108]`，用户 B 的购物车里买了商品 `[108, 101]`，两人在同一毫秒并发下单扣库存。如果代码直接按购物车列表顺序循环 `SELECT ... WHERE id = ? FOR UPDATE`，会不会发生死锁？只需加一行什么 Python 代码就能彻底根治？

---

### 7.2 进阶实战题（2 题｜真刀真枪写工业级并发代码）

**题 4（写出单条原子 SQL 扣库存 + 零额外查询返回最新库存）**：  
在 `flash_products (id, stock)` 表中，不用 `SELECT ... FOR UPDATE`，只用 **1 条 PostgreSQL SQL 语句** 完成“如果 `stock >= 3` 则安全扣减 `3` 件，并在同一条语句里直接把扣减后的剩余库存返回给 Python（若库存不足则不更新、返回空行）”。

**题 5（编写带 `DeadlockDetected` & `SerializationFailure` 自动重试的事务装饰器）**：  
结合 `M03-L02` 学过的带参装饰器，写出一个生产级工具函数思路/装饰器 `@retry_on_tx_conflict(max_attempts=3)`：当数据库事务抛出 `SQLSTATE` 为 **`40P01`（死锁）** 或 **`40001`（序列化冲突）** 时，自动做带随机抖动（Jitter）的指数退避重试，超过最大次数后再抛出异常！

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **`READ COMMITTED`**：第 2 次读到 **`800`**，这叫**不可重复读（Non-Repeatable Read）**（PG 每条语句取最新已提交快照）；
2. **`REPEATABLE READ`**：第 2 次依然读到 **`500`**（事务级冻结 MVCC 快照）；若此时事务 A 尝试 `UPDATE` 这行已被事务 B 修改并提交的数据，PostgreSQL 会直接中止事务 A 并抛出 **`SQLSTATE 40001: could not serialize access due to concurrent update`**，防止基于过时快照覆盖事务 B 的结果！

#### 题 2 参考答案
1. **运营编辑商品文案（极低冲突 + 读后人工思考几分钟才提交）**：首选 **乐观锁（版本号 `version` CAS）**！绝不能用悲观锁把行锁住几分钟；
2. **高并发纯扣减库存**：首选 **单条原子条件更新**（`UPDATE ... SET stock = stock - 1 WHERE id = %s AND stock >= 1`），无多步往返锁等待、效率最高（到 `M06-L02` 我们还会升级为 Redis Lua 原子预扣抗万级 QPS！）；
3. **银行多步复杂扣款校验（高冲突 + 跨表联动）**：首选 **悲观行锁 `SELECT ... FOR UPDATE`**，先锁定源账户行再安心走完限额校验与流水落库。

#### 题 3 参考答案
- **必然有死锁风险！** 用户 A 先锁 `105 → 101 → 108`，用户 B 先锁 `108 → 101`——当 A 握着 `101` 等 `108`、B 握着 `108` 等 `101` 时立刻死锁！
- **一行代码根治**：加锁前先按商品 ID 去重并升序排序：
  ```python
  ordered_ids = sorted(set(cart_product_ids))
  # 随后用 WHERE id = ANY(%s) ORDER BY id ASC FOR UPDATE 一次性按升序锁齐！
  ```

#### 题 4 参考答案
使用 PostgreSQL 极度好用的 **`RETURNING`** 子句，一条原子 SQL 搞定检查、扣减与返回：
```sql
UPDATE flash_products
SET stock = stock - 3
WHERE id = 1 AND stock >= 3
RETURNING id, stock;
```
在 Python 里 `row = cur.fetchone()`：若 `row is None`，直接判定“库存不足”；若 `row` 非空，既完成扣减又直接拿到最新剩余库存，零超卖且只耗 1 次网络往返！

#### 题 5 参考答案
```python
import random
import time
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

# ParamSpec / TypeVar 用于保留被装饰函数的原始参数签名与返回值类型提示
P = ParamSpec("P")
R = TypeVar("R")

# PostgreSQL 标准可重试并发冲突错误码：40P01=死锁，40001=序列化/可重复读并发写冲突
RETRYABLE_SQLSTATES = {"40P01", "40001"}


def retry_on_tx_conflict(max_attempts: int = 3, base_delay: float = 0.05) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(fn: Callable[P, R]) -> Callable[P, R]:
        @wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(1, max_attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    sqlstate = getattr(exc, "sqlstate", None)
                    if sqlstate not in RETRYABLE_SQLSTATES or attempt == max_attempts:
                        raise
                    # 指数退避 + 随机抖动（Jitter），防止两个冲突事务在下一毫秒再次同时撞车！
                    sleep_sec = base_delay * (2 ** (attempt - 1)) + random.uniform(0, base_delay)
                    time.sleep(sleep_sec)
            raise RuntimeError("unreachable")

        return wrapper

    return decorator
```

</details>

---

### 7.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可进入下一课 **`M04-L05`（内存加速引擎：Redis 核心数据结构与典型应用场景）**：

- [ ] **亲手复现并修复超卖**：跑通 `oversell_reproduce.py`，亲眼观测到无锁超卖至 `-1`、悲观锁 `FOR UPDATE` 与乐观锁 CAS 精准防超卖。
- [ ] **讲清 MVCC 与隔离级别**：能清晰对比 PostgreSQL `READ COMMITTED` 与 `REPEATABLE READ` 的快照差异，并能对比 PostgreSQL 与 MySQL InnoDB 的默认隔离级别和 MVCC 差异。
- [ ] **精准选型并发锁**：能根据冲突概率与事务复杂度，在悲观行锁、乐观锁版本号 CAS 与单条原子更新之间做出正确取舍。
- [ ] **根治死锁**：跑通 `deadlock_lab.py` 亲眼触发真实 `ERROR: deadlock detected`，牢记“按主键升序加锁 + 事务内绝不调外部 HTTP 接口”两大铁律。
