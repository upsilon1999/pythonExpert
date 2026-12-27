# M05-L06｜工业级测试体系：异步集成测试与事务回滚隔离（+ 推进 P3 MS-1）

> **所属阶段**：M05 现代 Python Web 工程化实战（第 6 / 7 单元｜**`L3 困难` · 工业级质量护城河**）  
> **前置依赖**：`M02-L07`（pytest 单元测试与 Fixture）、`M05-L03`（SQLAlchemy 2.0 Async）、`M05-L05`（P3 MS-1 v0.2.0）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M05/L06/async_integration_test/`（L3 核心实验室：独立 PG 16 端口 `15456` + 外层事务 Savepoint 回滚 `conftest.py` + 5 条反复写入相同唯一主键仍全绿且真库 0 行残留的实证测试！）
> - `projects/p3_flash_commerce/`（**推进 P3 MS-1 至 v0.3.0**：新增全局 PG 16 Savepoint 夹具 `tests/conftest.py`、4 条真实 PG 16 异步集成测试 `tests/test_pg_integration.py` 与 `pytest-cov` 分支覆盖率配置，全套 11 条测试 `0.91 s` 全绿！）

---

## 0. 本节学习导航与知识点难度分析

前面几课，我们已经用 `InMemoryUserRepository` 写出了毫秒级跑通的 FastAPI 测试。但请诚实回答一个资深后端面试高频追问：

> **“内存字典假库测试全绿，就代表线上连 PostgreSQL 16 绝对不会出 Bug 吗？”**

**绝不可能！** 内存字典测不出 PostgreSQL 的**唯一索引约束报错（`UniqueViolation`）**、测不出**外键级联删除（`ON DELETE CASCADE`）**、测不出**SQL 大小写/类型强转差异**、更测不出**SQLAlchemy 2.0 真实事务提交与回滚行为**！

可一旦让测试去连**真实的 PostgreSQL 数据库**，90% 的新手立刻会撞上一堵噩梦之墙：
- 第 1 个测试注册了 `alice` 成功，第 2 个测试再跑时因为库里还残留着上次的 `alice` 直接炸成 `409 Conflict`（**脏数据污染，Dirty Data Pollution**）！
- 如果每个用例前后都 `DROP TABLE` 再 `CREATE TABLE`，50 个测试跑一趟要花 40 秒，慢到没人愿意跑测试！

今天我们要彻底攻克工业界最优雅的高速数据库测试黑科技——**外层事务 + SQLAlchemy 2.0 Savepoint（保存点）自动回滚隔离**！让你**既测真实 PostgreSQL 16，又保持 0.16 秒飞速，还做到数据库一粒灰尘不留！**

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 测试金字塔（单元 / 集成 / 端到端） | `L1` | 分不清三层测试的边界：容易走两个极端——要么全写 Mock（内存模拟替代对象）假库从不测真 SQL（线上各种约束炸雷），要么连 1 个纯算法函数都要起整套 Docker 容器跑慢吞吞的端到端测试！ |
| **`pytest-asyncio` + `httpx.AsyncClient`（`ASGITransport`）** | `L2` | **新手头号崩溃报错**：`RuntimeError: Task ... got Future ... attached to a different loop`！根因是 `pytest-asyncio >= 0.24` 默认每个测试函数创建独立事件循环，而 `session` 级 `AsyncEngine` 连接池绑定在另一个循环上，跨循环复用瞬间炸毁！ |
| **测试数据库脏数据隔离：外层事务 + Savepoint 自动回滚** | `L3` | **最大认知障碍**：纳闷“既然业务路由函数内部自己写了 `await session.commit()`，那数据不是已经真正提交落盘进 PostgreSQL 了吗？外层还怎么回滚得了？！” —— 秘诀正是 SQLAlchemy 2.0 原生内置的 **`join_transaction_mode="create_savepoint"`**！它把业务代码里的每一次 `commit()` 自动悄悄降级成只释放内层 `SAVEPOINT`（保存点），最外层真实事务直到测试结束永远被 `rollback()`！ |
| 覆盖率统计（`pytest-cov`）与依赖覆写（`dependency_overrides`） | `L2` | ① 以为覆盖率越高越好、甚至为了凑 100% 去写毫无意义的断言；② 分不清**行覆盖率（Line Coverage）**与**分支覆盖率（Branch Coverage，`if/else` 两条路都走到才算覆盖）**。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（真实 PostgreSQL 16 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo（核心 L3）：外层事务 + Savepoint 零脏数据高速集成测试** | **单机 RPG 游戏的“总存档 + 关卡内临时保存点”**：<br>• 进入测试前先存一个**总存档**（外层 `outer_tx = await conn.begin()`）；<br>• 业务代码里每次 `await session.commit()` 只是打了一个**关卡内子保存点**（PostgreSQL `SAVEPOINT`），后续查询能看到刚写入的数据，报错回滚也只回退到子保存点；<br>• 测试结束直接**读取总存档回档**（`await outer_tx.rollback()`），1 毫秒把整张表瞬间恢复到一尘不染！ | `demos/M05/L06/async_integration_test/`（独立 PG 16 + `conftest.py` + 5 条测试） | 连续跑 2 遍 `pytest`（每次 5 条用例故意反复写入**完全相同的唯一用户名 `same_alice` 与订单号 `ORD-SAME-001`**）：<br>① 两次连跑均 **`5 passed in 0.16s`**（零冲突、零顺序依赖！）；<br>② 第 5 条用例绕过测试会话直查真实 PG 16：`SELECT COUNT(*) FROM it_users` 与 `it_orders` 严格等于 **`0`**！ | SQLAlchemy 2.0 `AsyncSession(bind=conn, join_transaction_mode="create_savepoint")` 嵌套保存点映射机制 + `pytest-asyncio` 统一 `session` 级事件循环配置 + `app.dependency_overrides` 零侵入注入。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **搭建零脏数据异步集成测试夹具**：独立写出 `conftest.py` 中的 `session` 级引擎、`function` 级外层事务 + `create_savepoint` 会话与 `httpx.AsyncClient` 依赖覆写夹具，彻底避开 `attached to a different loop` 深坑。
2. **用实测数据验证隔离与覆盖率**：跑通 M05-L06 5 条 Savepoint 实验室测试与 **P3 旗舰项目全套 11 条测试（7 条高速内存单测 + 4 条真实 PG 16 集成测试）**，并会使用 `pytest --cov` 定位未测试的高危代码分支。

---

## 1. 环境准备：安装 `pytest-cov`

在 Windows 11 PowerShell 激活你的 `pyexpert`（或 `p3-flash-commerce`）Conda 环境，确认安装 `pytest`、`pytest-asyncio` 与 **`pytest-cov`（pytest 官方代码覆盖率统计插件）**：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "pytest>=8.3,<9.0" "pytest-asyncio>=0.24,<1.0" "pytest-cov>=5.0,<7.0"
```

---

## 2. 工业级测试金字塔与外层事务 + Savepoint 原理（L1 / L3）

### 2.1 测试金字塔（Testing Pyramid）：把每一秒 CI（持续集成，每次提交代码自动跑测试的流水线）时间花在刀刃上

| 层级 | 占比建议 | 运行速度 | 典型测试对象（以本项目 P3 为例） | 是否需要 Docker？ |
| :--- | :---: | :---: | :--- | :---: |
| **1. 单元测试（Unit Test，塔底）** | **~70%** | 毫秒级 | 纯函数（Base62、密码慢哈希、JWT 验签）、脱离真库的 Service + `InMemoryRepo`、Pydantic 边界校验 | ❌ 零依赖，随写随跑 |
| **2. 集成测试（Integration Test，塔中）** | **~25%** | 百毫秒~秒级 | FastAPI `httpx.AsyncClient` + **真实 PostgreSQL 16（Savepoint 回滚）**、SQL 约束/索引/事务、Alembic 迁移 | ✅ 需要测试数据库 |
| **3. 端到端测试（E2E Test，塔尖）** | **~5%** | 秒~分钟级 | 完整启动 Uvicorn + PG + Redis + MQ 模拟真实用户下单到支付关单的少数黄金主链路 | ✅ 全套真实容器 |

### 2.2 一张图彻底看透“外层事务 + Savepoint 自动回滚”（L3 核心原理）

为什么业务代码里明明执行了 `await session.commit()`，测试结束还能回滚得干干净净？盯紧下方 PostgreSQL 真实执行的 SQL 时序：

```mermaid
sequenceDiagram
    autonumber
    participant Pytest as pytest Fixture (conftest.py)
    participant SA as SQLAlchemy AsyncSession<br/>(join_transaction_mode="create_savepoint")
    participant PG as 真实 PostgreSQL 16

    Pytest->>PG: ① BEGIN; （开启最外层事务 outer_tx）
    Pytest->>SA: ② 绑定同一条 conn 并开启 SAVEPOINT sp_1
    SA->>PG: SAVEPOINT sa_savepoint_1;
    Note over SA,PG: 业务路由 POST /users 执行 INSERT + await session.commit()
    SA->>PG: ③ INSERT INTO it_users (username) VALUES ('same_alice');
    SA->>PG: ④ RELEASE SAVEPOINT sa_savepoint_1; （⚠️ 仅释放子保存点，外层事务未提交！）
    SA->>PG: 自动开启下一个 SAVEPOINT sa_savepoint_2; （供本用例第 2 次请求继续用！）
    Note over SA,PG: 若同用例第 2 次插入重复 same_alice 触发 UniqueViolation -> 业务调用 session.rollback()
    SA->>PG: ⑤ ROLLBACK TO SAVEPOINT sa_savepoint_2; （外层事务依然完好！）
    Note over Pytest,PG: 本测试用例断言全部结束，进入 Fixture finally 清理阶段
    Pytest->>PG: ⑥ ROLLBACK; （撤销整个最外层事务 outer_tx -> 1 毫秒归零，零脏数据！）
```

---

## 3. L3 核心实验室：零脏数据 5 条高速集成测试全代码（完整零省略）

### 3.1 独立测试库与 `pytest.ini` 事件循环铁律

> **文件路径**：`demos/M05/L06/async_integration_test/docker-compose.yml`

```yaml
# ==============================================================================
# M05-L06 L3 实验室基础设施：独立 PostgreSQL 16 测试库（零脏数据 Savepoint 回滚实验）
# 路径：demos/M05/L06/async_integration_test/docker-compose.yml
#
# 端口规划（避免与 P2 的 15442、P3 的 15443 及 L03 的 15453 冲突）：
#   - PostgreSQL 16：宿主机 15456 -> 容器 5432
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动测试库：docker compose -f .\demos\M05\L06\async_integration_test\docker-compose.yml up -d --wait
#   2. 运行 5 条零脏数据集成测试：pytest .\demos\M05\L06\async_integration_test -v
#   3. 停止清理  ：docker compose -f .\demos\M05\L06\async_integration_test\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m05-l06-test-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m05_l06_test_postgres
    ports:
      - "${TEST_LAB_PG_PORT:-15456}:5432"
    environment:
      POSTGRES_USER: "${TEST_LAB_PG_USER:-test_user}"
      POSTGRES_PASSWORD: "${TEST_LAB_PG_PASS:-test_pass}"
      POSTGRES_DB: "${TEST_LAB_PG_DB:-test_orders_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${TEST_LAB_PG_USER:-test_user} -d ${TEST_LAB_PG_DB:-test_orders_db}"]
      interval: 3s
      timeout: 3s
      retries: 15
```

> **文件路径**：`demos/M05/L06/async_integration_test/pytest.ini`（**防 `attached to a different loop` 必背配置！**）

```ini
[pytest]
asyncio_mode = auto
asyncio_default_fixture_loop_scope = session
asyncio_default_test_loop_scope = session
addopts = -v
```

### 3.2 被测应用、Savepoint 夹具与 5 条实证用例

> **文件路径**：`demos/M05/L06/async_integration_test/app.py`

```python
"""M05-L06 被测 FastAPI + SQLAlchemy 2.0 Async 迷你业务应用（真实调用 await session.commit()）。"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ForeignKey, Numeric, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

TEST_DB_URL = os.getenv(
    "M05_L06_DATABASE_URL",
    "postgresql+asyncpg://test_user:test_pass@127.0.0.1:15456/test_orders_db",
)


class Base(DeclarativeBase):
    pass


class LabUser(Base):
    __tablename__ = "it_users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)


class LabOrder(Base):
    __tablename__ = "it_orders"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    order_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("it_users.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


class OrderCreate(BaseModel):
    order_no: str = Field(..., min_length=3, max_length=40)
    user_id: int = Field(..., ge=1)
    amount: Decimal = Field(..., gt=Decimal("0"))


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_no: str
    user_id: int
    amount: Decimal


_default_engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
_default_session_factory = async_sessionmaker(_default_engine, expire_on_commit=False)


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """生产默认数据库会话依赖（测试期间将被 conftest.py 的 Savepoint 事务会话零侵入覆写！）。"""
    async with _default_session_factory() as session:
        yield session


app = FastAPI(title="M05-L06 Savepoint 事务隔离被测服务", version="1.0.0")


@app.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LabUser:
    user = LabUser(username=payload.username)
    session.add(user)
    try:
        # 注意：业务代码照常调用真实的 await session.commit()，完全不知道自己正跑在 Savepoint 里！
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"用户名 '{payload.username}' 已存在",
        ) from exc
    return user


@app.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LabOrder:
    order = LabOrder(order_no=payload.order_no, user_id=payload.user_id, amount=payload.amount)
    session.add(order)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"订单号 '{payload.order_no}' 冲突或用户不存在",
        ) from exc
    return order


@app.get("/orders", response_model=list[OrderOut])
async def list_orders(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[LabOrder]:
    return list((await session.scalars(select(LabOrder).order_by(LabOrder.id))).all())
```

> **文件路径**：`demos/M05/L06/async_integration_test/conftest.py`

```python
"""M05-L06 工业级核心夹具（conftest.py）：外层事务 + SQLAlchemy 2.0 Savepoint 自动回滚！

魔法原理（3 步零脏数据闭环）：
  1. 每个测试用例开始：借 1 条独立 PG 连接，开启最外层事务 `outer_tx = await conn.begin()`；
  2. 给 FastAPI 注入绑定在该连接上的 AsyncSession，并声明 `join_transaction_mode="create_savepoint"`：
     -> 业务代码每次调用 `await session.commit()`，只释放内层 SAVEPOINT，绝不真正提交外层事务！
     -> 业务代码调用 `await session.rollback()`，也只会回滚到最近的 SAVEPOINT，外层事务毫发无损！
  3. 每个测试用例结束：执行 `await outer_tx.rollback()`，毫秒级彻底抹除本用例一切写入，零脏数据！
"""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

LAB_DIR = Path(__file__).resolve().parent
if str(LAB_DIR) not in sys.path:
    sys.path.insert(0, str(LAB_DIR))

from app import TEST_DB_URL, Base, app, get_db_session  # noqa: E402


@pytest_asyncio.fixture(scope="session")
async def db_engine() -> AsyncIterator[AsyncEngine]:
    """整个测试会话只初始化一次引擎与表结构，大幅提速！"""
    engine = create_async_engine(TEST_DB_URL, pool_pre_ping=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """每个测试用例独占一个外层事务 + Savepoint 会话，用例结束 100% 回滚零脏数据！"""
    async with db_engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(
            bind=conn,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()


@pytest_asyncio.fixture(scope="function")
async def async_client(db_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """通过 dependency_overrides 把 Savepoint 会话注入 FastAPI 应用。"""

    async def _override_get_db_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_get_db_session
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
```

> **文件路径**：`demos/M05/L06/async_integration_test/test_savepoint_isolation.py`

```python
"""M05-L06 L3 核心实证：5 个独立异步集成测试反复写入同一唯一主键，全绿且真库残留 0 行！"""

from __future__ import annotations

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from app import LabOrder, LabUser


async def test_01_create_alice_and_commit(async_client: httpx.AsyncClient) -> None:
    resp = await async_client.post("/users", json={"username": "same_alice"})
    assert resp.status_code == 201
    assert resp.json()["username"] == "same_alice"


async def test_02_create_identical_alice_again_no_conflict(async_client: httpx.AsyncClient) -> None:
    """如果上个用例没回滚，这里必定因为唯一索引触发 409！全绿证明已彻底隔离！"""
    resp = await async_client.post("/users", json={"username": "same_alice"})
    assert resp.status_code == 201

    # 同一个用例内故意重复插第 2 次：验证真实 PG 唯一约束与内部 rollback 依然正常工作！
    dup_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert dup_resp.status_code == 409


async def test_03_multi_commit_order_flow_still_rolls_back(async_client: httpx.AsyncClient) -> None:
    """同一个用例内连续触发 2 次业务 commit()（建用户 + 下单），用例结束依然全部回滚！"""
    u_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert u_resp.status_code == 201
    uid = u_resp.json()["id"]

    o_resp = await async_client.post(
        "/orders",
        json={"order_no": "ORD-SAME-001", "user_id": uid, "amount": "199.90"},
    )
    assert o_resp.status_code == 201

    list_resp = await async_client.get("/orders")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["order_no"] == "ORD-SAME-001"


async def test_04_repeat_same_order_no_zero_pollution(async_client: httpx.AsyncClient) -> None:
    """再次写入完全相同的用户名与订单号，验证用例之间 0 顺序依赖、任意重跑全绿！"""
    u_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert u_resp.status_code == 201
    o_resp = await async_client.post(
        "/orders",
        json={"order_no": "ORD-SAME-001", "user_id": u_resp.json()["id"], "amount": "299.00"},
    )
    assert o_resp.status_code == 201


async def test_05_verify_real_pg_tables_completely_empty(db_engine: AsyncEngine) -> None:
    """硬核终极验真：绕过测试会话，直接连真实 PostgreSQL 16 核查两张表行数为 0！"""
    async with db_engine.connect() as fresh_conn:
        user_count = await fresh_conn.scalar(select(func.count()).select_from(LabUser))
        order_count = await fresh_conn.scalar(select(func.count()).select_from(LabOrder))
    assert user_count == 0
    assert order_count == 0
```

> **pytest 夹具细节顺手科普（绝不留黑盒！）**：
> 1. **为什么文件名必须叫 `conftest.py`？** 这是 pytest 的官方约定文件名——放进 `conftest.py` 里的 Fixture 夹具会被同目录及所有子目录的测试文件**自动发现注入**，不需要写任何 `import`！
> 2. **`scope="session"` vs `scope="function"`**：`db_engine` 设为 `session` 级，整个 `pytest` 运行期间只建 1 次数据库引擎与表结构；`db_session` 和 `async_client` 设为 `function` 级，确保每个测试函数独享一次全新的外层事务回滚与干净的 `dependency_overrides`！
> 3. **`pytestmark = pytest.mark.integration`**（在 P3 的 `test_pg_integration.py` 顶部）：一行代码给整个文件里的所有测试函数统一打上 `integration` 标签，方便用 `pytest -m integration` 或 `pytest -m "not integration"` 精准筛选！

#### 运行实测命令（故意连跑 2 遍，亲眼见证 0.16 秒飞速与零脏数据！）

```powershell
docker compose -f .\demos\M05\L06\async_integration_test\docker-compose.yml up -d --wait
pytest .\demos\M05\L06\async_integration_test -v
pytest .\demos\M05\L06\async_integration_test -v
docker compose -f .\demos\M05\L06\async_integration_test\docker-compose.yml down -v
```

**预期终端输出（Windows 11 + Docker PostgreSQL 16 真实实测）**：

```text
============================= test session starts =============================
asyncio: mode=Mode.AUTO, asyncio_default_fixture_loop_scope=session, asyncio_default_test_loop_scope=session
collecting ... collected 5 items

demos\M05\L06\async_integration_test\test_savepoint_isolation.py::test_01_create_alice_and_commit PASSED [ 20%]
demos\M05\L06\async_integration_test\test_savepoint_isolation.py::test_02_create_identical_alice_again_no_conflict PASSED [ 40%]
demos\M05\L06\async_integration_test\test_savepoint_isolation.py::test_03_multi_commit_order_flow_still_rolls_back PASSED [ 60%]
demos\M05\L06\async_integration_test\test_savepoint_isolation.py::test_04_repeat_same_order_no_zero_pollution PASSED [ 80%]
demos\M05\L06\async_integration_test\test_savepoint_isolation.py::test_05_verify_real_pg_tables_completely_empty PASSED [100%]

============================== 5 passed in 0.16s ==============================
```

---

## 4. 推进旗舰项目 3（MS-1 v0.3.0）：接入真实 PG 16 集成测试与覆盖率配置

我们同步把这套 Savepoint 事务回滚测试体系正式装备到了 `projects/p3_flash_commerce/` 中：
- `tests/conftest.py`：提供 `pg_engine`、`pg_session`（`join_transaction_mode="create_savepoint"`）与 `pg_client` 夹具——且具备优雅降级能力：本地没起 Docker 时自动 `pytest.skip` 集成用例，绝不妨碍你秒跑 7 条纯内存测试；
- `tests/test_pg_integration.py`：打上 **`@pytest.mark.integration`** 标记，新增 4 条真实 PostgreSQL 16 集成测试（覆盖重复注册 `409`、重跑同用户名零冲突、全链路注册/登录/刷新/防重放、以及直查真库零残留断言）；
- `pyproject.toml`：统一配好 `session` 级事件循环与 `[tool.coverage.run]`（开启 `branch = true` 分支覆盖率）。

### 4.1 关键测试夹具源码（与磁盘 100% 一致）

> **文件路径**：`projects/p3_flash_commerce/tests/conftest.py`

```python
"""P3-flash-commerce 全局 pytest 夹具：提供真实 PostgreSQL 16 外层事务 + Savepoint 自动回滚隔离！"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from flash_commerce.api.dependencies import get_db_session, get_token_blacklist
from flash_commerce.core.config import get_settings
from flash_commerce.main import create_app
from flash_commerce.models.user import Base
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist


@pytest_asyncio.fixture(scope="session")
async def pg_engine() -> AsyncIterator[AsyncEngine]:
    """尝试连接 P3 PostgreSQL 16；若本地未启动容器则优雅跳过带 @pytest.mark.integration 的用例。"""
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await conn.run_sync(Base.metadata.create_all)
    except Exception as exc:
        await engine.dispose()
        pytest.skip(
            f"未检测到运行中的 P3 PostgreSQL 16 容器（{exc}），已跳过 PG 集成测试；"
            "启动容器后可全量执行：docker compose up -d --wait"
        )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def pg_session(pg_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """外层事务 + Savepoint 零脏数据隔离：业务代码照常 commit()，测试结束 100% 回滚！"""
    async with pg_engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(
            bind=conn,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()


@pytest_asyncio.fixture(scope="function")
async def pg_client(pg_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """将真实 PostgreSQL Savepoint 会话通过 dependency_overrides 注入 P3 FastAPI 应用。"""
    app = create_app()
    blacklist = InMemoryTokenBlacklist()

    async def _override_db_session() -> AsyncIterator[AsyncSession]:
        yield pg_session

    app.dependency_overrides[get_db_session] = _override_db_session
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
```

### 4.2 运行 P3 全套 11 条测试与代码覆盖率报告

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce

# 1. 启动 PG 16 并执行 Alembic 迁移
docker compose up -d --wait
alembic upgrade head

# 2. 全量运行 11 条测试（7 条高速内存测试 + 4 条真实 PG 16 Savepoint 集成测试！）
pytest -v

# 3. 按需分层运行 & 统计分支覆盖率（安装了 pytest-cov 后可直接执行）：
#    仅跑无 Docker 的快速单测：pytest -m "not integration"
#    仅跑真库集成测试       ：pytest -m integration
#    生成缺失行号覆盖率报告 ：pytest --cov=flash_commerce --cov-report=term-missing

# 4. 学完后清理容器
docker compose down -v
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
============================= test session starts =============================
collected 11 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [  9%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [ 18%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 27%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [ 36%]
tests/test_observability_and_errors.py::test_request_id_generation_and_passthrough PASSED [ 45%]
tests/test_observability_and_errors.py::test_rfc7807_domain_and_validation_errors PASSED [ 54%]
tests/test_observability_and_errors.py::test_unhandled_500_hides_traceback_and_keeps_request_id PASSED [ 63%]
tests/test_pg_integration.py::test_pg_register_duplicate_and_rollback PASSED [ 72%]
tests/test_pg_integration.py::test_pg_repeat_same_username_zero_dirty_data PASSED [ 81%]
tests/test_pg_integration.py::test_pg_full_auth_and_refresh_lifecycle PASSED [ 90%]
tests/test_pg_integration.py::test_pg_users_table_clean_after_rollbacks PASSED [100%]

============================= 11 passed in 0.91s ==============================
```

> **覆盖率正确心态（资深工程师经验）**：  
> 看到 `--cov-report=term-missing` 打印出的 `Missing` 行号，你的目标**不是机械刷到 100%**（那只会诱使人写毫无意义的“凑数测试”），而是精准盯住**核心交易、鉴权守卫、异常分支、数据库回滚路径**是否漏测！在企业 CI 中，核心业务模块通常把覆盖率门禁设为 **80% ~ 85%**。

---

## 5. Windows 11 与异步集成测试常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 跑第 2 条异步数据库测试就炸出：`RuntimeError: Task ... got Future ... attached to a different loop`！ | `pytest-asyncio >= 0.24` 默认每个测试函数新建一个事件循环，而 `scope="session"` 的 `AsyncEngine` 连接池仍绑定在第 1 个测试的旧循环上！ | 在 `pyproject.toml` / `pytest.ini` 显式统一配齐 **`asyncio_default_fixture_loop_scope = "session"`** 与 **`asyncio_default_test_loop_scope = "session"`**！ |
| **坑 2** | 写了外层事务回滚，但业务代码一调 `await session.commit()` 数据还是真的落盘了，第 2 个用例依然冲突！ | 忘了给测试 `AsyncSession` 传 **`join_transaction_mode="create_savepoint"`**！ | 牢记 SQLAlchemy 2.0 黄金参数：`AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)`！ |
| **坑 3** | 测试用例里调了 `httpx.AsyncClient(transport=ASGITransport(app=app))`，发现 FastAPI 的 `lifespan` 启动钩子根本没执行，`request.app.state` 报 `AttributeError`！ | `httpx.ASGITransport` **默认不触发 ASGI lifespan 事件**（这是设计如此，为了隔离单测不连外部中间件）！ | ① 如本项目，通过 `app.dependency_overrides` 精准覆写依赖（最干净高速）；② 若某端到端用例确实要触发 `lifespan`，请使用第三方辅助库 `asgi-lifespan` 的 `LifespanManager(app)`。 |
| **坑 4** | 直接把集成测试连向了本地开发库，结果测试建表前的 `drop_all()` 把自己辛辛苦苦造的开发演示数据全删光了！ | 开发库与测试库混用是高危习惯！ | ① 测试用独立的测试数据库（如 `commerce_test_db`）或独立端口容器（如 `15456`）；② P3 生产级 `conftest.py` 绝不调用 `drop_all()`，仅依靠 `outer_tx.rollback()` 温柔零破坏回滚！ |
| **坑 5** | 在测试里测试 PostgreSQL 自增主键 `assert user.id == 1`，结果第 2 个用例虽然回滚了但 `user.id` 变成了 `2`，断言意外失败！ | **PostgreSQL 特性（极其经典！）**：数据库**自增序列（Sequence / IDENTITY）不受事务 `ROLLBACK` 回退**！回滚删掉了行，但自增发号器已经往前拨了 1 格！ | 写数据库集成测试**绝不能硬编码断言 `assert user.id == 1`**，应断言 `assert user.id >= 1` 并拿接口动态返回的 `uid = resp.json()["id"]` 继续后续查询！ |

---

## 6. 分层练习、参考答案与自测验收清单（DoD）

### 6.1 基础巩固题（3 题）

**题 1（灵魂拷问：PostgreSQL 自增 ID 为什么回滚后还是跳号？）**：  
在 `test_savepoint_isolation.py` 中，`test_01` 创建了 `same_alice`（假设拿到 `id=1`）并回滚，紧接着 `test_02` 再次创建 `same_alice` 时，为什么拿到的是 `id=2` 而不是 `id=1`？这算脏数据泄漏吗？测试断言应该怎么写才健壮？

**题 2（`pytest-asyncio` 事件循环排雷）**：  
如果把 `pytest.ini` 中的 `asyncio_default_test_loop_scope = session` 删掉，保留 `scope="session"` 的 `db_engine` Fixture，执行 `pytest` 运行多条异步数据库测试时会触发什么经典报错？请解释根本原因。

**题 3（测试金字塔分层实践）**：  
请判断下面 3 个测试分别属于「单元测试」还是「集成测试」，以及应不应该打 `@pytest.mark.integration` 标记：
- 用例 A：测试 `encode_base62(42)` 再 `decode_base62()` 还原为 `42`；
- 用例 B：测试 `POST /api/v1/auth/register` 向真实 PostgreSQL 16 写入触发唯一索引约束 `uq_users_email`；
- 用例 C：测试 `AuthService.login()` 搭配 `InMemoryUserRepository` 验证错密码抛出 `InvalidCredentialsError`。

---

### 6.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展：给 `test_pg_integration.py` 新增一条真实 PG 16 邮箱大小写不敏感查重测试！）**：  
在 `projects/p3_flash_commerce/tests/test_pg_integration.py` 中新增一个测试用例：
1. 先注册 `username="case_u1"`, `email="MixCase@Example.COM"` → 断言 `201` 且返回的 `email` 自动归一化为 `"mixcase@example.com"`；
2. 再用不同用户名 `username="case_u2"`、但相同邮箱 `email="mixcase@example.com"` 注册 → 断言真实 PG 查重拦截返回 `409` 且 `code == "AUTH_DUPLICATE_USER"`；
3. 运行 `pytest -m integration -v` 验通，并确认结束后数据库依然 0 残留！

**题 5（资深后端思考：Savepoint 事务回滚模式的唯一适用边界在哪里？）**：  
外层事务 + Savepoint 回滚几乎完美，但有一种并发测试场景是**单连接外层事务绝对测不了的**（回忆 `M04-L04` 的双连接并发超卖与死锁实验！）。请思考：为什么测试“两个并发请求同时争抢同一行库存锁（`SELECT ... FOR UPDATE`）”时不能把两个请求绑在同一条 `db_session` 连接上？这种场景该怎么隔离测试库？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **不是脏数据泄漏！** PostgreSQL 为了极高并发性能，设计自增序列（`IDENTITY`/`SEQUENCE`）为**非事务性发号器**——两个并发事务同时领号绝不互相阻塞，代价是哪怕事务 `ROLLBACK`，领走的号码也不会退回！
- **健壮写法**：永远不要写 `assert resp.json()["id"] == 1`，应写 `assert isinstance(resp.json()["id"], int) and resp.json()["id"] >= 1`，并用动态拿到的 `uid` 驱动后续请求！

#### 题 2 参考答案
- 第 2 条测试会直接炸出 **`RuntimeError: Task ... got Future ... attached to a different loop`**！
- **根因**：`db_engine` 是 `session` 级的，它底层的 `asyncpg` TCP 连接池绑定在了第 1 个事件循环上；删掉 `asyncio_default_test_loop_scope = session` 后，第 2 个测试函数新建了第 2 个事件循环去操作绑定在第 1 个循环上的 `asyncpg` Socket，直接违反 `asyncio` 规则崩溃！

#### 题 3 参考答案
- **用例 A**：单元测试（纯算法、微秒级）→ 不打 `integration`；
- **用例 B**：集成测试（验证真实 PostgreSQL 约束与 SQL 执行）→ **必须打 `@pytest.mark.integration`**；
- **用例 C**：单元测试（纯内存假库测业务逻辑）→ 不打 `integration`。

#### 题 4 参考答案
```python
async def test_pg_email_case_insensitive_dedup(pg_client: httpx.AsyncClient) -> None:
    r1 = await pg_client.post(
        "/api/v1/auth/register",
        json={"username": "case_u1", "email": "MixCase@Example.COM", "password": "FlashBuy2026"},
    )
    assert r1.status_code == 201
    assert r1.json()["email"] == "mixcase@example.com"

    r2 = await pg_client.post(
        "/api/v1/auth/register",
        json={"username": "case_u2", "email": "mixcase@example.com", "password": "FlashBuy2026"},
    )
    assert r2.status_code == 409
    assert r2.json()["code"] == "AUTH_DUPLICATE_USER"
```

#### 题 5 参考答案
- **核心边界**：一条 `AsyncSession` / 一条 PostgreSQL 连接同一时刻**只能顺序执行一条 SQL**，且未提交的外层事务对**其他独立数据库连接不可见**！因此测试真正的多连接并发竞态/行锁/死锁时，两个并发请求必须各自使用**独立数据库连接并真实 `COMMIT`**！
- **该场景的正确隔离方案**：使用**专属独立测试库**（绝不碰开发库），在并发用例结束后用一条极快的 **`TRUNCATE TABLE orders, products, users RESTART IDENTITY CASCADE;`**（PostgreSQL 毫秒级整表清空并同步重置自增序列的命令）清理表数据，而不是用单连接 Savepoint！

</details>

---

### 6.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L06` 验收标准，全部打勾即可迎来 **M05 收官压轴课 `M05-L07`**！

- [ ] 启动实验 PG 16 容器并连续两遍跑通 `pytest .\demos\M05\L06\async_integration_test -v`（每次 `~0.16 s` 全绿，且真实表行数验真为 `0`）。
- [ ] 在 `projects/p3_flash_commerce` 下跑通全套 11 条测试（7 条高速内存单测 + 4 条真实 PG 16 Savepoint 集成测试），并验证停掉 Docker 后集成测试会优雅 `skip` 不报错。
- [ ] 能清晰画出“外层 `BEGIN` → 内层 `SAVEPOINT` / `RELEASE SAVEPOINT` → 外层 `ROLLBACK`”的执行链路，并准确说出 Savepoint 隔离与双连接并发锁测试的边界差异。

> **下一单元预告（`M05-L07` · 项目 3 里程碑 1 整合：电商核心单体 MS-1 设计与代码评审 · M05 阶段收官！）**：  
> 认证、RBAC、全局异常、JSON 日志、Savepoint 异步集成测试五大件全部就位！下一课我们将完成 **项目 3（`P3-flash-commerce`）Milestone 1** 的最后一块拼图——补齐**商品管理、库存管理、基础下单（含订单状态机）与 50 万行深分页 vs 游标分页（Keyset Pagination）实测对比**，完成 M05 阶段圆满毕业，并亲手指出当前单体在秒杀高并发下的 3 个致命瓶颈，无缝衔接 **M06 高并发架构篇**！
