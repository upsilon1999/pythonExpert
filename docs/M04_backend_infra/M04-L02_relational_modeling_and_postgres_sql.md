# M04-L02｜关系型数据库建模与 PostgreSQL 核心 SQL

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 2 / 7 单元｜**`L2 中等` · 后端存储与数据安全地基课**）  
> **前置依赖**：`M01-L04`（Docker 容器与 Compose 编排）、`M02-L01`（浮点精度陷阱与 `Decimal`）、`M04-L01`（TCP 连接与端口）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L02/docker-compose.yml`（一键拉起 PostgreSQL 16 + Adminer Web 数据库可视化面板）
> - `demos/M04/L02/schema_and_queries.sql`（电商核心四表 ER 建模 DDL + 模拟业务数据 DML + 6 组工业级 SQL 查询实证）
> - `demos/M04/L02/sql_injection_demo.py`（L2 核心 Demo：字符串拼接 SQL 注入绕过登录攻击复现 + 参数化查询免疫 + 动态列白名单 + 连接池实测对比）

---

## 0. 本节学习导航与知识点难度分析

学完 `M04-L01`，你已经知道浏览器和后端如何通过 HTTP 传话；但光会传话还不够——**如果服务器重启一下，所有用户的账号、商品库存和订单全都跟着内存蒸发，那这家电商公司第一天就得倒闭！**

后端系统最核心的资产，就是**持久、准确、高并发可读写的数据库**。而在工业界，**PostgreSQL 16** 凭借强大的标准 SQL 能力、严谨的事务机制和丰富的扩展生态，已成为现代 Python 后端的首选关系型数据库。

今天我们要一次性打通后端数据层的两大核心内功：
1. **怎么设计“经得起业务演进”的表结构**（为什么不能把所有字段全塞进一张大表？为什么有时候又要故意多存一份“快照价格”？）；
2. **怎么写出清晰高效的 SQL，并死死守住数据安全红线**（亲眼看黑客如何用短短 10 个字符的 `' OR '1'='1` 绕过密码直闯管理员后台，再用参数化查询与连接池彻底武装你的 Python 代码！）。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **表、主键、外键、范式与适度反范式** | `L2` | ① 以为把所有信息塞进一张 Excel 风格大表最省事，没意识到“订单和商品是多对多关系”，不拆出 `order_items` 明细表根本没法一单买多件商品；② 教条化死守“第三范式绝不冗余”，结果把历史订单的价格直接关联商品表，**商品一涨价，半年前所有历史订单金额全跟着变了！** |
| DDL/DML 与 `SELECT / JOIN / GROUP BY / HAVING` | `L1` | ① 分不清 `INNER JOIN` 与 `LEFT JOIN`，统计用户消费时不小心把 0 订单的新用户全漏掉；② 在 `LEFT JOIN` 里把右表过滤条件错写进 `WHERE`，导致 `LEFT JOIN` 悄悄退化成 `INNER JOIN`；③ 分不清 `WHERE`（分组前过滤行）与 `HAVING`（分组后过滤汇总结果）。 |
| **子查询、CTE（`WITH`）与窗口函数入门** | `L2` | ① 把多层嵌套子查询写得像“俄罗斯套娃”，过两天自己都看不懂（不会用 `WITH` 拆成模块化步骤）；② 面对“每个商品类目销量第 1 名”或“每笔订单占用户总消费百分比”这类需求时，用普通 `GROUP BY` 发现**明细行全被折叠掉了**，不知道**窗口函数（`OVER (PARTITION BY ...)`）**可以“既算分组统计、又保留每一行明细”！ |
| **连接池与参数化查询防 SQL 注入** | `L2` | ① 觉得用 Python `f"... WHERE username = '{u}'"` 拼 SQL 很直观，完全没意识到用户输入里的单引号 `'` 与 `-- ` 会直接改写 SQL 指令结构；② 看到 PostgreSQL 参数化占位符 `%s` 误以为是老式 Python 字符串拼接 `%`（大错！）；③ 每次查库都 `connect()` 再 `close()`，不知道 PostgreSQL 每个连接都会在服务端创建独立后端进程，高并发下瞬间打爆数据库！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行文件 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：Docker 一键 PG 16 + 电商四表建模与 6 组业务 SQL** | **超市小票 vs 商品价目表**：超市货架价签（`products`）明天会涨价，但印在你手里那张购物小票上的单价（`order_items.unit_price_snapshot`）必须永久定格在结账那一刻！ | `demos/M04/L02/docker-compose.yml`<br>`demos/M04/L02/schema_and_queries.sql` | 一条命令拉起 PostgreSQL 16 + Adminer；执行 SQL 一次跑出 4 表建表与 6 组查询：`LEFT JOIN` 精准保留 0 单新客 `diana`、`HAVING` 过滤低营收类目、CTE 分级打标、窗口函数不折叠行算出各品类 Top-1 与每单消费占比！ | 关系模型（1:N / M:N 拆表）、外键完整性约束、业务必需的快照反范式、SQL 执行顺序与窗口函数分组不折叠机制。 |
| **Demo 2（核心 L2）：SQL 注入万能密码攻破 + 参数化免疫 + 连接池对比** | **点餐单填备注的漏洞**：厨师把顾客写在纸条上的备注直接拼进厨房指令“给 `【用户名】` 上菜”，黑客在姓名栏写上 `老板' -- 别查付款了`，厨师傻傻照念就把 VIP 菜端给了黑客！而**参数化查询**就像把菜谱模板（代码）和顾客填的槽位（纯数据）装进两个隔离信封，备注永远变不成指令！ | `demos/M04/L02/sql_injection_demo.py` | 拼接版登录输入 `admin' -- ` 零密码直接返回 `(3, 'admin', 'admin')` 管理员身份！参数化查询面对同一载荷返回 `None` 彻底免疫；白名单秒拒 `id; DROP TABLE...` 动态排序注入；连接池复用比每次裸建连接提速数倍至数十倍！ | SQL 解析语法树与数据绑定的物理隔离；动态标识符（列名/表名）的白名单铁律；数据库连接池复用 TCP 与认证开销。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **能独立完成经典业务 ER 建模**：能为“用户-商品-订单-订单明细”设计合理的 PostgreSQL 表结构（含主键、外键、数据类型、约束与适度反范式快照字段）。
2. **能流畅编写中高级业务 SQL**：熟练掌握 `INNER/LEFT JOIN`、`GROUP BY + HAVING`、子查询、`WITH` CTE 与基础窗口函数（`ROW_NUMBER()` / `SUM() OVER`），并在 Adminer 或 `psql` 中验证。
3. **筑牢生产级 SQL 安全与性能底线**：绝不手拼 SQL、熟练使用参数化查询与动态列白名单，并理解为什么必须通过连接池访问 PostgreSQL。

---

## 1. 环境准备：启动 Docker PG 16 + 安装 PostgreSQL Python 驱动

### 1.1 确认 Conda 环境并安装 `psycopg` v3（PostgreSQL 官方现代驱动）

打开 Windows 11 PowerShell，进入工作区根目录、激活 `pyexpert` 环境，并安装 PostgreSQL 现代官方驱动 **`psycopg[binary]`** 与官方连接池库 **`psycopg-pool`**（注意 Windows PowerShell 下中括号 `[binary]` **必须用双引号包起来**，否则会被 PowerShell 当作通配符报错！）：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"
```

**预期终端输出（节选）**：

```text
Successfully installed psycopg-3.2.x psycopg-binary-3.2.x psycopg-pool-3.2.x
```

> **驱动选型顺手答疑**：为什么本阶段装 `psycopg` v3，而 `MASTER_PLAN.md` 里 `M05` 用 `SQLAlchemy + asyncpg`？  
> 因为 `M04` 阶段我们要**直面原生 SQL、索引执行计划与数据库锁原理**，`psycopg`（PostgreSQL 官方新一代驱动，全面取代老旧的 `psycopg2`）最轻量直接；到了 `M05` 工程化实战，我们再引入架在异步驱动 `asyncpg` 之上的 **SQLAlchemy 2.0 ORM**，届时你就会彻底看透 ORM 底层究竟帮你生成了什么 SQL！  
> **离线友好说明**：如果你暂时没装 `psycopg`，本节的 `sql_injection_demo.py` 也内置了离线自动降级模式（使用 Python 标准库自带的 `sqlite3` 完整复现相同原理），但**强烈建议安装 `psycopg` 并连接真实 Docker PostgreSQL 16**，为后续 `M04-L03` 索引调优、`M04-L04` 事务与锁做好准备！

### 1.2 一键启动本节独立 Docker 基础设施（PostgreSQL 16 + Adminer）

先查看本节自包含的 `demos/M04/L02/docker-compose.yml`（端口特意设为宿主机 `15432` 与 `18080`，绝不与本机已有服务冲突）：

```yaml
# ==============================================================================
# M04-L02 配套基础设施：PostgreSQL 16 + Adminer（轻量 Web 数据库可视化面板）
# 路径：demos/M04/L02/docker-compose.yml
#
# 端口规划（避免与本机已装 PG 或 env/docker-compose.base.yml 的 5432 冲突）：
#   - PostgreSQL 16：宿主机 15432 -> 容器 5432
#   - Adminer WebUI：宿主机 18080 -> 容器 8080（浏览器打开 http://127.0.0.1:18080）
#
# 使用方式（Windows 11 PowerShell，在工作区根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L02\docker-compose.yml up -d
#   2. 查看状态：docker compose -f .\demos\M04\L02\docker-compose.yml ps
#   3. 执行 SQL：Get-Content .\demos\M04\L02\schema_and_queries.sql -Raw | docker compose -f .\demos\M04\L02\docker-compose.yml exec -T postgres psql -U pyexpert -d shop_lab
#   4. 停止销毁：docker compose -f .\demos\M04\L02\docker-compose.yml down
#   5. 彻底清卷：docker compose -f .\demos\M04\L02\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l02

services:
  postgres:
    image: postgres:16-alpine
    container_name: m04_l02_postgres
    ports:
      - "${PG_PORT:-15432}:5432"
    environment:
      POSTGRES_USER: "${PG_USER:-pyexpert}"
      POSTGRES_PASSWORD: "${PG_PASSWORD:-pyexpert_dev_pass}"
      POSTGRES_DB: "${PG_DB:-shop_lab}"
      TZ: "Asia/Shanghai"
    volumes:
      - m04_l02_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER:-pyexpert} -d ${PG_DB:-shop_lab}"]
      interval: 3s
      timeout: 3s
      retries: 10

  adminer:
    image: adminer:4
    container_name: m04_l02_adminer
    ports:
      - "${ADMINER_PORT:-18080}:8080"
    environment:
      # 打开浏览器登录页时，自动预填数据库主机名为同网络内的 postgres 服务名
      ADMINER_DEFAULT_SERVER: postgres
    depends_on:
      postgres:
        condition: service_healthy

volumes:
  m04_l02_pgdata:
    name: pyexpert_m04_l02_pgdata
```

确保 **Docker Desktop** 已启动，在 PowerShell 执行启动与状态检查命令：

```powershell
docker compose -f .\demos\M04\L02\docker-compose.yml up -d
docker compose -f .\demos\M04\L02\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME               IMAGE                COMMAND                  SERVICE    STATUS                    PORTS
m04_l02_adminer    adminer:4            "entrypoint.sh php -…"   adminer    Up 3 seconds              0.0.0.0:18080->8080/tcp
m04_l02_postgres   postgres:16-alpine   "docker-entrypoint.s…"   postgres   Up 6 seconds (healthy)    0.0.0.0:15432->5432/tcp
```

> **打开可视化 Web 数据库面板（Adminer）**：  
> 浏览器访问 **`http://127.0.0.1:18080`**，按下方填写登录（以后随时可以用它点开表看数据、跑 SQL）：
> - **系统（System）**：`PostgreSQL`
> - **服务器（Server）**：`postgres`（注意：**不是 `127.0.0.1`**！因为 Adminer 跑在 Docker 容器里，要通过同个 Compose 虚拟网络里的服务名 `postgres` 连过去！）
> - **用户名（Username）**：`pyexpert`
> - **密码（Password）**：`pyexpert_dev_pass`
> - **数据库（Database）**：`shop_lab`

---

## 2. 关系型数据库建模：表、键、约束与范式权衡（L2）

### 2.1 先扫清 6 个核心术语

1. **关系型数据库（RDBMS，Relational Database Management System）**：用一张张严格定义好列结构（**模式 Schema**）的二维**表（Table）**来存放数据，并通过“键”把不同表关联起来的系统（如 PostgreSQL、MySQL）。
2. **行（Row / Record）与列（Column / Field）**：一张表就像严格版的 Excel 表格——每一**列**规定了字段名和数据类型（如 `price NUMERIC(10, 2)`），每一**行**是一条具体记录（如“用户 alice”）。
3. **主键（Primary Key，简称 PK）**：一张表中**唯一标识每一行且绝不能为空**的“身份证号”。工业界首选**代理主键**（与业务无关的纯自增数字 `BIGINT GENERATED ALWAYS AS IDENTITY`，或分布式场景用的 **雪花 ID / UUID（全局唯一不重复的分布式编号）**），绝不用手机号、邮箱这种用户随时可能修改的业务字段当主键！
4. **外键（Foreign Key，简称 FK）**：在一张表里存放另一张表主键的列（例如 `orders.user_id` 指向 `users.id`），由数据库引擎强制校验**引用完整性**——绝不允许插入一个“根本不存在的 `user_id = 99999`”的幽灵订单！
   - `ON DELETE RESTRICT`：只要某用户还有历史订单，就**禁止直接物理删除**该用户（防止订单变孤儿，后端真实业务多用逻辑删除/封禁）；
   - `ON DELETE CASCADE`：级联删除——删掉一张草稿订单时，自动把从属于它的 `order_items` 明细一并清掉。
5. **完整性约束（Constraints）**：把业务铁律直接交给数据库兜底，哪怕后端代码漏校验，脏数据也绝进不了库：
   - `NOT NULL`（必填）、`UNIQUE`（唯一键，ER 图中简写 **`UK`**，防用户名/订单号重复）、`CHECK (price >= 0)`（检查约束，禁止负价格、负库存）、`DEFAULT`（默认值）。
6. **ER 图（Entity-Relationship Diagram，实体关系图）**：架构师写代码前画的“数据关系蓝图”，用来清晰表达表与表之间是 **1 对 1（1:1）**、**1 对多（1:N）** 还是 **多对多（M:N）**。

### 2.2 电商四表核心 ER 建模蓝图（重点看为什么必须拆 4 张表！）

思考一个经典电商场景：一个用户可以下多笔订单（`1:N`），一笔订单里可以买多种商品，同一种商品也可以出现在成千上万笔订单里（订单与商品是 **`M:N` 多对多关系**）。

在关系型数据库中，**任何 `M:N` 多对多关系，都必须拆成一张“中间明细表”来化解！** 于是我们得到工业界最经典的电商四表模型：

```mermaid
erDiagram
    users ||--o{ orders : "1:N 下单"
    orders ||--|{ order_items : "1:N 包含明细"
    products ||--o{ order_items : "1:N 被购买"

    users {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password_hash
        varchar role
        timestamptz created_at
    }

    products {
        bigint id PK
        varchar sku UK
        varchar name
        varchar category
        numeric price
        integer stock
        timestamptz created_at
    }

    orders {
        bigint id PK
        varchar order_no UK
        bigint user_id FK
        varchar status
        numeric total_amount "适度反范式汇总金额"
        timestamptz created_at
    }

    order_items {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        varchar product_name_snapshot "快照反范式：防商品改名"
        numeric unit_price_snapshot "快照反范式：防商品涨价"
        integer quantity
    }
```

> **图例与两大 PostgreSQL 数据类型铁律（资深后端基本功）**：
> - 图中 `PK` = 主键、`FK` = 外键、`UK` = 唯一键；`SKU`（Stock Keeping Unit，库存量单位）是电商行业用来唯一标识某款具体规格商品的编码（如 `SKU-KB-001`）。
> 1. **金额严禁 `FLOAT / REAL`**：还记得 `M02-L01` 实测过的 `0.1 + 0.2 = 0.30000000000000004` 吗？数据库中存金额必须使用**精确十进制数 `NUMERIC(10, 2)`**（最多 10 位有效数字、其中 2 位小数），或用整数 `BIGINT` 存“分”！
> 2. **时间一律用 `TIMESTAMPTZ`**（带时区的时间戳 `TIMESTAMP WITH TIME ZONE`），不要用无时区的 `TIMESTAMP`——无论服务器部署在东八区还是 UTC，都能准确换算不出错！

### 2.3 范式（Normalization）vs 适度反范式（Denormalization）

很多初学者被教科书里的“第一/二/三范式”绕晕，其实用 3 句大白话就能彻底秒懂：
- **第一范式（1NF：列不可再分）**：不要在 `orders` 表建一个叫 `items` 的列塞入 `"键盘x1,鼠标x2"` 这种逗号拼接字符串——根本没法统计每种商品卖了几件！
- **第二范式（2NF：非主键列必须完全依赖整个主键）**：把每个实体的属性归回各自的表（商品的 `category` 属于 `products`，不属于 `order_items`）。
- **第三范式（3NF：消除传递依赖，一份事实只存一处）**：不要在 `orders` 表里反复存 `user_email`——否则用户改一次邮箱，你要满世界去改他历史 100 笔订单里的邮箱，漏改一条就产生**更新异常（数据不一致）**！

**但是！资深后端绝不教条化死守 3NF！请看我们模型里刻意设计的两处「适度反范式」**：
1. **`order_items.product_name_snapshot` 与 `unit_price_snapshot`（业务必需快照）**：  
   如果机械套用 3NF 不存单价快照、查询历史订单时去 `JOIN products` 读当前 `products.price`，那**今天键盘从 499 元涨到 599 元，客户半年前买的订单金额就凭空多了 100 元——这是灾难级财务事故！** 订单明细存下单瞬间的商品名与成交价快照，是铁打的工业规范！
2. **`orders.total_amount`（以空间换时间的查询优化）**：  
   虽然总金额可以通过 `SUM(unit_price_snapshot * quantity)` 实时算出来，但“我的订单列表”每天被查几百万次，在主表冗余一份 `total_amount` 可以省掉高频多表 `JOIN + SUM` 计算（代价是写入/修改订单时必须在同一个数据库事务里保证主表与明细金额一致）。

---

## 3. PostgreSQL 核心 SQL 全通关：从 DDL 到窗口函数（L1 / L2）

### 3.1 SQL 语言家族与一条 `SELECT` 的真实执行顺序

SQL（Structured Query Language，结构化查询语言）按职责主要分三类：
- **DDL（Data Definition Language，数据定义语言）**：造房子改户型 —— `CREATE TABLE`、`ALTER TABLE`、`DROP TABLE`。
- **DML（Data Manipulation Language，数据操作语言）**：往屋里搬/改/搬走家具 —— `INSERT`、`UPDATE`、`DELETE`。
- **DQL（Data Query Language，数据查询语言，常广义归入 DML）**：找东西与做报表 —— `SELECT`。

> **破解 90% SQL 疑难杂症的金钥匙：`SELECT` 语句的逻辑执行顺序**  
> 你**写** SQL 的顺序是 `SELECT ... FROM ... WHERE ... GROUP BY ... HAVING ... ORDER BY ... LIMIT ...`，  
> 但 PostgreSQL **执行**它的逻辑顺序完全不同：
> ```text
> ① FROM / JOIN  -->  ② WHERE（过滤原始行） -->  ③ GROUP BY（按列分组）
>     -->  ④ HAVING（过滤分组后的聚合结果） -->  ⑤ SELECT（计算列与窗口函数）
>     -->  ⑥ ORDER BY（排序） -->  ⑦ LIMIT / OFFSET（分页截取）
> ```
> 看懂这条顺序，两个经典困惑瞬间迎刃而解：
> 1. **为什么 `WHERE` 里不能用 `SUM(amount) > 500`？** 因为执行 `WHERE` 时还没开始 `GROUP BY` 分组汇总呢！过滤聚合结果必须写在 **`HAVING`** 里！
> 2. **为什么 `WHERE` 里不能用 `SELECT` 定义的别名（如 `line_subtotal`），而 `ORDER BY` 却可以？** 因为 `WHERE` 在 `SELECT` **之前**执行，而 `ORDER BY` 在 `SELECT` **之后**执行！

### 3.2 4 个最容易踩坑的 SQL 核心概念速览

1. **`INNER JOIN` vs `LEFT JOIN`（以及 `ON` 与 `WHERE` 的陷阱）**：
   - **`INNER JOIN`（内连接）**：只保留左右两张表**都能匹配上**的行（没下过单的用户 `diana` 会消失）。
   - **`LEFT JOIN`（左外连接）**：**左表一个都不许丢！** 右表匹配不上时，右表列自动填 `NULL`。
   - **致命陷阱**：用 `users LEFT JOIN orders` 查“所有用户的已支付订单数”时，条件 `o.status = 'paid'` **必须写在 `ON` 里**！如果错写进 `WHERE o.status = 'paid'`，因为 `diana` 对应的 `o.status` 是 `NULL`，`NULL = 'paid'` 不成立，直接把 `diana` 过滤掉，导致 `LEFT JOIN` 白写了！
2. **`NULL` 的三值逻辑与 `COALESCE()`**：
   - SQL 里的 `NULL` 表示“未知/缺失”，`NULL = NULL` 的结果不是 `TRUE` 而是 `UNKNOWN`！判断空值必须写 **`IS NULL` / `IS NOT NULL`**；
   - 把 `NULL` 优雅替换成默认值 `0`，用标准函数 **`COALESCE(SUM(o.total_amount), 0)`**；
   - **`COUNT(*)` vs `COUNT(o.id)`**：`COUNT(*)` 会把右表全是 `NULL` 的那一行也数成 `1`（导致 0 订单的 `diana` 订单数变成 `1`！），统计右表匹配条数必须写 **`COUNT(o.id)`**（自动忽略 `NULL`）！
3. **CTE（Common Table Expression，`WITH` 公用表表达式）**：
   - 就像 Python 里把复杂逻辑拆成清晰的小函数或临时变量！用 `WITH step1 AS (...), step2 AS (...) SELECT ... FROM step2` 自上而下写出像诗歌一样易读的多步查询，彻底告别层层嵌套的“套娃子查询”！
4. **窗口函数（Window Function：`OVER (PARTITION BY ... ORDER BY ...)`）**：
   - **普通 `GROUP BY` 聚合**：把同一个分组的 10 行**压扁折成 1 行**，明细全没了；
   - **窗口函数**：**绝不折叠任何原始行**！像给每行数据开了一扇“只看同组小伙伴的小窗户（`PARTITION BY`）”，一边完整保留原始明细，一边算出“组内排名”或“组内总和（`SUM(...) OVER (...)`）”！
   - **三大排名函数一行秒懂**（假设同组 3 条成绩为 `100, 100, 90`）：
     - `ROW_NUMBER()`：`1, 2, 3`（绝不并列，最适合取“每类目只要 1 条冠军”）；
     - `RANK()`：`1, 1, 3`（并列后跳过第 2 名，像奥运金牌并列）；
     - `DENSE_RANK()`：`1, 1, 2`（并列后不跳名次）。

### 3.3 Demo 1 实战：在真实 PostgreSQL 16 中一键跑通四表建模与 6 组查询

完整阅读 `demos/M04/L02/schema_and_queries.sql`（无任何省略）：

```sql
-- =============================================================================
-- M04-L02 配套完整实战脚本：电商核心四表建模（DDL + DML + 核心查询全通关）
-- 路径：demos/M04/L02/schema_and_queries.sql
-- 适用数据库：PostgreSQL 16
--
-- 运行方式（Windows 11 PowerShell，确保已启动 M04-L02 的 docker-compose.yml）：
--   Get-Content .\demos\M04\L02\schema_and_queries.sql -Raw -Encoding UTF8 |
--     docker compose -f .\demos\M04\L02\docker-compose.yml exec -T postgres psql -U pyexpert -d shop_lab
-- =============================================================================

\echo '>>> [1/3] 清理旧表并创建 4 张核心电商业务表（DDL）...'

-- 幂等重建：按外键依赖的逆序清理，确保脚本可任意次重复执行
DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- 1. 用户表（实体 1）
CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL DEFAULT 'customer'
                  CHECK (role IN ('customer', 'admin')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 2. 商品表（实体 2）
-- 注意：金额严禁使用 FLOAT/REAL（回忆 M02-L01 浮点精度陷阱），必须使用精确十进制 NUMERIC(10, 2)！
CREATE TABLE products (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku        VARCHAR(32)    NOT NULL UNIQUE,
    name       VARCHAR(120)   NOT NULL,
    category   VARCHAR(50)    NOT NULL,
    price      NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    stock      INTEGER        NOT NULL CHECK (stock >= 0),
    created_at TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

-- 3. 订单主表（实体 3：与 users 形成 1:N 一对多关系）
-- 设计亮点：total_amount 属于【适度反范式冗余字段】，避免每次列表展示都去 SUM 整张明细表
CREATE TABLE orders (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_no     VARCHAR(32)    NOT NULL UNIQUE,
    user_id      BIGINT         NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status       VARCHAR(20)    NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'paid', 'cancelled')),
    total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

-- 4. 订单明细表（拆解 orders 与 products 的 M:N 多对多关系）
-- 设计亮点：product_name_snapshot 与 unit_price_snapshot 属于【业务必需快照反范式】——
--           即使商品未来涨价或改名，历史订单里的成交价绝不能跟着被篡改！
CREATE TABLE order_items (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id              BIGINT         NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id            BIGINT         NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    product_name_snapshot VARCHAR(120)   NOT NULL,
    unit_price_snapshot   NUMERIC(10, 2) NOT NULL CHECK (unit_price_snapshot >= 0),
    quantity              INTEGER        NOT NULL CHECK (quantity > 0),
    UNIQUE (order_id, product_id)
);

\echo '>>> [2/3] 灌入模拟电商业务数据（DML）...'

INSERT INTO users (username, email, password_hash, role) VALUES
    ('alice', 'alice@example.com', 'hash_demo_alice_123', 'customer'),
    ('bob',   'bob@example.com',   'hash_demo_bob_456',   'customer'),
    ('carol', 'carol@example.com', 'hash_demo_carol_789', 'customer'),
    ('diana', 'diana@example.com', 'hash_demo_diana_000', 'customer'), -- 刻意安排 0 订单的新用户，验证 LEFT JOIN！
    ('admin', 'admin@example.com', 'hash_demo_admin_999', 'admin');

INSERT INTO products (sku, name, category, price, stock) VALUES
    ('SKU-KB-001', '机械键盘 Pro 87',   '外设', 499.00, 50),
    ('SKU-MS-002', '静音无线鼠标 Air',  '外设', 199.00, 120),
    ('SKU-MN-003', '27寸 4K 显示器',    '显示', 1899.00, 25),
    ('SKU-BK-004', 'PostgreSQL 实战指南', '图书', 89.00,  200),
    ('SKU-BK-005', 'Python 后端架构演进', '图书', 108.00, 150);

-- 插入 6 笔订单（覆盖 paid / pending / cancelled 三种状态）
INSERT INTO orders (order_no, user_id, status, total_amount, created_at) VALUES
    ('ORD-20260101-001', 1, 'paid',      698.00,  '2026-12-01 10:15:00+08'),
    ('ORD-20260102-002', 1, 'paid',      1988.00, '2026-12-05 14:30:00+08'),
    ('ORD-20260103-003', 2, 'paid',      998.00,  '2026-12-08 09:20:00+08'),
    ('ORD-20260104-004', 2, 'cancelled', 1899.00, '2026-12-10 18:00:00+08'),
    ('ORD-20260105-005', 3, 'paid',      305.00,  '2026-12-12 20:45:00+08'),
    ('ORD-20260106-006', 3, 'pending',   499.00,  '2026-12-20 11:00:00+08');

-- 插入 9 条订单明细
INSERT INTO order_items (order_id, product_id, product_name_snapshot, unit_price_snapshot, quantity) VALUES
    (1, 1, '机械键盘 Pro 87',     499.00, 1),
    (1, 2, '静音无线鼠标 Air',    199.00, 1),
    (2, 3, '27寸 4K 显示器',      1899.00, 1),
    (2, 4, 'PostgreSQL 实战指南', 89.00,  1),
    (3, 1, '机械键盘 Pro 87',     499.00, 2),
    (4, 3, '27寸 4K 显示器',      1899.00, 1),
    (5, 2, '静音无线鼠标 Air',    199.00, 1),
    (5, 5, 'Python 后端架构演进', 108.00, 1), -- 模拟当年做活动减了 2 元或订单另有优惠，见快照价
    (6, 1, '机械键盘 Pro 87',     499.00, 1);

-- 修正第 5 笔订单明细总和与主表对齐（199 + 106 = 305）以体现快照单价可以与当前商品目录价 108 不同！
UPDATE order_items
SET unit_price_snapshot = 106.00
WHERE order_id = 5 AND product_id = 5;

\echo '>>> [3/3] 执行 6 组核心业务 SQL 查询实证...'

\echo ''
\echo '=== 查询 1（INNER JOIN 多表联查）：所有已支付订单的完整购买明细 ==='
SELECT
    o.order_no,
    u.username,
    oi.product_name_snapshot AS product_name,
    oi.unit_price_snapshot   AS unit_price,
    oi.quantity,
    (oi.unit_price_snapshot * oi.quantity) AS line_subtotal
FROM orders AS o
INNER JOIN users AS u       ON o.user_id = u.id
INNER JOIN order_items AS oi ON oi.order_id = o.id
WHERE o.status = 'paid'
ORDER BY o.id, oi.id;

\echo ''
\echo '=== 查询 2（LEFT JOIN 防漏人）：统计所有普通用户的已支付订单数与总消费（包含 0 单的 diana！） ==='
-- 关键技巧：过滤右表状态的条件 o.status = 'paid' 必须写在 ON 中！
-- 如果错写进 WHERE o.status = 'paid'，会把右表为 NULL 的 diana 过滤掉，LEFT JOIN 退化为 INNER JOIN！
SELECT
    u.username,
    COUNT(o.id)                       AS paid_order_count,
    COALESCE(SUM(o.total_amount), 0)  AS paid_total_amount
FROM users AS u
LEFT JOIN orders AS o
    ON u.id = o.user_id AND o.status = 'paid'
WHERE u.role = 'customer'
GROUP BY u.id, u.username
ORDER BY paid_total_amount DESC, u.id ASC;

\echo ''
\echo '=== 查询 3（GROUP BY + HAVING）：按商品类目统计已支付销量与营收，筛选营收 >= 500 的热门类目 ==='
SELECT
    p.category,
    SUM(oi.quantity)                          AS total_qty_sold,
    SUM(oi.unit_price_snapshot * oi.quantity) AS category_revenue
FROM order_items AS oi
INNER JOIN orders AS o   ON oi.order_id = o.id
INNER JOIN products AS p ON oi.product_id = p.id
WHERE o.status = 'paid'
GROUP BY p.category
HAVING SUM(oi.unit_price_snapshot * oi.quantity) >= 500
ORDER BY category_revenue DESC;

\echo ''
\echo '=== 查询 4（子查询 Subquery）：找出当前定价高于全店平均价的高客单价商品 ==='
SELECT
    sku,
    name,
    price,
    ROUND((SELECT AVG(price) FROM products), 2) AS store_avg_price
FROM products
WHERE price > (SELECT AVG(price) FROM products)
ORDER BY price DESC;

\echo ''
\echo '=== 查询 5（CTE WITH 公用表表达式）：像写模块化代码一样分级统计用户消费等级 ==='
WITH paid_user_stats AS (
    SELECT
        u.id AS user_id,
        u.username,
        COUNT(o.id)                      AS order_cnt,
        COALESCE(SUM(o.total_amount), 0) AS total_spent
    FROM users AS u
    LEFT JOIN orders AS o
        ON u.id = o.user_id AND o.status = 'paid'
    WHERE u.role = 'customer'
    GROUP BY u.id, u.username
)
SELECT
    username,
    order_cnt,
    total_spent,
    CASE
        WHEN total_spent >= 1500 THEN 'VIP-黄金'
        WHEN total_spent >= 500  THEN 'VIP-白银'
        WHEN total_spent > 0     THEN '普通买家'
        ELSE '沉默新客'
    END AS customer_tier
FROM paid_user_stats
ORDER BY total_spent DESC, user_id ASC;

\echo ''
\echo '=== 查询 6（窗口函数 Window Function）：不折叠明细，同时算每类目销量冠军 + 每单占该用户消费占比 ==='
WITH product_sales AS (
    SELECT
        p.category,
        p.name,
        SUM(oi.quantity)                          AS qty_sold,
        SUM(oi.unit_price_snapshot * oi.quantity) AS revenue
    FROM order_items AS oi
    INNER JOIN orders AS o   ON oi.order_id = o.id
    INNER JOIN products AS p ON oi.product_id = p.id
    WHERE o.status = 'paid'
    GROUP BY p.category, p.id, p.name
),
ranked_products AS (
    SELECT
        category,
        name,
        qty_sold,
        revenue,
        ROW_NUMBER() OVER (PARTITION BY category ORDER BY revenue DESC, qty_sold DESC) AS rank_in_category
    FROM product_sales
)
SELECT
    category,
    name             AS top_product_name,
    qty_sold,
    revenue,
    rank_in_category
FROM ranked_products
WHERE rank_in_category = 1
ORDER BY revenue DESC;

\echo ''
\echo '=== 查询 6 补充（窗口函数 SUM OVER）：查看每笔已支付订单占该用户历史总消费的百分比 ==='
SELECT
    u.username,
    o.order_no,
    o.total_amount,
    SUM(o.total_amount) OVER (PARTITION BY o.user_id) AS user_total_spent,
    ROUND(
        o.total_amount * 100.0 / SUM(o.total_amount) OVER (PARTITION BY o.user_id),
        1
    ) AS pct_of_user_total
FROM orders AS o
INNER JOIN users AS u ON o.user_id = u.id
WHERE o.status = 'paid'
ORDER BY u.username, o.created_at;
```

> **SQL 语法细节顺手科普（拆掉每一处陌生关键字）**：
> - **`\echo '...'`**：以反斜杠开头的命令不是标准 SQL，而是 `psql` 客户端自带的“元命令”，用来在执行脚本时打印醒目分段标题；
> - **`DROP TABLE IF EXISTS ... CASCADE`**：`CASCADE` 表示“连同依赖这张表的外键约束一起级联清理”，防止删表时因外键引用报错；
> - **`BIGINT GENERATED ALWAYS AS IDENTITY`**：PostgreSQL 10+ 符合 SQL 标准的现代自增主键写法，比老教程里的 `SERIAL` 更严谨（禁止业务代码误手动塞入冲突 ID）；
> - **`CASE WHEN ... THEN ... ELSE ... END`**：SQL 里的 `if / elif / else` 条件分支表达式。

#### 在 PowerShell 中把 SQL 脚本喂给 PostgreSQL 16 执行

```powershell
Get-Content .\demos\M04\L02\schema_and_queries.sql -Raw -Encoding UTF8 | docker compose -f .\demos\M04\L02\docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U pyexpert -d shop_lab
```

> **命令参数拆解（拒绝盲抄）**：
> - `Get-Content ... -Raw -Encoding UTF8`：把 SQL 文件作为完整 UTF-8 字符串读出并通过管道 `|` 传给右侧命令；
> - `docker compose exec -T`：`-T` 表示**关闭伪终端分配（Disable TTY）**，当使用管道 `|` 重定向输入给容器内命令时必须加上 `-T`；
> - `psql -v ON_ERROR_STOP=1`：`psql` 是 PostgreSQL 官方命令行客户端，`-v ON_ERROR_STOP=1` 让脚本一旦遇到任何 SQL 报错立刻中止并返错，绝不静默跳过！

**预期终端输出（PostgreSQL 16 实测完整输出）**：

```text
>>> [1/3] 清理旧表并创建 4 张核心电商业务表（DDL）...
DROP TABLE
DROP TABLE
DROP TABLE
DROP TABLE
CREATE TABLE
CREATE TABLE
CREATE TABLE
CREATE TABLE
>>> [2/3] 灌入模拟电商业务数据（DML）...
INSERT 0 5
INSERT 0 5
INSERT 0 6
INSERT 0 9
UPDATE 1
>>> [3/3] 执行 6 组核心业务 SQL 查询实证...

=== 查询 1（INNER JOIN 多表联查）：所有已支付订单的完整购买明细 ===
     order_no     | username |    product_name     | unit_price | quantity | line_subtotal
------------------+----------+---------------------+------------+----------+---------------
 ORD-20260101-001 | alice    | 机械键盘 Pro 87     |     499.00 |        1 |        499.00
 ORD-20260101-001 | alice    | 静音无线鼠标 Air    |     199.00 |        1 |        199.00
 ORD-20260102-002 | alice    | 27寸 4K 显示器      |    1899.00 |        1 |       1899.00
 ORD-20260102-002 | alice    | PostgreSQL 实战指南 |      89.00 |        1 |         89.00
 ORD-20260103-003 | bob      | 机械键盘 Pro 87     |     499.00 |        2 |        998.00
 ORD-20260105-005 | carol    | 静音无线鼠标 Air    |     199.00 |        1 |        199.00
 ORD-20260105-005 | carol    | Python 后端架构演进 |     106.00 |        1 |        106.00
(7 rows)

=== 查询 2（LEFT JOIN 防漏人）：统计所有普通用户的已支付订单数与总消费（包含 0 单的 diana！） ===
 username | paid_order_count | paid_total_amount
----------+------------------+-------------------
 alice    |                2 |           2686.00
 bob      |                1 |            998.00
 carol    |                1 |            305.00
 diana    |                0 |                 0
(4 rows)

=== 查询 3（GROUP BY + HAVING）：按商品类目统计已支付销量与营收，筛选营收 >= 500 的热门类目 ===
 category | total_qty_sold | category_revenue
----------+----------------+------------------
 显示     |              1 |          1899.00
 外设     |              5 |          1895.00
(2 rows)

=== 查询 4（子查询 Subquery）：找出当前定价高于全店平均价的高客单价商品 ===
    sku     |      name      |  price  | store_avg_price
------------+----------------+---------+-----------------
 SKU-MN-003 | 27寸 4K 显示器 | 1899.00 |          558.80
(1 row)

=== 查询 5（CTE WITH 公用表表达式）：像写模块化代码一样分级统计用户消费等级 ===
 username | order_cnt | total_spent | customer_tier
----------+-----------+-------------+---------------
 alice    |         2 |     2686.00 | VIP-黄金
 bob      |         1 |      998.00 | VIP-白银
 carol    |         1 |      305.00 | 普通买家
 diana    |         0 |           0 | 沉默新客
(4 rows)

=== 查询 6（窗口函数 Window Function）：不折叠明细，同时算每类目销量冠军 + 每单占该用户消费占比 ===
 category |  top_product_name   | qty_sold | revenue | rank_in_category
----------+---------------------+----------+---------+------------------
 显示     | 27寸 4K 显示器      |        1 | 1899.00 |                1
 外设     | 机械键盘 Pro 87     |        3 | 1497.00 |                1
 图书     | Python 后端架构演进 |        1 |  106.00 |                1
(3 rows)

=== 查询 6 补充（窗口函数 SUM OVER）：查看每笔已支付订单占该用户历史总消费的百分比 ===
 username |     order_no     | total_amount | user_total_spent | pct_of_user_total
----------+------------------+--------------+------------------+-------------------
 alice    | ORD-20260101-001 |       698.00 |          2686.00 |              26.0
 alice    | ORD-20260102-002 |      1988.00 |          2686.00 |              74.0
 bob      | ORD-20260103-003 |       998.00 |           998.00 |             100.0
 carol    | ORD-20260105-005 |       305.00 |           305.00 |             100.0
(4 rows)
```

> **现在刷新你的 Adminer 页面（`http://127.0.0.1:18080`）**，左侧立刻出现了刚建好的 `users`、`products`、`orders`、`order_items` 四张表，你可以直接点进去查看数据与外键关系！
>
> **随时进出 `psql` 交互命令行速查（做课后 SQL 练习超好用）**：
> ```powershell
> docker compose -f .\demos\M04\L02\docker-compose.yml exec postgres psql -U pyexpert -d shop_lab
> ```
> 进入 `shop_lab=#` 提示符后常用 3 个元命令：`\dt`（列出所有表）、`\d orders`（查看 `orders` 表字段与约束）、`\q`（退出 `psql`）。

---

## 4. Python 连接数据库的两大底线：防 SQL 注入与连接池（L2）

### 4.1 什么是 SQL 注入（SQL Injection）？为什么堪称 Web 安全头号杀手？

**SQL 注入（SQL Injection，常年位居全球权威 Web 安全组织 OWASP 漏洞榜首）**的本质只有一句话：**程序把“不可信的用户输入数据”当成“可执行的 SQL 代码指令”直接拼在了一起！**

假设一个天真的登录接口这样拼 SQL：
```python
sql = f"SELECT id, username, role FROM demo_users WHERE username = '{username}' AND password_hash = '{password}'"
```
当黑客在“用户名”输入框里输入 **`admin' -- `**（注意 `--` 是 SQL 单行注释符，后面带一个空格），拼接出的 SQL 瞬间变成：
```sql
SELECT id, username, role FROM demo_users WHERE username = 'admin' -- ' AND password_hash = '随便填'
```
`-- ` 后面的密码校验被数据库引擎当成**注释**直接扔进了垃圾桶！黑客**连密码是什么都不知道**，直接以超级管理员 `admin` 身份大摇大摆闯进后台！更可怕的是，黑客甚至可以通过 **`UNION SELECT`**（把黑客自造的另一条查询结果拼接到原查询后面一起吐出来）拖走全库百万用户资料！

### 4.2 终极防线：参数化查询（Parameterized Query）+ 动态标识符白名单

```mermaid
flowchart LR
    subgraph Bad["❌ 天真拼接：代码与数据混成一锅粥"]
        U1["用户输入: admin' -- "] --> S1["f-string 拼接后整体交给 PG 解析\n语法树被恶意改写！"]
    end
    subgraph Good["✅ 参数化查询：代码骨架与数据物理隔离"]
        T["① 固定 SQL 模板\nWHERE username = %s AND password_hash = %s"] --> AST["PostgreSQL 先编译固定语法树"]
        U2["② 用户输入作为独立参数元组\n('admin\\' -- ', 'xxx')"] --> Bind["按纯字面量值安全绑定\n单引号和 -- 永远变不成 SQL 指令！"]
        AST --> Exec["安全执行查询"]
        Bind --> Exec
    end
```

1. **所有“数据值”（`WHERE` 条件值、`INSERT` 值、`UPDATE` 新值）100% 强制参数化**：
   - 正确写法：`cur.execute("SELECT ... WHERE username = %s", (username,))`（注意第二个参数必须是元组或列表！**千万不要把逗号 `,` 写成 `%`！** `sql % (username,)` 是 Python 字符串拼接，依然会被注入！）
2. **动态表名、列名、排序方向（`ORDER BY col DESC`）不能用 `%s` 占位符，怎么办？**
   - 必须用**严格白名单字典映射（Allowlist）**：把前端传来的字符串去后端写死的字典里查（如 `ALLOWED_ORDER_COLUMNS = {"id": "id", "username": "username"}`），查不到直接抛 `ValueError` 返回 `400 Bad Request`，绝不把用户输入直接塞进 SQL！

### 4.3 为什么生产环境绝不能“每次查询新建数据库连接”？（连接池 Connection Pool）

还记得 `M04-L01` 里短连接比 Keep-Alive 慢上百倍的震撼实测吗？**数据库连接比普通 HTTP 连接还要昂贵得多！**
1. **每次新建 PG 连接的 4 重高昂开销**：TCP 三次握手 →（可选 TLS 握手）→ **SCRAM-SHA-256**（PostgreSQL 16 默认的安全密码质询握手认证协议）→ **PostgreSQL 主进程专门 `fork`（操作系统克隆新进程的系统调用）出一个独立的后端进程（Backend Process）并分配数 MB 私有内存**！
2. **连接数上限雪崩**：PostgreSQL 默认 `max_connections` 只有 **`100`** 左右。如果 500 个并发请求同时各自新建一条连接，瞬间爆出 `FATAL: sorry, too many clients already`，全站瘫痪！
3. **工业界标准解法——连接池（Connection Pool，如 `psycopg_pool.ConnectionPool`）**：程序启动时预先建好一小批“热连接”（例如 `min_size=2, max_size=10`）养在池子里；哪个请求要查库，从池里 `with pool.connection() as conn:` **零毫秒借走一条**，查完自动归还回池（绝不真的断开 TCP）！既极速复用，又自动限流保护数据库不被撑爆！

### 4.4 Demo 2 实战：SQL 注入攻防 + 动态排序白名单 + 连接池实测

完整阅读 `demos/M04/L02/sql_injection_demo.py`（无任何省略）：

```python
# 文件路径：demos/M04/L02/sql_injection_demo.py
"""
M04-L02 核心 L2 Demo：SQL 注入攻击复现、参数化查询免疫、白名单防动态列注入与连接池实测

实验设计（3 个递进式真实后端安全与性能实验）：
  1. 实验 1（高危漏洞复现）：
     使用 f-string 拼接 SQL 实现登录校验，黑客输入 `admin' -- ` 或 `' OR '1'='1' -- `，
     直接注释掉密码判断条件，在完全不知道密码的情况下以超级管理员（admin）身份绕过登录！
  2. 实验 2（工业界防线）：
     改用【参数化查询（Parameterized Query）】（PostgreSQL 占位符 `%s` / SQLite 占位符 `?`），
     使用完全相同的攻击载荷再次攻击——数据库将输入严格视为“纯数据字面量”，攻击 100% 彻底失效！
     并顺带演示动态排序字段（ORDER BY）不能用占位符时的【白名单校验】标准写法。
  3. 实验 3（连接池性能实证）：
     连续执行 100 次查询，对比“每次新建/关闭数据库连接”与“连接池（Connection Pool）复用连接”
     的耗时差距，直观理解为什么生产级后端绝不裸连数据库。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  推荐（连接本节 Docker 启动的 PostgreSQL 16，需先安装 psycopg[binary] 与 psycopg-pool）：
      python .\\demos\\M04\\L02\\sql_injection_demo.py
  强制指定使用标准库 SQLite 离线快速复现相同 SQL 注入与防御原理（零第三方依赖）：
      python .\\demos\\M04\\L02\\sql_injection_demo.py --backend sqlite
"""

from __future__ import annotations

import argparse
import queue
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from typing import Any

# PostgreSQL 连接默认参数（与 demos/M04/L02/docker-compose.yml 完全对齐）
DEFAULT_PG_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15432/shop_lab"


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


# ------------------------------------------------------------------------------
# 后端适配器：优先使用真实 PostgreSQL 16 (psycopg v3 + psycopg_pool)，
# 若本机未安装 psycopg 或 Docker PG 未启动，则清晰提示并支持用内置 sqlite3 演示核心原理。
# ------------------------------------------------------------------------------


def _try_import_psycopg() -> tuple[Any | None, Any | None]:
    try:
        import psycopg  # type: ignore[import-not-found]
        from psycopg_pool import ConnectionPool  # type: ignore[import-not-found]

        return psycopg, ConnectionPool
    except ImportError:
        return None, None


def init_demo_table(conn: Any, is_postgres: bool) -> None:
    """准备干净的实验用账号表 demo_users（避免干扰业务表 users）。"""
    with closing(conn.cursor()) as cur:
        cur.execute("DROP TABLE IF EXISTS demo_users")
        if is_postgres:
            cur.execute(
                """
                CREATE TABLE demo_users (
                    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    username      VARCHAR(50)  NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role          VARCHAR(20)  NOT NULL
                )
                """
            )
            cur.executemany(
                "INSERT INTO demo_users (username, password_hash, role) VALUES (%s, %s, %s)",
                [
                    ("alice", "alice_secret_hash", "customer"),
                    ("bob", "bob_secret_hash", "customer"),
                    ("admin", "ultra_strong_admin_hash_999", "admin"),
                ],
            )
        else:
            cur.execute(
                """
                CREATE TABLE demo_users (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    username      TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role          TEXT NOT NULL
                )
                """
            )
            cur.executemany(
                "INSERT INTO demo_users (username, password_hash, role) VALUES (?, ?, ?)",
                [
                    ("alice", "alice_secret_hash", "customer"),
                    ("bob", "bob_secret_hash", "customer"),
                    ("admin", "ultra_strong_admin_hash_999", "admin"),
                ],
            )
    conn.commit()


# ==============================================================================
# 实验 1（反面教材）：天真的 f-string 字符串拼接 SQL -> 致命 SQL 注入！
# ==============================================================================


def vulnerable_login(conn: Any, username: str, password: str) -> tuple[int, str, str] | None:
    """
    【绝对禁止写入生产代码！】
    错误根源：把不可信的用户输入直接拼进 SQL 字符串，导致用户输入里的单引号 ' 与注释符 --
    直接改写了原本的 SQL 语法树结构！
    """
    bad_sql = (
        "SELECT id, username, role FROM demo_users "
        f"WHERE username = '{username}' AND password_hash = '{password}'"
    )
    print(f"    [危险 SQL 实际执行] {bad_sql}")
    with closing(conn.cursor()) as cur:
        cur.execute(bad_sql)
        row = cur.fetchone()
    return tuple(row) if row else None


# ==============================================================================
# 实验 2（工业标准）：参数化查询（Parameterized Query）-> 100% 免疫 SQL 注入！
# ==============================================================================


def safe_login(
    conn: Any,
    username: str,
    password: str,
    *,
    is_postgres: bool,
) -> tuple[int, str, str] | None:
    """
    【工业界铁律】SQL 代码骨架与用户数据彻底分离：
      - PostgreSQL (psycopg) 使用 `%s` 作为参数占位符（不是 Python 字符串格式化！）
      - SQLite (sqlite3) 使用 `?` 作为参数占位符
    数据库先编译固定 SQL 语法树，再把 params 当成纯文本字面量代入，单引号和 -- 永远不可能变成 SQL 指令！
    """
    placeholder = "%s" if is_postgres else "?"
    safe_sql = (
        f"SELECT id, username, role FROM demo_users "
        f"WHERE username = {placeholder} AND password_hash = {placeholder}"
    )
    with closing(conn.cursor()) as cur:
        cur.execute(safe_sql, (username, password))
        row = cur.fetchone()
    return tuple(row) if row else None


# 动态排序字段无法用参数化占位符，必须用【严格白名单映射】防御注入！
ALLOWED_ORDER_COLUMNS: dict[str, str] = {
    "id": "id",
    "username": "username",
    "role": "role",
}
ALLOWED_ORDER_DIRS: dict[str, str] = {
    "asc": "ASC",
    "desc": "DESC",
}


def safe_list_users_sorted(conn: Any, sort_by: str, sort_dir: str) -> list[tuple[int, str, str]]:
    """演示 ORDER BY 动态字段的安全白名单写法。"""
    col = ALLOWED_ORDER_COLUMNS.get(sort_by.lower())
    direction = ALLOWED_ORDER_DIRS.get(sort_dir.lower())
    if col is None or direction is None:
        raise ValueError(f"拦截到非法排序参数：sort_by={sort_by!r}, sort_dir={sort_dir!r}")

    # 经过白名单查表得到的 col 与 direction 完全源自后端硬编码常量，绝不混入用户输入！
    sql = f"SELECT id, username, role FROM demo_users ORDER BY {col} {direction}"
    with closing(conn.cursor()) as cur:
        cur.execute(sql)
        return [tuple(r) for r in cur.fetchall()]


def run_injection_experiments(conn: Any, *, is_postgres: bool) -> None:
    section("实验 1（触目惊心）：字符串拼接 SQL 被万能密码直接攻破！")

    print("  [场景 A：正常用户输入错误密码]")
    res_normal = vulnerable_login(conn, "alice", "wrong_password")
    print(f"    登录结果：{res_normal}（符合预期：密码错，拒绝登录）")

    print("\n  [场景 B：黑客攻击载荷 1 -> 精准冒充管理员 admin' -- ]")
    # 末尾的 `-- ` 是 SQL 单行注释（注意 -- 后面带空格），直接把后面的 AND password_hash = ... 整段注释掉！
    payload_admin = "admin' -- "
    res_hack1 = vulnerable_login(conn, payload_admin, "随便瞎填的密码")
    print(f"    登录结果：{res_hack1}  <-- [严重事故！黑客零密码直接以 admin 管理员身份登录成功！]")

    print("\n  [场景 C：黑客攻击载荷 2 -> 恒真条件绕过 ' OR '1'='1' -- ]")
    payload_or = "' OR '1'='1' -- "
    res_hack2 = vulnerable_login(conn, payload_or, "xxx")
    print(f"    登录结果：{res_hack2}  <-- [严重事故！WHERE 条件恒为真，直接吐出表中第一条账号！]")

    section("实验 2（终极防线）：改用参数化查询 + 动态列白名单，攻击 100% 失效！")

    for name, payload in [("载荷 1 (admin' -- )", payload_admin), ("载荷 2 (' OR '1'='1' -- )", payload_or)]:
        res_safe = safe_login(conn, payload, "随便瞎填的密码", is_postgres=is_postgres)
        print(f"  [参数化查询拦截 {name}] 登录结果 = {res_safe}（安全！系统老实寻找字面用户名，查无此人）")

    res_ok = safe_login(conn, "admin", "ultra_strong_admin_hash_999", is_postgres=is_postgres)
    print(f"  [参数化查询正常登录 admin]      登录结果 = {res_ok}（合法凭据正常放行）")

    print("\n  [进阶防线：ORDER BY 动态排序字段白名单校验]")
    print(f"    合法请求 (username, desc) -> {safe_list_users_sorted(conn, 'username', 'desc')}")
    try:
        safe_list_users_sorted(conn, "id; DROP TABLE demo_users; --", "asc")
    except ValueError as exc:
        print(f"    恶意排序载荷已被白名单秒拒 -> {exc}")


# ==============================================================================
# 实验 3（工程必知）：每次裸建连接 vs 连接池（Connection Pool）性能对比
# ==============================================================================


class MiniSqlitePool:
    """仅用于离线 SQLite 模式的教学极简连接池，直观演示“预建 + 借出 + 归还”原理。"""

    def __init__(self, db_path: str, pool_size: int = 4) -> None:
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=pool_size)
        for _ in range(pool_size):
            self._pool.put(sqlite3.connect(db_path, check_same_thread=False))

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._pool.get()
        try:
            yield conn
        finally:
            self._pool.put(conn)

    def close(self) -> None:
        while not self._pool.empty():
            self._pool.get().close()


def run_pool_benchmark_postgres(psycopg: Any, pool_cls: Any, dsn: str, queries: int = 100) -> None:
    section(f"实验 3（PostgreSQL 16 实测）：裸建连接 vs 连接池执行 {queries} 次查询")

    # 模式 A：每次查询都重新建立 TCP + PG 认证 + 进程分配 + 断开
    t0 = time.perf_counter()
    for _ in range(queries):
        with psycopg.connect(dsn) as conn:
            with closing(conn.cursor()) as cur:
                cur.execute("SELECT id, username FROM demo_users WHERE username = %s", ("alice",))
                assert cur.fetchone() is not None
    raw_ms = (time.perf_counter() - t0) * 1000

    # 模式 B：使用工业级 psycopg_pool.ConnectionPool 复用已建立的长连接
    with pool_cls(conninfo=dsn, min_size=2, max_size=4, open=True) as pool:
        pool.wait()  # 等待连接池预热完成
        t0 = time.perf_counter()
        for _ in range(queries):
            with pool.connection() as conn:
                with closing(conn.cursor()) as cur:
                    cur.execute("SELECT id, username FROM demo_users WHERE username = %s", ("alice",))
                    assert cur.fetchone() is not None
        pool_ms = (time.perf_counter() - t0) * 1000

    speedup = raw_ms / pool_ms if pool_ms > 0 else 0.0
    print(f"  [模式 A：每次裸建 PG 连接] {queries} 次查询总耗时 = {raw_ms:>7.2f} ms（反复握手 + 认证 + 创建后端进程）")
    print(f"  [模式 B：ConnectionPool]   {queries} 次查询总耗时 = {pool_ms:>7.2f} ms（零新建开销，直接借用热连接！）")
    print(f"  >>> 实测结论：连接池提速约 {speedup:.1f}x，并避免高并发下瞬间打爆 PostgreSQL 的 max_connections 上限！")


def run_pool_benchmark_sqlite(db_path: str, queries: int = 200) -> None:
    section(f"实验 3（SQLite 离线模拟）：反复开关文件连接 vs 连接池复用执行 {queries} 次查询")

    t0 = time.perf_counter()
    for _ in range(queries):
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, username FROM demo_users WHERE username = ?", ("alice",))
            assert cur.fetchone() is not None
        finally:
            conn.close()
    raw_ms = (time.perf_counter() - t0) * 1000

    pool = MiniSqlitePool(db_path, pool_size=4)
    try:
        t0 = time.perf_counter()
        for _ in range(queries):
            with pool.connection() as conn:
                cur = conn.cursor()
                cur.execute("SELECT id, username FROM demo_users WHERE username = ?", ("alice",))
                assert cur.fetchone() is not None
        pool_ms = (time.perf_counter() - t0) * 1000
    finally:
        pool.close()

    speedup = raw_ms / pool_ms if pool_ms > 0 else 0.0
    print(f"  [模式 A：每次重新 connect] {queries} 次查询总耗时 = {raw_ms:>7.2f} ms")
    print(f"  [模式 B：连接池借用复用]   {queries} 次查询总耗时 = {pool_ms:>7.2f} ms")
    print(f"  >>> 实测结论：即使无网络开销也提速 {speedup:.1f}x；在真实 PostgreSQL（含 TCP 握手 + 认证）下提速更悬殊（通常 10x~50x）！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L02 SQL 注入攻击复现、参数化防御与连接池实测")
    parser.add_argument(
        "--backend",
        choices=["auto", "postgres", "sqlite"],
        default="auto",
        help="选择数据库引擎：auto（优先连 Docker PG，不可用时回退 SQLite）/ postgres / sqlite",
    )
    parser.add_argument(
        "--dsn",
        default=DEFAULT_PG_DSN,
        help=f"PostgreSQL 连接串（默认 {DEFAULT_PG_DSN}）",
    )
    parser.add_argument(
        "--queries",
        type=int,
        default=100,
        help="实验 3 连接池压测查询次数（默认 100）",
    )
    args = parser.parse_args()

    psycopg, pool_cls = _try_import_psycopg()
    use_postgres = False

    if args.backend in ("auto", "postgres"):
        if psycopg is not None and pool_cls is not None:
            try:
                with psycopg.connect(args.dsn, connect_timeout=3) as test_conn:
                    with closing(test_conn.cursor()) as cur:
                        cur.execute("SELECT version()")
                        pg_ver = cur.fetchone()[0].split(",")[0]
                use_postgres = True
                print(f"[数据库引擎] 已成功连接真实 Docker PostgreSQL -> {pg_ver}")
            except Exception as exc:
                if args.backend == "postgres":
                    raise SystemExit(
                        f"[错误] 无法连接 PostgreSQL（{exc}）。\n"
                        "请先运行：docker compose -f .\\demos\\M04\\L02\\docker-compose.yml up -d"
                    ) from exc
                print(f"[提示] 未检测到运行中的 Docker PostgreSQL（{exc}），自动切换至内置 SQLite 演示核心原理。")
        else:
            if args.backend == "postgres":
                raise SystemExit(
                    "[错误] 当前环境尚未安装 psycopg 驱动。\n"
                    '请先运行：pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"'
                )
            print(
                "[提示] 当前环境尚未安装 psycopg/psycopg-pool，自动切换至内置 SQLite 演示核心原理。\n"
                '       安装驱动后即可直连 Docker PG 16：pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"'
            )

    if use_postgres:
        assert psycopg is not None and pool_cls is not None
        with psycopg.connect(args.dsn) as conn:
            init_demo_table(conn, is_postgres=True)
            run_injection_experiments(conn, is_postgres=True)
        run_pool_benchmark_postgres(psycopg, pool_cls, args.dsn, queries=args.queries)
    else:
        import os
        import tempfile

        tmp_fd, tmp_db = tempfile.mkstemp(prefix="m04_l02_demo_", suffix=".sqlite3")
        os.close(tmp_fd)
        try:
            conn = sqlite3.connect(tmp_db)
            try:
                init_demo_table(conn, is_postgres=False)
                run_injection_experiments(conn, is_postgres=False)
            finally:
                conn.close()
            run_pool_benchmark_sqlite(tmp_db, queries=max(args.queries, 200))
        finally:
            if os.path.exists(tmp_db):
                os.remove(tmp_db)

    print("\n[M04-L02 SQL 安全与连接池实证实验全部完成]")


if __name__ == "__main__":
    main()
```

> **Python 操作数据库（DB-API 2.0）核心概念顺手科普**：
> - **`DSN`（Data Source Name，数据库连接串）**：形如 `postgresql://用户名:密码@主机:端口/库名`，把连库所需全部信息浓缩成一行标准 URI；
> - **连接（`Connection`）vs 游标（`Cursor`）**：`Connection` 是通往数据库的 TCP 管道；`Cursor`（`conn.cursor()`）是你在这根管道里执行单条 SQL、逐条拉取结果（`fetchone()` / `fetchall()`）的工作手柄；
> - **`conn.commit()`**：凡是修改数据（`CREATE / INSERT / UPDATE / DELETE`）的操作，默认都在一个**事务**里暂存，必须显式 `commit()` 提交才会真正持久化落盘（`M04-L04` 将深挖事务与回滚！）；
> - **`with closing(conn.cursor()) as cur:`**：`psycopg` 游标原生支持 `with`，但内置 `sqlite3` 游标不支持；用标准库 `contextlib.closing` 包一层，即可统一保证两种驱动用完游标后自动调用 `.close()` 绝不泄漏！

#### 运行 Demo 2

```powershell
python .\demos\M04\L02\sql_injection_demo.py
```

**预期终端输出（下方为离线自动降级模式本地实测真实输出；若已安装 `psycopg` 并启动 Docker PG 16，脚本会自动打印 `[数据库引擎] 已成功连接真实 Docker PostgreSQL -> PostgreSQL 16.x`，实验 3 提速通常更悬殊，可达 10x~50x）**：

```text
[提示] 当前环境尚未安装 psycopg/psycopg-pool，自动切换至内置 SQLite 演示核心原理。
       安装驱动后即可直连 Docker PG 16：pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"

==========================================================================
 实验 1（触目惊心）：字符串拼接 SQL 被万能密码直接攻破！
==========================================================================
  [场景 A：正常用户输入错误密码]
    [危险 SQL 实际执行] SELECT id, username, role FROM demo_users WHERE username = 'alice' AND password_hash = 'wrong_password'
    登录结果：None（符合预期：密码错，拒绝登录）

  [场景 B：黑客攻击载荷 1 -> 精准冒充管理员 admin' -- ]
    [危险 SQL 实际执行] SELECT id, username, role FROM demo_users WHERE username = 'admin' -- ' AND password_hash = '随便瞎填的密码'
    登录结果：(3, 'admin', 'admin')  <-- [严重事故！黑客零密码直接以 admin 管理员身份登录成功！]

  [场景 C：黑客攻击载荷 2 -> 恒真条件绕过 ' OR '1'='1' -- ]
    [危险 SQL 实际执行] SELECT id, username, role FROM demo_users WHERE username = '' OR '1'='1' -- ' AND password_hash = 'xxx'
    登录结果：(1, 'alice', 'customer')  <-- [严重事故！WHERE 条件恒为真，直接吐出表中第一条账号！]

==========================================================================
 实验 2（终极防线）：改用参数化查询 + 动态列白名单，攻击 100% 失效！
==========================================================================
  [参数化查询拦截 载荷 1 (admin' -- )] 登录结果 = None（安全！系统老实寻找字面用户名，查无此人）
  [参数化查询拦截 载荷 2 (' OR '1'='1' -- )] 登录结果 = None（安全！系统老实寻找字面用户名，查无此人）
  [参数化查询正常登录 admin]      登录结果 = (3, 'admin', 'admin')（合法凭据正常放行）

  [进阶防线：ORDER BY 动态排序字段白名单校验]
    合法请求 (username, desc) -> [(2, 'bob', 'customer'), (1, 'alice', 'customer'), (3, 'admin', 'admin')]
    恶意排序载荷已被白名单秒拒 -> 拦截到非法排序参数：sort_by='id; DROP TABLE demo_users; --', sort_dir='asc'

==========================================================================
 实验 3（SQLite 离线模拟）：反复开关文件连接 vs 连接池复用执行 200 次查询
==========================================================================
  [模式 A：每次重新 connect] 200 次查询总耗时 =   38.35 ms
  [模式 B：连接池借用复用]   200 次查询总耗时 =    6.29 ms
  >>> 实测结论：即使无网络开销也提速 6.1x；在真实 PostgreSQL（含 TCP 握手 + 认证）下提速更悬殊（通常 10x~50x）！

[M04-L02 SQL 安全与连接池实证实验全部完成]
```

#### 学完后清理实验容器（释放 Windows 内存）

```powershell
# 停止容器（保留数据卷，下次 up -d 数据还在）
docker compose -f .\demos\M04\L02\docker-compose.yml down

# 如需连同数据卷一起彻底清空重建
docker compose -f .\demos\M04\L02\docker-compose.yml down -v
```

---

## 5. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | PowerShell 敲 `pip install psycopg[binary]` 报错：`no matches found` 或无法解析包名 | PowerShell 会把不带引号的方括号 `[binary]` 当作通配符解释！ | **永远给含方括号的 pip 包名加双引号**：`pip install "psycopg[binary]>=3.2,<4.0"`。 |
| **坑 2** | 管道执行 SQL 报错：`the input device is not a TTY. If you are using mintty...` | `docker compose exec` 默认尝试分配交互式终端（TTY），与 PowerShell 管道 `\|` 冲突。 | 加上 **`-T`** 参数即可：`docker compose ... exec -T postgres psql ...`。 |
| **坑 3** | PowerShell 管道执行含中文的 SQL 后，查出来中文全是乱码 | Windows PowerShell 5.1 的 `Get-Content` 默认按系统本地代码页（GBK）读文件而非 UTF-8！ | 务必同时加 **`-Raw -Encoding UTF8`**，且尽量确保终端已完成 `M01-L01` 的 UTF-8 配置（`chcp 65001`）。 |
| **坑 4** | 打开浏览器 `http://127.0.0.1:18080` 登录 Adminer，服务器填 `127.0.0.1` 或 `localhost` 报错 `Connection refused` | Adminer 自己跑在**另一个 Docker 容器**里！对 Adminer 容器而言，`127.0.0.1` 是它自己，不是 PostgreSQL 容器！ | 服务器（Server）栏必须填 Compose 里的服务名 **`postgres`**（端口默认 `5432`，不用填宿主机映射端口 `15432`！）。 |
| **坑 5** | Python 连 PG 报错：`connection to server at "127.0.0.1", port 15432 failed: Connection refused` | Docker 容器刚启动还没初始化完成，或者未运行 `docker compose up -d`。 | 运行 `docker compose -f .\demos\M04\L02\docker-compose.yml ps`，确认 `postgres` 状态变成 **`(healthy)`** 后再跑 Python 脚本。 |
| **坑 6** | 写 `psycopg` 参数化查询传单参数时写成 `cur.execute("SELECT ... WHERE id = %s", (user_id))` 报错 `TypeError: query parameters should be a sequence` | Python 里 `(user_id)` 不带逗号只是普通括号，**不是元组**！ | 单元素元组必须补一个尾随逗号：**`(user_id,)`**，或写成单元素列表 **`[user_id]`**！ |

---

## 6. 分层练习、参考答案与自测 DoD

### 6.1 基础巩固题（3 题）

**题 1（抓出 `LEFT JOIN` 的隐蔽退化 Bug）**：  
有同事写了一段统计“所有普通用户的已支付订单数”的 SQL，结果 0 订单的 `diana` 凭空消失了！请指出下面 SQL 里的 **2 处错误**并修复：
```sql
SELECT u.username, COUNT(*) AS paid_cnt
FROM users AS u
LEFT JOIN orders AS o ON u.id = o.user_id
WHERE u.role = 'customer' AND o.status = 'paid'
GROUP BY u.id, u.username;
```

**题 2（判断以下 3 段 Python SQL 代码哪些存在 SQL 注入漏洞）**：
```python
# 代码 A
cur.execute("SELECT * FROM users WHERE email = %s" % (email,))

# 代码 B
cur.execute("SELECT * FROM users WHERE email = %s", (email,))

# 代码 C
cur.execute(f"SELECT * FROM products ORDER BY {user_input_col} DESC")
```

**题 3（理解 `WHERE` vs `HAVING` 与 `NUMERIC` 类型）**：  
1. 为什么下面语句会报错：`SELECT category, SUM(price) AS total_p FROM products WHERE SUM(price) > 500 GROUP BY category;`？请改正。
2. 为什么电商商品表的价格列要定义为 `NUMERIC(10, 2)` 而不是 `DOUBLE PRECISION`（浮点）？

---

### 6.2 进阶实战题（2 题｜真刀真枪写 SQL 与设计表）

**题 4（编写多表聚合 + CTE + 窗口函数业务报表 SQL）**：  
基于本节已建好的 `shop_lab` 四张表（`users` / `products` / `orders` / `order_items`），写出一条 PostgreSQL 查询语句，输出**“从未被任何已支付订单买过的商品（滞销商品）”**（提示：可以用 `LEFT JOIN ... IS NULL` 或 `NOT EXISTS` 子查询）。在你的 Docker PostgreSQL 16 中亲自跑通验证结果（看看哪个商品没卖出去过，或者手动插入一件新滞销商品验证！）。

**题 5（扩展 ER 建模：为电商系统新增“优惠券（Coupons）”功能）**：  
产品经理新提需求：“用户领取优惠券后，下单时可以勾选使用 1 张优惠券抵扣金额（满减券，如满 500 减 50）；一张优惠券模板可以被 1000 个用户领取，每个用户领到属于自己的券实例，下单用完后标记为已使用并关联到具体订单。”  
请你思考并画出/写出需要新增哪 **2 张表**（提示：券模板表 vs 用户领券实例表），并写出核心主键、外键与防止重复核销的关键约束！

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
隐藏的 **2 处错误**：
1. **`o.status = 'paid'` 错写在了 `WHERE` 中**：对于 0 订单的 `diana`，右表 `o.status` 为 `NULL`，放到 `WHERE` 会把 `diana` 直接过滤掉，导致 `LEFT JOIN` 退化为 `INNER JOIN`！必须移到 **`ON u.id = o.user_id AND o.status = 'paid'`** 中；
2. **`COUNT(*)` 会把右表为 `NULL` 的左表保留行也计为 `1`**：导致 `diana` 被误算成有 1 笔订单！必须改成 **`COUNT(o.id)`**（自动忽略 `NULL`）。

**修复后 SQL**：
```sql
SELECT u.username, COUNT(o.id) AS paid_cnt
FROM users AS u
LEFT JOIN orders AS o
    ON u.id = o.user_id AND o.status = 'paid'
WHERE u.role = 'customer'
GROUP BY u.id, u.username;
```

#### 题 2 参考答案
- **代码 A（高危漏洞！）**：中间用的是 **`%`**（Python 字符串格式化操作符，直接把 `email` 拼进 SQL 字符串），**不是参数化查询**！
- **代码 B（安全！）**：中间用的是逗号 **`,`**, 把参数元组 `(email,)` 作为 `execute()` 的第二个参数交给数据库驱动做参数化绑定！
- **代码 C（高危漏洞！）**：`ORDER BY` 直接用 f-string 拼用户输入，黑客可注入子查询或报错注入——必须用**白名单字典**映射校验！

#### 题 3 参考答案
1. `WHERE` 在 `GROUP BY` 之前执行，不能包含聚合函数 `SUM()`；应改为 **`HAVING`**：
   ```sql
   SELECT category, SUM(price) AS total_p
   FROM products
   GROUP BY category
   HAVING SUM(price) > 500;
   ```
2. 浮点数采用二进制 IEEE 754 近似表示，无法精确表示 `0.1`、`0.2` 等十进制小数，累计求和会出现 `0.00000000000004` 级别的财务误差；`NUMERIC(10, 2)` 按十进制精确存储，保证分毫不差。

#### 题 4 参考答案
推荐工业级写法（`NOT EXISTS` 语义清晰且易于利用索引）：
```sql
SELECT p.id, p.sku, p.name, p.price
FROM products AS p
WHERE NOT EXISTS (
    SELECT 1
    FROM order_items AS oi
    INNER JOIN orders AS o ON o.id = oi.order_id
    WHERE oi.product_id = p.id
      AND o.status = 'paid'
);
```
> 在当前初始测试数据中，5 件商品在已支付订单里均至少售出 1 件，因此返回 0 行；你可以先 `INSERT INTO products (sku, name, category, price, stock) VALUES ('SKU-NEW-006', '人体工学脚踏', '外设', 129.00, 30);` 再重跑上面的查询，立刻精准揪出这件 0 销量新品！

#### 题 5 参考答案
需拆分为 **优惠券模板表（`coupon_templates`）** 与 **用户领券实例表（`user_coupons`）**（1:N 关系），并在 `orders` 表增加可空外键 `user_coupon_id`（或由 `user_coupons.used_order_id` 反指）：
```sql
-- 1. 优惠券模板表（运营配置：满 500 减 50，总发行量 1000 张）
CREATE TABLE coupon_templates (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title           VARCHAR(100)   NOT NULL,
    min_order_amt   NUMERIC(10, 2) NOT NULL CHECK (min_order_amt >= 0),
    discount_amount NUMERIC(10, 2) NOT NULL CHECK (discount_amount > 0),
    total_quota     INTEGER        NOT NULL CHECK (total_quota > 0),
    expires_at      TIMESTAMPTZ    NOT NULL
);

-- 2. 用户领券实例表（每人每模板限领 1 张 -> UNIQUE (template_id, user_id)）
CREATE TABLE user_coupons (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template_id   BIGINT      NOT NULL REFERENCES coupon_templates(id) ON DELETE RESTRICT,
    user_id       BIGINT      NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status        VARCHAR(20) NOT NULL DEFAULT 'unused'
                  CHECK (status IN ('unused', 'used', 'expired')),
    used_order_id BIGINT      UNIQUE REFERENCES orders(id) ON DELETE RESTRICT, -- UNIQUE 防止一张券被两笔订单重复核销！
    claimed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (template_id, user_id)
);
```

</details>

---

### 6.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可进入下一课 **`M04-L03`（数据库性能命脉：B+Tree 索引与执行计划调优）**：

- [ ] **Docker 环境验通**：成功用 `docker compose` 一键启动 PostgreSQL 16 + Adminer，并通过 `psql` 跑通 `schema_and_queries.sql` 全部 6 组查询、在 Adminer 页面看到 4 张表与数据。
- [ ] **掌握四表 ER 建模**：能说清为何拆分 `order_items` 解决 M:N 关系，以及为何 `unit_price_snapshot` 是“业务必需的适度反范式”。
- [ ] **手写核心 SQL**：能不查笔记写出带 `LEFT JOIN`、`GROUP BY + HAVING`、`WITH` CTE 与 `ROW_NUMBER() OVER (PARTITION BY ...)` 的业务查询。
- [ ] **筑牢安全与性能底线**：亲手运行 `sql_injection_demo.py` 观察注入攻破与参数化免疫全过程，牢记“数据用占位符、动态列用白名单、生产必用连接池”。
