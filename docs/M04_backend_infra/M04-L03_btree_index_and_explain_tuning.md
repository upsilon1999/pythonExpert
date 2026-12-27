# M04-L03｜数据库性能命脉：B+Tree 索引与执行计划调优

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 3 / 7 单元｜**`L3 困难` · 后端性能调优核心课**）  
> **前置依赖**：`M04-L02`（关系型数据库建模与 PostgreSQL 核心 SQL）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L03/docker-compose.yml`（本节独立 PostgreSQL 16 调优实验室，端口 `15433` 防冲突）
> - `demos/M04/L03/seed_1m_orders.py`（L3 造数脚本：**2.5 秒**向 PostgreSQL 16 极速灌入 **100 万条**模拟订单数据，支持 `psycopg COPY` 与零依赖 Docker `generate_series` 双模式）
> - `demos/M04/L03/index_tuning_lab.sql`（L3 核心实战：100 万行数据下 6 组 `EXPLAIN (ANALYZE, BUFFERS)` 实测，亲眼见证 **`369x ~ 1800x` 加速**、覆盖索引零回表、最左前缀失效与低选择性陷阱）

---

## 0. 本节学习导航与知识点难度分析

在本地开发时，你的表里往往只有几十条测试数据，怎么写 SQL 都是 `1 ms` 瞬间返回。  
可一旦项目上线半年，订单表涨到 **100 万行、1000 万行**，某天早上高峰期运维突然拉响红色警报：**数据库 CPU 100%，接口全部 `504 Gateway Timeout`！**

90% 的这类线上雪崩，真凶往往只是**一条少了合适索引、或者不小心让索引失效的慢 SQL**！

掌握**B+Tree 索引底层原理**与**`EXPLAIN (ANALYZE, BUFFERS)` 执行计划诊断**，正是区分“初级 CRUD 写手”与“资深后端工程师”最硬核的分水岭之一。今天我们直接在你电脑的 Docker PostgreSQL 16 里灌进 **100 万行真实订单数据**，用眼睛亲手量出优化前后的惊人差距！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 全表扫描 vs 索引查找、B+Tree 物理直觉 | `L2` | ① 以为数据库查表像 Python 查内存列表一样快（错！数据库数据按 **8 KB 数据页** 存在磁盘里，全表扫描 100 万行要硬生生读完上万个数据页！）；② 听过“B+Tree”却想象不出它长什么样，不知道为什么数据库不用哈希表、也不用二叉树，偏偏选了“矮胖多叉”的 B+Tree。 |
| **联合索引与最左前缀原则、覆盖索引与回表** | `L3` | ① 建了 `(user_id, status, created_at)` 联合索引，却只查 `WHERE status = 'paid'` 以为能命中索引（大错！跳过最左列就像电话簿按“姓 + 名”排序，只知道“名”根本没法二分查！）；② 不明白查完二级索引为什么还要**“回表”**去主表捞其他列，以及 PostgreSQL 的 `INCLUDE` 覆盖索引如何彻底消灭回表。 |
| **读懂 `EXPLAIN ANALYZE` 关键指标** | `L3` | 第一次看到 `EXPLAIN ANALYZE` 输出满屏的 `cost=0.42..60.62`、`actual time`、`Buffers: shared hit`、`Heap Fetches`，完全不知道该盯哪几行；甚至在生产库直接对 `DELETE` / `UPDATE` 敲 `EXPLAIN ANALYZE` 把线上数据给真删了！ |
| 常见索引失效场景（隐式转换 / 函数 / 前导 `%`） | `L2` | ① 给 `order_no` 建了索引却写 `WHERE LOWER(order_no) = ...` 或 `LIKE '%042000'`，纳闷“明明建了索引怎么还是慢？”；② 以为“给每张表每一列都建索引就万事大吉”，不知道低选择性列（如 `status`）建了优化器也拒用，还会拖慢写入并让索引体积超过主表本身！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行文件 | 预期核心观测现象（100 万行实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L3）：100 万行订单慢查询百倍加速 + 覆盖索引零回表** | **翻 1000 页厚词典查一个词**：没有目录（无索引）时，你只能从第 1 页翻到第 1000 页（`Seq Scan` 扫完 `12,773` 个数据页）；有了多级拼音目录（3 层 B+Tree 索引），只需翻 3 次就能精准定位（仅读 `13` 页）；如果目录旁边顺手印好了释义（覆盖索引 `INCLUDE`），连正文页都不用翻（`Index Only Scan`，`Heap Fetches: 0`，仅读 `4` 页）！ | `demos/M04/L03/seed_1m_orders.py`<br>`demos/M04/L03/index_tuning_lab.sql`（实验 1~3） | 无索引查用户 42 最近 10 单：`Parallel Seq Scan`，读 **`12,773` 页**、`14.0 ms`（冷盘可达数百 ms）+ 内存排序 `Sort`；建联合索引 `(user_id, status, created_at DESC)` 后：`Index Scan`，仅读 **`13` 页**、**`0.038 ms`（提速 369 倍，I/O 骤降 982 倍！）**且排序节点彻底消失；加 `INCLUDE` 后变为 `Index Only Scan`（`Heap Fetches: 0`，仅 **`4` 页**）！ | B+Tree 多叉矮树将百万行查找压至 3~4 次页读；索引预排序天然消除 `Sort`；覆盖索引消灭随机回表 I/O。 |
| **Demo 2（核心 L3）：最左前缀违背 + 三大失效元凶 + 索引空间膨胀实证** | **给词典目录套上“倒着念”规则**：词典按首字母排好序，如果你偏要查“最后一个字是 `0` 的词”（`LIKE '%0'`）或先对词做变形再比对（`LOWER(col)`），原本有序的目录瞬间作废，只能退回从第 1 页硬翻到最后！ | `demos/M04/L03/index_tuning_lab.sql`（实验 4~6） | 跳过 `user_id` 立刻退化回 `Parallel Seq Scan`（`12,773` 页）；`LOWER(order_no)` 耗 **`56.6 ms`** vs 右侧 `UPPER(...)` 仅 **`0.031 ms`（1,827 倍差距！）**；`LIKE '%042000'` 全表扫 `26.6 ms` vs `LIKE 'ORD-0000042%'` 仅 `0.185 ms`；占比 70% 的 `status='paid'` 即使有索引也被优化器果断弃用，且 5 个索引总占盘 **`126.8 MB` > 主表 `99 MB`**！ | B+Tree 依赖严格最左有序性；成本优化器基于统计选择性自动权衡全表顺序扫 vs 索引随机回表；索引以空间与写放大换取读加速。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **看穿 B+Tree 与回表机制**：能画图讲清为什么 3 层 B+Tree 能支撑千万级数据 3~4 次磁盘页读取，说清“二级索引回表”与“覆盖索引 `Index Only Scan`”的本质差异。
2. **独立解读 `EXPLAIN (ANALYZE, BUFFERS)`**：一眼识别 `Seq Scan`、`Index Scan`、`Index Only Scan`、`Rows Removed by Filter`、`Heap Fetches` 与 `Buffers: shared hit/read`，用数据而非猜想做调优。
3. **设计最优联合索引并规避失效陷阱**：面对任意业务 `WHERE + ORDER BY` 查询，能迅速给出最优联合索引列顺序，并一眼揪出套函数、前导 `%`、类型转换和跳过最左前缀等失效写法。

---

## 1. 环境准备：启动 100 万行调优实验室

先查看本节自包含的 `demos/M04/L03/docker-compose.yml`（宿主机端口 `15433`，并合理配置了 `shared_buffers` 与 `maintenance_work_mem` 让百万行实验流畅运行）：

```yaml
# ==============================================================================
# M04-L03 配套基础设施：PostgreSQL 16（100 万行索引调优实验室）
# 路径：demos/M04/L03/docker-compose.yml
#
# 端口规划（避免与本机 5432 及 M04-L02 的 15432 冲突）：
#   - PostgreSQL 16：宿主机 15433 -> 容器 5432
#
# 使用方式（Windows 11 PowerShell，在工作区根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L03\docker-compose.yml up -d
#   2. 灌入百万行：python .\demos\M04\L03\seed_1m_orders.py
#   3. 跑调优实验：Get-Content .\demos\M04\L03\index_tuning_lab.sql -Raw -Encoding UTF8 | docker compose -f .\demos\M04\L03\docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U pyexpert -d index_lab
#   4. 停止清理：docker compose -f .\demos\M04\L03\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l03

services:
  postgres:
    image: postgres:16-alpine
    container_name: m04_l03_postgres
    ports:
      - "${PG_PORT:-15433}:5432"
    environment:
      POSTGRES_USER: "${PG_USER:-pyexpert}"
      POSTGRES_PASSWORD: "${PG_PASSWORD:-pyexpert_dev_pass}"
      POSTGRES_DB: "${PG_DB:-index_lab}"
      TZ: "Asia/Shanghai"
    # 适度调大共享缓冲与维护内存，让 100 万行建表与建索引体验更贴近真实生产环境
    command:
      - "postgres"
      - "-c"
      - "shared_buffers=256MB"
      - "-c"
      - "work_mem=16MB"
      - "-c"
      - "maintenance_work_mem=128MB"
    volumes:
      - m04_l03_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER:-pyexpert} -d ${PG_DB:-index_lab}"]
      interval: 3s
      timeout: 3s
      retries: 10

volumes:
  m04_l03_pgdata:
    name: pyexpert_m04_l03_pgdata
```

> **Compose 里 3 个 PostgreSQL 内存参数顺手科普**：
> - `shared_buffers=256MB`：PG 用来缓存热点 8 KB 数据页的共享内存池；
> - `work_mem=16MB`：单条 SQL 做内存排序（`Sort`）或哈希关联时可使用的私有内存；
> - `maintenance_work_mem=128MB`：建索引（`CREATE INDEX`）和垃圾清理（`VACUUM`）时专用的加速内存。

在 Windows 11 PowerShell 进入仓库根目录，激活环境并启动本节 PostgreSQL 16 容器：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
docker compose -f .\demos\M04\L03\docker-compose.yml up -d
docker compose -f .\demos\M04\L03\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME               IMAGE                COMMAND                  SERVICE    STATUS                    PORTS
m04_l03_postgres   postgres:16-alpine   "docker-entrypoint.s…"   postgres   Up 5 seconds (healthy)    0.0.0.0:15433->5432/tcp
```

---

## 2. 索引的物理直觉：为什么 B+Tree 能把百万行查进 1 毫秒？（L2）

### 2.1 数据库不是按“行”读磁盘，而是按“8 KB 数据页”读磁盘！

先建立最底层的物理认知，后面一切调优都会变得像小学算术一样透明：
1. **数据页（Page / Block）**：PostgreSQL 把表里的行打包存放在一个个固定大小 **`8 KB`** 的数据块里（叫做**页**，就像书里的每一页纸）。磁盘读写最小单位是“一整页”，哪怕你只想查 1 行数据，数据库也必须把包含它的整整 `8 KB` 数据页读进内存缓冲池（**Shared Buffers**）。
2. **堆表（Heap Table）**：PostgreSQL 存放原始表数据的文件区域。我们今天要灌入的 100 万行 `bench_orders` 表，大约占 `99 MB`，也就是 **`12,659` 个 8 KB 数据页**！
3. **全表扫描（`Seq Scan`，Sequential Scan）**：没有索引时，数据库只能像翻一本没有目录的 12,659 页巨著一样，从第 1 页硬生生顺序翻到第 12,659 页，把 100 万行逐行放进内存检查 `WHERE` 条件——这就是慢查询的万恶之源！

### 2.2 为什么数据库索引偏偏选 B+Tree？（而不是哈希表或二叉树？）

**索引（Index）** 本质上就是数据库专门为你维护的**“额外有序目录”**。为什么工业界关系型数据库默认清一色选用 **B+Tree（Balanced Plus Tree，多路平衡搜索树）**？对比一下就秒懂：

- **为什么不用哈希表（Hash Index）？** 哈希表虽然精确等值查找 `user_id = 42` 是 $O(1)$，但它**彻底打乱了顺序**！遇到范围查询（`created_at >= '2026-12-01'`）、排序（`ORDER BY created_at DESC`）或前缀模糊（`LIKE 'ORD-001%'`）直接抓瞎！
- **为什么不用普通二叉搜索树（Binary Search Tree）？** 二叉树每个节点最多只有 2 个分叉，存 100 万行树高要达到 **20 层**（$\log_2(10^6) \approx 20$），查一次要做 20 次磁盘随机读取，太慢！
- **B+Tree 的绝妙设计（专为磁盘 8 KB 数据页而生！）**：
  1. **极其“矮胖”的多叉树**：每个 8 KB 节点不是只分 2 叉，而是塞满几百个键值指针（分支因子高达 **300~500 叉**）！算一笔账：只要 **3 层** 高度，就能轻松装下 $400 \times 400 \times 400 = 6400\text{ 万}$ 条记录！从 100 万行甚至数千万行里找任意 1 条，**最多只需要读 3~4 个 8 KB 数据页！**
  2. **所有叶子节点有序并用双向链表串起来**：一旦定位到区间起点，顺着底部链表往后一扫，**范围查询（`BETWEEN` / `>=`）和排序（`ORDER BY`）瞬间完成！**

```mermaid
flowchart TD
    Root["第 1 层：根节点 (1 个 8KB 页，常驻内存)<br/>[ user_id: 1..16000 | 16001..33000 | 33001..50000 ]"]
    Root --> B1["第 2 层：分支节点 A<br/>[ 1..500 | 501..1000 | ... ]"]
    Root --> B2["第 2 层：分支节点 B<br/>[ 16001..20000 | ... ]"]
    Root --> B3["第 2 层：分支节点 C<br/>[ 33001..40000 | ... ]"]
    B1 --> L1["第 3 层：叶子节点 1<br/>(user_id=42, status='paid', created_at...) -> 物理行指针 CTID"]
    B1 --> L2["第 3 层：叶子节点 2<br/>(user_id=43, ...) -> 物理行指针 CTID"]
    L1 <-->|"双向链表：天生有序，极速支持范围查询与 ORDER BY！"| L2
    L1 -.->|"回表 (Heap Fetch)：按 CTID 去主表堆页捞出 note 等其他列"| Heap["主表堆页 (Heap Table，共 12,659 页)"]
```

---

## 3. 联合索引、最左前缀、覆盖索引与回表（L3）

### 3.1 联合索引与“最左前缀原则（Leftmost Prefix Rule）”

真实业务很少只查单个字段，最常见的是多条件组合，例如：
```sql
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;
```
如果我们建了一棵三列**联合索引（Composite Index）**：`(user_id, status, created_at DESC)`，B+Tree 叶子节点里的排序规则完全等价于**“电话簿先按【姓】排，同姓再按【名】排，同名再按【出生日期倒序】排”**：
- 查 `WHERE user_id = 42`：**命中！**（走了最左第 1 列）
- 查 `WHERE user_id = 42 AND status = 'paid'`：**命中！**（走了最左前 2 列）
- 查 `WHERE user_id = 42 AND status = 'paid' ORDER BY created_at DESC`：**完美命中！**（不仅前两列精准定位，连 `created_at DESC` 都在叶子节点里**提前排好序**了，直接省掉昂贵的内存排序 `Sort`！）
- 查 `WHERE status = 'paid' AND created_at >= '...'`：**彻底失效！**（跳过了最左列 `user_id`——就像只知道对方叫“小明”却不知道姓什么，整本电话簿里姓张、姓李、姓王的全都有小明，毫无全局有序性，只能从头全表扫！）

> **资深后端设计联合索引的 4 句黄金口诀**：
> 1. **等值匹配列（`=` / `IN`）放最前面**，且把**区分度（选择性）最高的列**放最左（例如 `user_id` 有 5 万个不同值，区分度远高于只有 3 个值的 `status`，所以 `(user_id, status)` 远优于 `(status, user_id)`！）；
> 2. **范围查询列（`>` / `<` / `BETWEEN`）或排序列（`ORDER BY`）放后面**（因为范围列之后的索引列将失去全局有序性，无法继续用于排序）；
> 3. **只需展示、不参与过滤排序的列，放进 PostgreSQL 专属 `INCLUDE (...)`** 构成覆盖索引！
> 4. **能用 1 个联合索引复用覆盖多个查询，就绝不重复建一堆冗余单列索引**（建了 `(user_id, status)` 后，单独的 `(user_id)` 索引就是纯废品，直接删掉省空间！）。

### 3.2 什么是“回表”？什么是“覆盖索引（Index Only Scan）”？

看懂刚才的 B+Tree 图，你就秒懂面试高频考点：
- **回表（Heap Fetch）**：PostgreSQL 的普通二级索引叶子节点里，只存了**索引列的值 + 主表物理行指针（`CTID`，即“第几页第几行”）**，并没有存 `order_no`、`total_amount`、`note` 等其他列。所以查到索引后，数据库必须拿着 `CTID` 指针跳回主表堆页去把整行数据捞出来——这个额外跳转动作就叫**回表**！
- **覆盖索引（Covering Index）与 `Index Only Scan`**：如果我们把经常顺带展示的列通过 **`INCLUDE (order_no, total_amount)`** 一并捎带在索引叶子节点里，查询只需这几列时，**查完索引树就直接返回结果，彻底免去回表！** 执行计划里会出现性能巅峰标志——**`Index Only Scan`** 且 **`Heap Fetches: 0`**！

> **双生态横向对比（PostgreSQL vs MySQL InnoDB）**：  
> - **PostgreSQL**：主表是无序**堆表（Heap）**，包括主键在内的所有索引叶子节点都存物理行指针 `CTID`，回表只需 1 次页定位；另外依赖 **`Visibility Map（可见性映射，简称 VM，记录哪些数据页里的所有行都已对全部事务可见）`** 才能实现真正的 `Heap Fetches: 0`（执行 `VACUUM` 会刷新 VM）。  
> - **MySQL InnoDB**：主键索引即数据本身（叫**聚簇索引 Clustered Index**），二级索引叶子节点存的是**主键值**，所以二级索引回表时还要再去主键 B+Tree 查一遍。两者核心优化思想（最左前缀 + 覆盖索引减回表）**100% 通用**！

---

## 4. 怎么像资深 DBA 一样读懂 `EXPLAIN (ANALYZE, BUFFERS)`？（L3）

在 SQL 前面加上 **`EXPLAIN (ANALYZE, BUFFERS)`**，PostgreSQL 会把这条 SQL **真实执行一遍**，并吐出一份精确到微秒和数据页数的“X 光体检报告”。

> **生产安全红线警告**：  
> - 纯 `EXPLAIN`（不带 `ANALYZE`）：只估算计划，**不会真正执行 SQL**，100% 安全；  
> - **`EXPLAIN ANALYZE` 会真实执行 SQL！** 如果你对 `DELETE` 或 `UPDATE` 做执行计划分析，**必须包在 `BEGIN; EXPLAIN ANALYZE DELETE ...; ROLLBACK;` 事务里并回滚**，绝不能裸跑！

读执行计划不需要背全书，盯死下面 **6 个黄金指标** 即可秒破一切慢 SQL：

| 指标关键词 | 通俗含义 | 健康信号 vs 危险信号 |
| :--- | :--- | :--- |
| **扫描方式（Scan Node）** | 数据库怎么找数据 | ✅ `Index Only Scan` > `Index Scan` > `Bitmap Heap Scan`（位图堆扫描：命中几百上千行时先按页号排序再批量顺序回表，减少随机跳盘）；<br>🚨 大表上出现 **`Seq Scan` / `Parallel Seq Scan`**（全表扫描）立刻拉响警报！ |
| **`cost=启动成本..总成本`** | 优化器执行前的**估算开销**（无量纲相对值，供优化器选路） | 仅作参考，最终以 `actual time` 和 `Buffers` 为准。 |
| **`actual time=首行ms..末行ms`** | **真实耗时**（单位毫秒，`loops=N` 表示该节点被执行 `N` 次——在并行扫描中 `loops=3` 代表 1 个主进程 + 2 个后台 Worker 各自负责约 1/3 数据，实际总行数 = 显示行数 × `loops`！） | 线上核心 **OLTP（Online Transaction Processing，联机事务处理，即日常高并发下单/查单等短平快接口）** 查询通常应压在 **`< 10 ms`**（理想 `< 1 ms`）。 |
| **`Rows Removed by Filter`** | 辛苦读进内存后，因为不满足 `WHERE` 又被扔掉的**白忙活行数** | 🚨 如果该数字高达几十万行，说明过滤条件没走索引，纯靠 CPU 硬筛！ |
| **`Heap Fetches`** | `Index Only Scan` 时被迫回表核对可见性的次数 | ✅ **`0`** 为最完美（执行 **`VACUUM`** 清理旧版本死行并刷新可见性映射后）；过大说明表很久没清理。 |
| **`Buffers: shared hit=X read=Y`** | **最硬核的真实 I/O 指标！** `hit` = 命中内存缓存页数，`read` = 穿透读磁盘页数（每页 `8 KB`） | ✅ 查 10 条订单理想只需 **`4 ~ 20` 页**；<br>🚨 动辄读 **`12,000+` 页**（近 100 MB）就是实打实的全表灾难！ |

---

## 5. L3 百万行实战：造数 + 6 组 `EXPLAIN (ANALYZE, BUFFERS)` 实证

### 5.1 第一步：2.5 秒向 PostgreSQL 16 极速灌入 100 万条订单数据

完整阅读 `demos/M04/L03/seed_1m_orders.py`（无任何省略）：

```python
# 文件路径：demos/M04/L03/seed_1m_orders.py
"""
M04-L03 核心 L3 Demo 前置造数器：3~5 秒向 PostgreSQL 16 极速灌入 100 万条模拟订单数据！

核心工程亮点：
  1. 为什么不用循环写 100 万次 `INSERT INTO ...`？（那样要跑十几分钟！）
     - 模式 A（已安装 `psycopg` 驱动时默认启用）：使用 PostgreSQL 核弹级流式批量导入协议
       `COPY bench_orders (...) FROM STDIN`，100 万行仅需约 3~5 秒（每秒 20 万+ 行）！
     - 模式 B（`--via-docker` 或未安装 `psycopg` 时自动切换）：通过 `docker compose exec -T postgres psql`
       直接调用 PostgreSQL 原生集合生成函数 `generate_series(1, 1000000)` 灌入完全同构的 100 万行，
       零 Python 第三方依赖，同样仅需约 2~4 秒！
  2. 灌完数据后立即执行 `VACUUM ANALYZE bench_orders`，刷新 PostgreSQL 统计信息与可见性映射（VM），
     确保后续 `EXPLAIN (ANALYZE, BUFFERS)` 的成本估算与 `Index Only Scan` 结果 100% 精准真实。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节数据库：
      docker compose -f .\\demos\\M04\\L03\\docker-compose.yml up -d
  灌入 100 万行模拟订单数据：
      python .\\demos\\M04\\L03\\seed_1m_orders.py
  自定义行数（如快速验证 20 万行）或强制使用 Docker psql 模式：
      python .\\demos\\M04\\L03\\seed_1m_orders.py --rows 1000000 --via-docker
"""

from __future__ import annotations

import argparse
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15433/index_lab"
COMPOSE_FILE = Path("demos") / "M04" / "L03" / "docker-compose.yml"

DDL_SQL = """
DROP TABLE IF EXISTS bench_orders CASCADE;

CREATE TABLE bench_orders (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_no     VARCHAR(32)    NOT NULL,
    user_id      INTEGER        NOT NULL,
    status       VARCHAR(16)    NOT NULL,
    total_amount NUMERIC(10, 2) NOT NULL,
    created_at   TIMESTAMPTZ    NOT NULL,
    note         VARCHAR(120)   NOT NULL
);
"""


def _try_import_psycopg() -> Any | None:
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg
    except ImportError:
        return None


def seed_via_psycopg_copy(psycopg: Any, dsn: str, total_rows: int) -> None:
    """模式 A：使用 psycopg v3 + PostgreSQL COPY FROM STDIN 高速流式灌入百万行。"""
    print(f"[模式 A：psycopg COPY 流式导入] 正在向 PostgreSQL 16 灌入 {total_rows:,} 条模拟订单...")
    t0 = time.perf_counter()

    # 状态分布刻意贴近真实电商：70% paid、20% pending、10% cancelled（高倾斜，便于实验 6 观测低选择性！）
    statuses = ("paid", "paid", "paid", "paid", "paid", "paid", "paid", "pending", "pending", "cancelled")
    # 预先生成 2026 年 365 天日期字符串表（精准覆盖全年且避免循环内重复构造日期对象）
    base_day = date(2026, 1, 1)
    date_table = [(base_day + timedelta(days=d)).isoformat() for d in range(365)]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(DDL_SQL)

            copy_sql = (
                "COPY bench_orders (order_no, user_id, status, total_amount, created_at, note) "
                "FROM STDIN"
            )
            with cur.copy(copy_sql) as copy:
                for i in range(1, total_rows + 1):
                    # 50,000 个用户，每人平均约 20 笔订单（确保查单用户时选择性极高！）
                    user_id = (i % 50_000) + 1
                    status = statuses[i % 10]
                    day_str = date_table[i % 365]
                    hour = (i // 365) % 24
                    minute = i % 60
                    created_at = f"{day_str} {hour:02d}:{minute:02d}:00+08"
                    amount = f"{((i * 37) % 19900 + 100) / 100:.2f}"
                    order_no = f"ORD-{i:010d}"
                    note = f"order-memo-batch-{i % 1000}"

                    copy.write_row((order_no, user_id, status, amount, created_at, note))

                    if i % 250_000 == 0:
                        elapsed = time.perf_counter() - t0
                        print(f"  进度：{i:>10,} / {total_rows:,} 行（已耗时 {elapsed:.2f} s）")
        conn.commit()

        print("  正在执行 VACUUM ANALYZE bench_orders 刷新表统计信息与可见性映射...")
        # VACUUM 不能运行在普通事务块中，必须临时切为 autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("VACUUM ANALYZE bench_orders;")
            cur.execute(
                "SELECT COUNT(*), pg_size_pretty(pg_total_relation_size('bench_orders')) FROM bench_orders;"
            )
            row_count, table_size = cur.fetchone()

    total_sec = time.perf_counter() - t0
    print(
        f"[灌数完成] 实际行数 = {row_count:,} | 表磁盘占用 = {table_size} | "
        f"总耗时 = {total_sec:.2f} s（约 {row_count / total_sec:,.0f} 行/秒）"
    )


def seed_via_docker_psql(total_rows: int) -> None:
    """模式 B：零第三方依赖，调用容器内 PostgreSQL 原生 generate_series() 极速灌入百万行。"""
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请先在仓库根目录 e:\\workspace\\pythonExpert 下执行。")

    print(f"[模式 B：Docker PG 原生 generate_series] 正在灌入 {total_rows:,} 条模拟订单...", flush=True)
    t0 = time.perf_counter()

    seed_sql = f"""
{DDL_SQL}

INSERT INTO bench_orders (order_no, user_id, status, total_amount, created_at, note)
SELECT
    'ORD-' || lpad(g::text, 10, '0') AS order_no,
    (g % 50000) + 1 AS user_id,
    CASE
        WHEN g % 10 < 7 THEN 'paid'
        WHEN g % 10 < 9 THEN 'pending'
        ELSE 'cancelled'
    END AS status,
    ROUND((((g * 37) % 19900 + 100) / 100.0)::numeric, 2) AS total_amount,
    TIMESTAMPTZ '2026-01-01 00:00:00+08'
        + ((g % 365) || ' days')::interval
        + (((g / 365) % 24) || ' hours')::interval
        + ((g % 60) || ' minutes')::interval AS created_at,
    'order-memo-batch-' || (g % 1000) AS note
FROM generate_series(1, {total_rows}) AS g;

VACUUM ANALYZE bench_orders;

SELECT
    COUNT(*) AS total_rows,
    pg_size_pretty(pg_relation_size('bench_orders')) AS heap_table_size,
    pg_size_pretty(pg_total_relation_size('bench_orders')) AS total_size_with_pk
FROM bench_orders;
"""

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
        "-U",
        "pyexpert",
        "-d",
        "index_lab",
    ]
    result = subprocess.run(cmd, input=seed_sql, text=True, encoding="utf-8", check=False)
    if result.returncode != 0:
        raise SystemExit(
            "\n[错误] 灌入失败！请确认已启动本节 PostgreSQL 容器：\n"
            "  docker compose -f .\\demos\\M04\\L03\\docker-compose.yml up -d"
        )

    total_sec = time.perf_counter() - t0
    print(f"[灌数完成] 100 万行数据与统计信息已就绪，总耗时 = {total_sec:.2f} s！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L03 向 PostgreSQL 16 极速灌入 100 万条订单数据")
    parser.add_argument("--rows", type=int, default=1_000_000, help="灌入行数（默认 1,000,000）")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument(
        "--via-docker",
        action="store_true",
        help="强制通过 docker compose exec psql 原生 generate_series 极速灌入（无需 psycopg）",
    )
    args = parser.parse_args()

    if args.via_docker:
        seed_via_docker_psql(args.rows)
        return

    psycopg = _try_import_psycopg()
    if psycopg is not None:
        seed_via_psycopg_copy(psycopg, args.dsn, args.rows)
    else:
        print("[提示] 当前环境未检测到 psycopg 驱动，自动切换至 Docker PG 原生 generate_series 极速灌入模式...", flush=True)
        seed_via_docker_psql(args.rows)


if __name__ == "__main__":
    main()
```

> **百万行 2.5 秒极速灌数技巧顺手科普**：
> - **`COPY ... FROM STDIN`**：PostgreSQL 专属的批量流式写入通道，跳过 100 万次 SQL 词法解析与往返 RTT，速度是逐条 `INSERT` 的几十倍！
> - **`generate_series(1, 1000000)`**：PostgreSQL 内置的集合生成函数（像 SQL 版的 Python `range()`），在数据库引擎内部零网络传输直接生成百万行测试数据；
> - **`VACUUM ANALYZE` 与 `conn.autocommit = True`**：`VACUUM` 负责清理垃圾旧行并更新可见性映射（VM），`ANALYZE` 负责抽样统计各列数据分布供优化器精准估价；由于 `VACUUM` 是库级维护命令，PG 规定它**不能在普通事务块内执行**，因此 Python 驱动需临时开启 `autocommit = True`。

#### 运行造数脚本

```powershell
python .\demos\M04\L03\seed_1m_orders.py
```

**预期终端输出（Windows 11 + Docker PG 16 实测）**：

```text
[模式 B：Docker PG 原生 generate_series] 正在灌入 1,000,000 条模拟订单...
DROP TABLE
CREATE TABLE
INSERT 0 1000000
VACUUM
 total_rows | heap_table_size | total_size_with_pk
------------+-----------------+--------------------
    1000000 | 99 MB           | 120 MB
(1 row)

[灌数完成] 100 万行数据与统计信息已就绪，总耗时 = 2.45 s！
```

### 5.2 第二步：执行 6 组百万行索引调优实证 SQL

完整阅读 `demos/M04/L03/index_tuning_lab.sql`（无任何省略）：

```sql
-- =============================================================================
-- M04-L03 核心 L3 实战实验室：100 万行订单表 B+Tree 索引与 EXPLAIN ANALYZE 调优实证
-- 路径：demos/M04/L03/index_tuning_lab.sql
-- 适用数据库：PostgreSQL 16（需先运行 seed_1m_orders.py 灌入 100 万行 bench_orders）
--
-- 运行方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
--   Get-Content .\demos\M04\L03\index_tuning_lab.sql -Raw -Encoding UTF8 |
--     docker compose -f .\demos\M04\L03\docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U pyexpert -d index_lab
-- =============================================================================

\echo '>>> [准备阶段] 清理可能残留的二级索引，回到“只有主键”的裸表基线状态...'
DROP INDEX IF EXISTS idx_orders_user_status_created;
DROP INDEX IF EXISTS idx_orders_covering;
DROP INDEX IF EXISTS idx_orders_order_no;
DROP INDEX IF EXISTS idx_orders_order_no_prefix;
DROP INDEX IF EXISTS idx_orders_status_low_sel;
ANALYZE bench_orders;

-- =============================================================================
-- 实验 1：无索引裸查（基线灾难：Seq Scan 全表扫描 100 万行！）
-- 业务场景：用户 42 打开“我的已支付订单”，按时间倒序看最近 10 笔
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 1（无索引基线）：Seq Scan 全表扫描 100 万行 —— 盯住 Execution Time 与 Buffers！'
\echo '========================================================================='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- =============================================================================
-- 实验 2：建立科学顺序的联合索引（等值列在前 + 排序/范围列在后）-> 百倍加速！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 2（建联合索引）：(user_id, status, created_at DESC) -> 见证百倍加速！'
\echo '========================================================================='
CREATE INDEX idx_orders_user_status_created
    ON bench_orders (user_id, status, created_at DESC);
ANALYZE bench_orders;

EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- =============================================================================
-- 实验 3：覆盖索引（Index Only Scan + INCLUDE）彻底消灭回表（Heap Fetches: 0）！
-- 说明：普通索引叶子节点里没有 order_no 和 total_amount，必须拿指针去主表“回表”捞数据；
--       使用 PostgreSQL 专属 INCLUDE 语法顺便把这两个展示列捎带在叶子节点里，
--       查完索引直接返回结果，连主表（Heap）的门都不用敲！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 3（覆盖索引 vs 回表）：INCLUDE 捎带展示列 -> Index Only Scan (Heap Fetches: 0)！'
\echo '========================================================================='
CREATE INDEX idx_orders_covering
    ON bench_orders (user_id, status, created_at DESC)
    INCLUDE (order_no, total_amount);
VACUUM ANALYZE bench_orders;

\echo '--- 3A. 只查索引已覆盖的列（无需回表 -> Index Only Scan）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

\echo '--- 3B. 多查了一个未覆盖的 note 列（被迫回表 -> Index Scan）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT order_no, total_amount, created_at, note
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- 清理覆盖索引，保留单一联合索引便于观察后续最左前缀实验
DROP INDEX IF EXISTS idx_orders_covering;

-- =============================================================================
-- 实验 4：违反最左前缀原则（跳过最左列 user_id，直接查 status + created_at）-> 索引失效！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 4（违反最左前缀）：索引是 (user_id, status, created_at)，跳过 user_id 直接退化全表扫！'
\echo '========================================================================='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE status = 'paid' AND created_at >= TIMESTAMPTZ '2026-12-25 00:00:00+08'
ORDER BY created_at DESC
LIMIT 20;

-- =============================================================================
-- 实验 5：索引失效三大经典元凶实证（套函数 / 前导 % / 类型不匹配写法）
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 5（索引失效元凶）：对索引列套函数、前导 % 模糊匹配与改写提速对比'
\echo '========================================================================='
-- 注意：PostgreSQL 中若要让 B-Tree 同时支持等值与前缀 LIKE 'ORD-0000042%'，
-- 可使用 text_pattern_ops / varchar_pattern_ops（按字节序排序，不受 locale 影响）
CREATE INDEX idx_orders_order_no ON bench_orders (order_no);
CREATE INDEX idx_orders_order_no_prefix ON bench_orders (order_no varchar_pattern_ops);
ANALYZE bench_orders;

\echo '--- 5A-反面（对索引列套函数 LOWER(order_no)）-> 索引彻底失效，全表扫描！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE LOWER(order_no) = 'ord-0000042000';

\echo '--- 5A-正面（去掉列上的函数，把转换挪到右侧常量）-> 瞬间毫秒级 Index Scan！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no = UPPER('ord-0000042000');

\echo '--- 5B-反面（前导通配符 LIKE ''%042000''）-> 索引失效，全表扫描！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no LIKE '%042000';

\echo '--- 5B-正面（后缀通配符 LIKE ''ORD-0000042%'' + varchar_pattern_ops）-> 毫秒级命中！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no LIKE 'ORD-0000042%';

\echo '--- 5C-反面（类型强转套在索引列上 user_id::text = ''42''）-> 索引彻底失效！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE user_id::text = '42'
LIMIT 10;

-- =============================================================================
-- 实验 6：为什么不能“给所有列都建索引”？（低选择性失效 + 索引磁盘空间膨胀实测）
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 6（选择性与空间代价）：status 只有 3 种值（paid 占 70%），建了索引 PG 也不用！'
\echo '========================================================================='
CREATE INDEX idx_orders_status_low_sel ON bench_orders (status);
ANALYZE bench_orders;

\echo '--- 查占比 70% 的 paid 订单总金额（需读表内 total_amount）：PG 成本优化器主动放弃索引，选择顺序扫全表！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT SUM(total_amount) FROM bench_orders WHERE status = 'paid';

\echo '--- 盘点 100 万行主表与各个索引的真实磁盘占用（建越多索引，写越慢、占盘越大！）---'
SELECT
    relname AS object_name,
    CASE relkind WHEN 'r' THEN '主表(Table)' WHEN 'i' THEN '索引(Index)' END AS kind,
    pg_size_pretty(pg_relation_size(oid)) AS disk_size
FROM pg_class
WHERE relkind IN ('r', 'i')
  AND (relname LIKE 'bench_orders%' OR relname LIKE 'idx_orders%')
ORDER BY pg_relation_size(oid) DESC;
```

#### 运行 6 组百万行调优实验

```powershell
Get-Content .\demos\M04\L03\index_tuning_lab.sql -Raw -Encoding UTF8 | docker compose -f .\demos\M04\L03\docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U pyexpert -d index_lab
```

**预期核心终端输出（真实 PostgreSQL 16 · 100 万行实测精选节选）**：

```text
=== 实验 1（无索引基线）===
 Limit  (cost=19909.10..19910.27 rows=10 width=37) (actual time=12.097..14.489 rows=10 loops=1)
   Buffers: shared hit=12773
   ->  Gather Merge ...
         ->  Sort (Sort Key: created_at DESC, Sort Method: quicksort Memory: 25kB)
               ->  Parallel Seq Scan on bench_orders
                     Filter: ((user_id = 42) AND ((status)::text = 'paid'::text))
                     Rows Removed by Filter: 333327    <-- 3 个并行工作进程合计白筛了 999,986 行！
                     Buffers: shared hit=12659         <-- 硬扫 12,659 个 8KB 数据页 (~100 MB)！
 Execution Time: 14.023 ms   (冷磁盘或高并发争抢时轻松飙升至数百毫秒~秒级！)

=== 实验 2（建联合索引 (user_id, status, created_at DESC)）===
 Limit  (cost=0.42..43.42 rows=10 width=37) (actual time=0.019..0.026 rows=10 loops=1)
   Buffers: shared hit=10 read=3                       <-- 仅读 13 页！I/O 暴降 982 倍！Sort 节点彻底消失！
   ->  Index Scan using idx_orders_user_status_created on bench_orders
         Index Cond: ((user_id = 42) AND ((status)::text = 'paid'::text))
 Execution Time: 0.038 ms                              <-- 提速 369 倍！

=== 实验 3A（INCLUDE 覆盖索引）===
 Limit ... (actual time=0.026..0.027 rows=10 loops=1)
   Buffers: shared hit=1 read=3                        <-- 仅读 4 页！连主表堆页都不需要回表！
   ->  Index Only Scan using idx_orders_covering on bench_orders
         Index Cond: ((user_id = 42) AND (status = 'paid'::text))
         Heap Fetches: 0
 Execution Time: 0.040 ms

=== 实验 6（100 万行主表与索引磁盘占用实测）===
          object_name           |    kind     | disk_size
--------------------------------+-------------+-----------
 bench_orders                   | 主表(Table) | 99 MB
 idx_orders_user_status_created | 索引(Index) | 39 MB
 idx_orders_order_no            | 索引(Index) | 30 MB
 idx_orders_order_no_prefix     | 索引(Index) | 30 MB
 bench_orders_pkey              | 索引(Index) | 21 MB
 idx_orders_status_low_sel      | 索引(Index) | 6808 kB
```

#### 100 万行实测全景对照表（直接记住这组震撼数字！）

| 实验编号 | 场景与写法 | 扫描方式 | 读写数据页（8KB/页） | 实测执行耗时 | 对比结论 |
| :---: | :--- | :--- | :---: | :---: | :--- |
| **实验 1** | 无索引裸查 `user_id=42 AND status='paid' ORDER BY created_at DESC` | `Parallel Seq Scan` + `Sort` | **`12,773` 页** | `14.023 ms` | 扫光 100 MB 全表并排序 |
| **实验 2** | 联合索引 `(user_id, status, created_at DESC)` | **`Index Scan`**（无 `Sort`！） | **`13` 页** | **`0.038 ms`** | **I/O 降 982 倍，提速 369 倍！** |
| **实验 3A** | 覆盖索引 `INCLUDE (order_no, total_amount)` | **`Index Only Scan`**（`Heap Fetches: 0`） | **`4` 页** | **`0.040 ms`** | 零回表，页读再砍 3 倍！ |
| **实验 4** | 跳过最左列 `user_id`，查 `status` + `created_at` | `Parallel Seq Scan` | **`12,773` 页** | `15.638 ms` | 违反最左前缀，索引完全失效 |
| **实验 5A** | `LOWER(order_no) = '...'` vs `order_no = UPPER('...')` | `Parallel Seq Scan` vs `Index Scan` | `12,659` 页 vs **`4` 页** | `56.640 ms` vs **`0.031 ms`** | **套函数慢了 1,827 倍！** |
| **实验 5B** | `LIKE '%042000'` vs `LIKE 'ORD-0000042%'` | `Parallel Seq Scan` vs `Index Scan` | `12,659` 页 vs **`21` 页** | `26.604 ms` vs **`0.185 ms`** | 前导 `%` 慢了 143 倍！ |
| **实验 5C** | 类型强转 `user_id::text = '42'` | `Seq Scan` | `5,706` 页 | `25.186 ms` | 类型转换套列上致索引失效 |
| **实验 6** | 查占 70% 的 `status='paid'` 总金额（已建 `status` 索引） | `Parallel Seq Scan` | `12,659` 页 | `35.336 ms` | 低选择性列优化器果断弃用索引！ |

> **资深后端硬核视角：为什么本机全表扫只要 `14 ms`，线上却会拖垮到 `500 ms+` 甚至超时？**  
> 盯紧 `Buffers: shared hit=12773` 这个数字！因为我们刚灌完数据，且容器给了 `256 MB` 共享内存，整张 `99 MB` 的表正好**100% 躺在内存热缓存里（`shared hit`）**，且只有你 1 个人在查！  
> 换成真实生产环境：订单表往往是 **50 GB**（远超内存，大量穿透去读慢速云盘 `shared read`），并且高峰期 **200 个用户每秒同时查**——每次全表扫 12,773 页 × 200 QPS = 每秒要吞吐 **20 GB**，CPU 与磁盘 I/O 瞬间飙到 100% 直接雪崩！所以**资深 DBA 做调优时，看 `Buffers`（页读写量从 `12,773` 降到 `4~13` 页）比单看本机毫秒数靠谱十倍！**

---

## 6. 常见索引失效场景与资深后端进阶武器（L2）

把实验 4~6 提炼成日常写 SQL 与 Code Review 必查的 **5 条防失效清单**：

1. **绝不在索引列上套函数或做算术运算**：
   - ❌ `WHERE EXTRACT(YEAR FROM created_at) = 2026`、`WHERE total_amount + 10 > 100`、`WHERE LOWER(email) = 'a@b.com'`
   - ✅ 改写为等价范围或把运算移到右侧常量：`WHERE created_at >= '2026-01-01' AND created_at < '2027-01-01'`、`WHERE total_amount > 90`！（如果业务真的必须忽略大小写查邮箱，PostgreSQL 支持建**表达式索引**：`CREATE INDEX idx_users_lower_email ON users (LOWER(email));`！）
2. **绝不用前导通配符 `LIKE '%keyword'`**：
   - 前缀匹配 `LIKE 'ORD-2026%'` 可用 B+Tree 索引（在 PostgreSQL 默认非 `C` 排序规则下，别忘了加 **`varchar_pattern_ops` / `text_pattern_ops`** 操作符类！）；
   - 如果业务确实要做“任意位置包含某关键词”的全文搜索，请用 PostgreSQL 专属 **GIN（广义倒排索引，类似书后按关键词反查页码的索引）+ `pg_trgm`（官方三元组分词模糊搜索插件）**，或专门的搜索引擎（如 Elasticsearch）。
3. **警惕类型不匹配导致的隐式类型转换**：
   - PostgreSQL 类型检查非常严格（写 `WHERE order_no = 42000` 会直接报错拦截）；但在 **MySQL** 中，字符串列传整数 `WHERE phone = 13800138000` 会**悄悄把整张表的 `phone` 转成浮点数再比较，导致索引无声失效、线上瞬间雪崩！** 永远保持传入参数类型与表列定义 100% 一致！
4. **不要给低选择性列建全表普通索引——改用 PostgreSQL 王牌武器：部分索引（Partial Index）！**
   - 想想实验 6：`status = 'paid'` 占了 70%，查它根本用不上索引；但后台定时任务每分钟都在查**“占比极小的待支付订单 `status = 'pending'`”**怎么办？
   - PostgreSQL 专属绝技——**部分索引（Partial Index）**：
     ```sql
     CREATE INDEX idx_orders_pending_created
         ON bench_orders (created_at)
         WHERE status = 'pending';
     ```
     它**只为 `status = 'pending'` 的行建索引**！体积只有全表索引的几分之一，查待支付订单飞快，且写 `paid` / `cancelled` 订单时**零维护开销**！
5. **警惕索引的“写放大”代价**：
   - 看实验 6 最后的磁盘报告：主表 `bench_orders` 才 `99 MB`，5 个索引合计高达 **`126.8 MB`**！每多建 1 个索引，每一次 `INSERT / UPDATE / DELETE` 都必须同步修改对应 B+Tree 并可能触发节点分裂。**单张核心业务表的二级索引通常克制在 3~5 个以内！**

---

## 7. Windows 11 与 PostgreSQL 生产常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在测试或线上对 `UPDATE` / `DELETE` 直接运行 `EXPLAIN ANALYZE` 导致数据真的被修改或删除！ | `EXPLAIN ANALYZE` 会**真实执行**语句以测量耗时。 | 永远养成铁律：非 `SELECT` 语句做 `EXPLAIN ANALYZE` 时，**必须包裹在 `BEGIN; EXPLAIN ANALYZE ...; ROLLBACK;` 中执行！** |
| **坑 2** | 建了 `CREATE INDEX ON orders (order_no)`，跑 `LIKE 'ORD-0000042%'` 却依然是 `Seq Scan`！ | PostgreSQL 初始化数据库时默认使用本地化字符排序规则（Locale，如 `en_US.utf8`），标准 B-Tree 默认不加速 `LIKE` 前缀匹配。 | 建索引时显式指定操作符类 **`CREATE INDEX ON orders (order_no varchar_pattern_ops);`**（对应 `TEXT` 列用 `text_pattern_ops`）。 |
| **坑 3** | 刚删/灌了大量数据，明明建了覆盖索引，`EXPLAIN` 却走错索引或 `Heap Fetches` 依然很大 | PostgreSQL 统计信息（`pg_statistic`）与可见性映射（VM）尚未及时更新。 | 大批量变更数据后，执行 **`VACUUM ANALYZE 表名;`** 立即刷新统计信息与 VM。 |
| **坑 4** | 线上给千万行大表执行普通 `CREATE INDEX ...`，导致整张表被锁住几分钟无法下单！ | PostgreSQL 普通 `CREATE INDEX` 会阻止对该表的并发写入（`INSERT/UPDATE/DELETE` 全卡死）！ | **线上建索引唯一铁律**：必须加 **`CONCURRENTLY`** 关键字——`CREATE INDEX CONCURRENTLY idx_xxx ON orders (...);`（无锁在线建索引，不阻塞业务读写！）。 |
| **坑 5** | Docker 启动 `M04-L03` 灌 100 万行时内存报错或容器退出（Exit 137 OOM） | WSL2 / Docker Desktop 给虚拟机分配的内存过低（< 1 GB）。 | 检查 Windows 任务栏 Docker Desktop → Settings → Resources，确保内存至少分配 **2 GB+**；或先用 `python .\demos\M04\L03\seed_1m_orders.py --rows 300000` 跑 30 万行同样能清晰观测百倍加速！ |

#### 学完后清理实验容器（释放 Windows 内存与约 230 MB 磁盘）

```powershell
docker compose -f .\demos\M04\L03\docker-compose.yml down -v
```

---

## 8. 分层练习、参考答案与自测 DoD

### 8.1 基础巩固题（3 题）

**题 1（联合索引最左前缀实战判断）**：  
假设表 `orders` 建有联合索引 `idx_a_b_c ON orders (user_id, status, created_at)`，请判断下面 4 条查询的 `WHERE / ORDER BY` 能否有效利用该索引，并说明原因：
1. `WHERE user_id = 100 AND created_at >= '2026-12-01'`
2. `WHERE status = 'paid' AND user_id = 100`
3. `WHERE status = 'paid' AND created_at >= '2026-12-01'`
4. `WHERE user_id = 100 AND status = 'paid' ORDER BY created_at DESC`

**题 2（诊断慢 SQL：找出索引失效元凶并改写）**：  
有一张 500 万行的用户表 `users`（对 `created_at` 和 `phone` 均建有 B-Tree 索引），下面两条慢 SQL 在线上引发了全表扫描，请分别指出原因并给出等价高性能改写：
```sql
-- 慢 SQL A：查 2026 年 12 月注册的新用户
SELECT id, username FROM users WHERE TO_CHAR(created_at, 'YYYY-MM') = '2026-12';

-- 慢 SQL B：查手机号以 138 开头的用户（假设默认 UTF-8 locale 建的是普通 B-Tree）
SELECT id, username FROM users WHERE phone LIKE '138%';
```

**题 3（读懂 `EXPLAIN (ANALYZE, BUFFERS)` 片段）**：  
看到下面这段执行计划，你能一眼提炼出哪 3 个关键问题？
```text
Seq Scan on orders  (cost=0.00..28500.00 rows=50 width=64) (actual time=1.200..412.500 rows=12 loops=1)
  Filter: ((buyer_id = 888) AND (is_deleted = false))
  Rows Removed by Filter: 999988
  Buffers: shared hit=320 read=12339
```

---

### 8.2 进阶实战题（2 题｜真刀真枪调优与设计索引）

**题 4（给真实业务接口设计最优单条索引）**：  
电商运营后台有一个高频查询接口：“按店铺 `shop_id` 查看某个状态 `status` 的订单，按支付金额 `total_amount` 从高到低取前 20 笔，页面列表只需要展示 `order_no` 和 `total_amount`”。  
请写出一条能同时**消灭全表扫描、消灭内存排序 `Sort`、且彻底消灭回表（实现 `Index Only Scan`）**的最优 PostgreSQL 建索引语句！

**题 5（动手实测 PostgreSQL 专属“部分索引 Partial Index”瘦身奇迹）**：  
在 `M04-L03` 已经灌好 100 万行数据的 `bench_orders` 表上，分别建立：
- 全表索引：`CREATE INDEX idx_full_cancelled ON bench_orders (created_at);`
- 部分索引：`CREATE INDEX idx_partial_cancelled ON bench_orders (created_at) WHERE status = 'cancelled';`（`cancelled` 仅占 10%）
用 `pg_size_pretty(pg_relation_size(...))` 对比两者的磁盘体积差异，并用 `EXPLAIN (ANALYZE, BUFFERS)` 验证查询 `SELECT id, order_no FROM bench_orders WHERE status = 'cancelled' ORDER BY created_at DESC LIMIT 10;` 精准命中了极度轻巧的部分索引！

---

### 8.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **部分命中（仅 `user_id` 走索引查找，`created_at` 只能在命中的 `user_id=100` 范围内顺带过滤，不能跳过中间列 `status` 直接二分定位）**：因为中间缺了 `status`！不过由于 `user_id` 区分度高，整体仍走 `Index Scan` 且速度很快；
2. **完全命中！** `AND` 前后交换顺序不影响最左前缀——PostgreSQL 查询优化器会自动把 `WHERE status = 'paid' AND user_id = 100` 重排匹配 `(user_id, status)`！
3. **完全失效（退化全表扫描）！** 跳过了最左列 `user_id`；
4. **完美命中且消除 `Sort`！** 前两列等值锁定，第三列 `created_at` 在 B+Tree 叶子节点天然有序（即使索引是升序，B+Tree 双向链表也支持反向扫描 `Index Scan Backward`）。

#### 题 2 参考答案
- **慢 SQL A**：对索引列 `created_at` 套了函数 `TO_CHAR(...)` 导致索引彻底失效！  
  **改写（左闭右开时间区间）**：
  ```sql
  SELECT id, username
  FROM users
  WHERE created_at >= TIMESTAMPTZ '2026-12-01 00:00:00+08'
    AND created_at <  TIMESTAMPTZ '2027-01-01 00:00:00+08';
  ```
- **慢 SQL B**：PostgreSQL 在非 `C` 排序规则下，普通 B-Tree 默认不加速 `LIKE '138%'` 前缀匹配！  
  **修复**：为 `phone` 补建带 `varchar_pattern_ops` 操作符类的索引：
  ```sql
  CREATE INDEX CONCURRENTLY idx_users_phone_prefix ON users (phone varchar_pattern_ops);
  ```

#### 题 3 参考答案
1. **`Seq Scan` 全表扫描 + `412.5 ms` 高耗时**：100 万行里其实只想要 12 行，却把整张表从头扫到尾；
2. **`Rows Removed by Filter: 999988`**：高达 99.9988% 的行读出来之后又被白白过滤扔掉，典型缺少索引（建议建 `(buyer_id)` 或带 `WHERE is_deleted = false` 的部分索引）；
3. **`Buffers: shared hit=320 read=12339`**：穿透缓存硬生生从磁盘读了 `12,339` 个 8 KB 数据页（近 **99 MB** 真实磁盘 I/O）！

#### 题 4 参考答案
按黄金口诀（等值列在前 → 排序列在后 → 展示列放 `INCLUDE`）：
```sql
CREATE INDEX CONCURRENTLY idx_orders_shop_status_amt_cov
    ON orders (shop_id, status, total_amount DESC)
    INCLUDE (order_no);
```
> 注：`total_amount` 已在索引键中，无需重复写进 `INCLUDE`；这样 `WHERE shop_id = ? AND status = ? ORDER BY total_amount DESC LIMIT 20` 只查 `order_no` 和 `total_amount` 时，将直接触发无排序、零回表的 **`Index Only Scan`**！

#### 题 5 参考答案
```sql
CREATE INDEX idx_full_cancelled ON bench_orders (created_at);
CREATE INDEX idx_partial_cancelled ON bench_orders (created_at DESC) WHERE status = 'cancelled';
VACUUM ANALYZE bench_orders;

-- 1. 对比磁盘体积（部分索引体积仅约全表索引的 1/10！）
SELECT
    relname,
    pg_size_pretty(pg_relation_size(oid)) AS index_size
FROM pg_class
WHERE relname IN ('idx_full_cancelled', 'idx_partial_cancelled');

-- 2. 验证精准命中轻巧的部分索引
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no
FROM bench_orders
WHERE status = 'cancelled'
ORDER BY created_at DESC
LIMIT 10;
```

</details>

---

### 8.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可进入下一课 **`M04-L04`（并发数据一致性：事务 ACID、隔离级别与锁机制）**：

- [ ] **跑通百万行实证**：成功用 `seed_1m_orders.py` 在本地 Docker PostgreSQL 16 灌入 100 万行数据并跑完 `index_tuning_lab.sql` 全部 6 组实验。
- [ ] **读懂执行计划**：能准确解释 `Seq Scan`、`Index Scan`、`Index Only Scan`、`Heap Fetches`、`Rows Removed by Filter` 与 `Buffers: shared hit/read`。
- [ ] **设计联合与覆盖索引**：给定包含 `WHERE` + `ORDER BY` + 展示列的查询，能独立写出符合最左前缀原则的最优联合/覆盖索引（含线上 `CONCURRENTLY` 铁律）。
- [ ] **一眼识别失效陷阱**：能迅速排查套函数、前导 `%`、类型转换、跳过最左列与低选择性列问题，并知道何时使用部分索引（Partial Index）。
