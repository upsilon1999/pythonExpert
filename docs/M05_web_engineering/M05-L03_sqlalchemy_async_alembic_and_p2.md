# M05-L03｜异步数据持久层：SQLAlchemy 2.0 Async 与 Alembic 迁移（+ 完成 P2 最终版）

> **所属阶段**：M05 现代 Python Web 工程化实战（第 3 / 7 单元｜**`L3 困难` & 项目 2 最终版交付里程碑**）  
> **前置依赖**：`M04-L02`（PostgreSQL 建模与 SQL）、`M04-L06`（P2 短链原型）、`M05-L02`（分层架构、Depends、`pydantic-settings`）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M05/L03/async_orm_n_plus_1/docker-compose.yml`（本节独立 PostgreSQL 16 实验室，端口 `15453`）
> - `demos/M05/L03/async_orm_n_plus_1/n_plus_1_and_greenlet_lab.py`（L3 核心 Demo：实证 `MissingGreenlet` 爆雷、N+1 雪崩 21 条 SQL、`selectinload` 2 条 SQL 正解与 `expire_on_commit=False` 铁律）
> - `projects/p2_url_shortener/`（**正式交付项目 2 最终版 v1.0.0**：完整异步 FastAPI + SQLAlchemy 2.0 Async + Alembic 版本化迁移 + Redis 7 + 9 条全绿测试套件！）

---

## 0. 本节学习导航与知识点难度分析

上一课（`M05-L02`），我们用 `Protocol` + FastAPI `Depends` 为数据仓储层留出了标准的“Type-C 插槽”。今天，我们将为这台现代 Web 引擎正式接上 Python 后端生态最核心的持久层双剑客：
1. **ORM（Object-Relational Mapping，对象关系映射，把数据库里的表和行自动映射成 Python 类和对象，既能享受强类型提示与防 SQL 注入，又能随时下钻写原生级复杂查询）** —— 工业绝对标准 **SQLAlchemy 2.0 Async**（搭配 **Cython（把 Python 代码编译成 C 语言机器码以极大提速的编译器）** 加速的高性能纯异步 PostgreSQL 驱动 **`asyncpg`**）；
2. **Alembic（SQLAlchemy 官方配套的版本化数据库迁移工具，相当于数据库表结构的 “Git”）** —— 彻底告别“手工登录生产库敲 `ALTER TABLE` 改崩线上表”的草台班子操作！

学完并实测完核心原理后，我们还会把 `M04-L06` 启动的 **项目 2（`P2-mini-url-shortener`）** 正式升级交付为 **v1.0.0 异步工程最终版**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **异步引擎（`create_async_engine` + `asyncpg`）与连接池调参** | `L2` | ① 搞混连接串协议头：异步 PostgreSQL 必须写 `postgresql+asyncpg://...`（写 `postgresql://` 会报缺少同步驱动错！）；② 不理解 `pool_size`、`max_overflow`、`pool_pre_ping`、`pool_recycle` 各自保护什么，经常全用默认裸奔上线导致防火墙断连报错；③ 忘了配置 **`expire_on_commit=False`** 导致 `await session.commit()` 后一读字段就炸异常！ |
| **SQLAlchemy 2.0 声明式模型（`Mapped`）与 `select()` 语句** | `L2` | 网上充斥大量过时的 SQLAlchemy 1.x 旧写法（`Column(Integer)`、`session.query(User).filter(...)`），与 2.0 现代强类型写法（`Mapped[int] = mapped_column(...)`、`await session.scalars(select(User).where(...))`）混看极易懵圈！**本课程 100% 统一采用现代 2.0 标准！** |
| **异步 ORM 最大坑：懒加载 `MissingGreenlet` 报错与 `selectinload` / N+1 查询雪崩** | `L3` | ① 同步 ORM 里习惯了 `user.orders` 随手点一下就自动补发 SQL（**懒加载，Lazy Loading**），结果一到异步模式就当场炸出诡异报错 `MissingGreenlet`（看不懂什么是 greenlet、为什么报错！）；② 为了绕开报错自作聪明写 `for u in users: await session.scalars(select(Order)...)`，直接酿成 **N+1 查询雪崩**（20 个用户发 21 条 SQL，1,000 个用户发 1,001 条 SQL 把数据库打穿！）。 |
| **Alembic 版本化数据库迁移（`autogenerate` / `upgrade` / `downgrade`）** | `L2` | ① 不明白为什么不能每次靠 `Base.metadata.create_all()` 建表（`create_all` 只会新建不存在的表，绝不会帮已有表加字段、改索引，更无法回滚！）；② 忘了在 `alembic/env.py` 挂载 `target_metadata = Base.metadata` 导致 `--autogenerate` 生成空迁移脚本；③ **中文 Windows 11 专属暗坑**：`alembic.ini` 默认按系统本地编码（GBK）读取，里面一旦写中文注释直接炸 `UnicodeDecodeError`！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（真实 PostgreSQL 16 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo（核心 L3）：`MissingGreenlet` 爆雷 vs N+1 雪崩 21 条 SQL vs `selectinload` 2 条 SQL 压缩** | **餐厅点 20 桌外卖（每桌 3 道菜）**：<br>• **异步懒加载（`MissingGreenlet`）**：只拿了 20 张桌号牌回家，掀开盖子时才发现没带菜，想隔空瞬间把菜变出来——系统当场报错拒收！<br>• **N+1 循环查询**：跑回餐厅 20 趟，每次只取 1 桌的菜（总共跑 **21 趟**！）；<br>• **`selectinload` 预加载**：第 1 趟拿齐 20 张桌号清单，第 2 趟直接喊一声“把 1~20 号桌的菜一次性打包！”（总共只跑 **2 趟**！）。 | `demos/M05/L03/async_orm_n_plus_1/n_plus_1_and_greenlet_lab.py` | 查 20 位用户 × 3 笔订单（共 60 笔）：<br>① 懒加载直接炸出 **`MissingGreenlet`**；<br>② 循环补查发出整整 **`21 条 SQL`（16.96 ms）**；<br>③ 仅加 `.options(selectinload(User.orders))` 瞬间压成 **`2 条 SQL`（5.72 ms，SQL 数骤降 10.5 倍！）**；<br>④ 实证 `expire_on_commit=True` 提交后读属性同样炸 `MissingGreenlet`！ | SQLAlchemy 异步 `greenlet` 桥接机制禁止隐式属性 I/O；`selectinload`（`WHERE user_id IN (...)`）防 N+1 且避免 `JOIN` 笛卡尔积行爆炸；`expire_on_commit=False` 保会话安全。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **彻底征服异步 ORM 核心与陷阱**：熟练配置 `create_async_engine` 连接池与 `async_sessionmaker(expire_on_commit=False)`，能用 `Mapped` / `select()` 编写强类型异步 CRUD，一眼识别并根治 `MissingGreenlet` 与 N+1 查询雪崩。
2. **掌握 Alembic 数据库版本控制**：独立完成 `alembic upgrade head`、`alembic downgrade -1`、`alembic current` 与 `alembic check`（零漂移校验），绝不手动修改线上表结构。
3. **正式交付项目 2（`P2-mini-url-shortener` v1.0.0 最终版）**：在本地 Docker PG 16 + Redis 7 跑通全套 Alembic 迁移、9 条全绿单元测试与异步集成测试、FastAPI 302 跳转、防穿透与 ZSet 实时热榜！

---

## 1. 环境准备：安装 SQLAlchemy 2.0 Async、asyncpg、Alembic 与 Redis

如果你使用项目 2 专属环境（`projects/p2_url_shortener/environment.yml`），以下全部依赖已一键配齐；若继续沿用 `pyexpert` 环境，请在 Windows 11 PowerShell 执行：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "sqlalchemy>=2.0,<3.0" "asyncpg>=0.30,<1.0" "alembic>=1.14,<2.0" "greenlet>=3.0,<4.0" "redis>=5.0,<6.0" "pytest-asyncio>=0.24,<1.0"
```

> **为什么还要装 `greenlet`？**  
> **`greenlet`（Python 轻量级微协程切换库）** 是 SQLAlchemy 2.0 异步扩展层的底层引擎，负责把 SQLAlchemy 庞大的 SQL 编译/ORM 内部核心无缝桥接到 Python `asyncio` 事件循环中。没有 `greenlet`，调用 `create_async_engine` 会直接报错！

验证核心依赖版本：

```powershell
python -c "import sqlalchemy, asyncpg, alembic, greenlet, redis; print('sqlalchemy:', sqlalchemy.__version__, '| asyncpg:', asyncpg.__version__, '| alembic:', alembic.__version__, '| redis:', redis.__version__)"
```

**预期终端输出**：

```text
sqlalchemy: 2.0.51 | asyncpg: 0.30.0 | alembic: 1.18.5 | redis: 5.3.1
```

---

## 2. SQLAlchemy 2.0 Async 核心心法：连接池、强类型模型与 `flush()` vs `commit()`（L2）

### 2.1 异步引擎连接池 5 大黄金参数（生产防崩底座）

每一次建立 TCP + PostgreSQL 身份认证连接都要消耗 `5~30 ms` 和数 MB 内存，所以 `create_async_engine` 内部默认维护一个 **连接池（Connection Pool，提前建好并反复复用的数据库连接蓄水池）**。生产环境必调以下 5 个参数：

```python
engine = create_async_engine(
    "postgresql+asyncpg://user:pass@127.0.0.1:5432/dbname",
    echo=False,          # 开发调试可短暂开 True 打印每条 SQL；生产必须 False 防刷爆日志！
    pool_size=10,        # 常驻池中的连接数（平时够用）
    max_overflow=20,     # 突发流量时允许临时多建的连接数（总并发连接上限 = 10 + 20 = 30）
    pool_timeout=30,     # 30 条全被占满时，新请求最多等 30 秒，超时抛异常快速失败防雪崩
    pool_pre_ping=True,  # 每次借连接前发极轻量探活，自动丢弃被数据库重启/防火墙掐断的“僵尸连接”
    pool_recycle=1800,   # 每条连接最多活 30 分钟强制回收重建，防长连接老化
)
```

> **会话工厂铁律**：创建 `async_sessionmaker` 时**必须写 `expire_on_commit=False`**！默认 `True` 会在每次 `await session.commit()` 后把对象内存中所有属性标成“已过期”，你在路由返回 `UserPublic` 时 FastAPI 读取 `user.username` 会试图隐式发 `SELECT` 刷新——在异步模式下当场炸出 `MissingGreenlet`！

### 2.2 SQLAlchemy 2.0 现代强类型建模（告别 1.x 旧写法！）

| 维度 | ❌ 已淘汰的 SQLAlchemy 1.x 旧写法 | ✅ 本课程统一的 SQLAlchemy 2.0 现代写法 |
| :--- | :--- | :--- |
| 定义字段 | `username = Column(String(50), nullable=False)`（`mypy` 认不出它是 `str`！） | `username: Mapped[str] = mapped_column(String(50), nullable=False)`（IDE 自动补全 + `mypy` 零报错！） |
| 可空字段 | `expires_at = Column(DateTime, nullable=True)` | `expires_at: Mapped[datetime \| None] = mapped_column(DateTime(timezone=True), nullable=True)` |
| 构造查询 | `session.query(User).filter(User.id == 1).first()` | `await session.scalar(select(User).where(User.id == 1))` |

### 2.3 必懂高频区分：`await session.flush()` vs `await session.commit()`

在写 P2 短链创建接口时，你会看到一个极其优雅的用法：
- **`await session.flush()`**：把当前挂在 Session 里的 `INSERT/UPDATE` 语句**提前发给 PostgreSQL 执行**，让数据库立刻生成并回填自增主键 `entity.id`——但**事务还没有提交**！如果后面任何一行代码报错，整个事务依然 100% 自动回滚，数据库里不留任何残缺脏数据！
- **`await session.commit()`**：真正向 PostgreSQL 发送 `COMMIT`，把本事务内所有改动永久落盘并对其他并发连接可见！

---

## 3. 异步 ORM 最大深坑：`MissingGreenlet`、N+1 查询雪崩与 `selectinload` 实证（L3 核心 Demo）

### 3.1 为什么异步 ORM 严禁“懒加载”？以及 `selectinload` vs `joinedload` 怎么选？

在同步世界里，当你写 `for u in users: print(u.orders)` 时，SQLAlchemy 会在你访问 `.orders` 这个普通属性点号的一瞬间，悄悄同步发一条 `SELECT * FROM orders WHERE user_id = ?` 去查数据库——这叫 **懒加载（Lazy Loading）**。

但到了 `asyncio` 异步世界：
- Python 语法规定：普通属性访问 `u.orders` **前面不能写 `await`**！
- 如果 SQLAlchemy 偷偷发起同步网络等待，就会直接卡死整个 Uvicorn 事件循环（`M05-L01` 实测过的灾难）！
- 因此 SQLAlchemy 2.0 Async 干脆**直接禁止隐式属性 I/O**，只要你没提前加载就去点 `u.orders`，立刻抛出 **`MissingGreenlet`** 把隐患扼杀在摇篮里！

面对关联查询，工业界有两种 **预加载（Eager Loading，在查主表时就明确告诉 ORM 顺手把关联表也查出来）** 武器：

```mermaid
flowchart LR
    Q["查询 20 位用户及其订单<br/>select(User)"] --> Bad["❌ 不加预加载直接点 u.orders<br/>立刻炸 MissingGreenlet"]
    Q --> N1["❌ 手写 for 循环逐个查<br/>21 条 SQL（N+1 查询雪崩！）"]
    Q --> S["✅ .options(selectinload(User.orders))<br/>仅 2 条 SQL（第 2 条 WHERE user_id IN (...)）<br/>1:N 集合首选！零行膨胀"]
    Q --> J["✅ .options(joinedload(Order.user))<br/>仅 1 条 LEFT OUTER JOIN SQL<br/>N:1 / 1:1 单对象首选！"]
```

> **选型口诀（面试高频！）**：
> - **1 对多集合（如 `User → list[Order]`）**：首选 **`selectinload`**！因为如果用 `JOIN`，1 个用户有 100 笔订单，用户信息就会在网络结果集里被重复复制 100 遍（**笛卡尔积行膨胀，即 JOIN 把 1 条主表记录按子表行数重复拼成大量冗余宽行**）；而 `selectinload` 发 2 条极其干净的索引 SQL，性能稳如泰山！
> - **多对 1 / 1 对 1 单对象（如 `Order → User`）**：可用 **`joinedload`**（只需 1 条 `LEFT OUTER JOIN` 且绝不会行膨胀，**注**：查列表时配合 `result.unique().scalars().all()` 去重）。

### 3.2 启动实验室 PostgreSQL 16 并实测 4 大异步 ORM 实验

> **文件路径**：`demos/M05/L03/async_orm_n_plus_1/docker-compose.yml`

```yaml
# ==============================================================================
# M05-L03 L3 实验室基础设施：独立 PostgreSQL 16（异步 ORM N+1 与 MissingGreenlet 实验室）
# 路径：demos/M05/L03/async_orm_n_plus_1/docker-compose.yml
#
# 端口规划（避免与本机及 P2 项目的 15442 冲突）：
#   - PostgreSQL 16：宿主机 15453 -> 容器 5432
#
# 使用方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
#   1. 启动数据库：docker compose -f .\demos\M05\L03\async_orm_n_plus_1\docker-compose.yml up -d --wait
#   2. 运行实测  ：python .\demos\M05\L03\async_orm_n_plus_1\n_plus_1_and_greenlet_lab.py
#   3. 停止清理  ：docker compose -f .\demos\M05\L03\async_orm_n_plus_1\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m05-l03-orm-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m05_l03_orm_postgres
    ports:
      - "${ORM_LAB_PG_PORT:-15453}:5432"
    environment:
      POSTGRES_USER: "${ORM_LAB_PG_USER:-orm_lab}"
      POSTGRES_PASSWORD: "${ORM_LAB_PG_PASS:-orm_lab_pass}"
      POSTGRES_DB: "${ORM_LAB_PG_DB:-orm_lab_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${ORM_LAB_PG_USER:-orm_lab} -d ${ORM_LAB_PG_DB:-orm_lab_db}"]
      interval: 3s
      timeout: 3s
      retries: 15
```

> **文件路径**：`demos/M05/L03/async_orm_n_plus_1/n_plus_1_and_greenlet_lab.py`（完整代码零省略）

```python
"""M05-L03 核心 L3 Demo：SQLAlchemy 2.0 Async 懒加载 MissingGreenlet、N+1 雪崩与 selectinload 实测。

实证 4 大异步 ORM 生产高频坑与正解：
  实验 1：复现异步 ORM 最大坑——默认懒加载（Lazy Loading）直接炸出 `MissingGreenlet`；
  实验 2：复现天真循环补查触发的 **N+1 查询雪崩**（查 20 位用户及订单竟发出 21 条 SQL！）；
  实验 3：使用 `selectinload(User.orders)` 预加载，瞬间将 21 条 SQL 压缩为 **仅 2 条 SQL**；
  实验 4：实证 `async_sessionmaker(expire_on_commit=False)` 为什么是异步 ORM 铁律！

前置准备（Windows 11 PowerShell）：
    docker compose -f .\\demos\\M05\\L03\\async_orm_n_plus_1\\docker-compose.yml up -d --wait
运行方式：
    python .\\demos\\M05\\L03\\async_orm_n_plus_1\\n_plus_1_and_greenlet_lab.py
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time
from decimal import Decimal
from typing import Any

from sqlalchemy import ForeignKey, Numeric, String, event, select
from sqlalchemy.exc import MissingGreenlet
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

DEFAULT_DSN = os.getenv(
    "ORM_LAB_DSN",
    "postgresql+asyncpg://orm_lab:orm_lab_pass@127.0.0.1:15453/orm_lab_db",
)


# ==============================================================================
# 1. SQLAlchemy 2.0 现代声明式模型（强类型 Mapped + mapped_column）
# ==============================================================================
class Base(DeclarativeBase):
    """所有 ORM 表模型的统一基类（Alembic 也会扫描 Base.metadata）。"""


class User(Base):
    __tablename__ = "lab_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    # 1:N 关联：一个用户拥有多笔订单（默认 lazy="select"，在异步模式下直接访问会炸 MissingGreenlet！）
    orders: Mapped[list[Order]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Order(Base):
    __tablename__ = "lab_orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("lab_users.id", ondelete="CASCADE"), index=True)

    user: Mapped[User] = relationship(back_populates="orders")


# ==============================================================================
# 2. SQL 计数器（挂载到异步引擎底层 sync_engine，精准抓包每条发往 PG 的 SQL！）
# ==============================================================================
class SqlCounter:
    def __init__(self, engine: AsyncEngine) -> None:
        self.queries: list[str] = []
        event.listen(engine.sync_engine, "before_cursor_execute", self._on_query)

    def _on_query(
        self,
        conn: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        self.queries.append(" ".join(statement.split()))

    def reset(self) -> None:
        self.queries.clear()


async def seed_data(engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]) -> None:
    """重建表并写入 20 位用户 × 每人 3 笔订单（共 60 笔订单）。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        users = [
            User(
                username=f"user_{i:02d}",
                orders=[
                    Order(order_no=f"ORD-{i:02d}-{j}", amount=Decimal("99.50") * j)
                    for j in range(1, 4)
                ],
            )
            for i in range(1, 21)
        ]
        session.add_all(users)
        await session.commit()


async def run_lab(dsn: str, echo: bool) -> None:
    # 生产级异步引擎与连接池调参示范
    engine = create_async_engine(
        dsn,
        echo=echo,
        pool_size=10,          # 常驻连接池大小
        max_overflow=20,       # 高峰期允许临时溢出的最大额外连接数（总上限 30）
        pool_timeout=30,       # 池满时最多等待 30 秒，超时抛异常避免请求无限挂死
        pool_pre_ping=True,    # 每次借用连接前探活，自动剔除被防火墙/数据库重启断掉的死连接
        pool_recycle=1800,     # 连接最多存活 30 分钟强制回收重建
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    print("=" * 78)
    print(" M05-L03 异步 ORM 实测：MissingGreenlet 爆雷 vs N+1 雪崩 vs selectinload 正解")
    print("=" * 78)

    await seed_data(engine, session_factory)
    counter = SqlCounter(engine)
    print("[初始化完成] 已向 PostgreSQL 16 写入 20 位用户 × 3 笔订单 = 60 笔测试数据。")

    try:
        # ----------------------------------------------------------------------
        # 实验 1：异步懒加载直接触发 MissingGreenlet 异常！
        # ----------------------------------------------------------------------
        print("\n[实验 1] 异步 ORM 最大坑：不加预加载，直接访问 user.orders（触发懒加载）")
        counter.reset()
        async with session_factory() as session:
            users = list((await session.scalars(select(User).order_by(User.id))).all())
            try:
                _ = users[0].orders  # 致命点：同步属性访问试图隐式发 SQL！
                raise AssertionError("预期应触发 MissingGreenlet")
            except MissingGreenlet as exc:
                first_line = str(exc).splitlines()[0]
                print(f"  -> 💥 精准复现报错：{type(exc).__name__}")
                print(f"     异常摘要：{first_line}")
                print("     根因解读：在 async 模式下，Python 严禁通过普通属性点号隐式发起网络 I/O！")

        # ----------------------------------------------------------------------
        # 实验 2：天真手写循环补查 -> 触发惨烈的 N+1 查询雪崩（21 条 SQL）！
        # ----------------------------------------------------------------------
        print("\n[实验 2] 反面教材：为了绕开报错，手写 for 循环逐个查订单（N+1 查询雪崩！）")
        counter.reset()
        t0 = time.perf_counter()
        async with session_factory() as session:
            users = list((await session.scalars(select(User).order_by(User.id))).all())
            total_orders_n1 = 0
            for u in users:
                user_orders = list(
                    (await session.scalars(select(Order).where(Order.user_id == u.id))).all()
                )
                total_orders_n1 += len(user_orders)
        elapsed_n1_ms = (time.perf_counter() - t0) * 1000
        n1_sql_count = len(counter.queries)
        print(f"  -> 查出 {len(users)} 位用户共 {total_orders_n1} 笔订单")
        print(f"  -> 🚨 实际发出 SQL 总数 = {n1_sql_count} 条（1 条查用户 + 20 条循环查订单）| 耗时 = {elapsed_n1_ms:.2f} ms")
        print(f"     示例第 1 条：{counter.queries[0]}")
        print(f"     示例第 2 条：{counter.queries[1]}")
        print(f"     示例第 21 条：{counter.queries[-1]}")
        assert n1_sql_count == 21 and total_orders_n1 == 60

        # ----------------------------------------------------------------------
        # 实验 3：工业级正解——selectinload(User.orders) 一行代码压缩至 2 条 SQL！
        # ----------------------------------------------------------------------
        print("\n[实验 3] 工业级正解：使用 .options(selectinload(User.orders)) 批量预加载")
        counter.reset()
        t0 = time.perf_counter()
        async with session_factory() as session:
            stmt = select(User).options(selectinload(User.orders)).order_by(User.id)
            users = list((await session.scalars(stmt)).all())
            total_orders_opt = sum(len(u.orders) for u in users)
        elapsed_opt_ms = (time.perf_counter() - t0) * 1000
        opt_sql_count = len(counter.queries)
        print(f"  -> 查出 {len(users)} 位用户共 {total_orders_opt} 笔订单（零 MissingGreenlet！）")
        print(f"  -> ✅ 实际发出 SQL 总数 = {opt_sql_count} 条 | 耗时 = {elapsed_opt_ms:.2f} ms（SQL 数骤降 {n1_sql_count / opt_sql_count:.1f} 倍！）")
        for idx, sql in enumerate(counter.queries, start=1):
            print(f"     第 {idx} 条 SQL：{sql}")
        assert opt_sql_count == 2 and total_orders_opt == 60

        # ----------------------------------------------------------------------
        # 实验 4：为什么 async_sessionmaker 必须设置 expire_on_commit=False？
        # ----------------------------------------------------------------------
        print("\n[实验 4] 避坑实证：忘记设置 expire_on_commit=False 时 commit() 后读字段也会炸！")
        bad_factory = async_sessionmaker(engine, expire_on_commit=True)  # SQLAlchemy 默认值！
        async with bad_factory() as bad_session:
            new_u = User(username="expire_test_user")
            bad_session.add(new_u)
            await bad_session.commit()
            try:
                _ = new_u.username  # commit 后对象字段全部被标过期，访问会试图隐式发 SELECT -> 炸！
                raise AssertionError("预期 expire_on_commit=True 会触发 MissingGreenlet")
            except MissingGreenlet:
                print("  -> 💥 expire_on_commit=True：await session.commit() 后读取 new_u.username 立刻炸 MissingGreenlet！")

        async with session_factory() as good_session:
            good_u = User(username="safe_commit_user")
            good_session.add(good_u)
            await good_session.commit()
            print(f"  -> ✅ expire_on_commit=False：commit() 后直接读取 good_u.id={good_u.id}, username={good_u.username!r} 丝滑无异常！")

    finally:
        await engine.dispose()

    print("\n" + "=" * 78)
    print(" 全部 4 项 M05-L03 异步 ORM 实证 100% 通过！")
    print("=" * 78)


def main() -> None:
    parser = argparse.ArgumentParser(description="M05-L03 SQLAlchemy 2.0 Async N+1 与 MissingGreenlet 实验室")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help="PostgreSQL asyncpg 连接串")
    parser.add_argument("--echo", action="store_true", help="开启 SQLAlchemy echo=True 打印完整 SQL 日志")
    args = parser.parse_args()
    try:
        asyncio.run(run_lab(args.dsn, args.echo))
    except Exception as exc:
        raise SystemExit(
            f"[错误] 连接或运行 PostgreSQL 16 实验失败：{exc}\n"
            "请先启动本节实验容器：docker compose -f .\\demos\\M05\\L03\\async_orm_n_plus_1\\docker-compose.yml up -d --wait"
        ) from exc


if __name__ == "__main__":
    main()
```

#### 运行实测命令（含事后清理实验容器）

```powershell
docker compose -f .\demos\M05\L03\async_orm_n_plus_1\docker-compose.yml up -d --wait
python .\demos\M05\L03\async_orm_n_plus_1\n_plus_1_and_greenlet_lab.py
docker compose -f .\demos\M05\L03\async_orm_n_plus_1\docker-compose.yml down -v
```

**预期终端输出（Windows 11 + Docker PostgreSQL 16 真实实测）**：

```text
==============================================================================
 M05-L03 异步 ORM 实测：MissingGreenlet 爆雷 vs N+1 雪崩 vs selectinload 正解
==============================================================================
[初始化完成] 已向 PostgreSQL 16 写入 20 位用户 × 3 笔订单 = 60 笔测试数据。

[实验 1] 异步 ORM 最大坑：不加预加载，直接访问 user.orders（触发懒加载）
  -> 💥 精准复现报错：MissingGreenlet
     异常摘要：greenlet_spawn has not been called; can't call await_only() here. Was IO attempted in an unexpected place? (Background on this error at: https://sqlalche.me/e/20/xd2s)
     根因解读：在 async 模式下，Python 严禁通过普通属性点号隐式发起网络 I/O！

[实验 2] 反面教材：为了绕开报错，手写 for 循环逐个查订单（N+1 查询雪崩！）
  -> 查出 20 位用户共 60 笔订单
  -> 🚨 实际发出 SQL 总数 = 21 条（1 条查用户 + 20 条循环查订单）| 耗时 = 16.96 ms
     示例第 1 条：SELECT lab_users.id, lab_users.username FROM lab_users ORDER BY lab_users.id
     示例第 2 条：SELECT lab_orders.id, lab_orders.order_no, lab_orders.amount, lab_orders.user_id FROM lab_orders WHERE lab_orders.user_id = $1::INTEGER
     示例第 21 条：SELECT lab_orders.id, lab_orders.order_no, lab_orders.amount, lab_orders.user_id FROM lab_orders WHERE lab_orders.user_id = $1::INTEGER

[实验 3] 工业级正解：使用 .options(selectinload(User.orders)) 批量预加载
  -> 查出 20 位用户共 60 笔订单（零 MissingGreenlet！）
  -> ✅ 实际发出 SQL 总数 = 2 条 | 耗时 = 5.72 ms（SQL 数骤降 10.5 倍！）
     第 1 条 SQL：SELECT lab_users.id, lab_users.username FROM lab_users ORDER BY lab_users.id
     第 2 条 SQL：SELECT lab_orders.user_id AS lab_orders_user_id, lab_orders.id AS lab_orders_id, lab_orders.order_no AS lab_orders_order_no, lab_orders.amount AS lab_orders_amount FROM lab_orders WHERE lab_orders.user_id IN ($1::INTEGER, $2::INTEGER, $3::INTEGER, $4::INTEGER, $5::INTEGER, $6::INTEGER, $7::INTEGER, $8::INTEGER, $9::INTEGER, $10::INTEGER, $11::INTEGER, $12::INTEGER, $13::INTEGER, $14::INTEGER, $15::INTEGER, $16::INTEGER, $17::INTEGER, $18::INTEGER, $19::INTEGER, $20::INTEGER)

[实验 4] 避坑实证：忘记设置 expire_on_commit=False 时 commit() 后读字段也会炸！
  -> 💥 expire_on_commit=True：await session.commit() 后读取 new_u.username 立刻炸 MissingGreenlet！
  -> ✅ expire_on_commit=False：commit() 后直接读取 good_u.id=22, username='safe_commit_user' 丝滑无异常！

==============================================================================
 全部 4 项 M05-L03 异步 ORM 实证 100% 通过！
==============================================================================
```

> **提示**：你还可以加上 `--echo` 参数运行（`python .\demos\M05\L03\async_orm_n_plus_1\n_plus_1_and_greenlet_lab.py --echo`），亲眼目睹 SQLAlchemy 底层每一条 `BEGIN`、`SELECT`、`INSERT`、`COMMIT` 的完整实时日志！

---

## 4. Alembic 版本化数据库迁移：拒绝手工改线上表！（L2）

### 4.1 为什么生产环境严禁 `create_all()` 和手工 `ALTER TABLE`？

- **`Base.metadata.create_all()` 的致命短板**：它只会在表不存在时建新表；一旦线上 `short_links` 表里已经存了 500 万条短链，你给模型加了个新字段 `description`，`create_all()` 会直接跳过什么都不干！
- **手工在客户端执行 `ALTER TABLE` 的惨案**：开发库改了、测试库忘了、生产库拼错字段名、上线出事故想回滚却不记得改过哪几个索引！

**Alembic 的工业级解法**：把每一次表结构变更都沉淀为一个带版本号（`revision`）与父版本号（`down_revision`）的 Python 迁移脚本（放入 `alembic/versions/` 随 Git 一起审查提交），并在 PostgreSQL 里自动维护一张 `alembic_version` 表记录当前库走到了哪一版！

| 高频 Alembic 命令 | 作用说明 |
| :--- | :--- |
| `alembic revision --autogenerate -m "add xxx"` | 自动比对 `Base.metadata` 与当前数据库差异，生成新版迁移脚本草稿（**必须人工审查后才能上线！**） |
| `alembic upgrade head` | 按版本链表依次升级到最新版（CI/CD 发布上线标准指令） |
| `alembic downgrade -1` | 精准回退 1 个版本（执行 `downgrade()` 撤销字段/索引） |
| `alembic current` | 查看当前数据库停留的版本号 |
| `alembic check` | **零漂移体检**：校验 ORM 代码模型与当前数据库结构是否 100% 同步（常放进 CI 流水线！） |

```mermaid
flowchart LR
    Model["1. 修改 orm_models.py<br/>(新增字段 / 索引)"] --> Gen["2. alembic revision --autogenerate<br/>(自动比对差异生成脚本草稿)"]
    Gen --> Review["3. 人工审查脚本<br/>(确认 upgrade & downgrade)"]
    Review --> Up["4. alembic upgrade head<br/>(事务化变更 PG 表结构)"]
    Up --> Ver["5. PG alembic_version 表<br/>(记录最新 revision 版本号)"]
    Ver -.->|"发版异常紧急回退"| Down["alembic downgrade -1"]
```

---

## 5. 正式交付项目 2 最终版：`P2-mini-url-shortener` v1.0.0

现在我们把 `M04-L06` 启动的 **P2 短链原型（v0.1.0）** 无缝升级为 **v1.0.0 完整异步 FastAPI 工程**！所有新增与更新文件均已完整落地在 `projects/p2_url_shortener/` 中（原有 `base62.py`、`service.py` 与 7 条原型单元测试 100% 保留兼容）。

### 5.1 关键架构演进亮点（资深后端工程细节）

1. **Alembic 接管全部表结构演进**：移除 `docker-compose.yml` 中旧版 `init_schema.sql` 挂载，改为由 `0001_create_short_links.py`（建表 + 部分索引 `idx_short_links_active_url_hash`）与 `0002_add_description_and_created_idx.py`（新增 `description` 字段 + `created_at` 索引）双版本接管。
2. **单事务 `flush()` 无冲突短码生成**：插入带临时占位符的 `ShortLink` → `await session.flush()` 立即拿回 PostgreSQL 全局唯一自增 `id` → `encode_base62(id)` 回填短码 → `await session.commit()` 在**同一个原子事务**内一气呵成！
3. **FastAPI `lifespan`（官方应用启动初始化与优雅关闭生命周期钩子）托管连接池**：服务启动时创建全局唯一的 `AsyncEngine` 与 `redis.asyncio.Redis` 连接池挂载在 **`app.state`（FastAPI 实例自带的全局共享状态容器，专门存放连接池等进程级长寿对象）**；服务关闭时在 `finally` 中调用 `aclose()` 与 `dispose()` 优雅释放所有 TCP 连接！
4. **为什么短链跳转必须用 `302 Found`（临时重定向）而不是 `301 Moved Permanently`（永久重定向）？**  
   - **大坑揭秘**：如果返回 `301`，浏览器会把跳转关系永久缓存在用户电脑本地！用户第 2、3、100 次点击这条短链时，浏览器根本不再请求你的服务器而是直接跳往目标网址——结果你的 **Redis ZSet 点击排行榜统计全瞎**，且哪怕运营紧急停用（`DELETE`）了恶意短链，老用户浏览器依然继续跳转拦不住！因此现代短链分析服务标准采用 **`302 Found`**！
5. **DTO（Data Transfer Object，纯数据传输对象）隔离**：`SqlAlchemyShortLinkRepository` 将 ORM 行对象转为纯内存 `ShortLinkDTO` 再向上层传递，彻底杜绝上层意外触发跨会话 ORM 状态问题。

### 5.2 核心工程文件完整源码（与磁盘 100% 一致）

> **文件路径**：`projects/p2_url_shortener/alembic.ini`（注意：纯 ASCII 注释，免疫中文 Windows 11 GBK 解码坑！）

```ini
# ==============================================================================
# P2-mini-url-shortener Alembic migration configuration
# Path: projects/p2_url_shortener/alembic.ini
# Note: Keep pure ASCII in alembic.ini so Alembic works on Chinese Windows 11
#       even without PYTHONUTF8=1 (Alembic reads .ini with encoding="locale").
# Security: sqlalchemy.url is intentionally blank and loaded from env in env.py.
# ==============================================================================
[alembic]
script_location = alembic
prepend_sys_path = src
version_path_separator = os
sqlalchemy.url =

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARNING
handlers = console
qualname =

[logger_sqlalchemy]
level = WARNING
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
```

> **文件路径**：`projects/p2_url_shortener/alembic/env.py`

```python
"""Alembic 异步迁移入口（支持 SQLAlchemy 2.0 Async + asyncpg + autogenerate）。"""

from __future__ import annotations

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

# 确保 src/ 在导入路径中（无论是否执行过 pip install -e .）
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from url_shortener.config import get_settings  # noqa: E402
from url_shortener.orm_models import Base  # noqa: E402

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 将 ORM 模型元数据暴露给 Alembic，解锁 `alembic revision --autogenerate`！
target_metadata = Base.metadata


def get_database_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    """离线模式：仅生成纯 SQL 脚本（不连数据库，适合 DBA 审批变更）。"""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """在线异步模式：通过 asyncpg 连接 PostgreSQL 16 执行迁移。"""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_database_url()
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

> **文件路径**：`projects/p2_url_shortener/src/url_shortener/orm_models.py`

```python
"""SQLAlchemy 2.0 声明式 ORM 模型（Mapped + mapped_column）。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """P2 项目所有 ORM 模型的统一元数据基类（供 Alembic autogenerate 扫描）。"""


class ShortLink(Base):
    __tablename__ = "short_links"
    __table_args__ = (
        CheckConstraint("click_count >= 0", name="ck_short_links_click_count_non_negative"),
        Index(
            "idx_short_links_active_url_hash",
            "url_hash",
            postgresql_where=text("is_active = true"),
        ),
        Index("idx_short_links_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    short_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    click_count: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
```

> **文件路径**：`projects/p2_url_shortener/src/url_shortener/db.py`

```python
"""SQLAlchemy 2.0 异步引擎工厂与会话构造器。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from url_shortener.config import ShortenerSettings


def create_async_db_engine(settings: ShortenerSettings) -> AsyncEngine:
    """创建带生产级连接池参数的 PostgreSQL AsyncEngine（底层驱动 asyncpg）。"""
    return create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=30,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """铁律：异步会话必须设置 expire_on_commit=False，防止 commit 后读字段炸 MissingGreenlet！"""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
```

> **文件路径**：`projects/p2_url_shortener/src/url_shortener/dependencies.py`

```python
"""P2 v1.0.0 FastAPI 异步依赖注入装配中心（AsyncSession + Redis 生命周期管理）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from url_shortener.async_repo import (
    AsyncCacheProtocol,
    AsyncLinkRepositoryProtocol,
    AsyncRedisCache,
    SqlAlchemyShortLinkRepository,
)
from url_shortener.async_service import AsyncShortLinkService
from url_shortener.config import ShortenerSettings, get_settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """异步 yield 依赖：每个请求独占独立 AsyncSession，异常自动 rollback、结束必释放连接回池！"""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_link_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncLinkRepositoryProtocol:
    return SqlAlchemyShortLinkRepository(session)


async def get_cache(request: Request) -> AsyncCacheProtocol:
    return AsyncRedisCache(request.app.state.redis_client)


async def get_short_link_service(
    repo: Annotated[AsyncLinkRepositoryProtocol, Depends(get_link_repo)],
    cache: Annotated[AsyncCacheProtocol, Depends(get_cache)],
    settings: Annotated[ShortenerSettings, Depends(get_settings)],
) -> AsyncShortLinkService:
    return AsyncShortLinkService(
        repo=repo,
        cache=cache,
        base_ttl=settings.cache_base_ttl,
        jitter_sec=settings.cache_jitter_sec,
        null_ttl=settings.cache_null_ttl,
    )
```

> **文件路径**：`projects/p2_url_shortener/src/url_shortener/api.py`

```python
"""P2-mini-url-shortener v1.0.0 异步 FastAPI Web 应用入口。

本地启动命令（Windows 11 PowerShell，在 projects/p2_url_shortener 目录下执行）：
    1. 启动中间件：docker compose up -d --wait
    2. 执行迁移  ：alembic upgrade head
    3. 启动服务  ：uvicorn url_shortener.api:app --app-dir src --reload --host 127.0.0.1 --port 8000
    4. 访问文档  ：http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response, status
from fastapi.responses import RedirectResponse

from url_shortener.async_repo import ShortLinkDTO
from url_shortener.async_service import AsyncShortLinkService
from url_shortener.config import ShortenerSettings, get_settings
from url_shortener.db import create_async_db_engine, create_session_factory
from url_shortener.dependencies import get_short_link_service
from url_shortener.schemas import ShortLinkCreate, ShortLinkPublic, TopLinkItem

ServiceDep = Annotated[AsyncShortLinkService, Depends(get_short_link_service)]
SettingsDep = Annotated[ShortenerSettings, Depends(get_settings)]


def _to_public(dto: ShortLinkDTO, base_short_url: str) -> ShortLinkPublic:
    base = base_short_url.rstrip("/")
    return ShortLinkPublic(
        id=dto.id,
        short_code=dto.short_code,
        short_url=f"{base}/{dto.short_code}",
        original_url=dto.original_url,
        is_active=dto.is_active,
        expires_at=dto.expires_at,
        description=dto.description,
        created_at=dto.created_at,
    )


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """FastAPI 现代生命周期管理器：启动时初始化 PG 异步连接池与 Redis 连接池，关闭时优雅释放！"""
    settings = get_settings()
    engine = create_async_db_engine(settings)
    application.state.engine = engine
    application.state.session_factory = create_session_factory(engine)
    application.state.redis_client = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=3.0,
    )
    try:
        yield
    finally:
        await application.state.redis_client.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    application = FastAPI(
        title="P2-mini-url-shortener（v1.0.0 异步工程最终版）",
        description="基于 FastAPI + SQLAlchemy 2.0 Async + Alembic + PostgreSQL 16 + Redis 7 构建的高性能短链服务。",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.get("/health", tags=["系统探针"], summary="服务健康检查")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p2-mini-url-shortener", "version": "1.0.0"}

    @application.post(
        "/api/v1/links",
        response_model=ShortLinkPublic,
        status_code=status.HTTP_201_CREATED,
        tags=["短链管理"],
        summary="创建短链（支持 SHA-256 防重复生成与过期时间）",
    )
    async def create_short_link(
        payload: ShortLinkCreate,
        service: ServiceDep,
        settings: SettingsDep,
    ) -> ShortLinkPublic:
        try:
            dto = await service.create_short_link(
                payload.original_url,
                expires_at=payload.expires_at,
                description=payload.description,
                deduplicate=payload.deduplicate,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        return _to_public(dto, settings.base_short_url)

    @application.get(
        "/api/v1/links/{short_code}",
        response_model=ShortLinkPublic,
        tags=["短链管理"],
        summary="查询短链元数据详情",
    )
    async def get_short_link_detail(
        short_code: Annotated[str, Path(min_length=4, max_length=12, description="Base62 短码")],
        service: ServiceDep,
        settings: SettingsDep,
    ) -> ShortLinkPublic:
        dto = await service.get_link_detail(short_code)
        if dto is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在")
        return _to_public(dto, settings.base_short_url)

    @application.delete(
        "/api/v1/links/{short_code}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["短链管理"],
        summary="停用短链（软删除 PG 记录 + 同步清理 Redis 缓存）",
    )
    async def disable_short_link(
        short_code: Annotated[str, Path(min_length=4, max_length=12, description="Base62 短码")],
        service: ServiceDep,
    ) -> Response:
        disabled = await service.disable_short_link(short_code)
        if not disabled:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在或已停用")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @application.get(
        "/api/v1/stats/top",
        response_model=list[TopLinkItem],
        tags=["点击分析"],
        summary="获取点击量 Top-N 热门短链排行榜（Redis ZSet）",
    )
    async def get_top_links(
        service: ServiceDep,
        top_n: Annotated[int, Query(ge=1, le=50, description="返回前 N 名")] = 10,
    ) -> list[TopLinkItem]:
        pairs = await service.get_top_links(top_n=top_n)
        return [TopLinkItem(short_code=code, clicks=clicks) for code, clicks in pairs]

    # 关键：通配 302 跳转路由放最后，绝不拦截 /health、/docs、/openapi.json 与 /api/v1/...
    @application.get(
        "/{short_code}",
        status_code=status.HTTP_302_FOUND,
        tags=["短链跳转"],
        summary="高并发短链 302 重定向（Cache-Aside + 双重防穿透）",
    )
    async def redirect_short_link(
        short_code: Annotated[str, Path(min_length=1, max_length=32, description="短码")],
        service: ServiceDep,
    ) -> RedirectResponse:
        target_url = await service.resolve_short_code(short_code)
        if target_url is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="短链不存在或已过期")
        return RedirectResponse(url=target_url, status_code=status.HTTP_302_FOUND)

    return application


app = create_app()
```

> **异步 ORM & Alembic 代码细节顺手科普（绝不留黑盒！）**：
> 1. **`cascade="all, delete-orphan"` vs `ondelete="CASCADE"`**（在 `n_plus_1_and_greenlet_lab.py` 中）：前者告诉 SQLAlchemy 在 ORM 层面删 `User` 时连带清理内存关联的 `Order`，后者告诉 PostgreSQL 数据库在外键约束层面直接级联删除子行，双保险防止留下孤儿订单！
> 2. **为什么 `SqlCounter` 监听的是 `engine.sync_engine`？** SQLAlchemy 2.0 的 `AsyncEngine` 底层仍复用同步事件总线，挂载 SQL 审计/计数钩子时固定监听 `engine.sync_engine`。
> 3. **`server_default=text("true")` vs Python `default=True`**（在 `orm_models.py` 中）：`server_default` 会真正写进 PostgreSQL 的建表 DDL（`DEFAULT true`），哪怕别人绕过 Python 直接用 SQL 插数据也能自动生效；而 Python `default` 只在经过 ORM 插入时生效。
> 4. **为什么 `alembic/env.py` 里要传 `poolclass=pool.NullPool`？** Alembic 是一次性跑完就退出的命令行迁移脚本，不需要常驻连接池；用 `NullPool` 跑完立刻彻底关闭底层 TCP 连接，防止脚本退出时挂着残留连接。
> 5. **`alembic/env.py` 注释里的 DBA**：指 **DBA（Database Administrator，专职数据库管理员）**；大型企业在严格管控的生产库里常用 `alembic upgrade head --sql` 导出离线纯 SQL 交由 DBA 审批执行。
>
> **其余文件导览**：P2 其余配套模块（`config.py`、`schemas.py`、`async_repo.py`、`async_service.py`、`alembic/versions/0001_create_short_links.py`、`0002_add_description_and_created_idx.py` 与 `tests/test_async_api.py`）均已完整保存在 `projects/p2_url_shortener/` 目录中，建议在 VS Code 中对照阅读。

### 5.3 一键实操验通 P2 v1.0.0（pytest + Alembic 升降级 + 真实 PG/Redis FastAPI！）

#### 第一步：毫秒级运行全套 9 条自动化测试（零 Docker 依赖）

```powershell
cd E:\workspace\pythonExpert\projects\p2_url_shortener
pytest -v
```

**预期终端输出（真实实测）**：

```text
============================= test session starts =============================
collected 9 items

tests/test_async_api.py::test_create_redirect_stats_and_disable_flow PASSED [ 11%]
tests/test_async_api.py::test_validation_and_penetration_guard PASSED    [ 22%]
tests/test_prototype.py::TestBase62::test_encode_decode_roundtrip PASSED [ 33%]
tests/test_prototype.py::TestBase62::test_invalid_inputs_rejected PASSED [ 44%]
tests/test_prototype.py::TestShortLinkService::test_cache_aside_reduces_db_reads PASSED [ 55%]
tests/test_prototype.py::TestShortLinkService::test_deduplicate_and_invalid_url PASSED [ 66%]
tests/test_prototype.py::TestShortLinkService::test_disable_evicts_cache PASSED [ 77%]
tests/test_prototype.py::TestShortLinkService::test_expired_link_and_top_ranking PASSED [ 88%]
tests/test_prototype.py::TestShortLinkService::test_penetration_protection PASSED [100%]

============================== 9 passed in 0.71s ==============================
```

#### 第二步：启动 Docker 中间件，完整演练 Alembic 升级 → 回滚 → 再升级 → 零漂移体检！

```powershell
Copy-Item .\.env.example .\.env
docker compose up -d --wait
alembic upgrade head
alembic current
alembic downgrade -1
alembic current
alembic upgrade head
alembic check
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_short_links, create short_links table and partial hash index
INFO  [alembic.runtime.migration] Running upgrade 0001_create_short_links -> 0002_add_desc_idx, add optional description column and created_at index
0002_add_desc_idx (head)
INFO  [alembic.runtime.migration] Running downgrade 0002_add_desc_idx -> 0001_create_short_links, add optional description column and created_at index
0001_create_short_links
INFO  [alembic.runtime.migration] Running upgrade 0001_create_short_links -> 0002_add_desc_idx, add optional description column and created_at index
No new upgrade operations detected.
```

> 看到最后一行 **`No new upgrade operations detected.`**，就代表你的 SQLAlchemy ORM 模型与真实 PostgreSQL 16 表结构、索引、约束 100% 严丝合缝零漂移！

#### 第三步：启动 P2 v1.0.0 FastAPI 异步服务器并在 Swagger UI 验通！

```powershell
uvicorn url_shortener.api:app --app-dir src --reload --host 127.0.0.1 --port 8000
```

打开浏览器访问 **`http://127.0.0.1:8000/docs`**：
1. 调 `POST /api/v1/links` 传入 `{"original_url": "https://docs.sqlalchemy.org/en/20/", "description": "SQLAlchemy 2.0 Docs"}`，拿到 `201 Created` 与短码（例如 `13ynf`）；
2. 在浏览器地址栏直接输入 `http://127.0.0.1:8000/13ynf`，瞬间 `302` 跳转到 SQLAlchemy 官方文档！连点 3 次后调用 `GET /api/v1/stats/top`，实时看到 `clicks: 3`！
3. 调 `DELETE /api/v1/links/13ynf` 返回 `204`，再访问 `http://127.0.0.1:8000/13ynf` 立刻返回 `404`（Redis 缓存已同步失效）！
4. 还可以打开 **`http://127.0.0.1:18082`**（Adminer Web 控制台，服务器填 `postgres`，账号 `shortener`，密码 `shortener_dev_pass`，库 `shortener_db`）亲眼查看 `short_links` 表和 `alembic_version` 表！

学完后清理容器（本地 `.env` 已在 `.gitignore` 忽略名单中，可保留自用，也可随手删掉）：

```powershell
docker compose down -v
```

---

## 6. Windows 11 与异步 ORM / Alembic 常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 中文 Windows 11 运行 `alembic upgrade head` 炸出：`UnicodeDecodeError: 'gbk' codec can't decode byte ...`！ | **极隐蔽真坑！** Alembic 底层读取 `alembic.ini` 时用了 `encoding="locale"`（中文 Windows 默认是 GBK），一旦 `alembic.ini` 里写了 UTF-8 中文注释就会直接崩溃！ | ① `alembic.ini` 坚持**只写纯 ASCII 英文注释**（本仓库已照此规范处理！）；② 或在 PowerShell 设置 `$env:PYTHONUTF8 = "1"` 全局强制 Python UTF-8 模式。 |
| **坑 2** | 异步代码里报错：`MissingGreenlet: greenlet_spawn has not been called; can't call await_only() here` | 两大元凶：① 直接点选未预加载的 `relationship` 属性触发懒加载；② `async_sessionmaker` 忘了设 `expire_on_commit=False`，`commit()` 后读取字段触发隐式刷新！ | ① 关联查询显式加 `.options(selectinload(...))`；② 全局 `async_sessionmaker` 强制写死 `expire_on_commit=False`！ |
| **坑 3** | 跑 `alembic revision --autogenerate` 每次生成的脚本里 `upgrade()` 都是空的 `pass`！ | `alembic/env.py` 里 `target_metadata = None`，或者忘了把定义表模型的模块（`orm_models.py`）`import` 进来，导致 `Base.metadata.tables` 为空！ | 务必在 `env.py` 中 `import` 所有 ORM 模型模块并设置 `target_metadata = Base.metadata`！ |
| **坑 4** | 如果之前跑过 v0.1.0 的 `docker compose up` 留了旧数据卷 `pyexpert_p2_pgdata`，再跑 `alembic upgrade head` 报错 `DuplicateTableError: relation "short_links" already exists`！ | 旧卷里已经由 v0.1.0 的 `init_schema.sql` 建好了 `short_links` 表，但没有 `alembic_version` 记录！ | 执行一次 `docker compose down -v` 清空旧实验卷后重新 `docker compose up -d --wait`，再跑 `alembic upgrade head` 即可丝滑通过！ |
| **坑 5** | 在 `alembic/versions/` 里写升级脚本时，给已有 500 万行数据的线上表直接加 `NOT NULL` 且无默认值的列，或漏写 `downgrade()` | 无默认值的 `NOT NULL` 列会让历史行直接报错失败，并可能在老版本数据库锁表导致线上雪崩！ | 生产加必填列的黄金三步法：① 先加 `nullable=True` 列（或带轻量 `server_default`）→ ② 分批回填历史数据 → ③ 再单独迁移改为 `NOT NULL`；且每个迁移都必须写完整可执行的 `downgrade()`！ |
| **坑 6** | 在 `pytest` 中跑 `async def test_...` 报 `async def functions are not natively supported` | 没装 `pytest-asyncio` 或未在 `pyproject.toml` 配置 `asyncio_mode = "auto"`！ | 安装 `pytest-asyncio` 并在 `pyproject.toml` 的 `[tool.pytest.ini_options]` 下写 `asyncio_mode = "auto"`（本项目已配置完毕）。 |

---

## 7. 分层练习、参考答案与自测验收清单（DoD）

### 7.1 基础巩固题（3 题）

**题 1（异步 ORM 常见报错瞬间定位）**：  
下面两段使用 SQLAlchemy 2.0 Async 的代码都会在运行时炸出 **`MissingGreenlet`**，请分别指出根因并写出一行修复代码：
```python
# 代码片段 A
session_factory = async_sessionmaker(engine)
async with session_factory() as s:
    u = User(username="tom")
    s.add(u)
    await s.commit()
    print(u.id)

# 代码片段 B
async with session_factory() as s:
    users = (await s.scalars(select(User))).all()
    for u in users:
        print(u.username, len(u.orders))
```

**题 2（`selectinload` vs `joinedload` 场景二选一）**：  
假设有 `Department`（部门，1）和 `Employee`（员工，N）两张表：
1. 查出公司全部 10 个部门，并展示每个部门下的所有员工列表（每人多条）→ 应该用 `selectinload` 还是 `joinedload`？为什么？
2. 查出最新入职的 20 名员工，并展示每位员工所属的唯一部门名称 → 用哪一个最合适？

**题 3（短链 HTTP 状态码必考面试题）**：  
有实习生为了“帮服务器省流量”，把 `projects/p2_url_shortener/src/url_shortener/api.py` 里跳转接口的状态码从 `302 Found` 改成了 `301 Moved Permanently`。上线 1 周后产品经理崩溃了——请问会发生哪 **2 个灾难性业务后果**？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手迁移）

**题 4（亲手实战 Alembic `--autogenerate` 全流程！）**：  
在 `projects/p2_url_shortener/` 下（确保 Docker PG 16 已运行且已 `alembic upgrade head`）：
1. 在 `src/url_shortener/orm_models.py` 的 `ShortLink` 模型里新增一个可选字段：`creator_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)`（45 位足够兼容 IPv6 地址！）；
2. 运行 **`alembic revision --autogenerate -m "add creator_ip column"`**，打开 `alembic/versions/` 下自动生成的新脚本人工审查 `upgrade()` 与 `downgrade()`；
3. 依次运行 `alembic upgrade head` → `alembic check` → `alembic downgrade -1` 验证可进可退！

**题 5（架构思考：为什么 `SqlAlchemyShortLinkRepository.create_link()` 用 `flush()` 而不是先 `commit()` 再 `UPDATE` 再 `commit()`？）**：  
对比以下两种生成 Base62 短码的方案：
- 方案 A（两次 `commit()`）：第 1 次 `INSERT` 临时占位短码并 `commit()` 拿到 `id` → 第 2 次 `UPDATE` 回填 Base62 短码再 `commit()`；
- 方案 B（本项目的 `flush()` + 单次 `commit()`）：`add()` → `await session.flush()` 拿 `id` → 改 `entity.short_code` → 统一 `await session.commit()`。  
请问如果服务器在第 1 步刚完成、第 2 步还没执行时突然断电崩溃，方案 A 会留下什么灾难现场？方案 B 为什么完胜？

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **片段 A**：`async_sessionmaker(engine)` 默认 `expire_on_commit=True`，`commit()` 后 `u.id` 被标为过期，打印时试图隐式发 SQL 刷新导致炸 `MissingGreenlet` → 修复：`async_sessionmaker(engine, expire_on_commit=False)`。
- **片段 B**：查询 `User` 时未预加载 `orders`，循环读取 `u.orders` 触发异步懒加载炸 `MissingGreenlet` → 修复：`select(User).options(selectinload(User.orders))`。

#### 题 2 参考答案
1. **部门 → 员工列表（1:N 集合）**：首选 **`selectinload(Department.employees)`**！发出 2 条简洁 SQL（第 2 条用 `WHERE department_id IN (...)`），避免 `JOIN` 把部门字段重复复制几百遍造成行膨胀与网络带宽浪费。
2. **员工 → 所属部门（N:1 单对象）**：首选 **`joinedload(Employee.department)`**！每名员工只对应 1 个部门，1 条 `LEFT OUTER JOIN` 一次查完且绝不会产生行膨胀。

#### 题 3 参考答案
改成 `301`（永久重定向）会导致浏览器把短链目标永久缓存在本地磁盘：
1. **点击统计彻底失真**：用户第 2 次起点击短链直接绕过你的后端直奔目标网站，Redis ZSet 热榜永远只记第 1 次点击；
2. **下架停用形同虚设**：哪怕运营紧急调用 `DELETE` 封禁了涉诈或过期的短链，老用户的浏览器依然会继续按本地缓存跳转到危险网站，完全失去服务端控制权！

#### 题 4 参考答案
在 `projects/p2_url_shortener` 目录执行：
```powershell
alembic revision --autogenerate -m "add creator_ip column"
# 人工审查生成文件里的 op.add_column('short_links', sa.Column('creator_ip', sa.String(length=45), nullable=True))
alembic upgrade head
alembic check          # 输出：No new upgrade operations detected.
alembic downgrade -1   # 回滚删除 creator_ip 列，恢复至 0002_add_desc_idx
```
（演练完毕后记得删掉测试生成的 0003 迁移文件并还原 `orm_models.py`，保持工作区整洁。）

#### 题 5 参考答案
- **方案 A（两次 commit）的灾难现场**：第 1 次 `commit()` 已经把带垃圾临时短码 `_t8a3f...` 的半残脏记录永久写进了 PostgreSQL！服务器崩溃后，这条垃圾短链永远留在数据库里，而且如果用了 `url_hash` 去重，下次别人提交同一条长链接还会把垃圾短码 `_t8a3f...` 返回给用户！
- **方案 B（`flush()` + 单次 `commit()`）**：借助 PostgreSQL ACID 事务原子性（`M04-L04`），`flush()` 虽然拿到了自增 `id`，但尚未提交；一旦中途崩溃，数据库自动回滚整条 `INSERT`，**要么成功写入完整 Base62 短码，要么干干净净一条不留！**

</details>

---

### 7.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L03` 验收标准，全部打勾即宣告 **项目 2（`P2-mini-url-shortener` v1.0.0）圆满毕业**！

- [ ] 成功启动实验 PG 16 容器并跑通 `n_plus_1_and_greenlet_lab.py`，亲眼见证 `MissingGreenlet`、21 条 SQL N+1 雪崩、`selectinload` 2 条 SQL 压缩与 `expire_on_commit=False` 避坑。
- [ ] 在 `projects/p2_url_shortener` 下跑通 `pytest -v`（9 条用例 100% 全绿）。
- [ ] 在真实 Docker PostgreSQL 16 上完整走通 `alembic upgrade head` → `alembic downgrade -1` → `alembic upgrade head` → `alembic check`（零漂移！）。
- [ ] 启动 P2 v1.0.0 Uvicorn 服务，在 Swagger UI 验通短链创建、302 跳转、Redis ZSet 实时热榜与软删除清缓存全闭环。

> **下一单元预告（`M05-L04` · 身份认证与权限控制：密码学基础、JWT 与 RBAC + 启动项目 3 MS-1）**：  
> 项目 2 短链服务已圆满交付！从下一课起，我们将正式启动贯穿后期全程的 **旗舰项目 3（`P3-flash-commerce` 高并发秒杀与订单履约系统）**，第一战先筑牢安全大门——手撕 Argon2/bcrypt 慢哈希、JWT 签名防篡改与 RBAC 角色权限守卫！
