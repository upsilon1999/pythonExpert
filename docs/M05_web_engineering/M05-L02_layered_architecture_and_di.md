# M05-L02｜企业级工程结构：分层架构与依赖注入（DI）

> **所属阶段**：M05 现代 Python Web 工程化实战（第 2 / 7 单元｜**`L2 中等` · 后端工程化分水岭**）  
> **前置依赖**：`M02-L05`（OOP、组合优于继承、`Protocol` 鸭子类型）、`M03-L03`（`with` 上下文管理器防连接泄漏）、`M05-L01`（FastAPI 核心与 Pydantic v2）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套工程**：`demos/M05/L02/layered_di_demo/`（完整工业级分层工程模板 + 一键 4 大实证脚本 `verify_di_demo.py`）

---

## 0. 本节学习导航与知识点难度分析

上一课（`M05-L01`），我们把所有 Schema、内存数据库、路由函数都塞进了单个 `fastapi_basics_app.py`（约 250 行），写 5 个接口看起来挺爽快。

但请想象一下 3 个月后的真实电商项目（`P3-flash-commerce`）：
- 有用户、商品、库存、订单、支付、优惠券 **60+ 个接口**、**20+ 张数据库表**；
- 如果全塞在路由函数里：一个 `create_order` 函数长达 400 行，里面混着 HTTP 参数拆解、SQL 查表、扣库存、算折扣、发消息、写日志——想改一条“新用户送积分”规则要翻遍 5 个路由；想写单元测试必须先启动整套 PostgreSQL + Redis；把一个函数挪到定时任务里复用更是天方夜谭！

从“会写 Demo 脚本”迈向“**能驾驭大型生产级后端工程**”，靠的正是今天的两把核心手术刀：**分层架构（Layered Architecture）** 与 **依赖注入（Dependency Injection, DI）**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 为什么不能把所有代码全写在路由函数里 | `L1` | 只有 3 个接口时总觉得“拆成 6 个文件夹多此一举”，没体会过**紧耦合（Tight Coupling，各模块代码像耳机线一样死死缠在一起、牵一发而动全身）**带来的维护噩梦与“无法脱离数据库做单元测试”的痛点。 |
| **分层职责：Router → Service → Repository → Model/Schema** | `L2` | ① 最常问：**“Service 层和 Repository 层到底差在哪？感觉 Service 只是转手调了一下 Repository 呀？”** ② 极易**越界混写**：在 Service 里 `raise HTTPException(409)`（把业务层死死绑死在 HTTP 框架上），或者在 Router 里直接拼接 SQL！ |
| **FastAPI `Depends` 依赖注入与 `yield` 生命周期** | `L2` | ① 被“依赖注入（DI）/ 控制反转（IoC）”这类学术黑话吓退（其实大白话就是：**函数别自己 `new` 依赖对象，而是通过参数向框架“声明式索取”！**）；② 不理解多层嵌套 `Depends` 的解析顺序，以及 `yield` 依赖里的 `finally` 为什么能在接口抛异常时 100% 自动关闭数据库连接防泄漏！ |
| **`pydantic-settings` 多环境配置管理（`.env`）** | `L1` | 习惯把密码、端口、业务常量硬编码在 `.py` 文件里导致泄密或切环境改代码；搞不清“操作系统环境变量 > `.env` 文件 > 代码默认值”三层覆盖优先级，也常忘记 `@lru_cache` 单例缓存及其刷新机制。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行工程 | 预期核心观测现象（Windows 11 本地实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo（核心 L2）：`Depends` 零侵入切换底层存储 + `yield` 连接生命周期守卫 + `dependency_overrides` 测试接管** | **手机 Type-C 标准充电口**：<br>• `UserService` 是手机，`UserRepositoryProtocol` 是 **Type-C 接口标准**；<br>• 无论你插上“充电宝”（`InMemoryUserRepository`）还是“墙插快充头”（`SqlUserRepository` / 未来的 `PostgresUserRepository`），手机内部电路**一行不用改**！<br>• 而 `yield` 依赖就像**带自动断电保护的智能插座**：哪怕手机中途报错拔出，`finally` 也保证 100% 断电不漏电（关连接不泄漏）！ | `demos/M05/L02/layered_di_demo/`<br>一键验收脚本：`verify_di_demo.py` | ① 仅改环境变量 `STORAGE_BACKEND=memory` ↔ `sql`，同一套 Router 与 Service 代码零修改自动切换内存/真实 SQL 表；<br>② 故意触发 `409` / `404` 异常，连接轨迹依然严格 **`OPEN == CLOSE`**（零泄漏）；<br>③ 生产配置为 `sql` 时，用 `app.dependency_overrides` 瞬间接管为测试用 `InMemoryUserRepository`，测完真实 SQL 库零污染；<br>④ 环境变量自动覆盖 `.env` 与默认值，且缺 `X-API-Key` 秒返 `401`！ | **依赖倒置原则（DIP，高层业务不直接依赖具体数据库，而是双方共依抽象协议）** + FastAPI 依赖图自动装配 + `try...yield...finally` 资源安全闭环 + 12-Factor 配置分离原则。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **清晰划清四层边界**：能脱口而出 Router、Service、Repository、Model/Schema 四层各自的“必做职责”与“绝对禁忌”，彻底告别意大利面条代码与循环导入。
2. **熟练驾驭 FastAPI `Depends` 体系**：会编写嵌套依赖链、`yield` 资源生命周期依赖、`X-API-Key` 守卫依赖，并会用 `app.dependency_overrides` 在测试中零侵入替换底层存储。
3. **规范落地多环境配置**：熟练使用 `pydantic-settings` + `.env.example` + `@lru_cache` 管理配置，绝不把真实密钥硬编码进代码或提交进 Git。

---

## 1. 环境准备：安装 `pydantic-settings`

在 Windows 11 PowerShell 激活你的 `pyexpert`（或 `p2-url-shortener`）Conda 环境，确认安装 **`pydantic-settings`（Pydantic 官方出品的强类型环境变量与 `.env` 文件配置管理库）**：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "pydantic-settings>=2.6,<3.0"
```

验证安装是否就绪：

```powershell
python -c "import pydantic_settings, fastapi, httpx; print('pydantic_settings:', pydantic_settings.__version__, '| fastapi:', fastapi.__version__)"
```

**预期终端输出**：

```text
pydantic_settings: 2.14.2 | fastapi: 0.115.14
```

---

## 2. 企业级分层架构：各司其职的“四层防线”（L1 / L2）

软件工程最核心的法则之一叫 **关注点分离（Separation of Concerns, SoC，把不同性质的问题拆进彼此独立的模块，每个模块只操心一件事）**。

在现代 Python 后端（FastAPI + SQLAlchemy）项目中，经过千锤百炼的标准结构就是 **四层单向依赖架构**：

```mermaid
flowchart TB
    Client["HTTP 客户端<br/>(浏览器 / App / pytest)"] --> Router
    subgraph App["layered_di_demo/app（严格单向依赖，严禁反向导入！）"]
        Router["1. Router 路由层 (app/routers/)<br/>只懂 HTTP：解析参数 / 调 Service / 翻译异常为 404·409 / response_model 输出"]
        Service["2. Service 业务层 (app/services/)<br/>只懂业务规则：校验保留词 / 查重 / 密码哈希 / 赠积分 / 抛纯业务异常"]
        Protocol["3. Repository 抽象协议 (app/repositories/base.py)<br/>UserRepositoryProtocol（Type-C 标准接口）"]
        MemRepo["InMemoryUserRepository<br/>(内存字典实现：单测秒跑)"]
        SqlRepo["SqlUserRepository<br/>(SQL 持久化：M05-L03 升级为 PG Async)"]
        ModelSchema["4. Model & Schema (app/models/ & app/schemas/)<br/>内部领域实体 UserRecord ⇄ 对外 API 契约 UserCreate / UserPublic"]

        Router -->|"Depends 注入"| Service
        Service -->|"仅依赖抽象协议（依赖倒置）"| Protocol
        MemRepo -.->|"实现协议"| Protocol
        SqlRepo -.->|"实现协议"| Protocol
    end
```

### 2.1 一张表死死钉住四层“职责与禁忌”

| 层次 | 对应目录 | 核心职责（应该做什么） | 绝对禁忌（严禁做什么！） |
| :--- | :--- | :--- | :--- |
| **1. Router（路由/表现层）** | `app/routers/` | 使用 **`APIRouter`（FastAPI 子路由器，按业务域把大项目拆分成多个路由模块再挂载到主应用）** 声明 URL、HTTP 方法、状态码、通过 `Depends` 拿 Service、把业务异常翻译成 `HTTPException`。 | ❌ 严禁直接写 SQL / 操盘数据库；<br>❌ 严禁堆砌复杂 `if/else` 业务规则（如算折扣、赠积分）。 |
| **2. Service（业务逻辑层）** | `app/services/` | 编排完整业务用例（检查保留词 → 检查用户名与邮箱唯一 → 加盐哈希 → 赠送配置化初始积分 → 落库），抛出纯 Python **领域异常**（如 `DuplicateUserError`）。 | ❌ **严禁 `import fastapi` 或 `raise HTTPException`**！<br>❌ 严禁出现具体 SQL 语句或具体数据库类（只认 `Protocol`！）。 |
| **3. Repository（数据仓储层）** | `app/repositories/` | 屏蔽底层存储细节，只做纯粹的数据增删改查（`get_by_id`、`get_by_email`、`create`、`list_all`）。 | ❌ 严禁做跨实体业务决策（比如“注册成功后发短信、送 100 积分”绝不该写在 Repository 里！）。 |
| **4. Model / Schema（数据模型层）** | `app/models/`<br>`app/schemas/` | `models/` 存放内部领域实体（含 `password_hash`）；`schemas/` 存放对外 HTTP 请求体与响应体白名单契约（Pydantic v2）。 | ❌ 严禁把 `models/` 内部对象不经 `response_model` 直接裸奔返回给前端！ |

> **彻底解答 0 基础最大疑惑：“为什么 Service 不能直接 `raise HTTPException(409)`？”**  
> 设想下个月运营让你写一个命令行批量导表脚本（CLI），或者在 `M06-L04` 用 Celery 后台任务批量创建测试用户——如果 `UserService.register_user()` 里写死了 `raise HTTPException(409)`，在没有 HTTP 请求的后台任务里调用它就会显得不伦不类甚至把整个 FastAPI 框架强行耦合进来！  
> 而当 `UserService` 只抛出纯 Python 的 `DuplicateUserError` 时：HTTP 路由捕获后转成 `409 Conflict`，CLI 脚本捕获后打印“跳过重复行”，单元测试直接 `pytest.raises(DuplicateUserError)`——**一套业务代码，处处零修改复用！**

---

## 3. 彻底讲透 FastAPI 依赖注入（`Depends`）与 `yield` 生命周期（L2）

### 3.1 撕掉黑话面具：什么是依赖注入（DI）与控制反转（IoC）？

先看一段**天真的“硬编码紧耦合”反面写法**：

```python
# ❌ 反面教材：Service 内部自己把具体数据库写死了！
class BadUserService:
    def __init__(self) -> None:
        # 灾难：只要一实例化 BadUserService，就强行连真数据库！
        # 想写单元测试？对不起，必须先在电脑上启动真数据库并删库清数据！
        self._repo = SqlUserRepository(sqlite3.connect("prod.sqlite3"))
```

再看 **依赖注入（Dependency Injection, DI，不自己创建依赖，而是通过参数把依赖递进来）** 写法：

```python
# ✅ 工业级标准：把依赖（repo 与 welcome_points）通过构造函数“注入”进来！
class UserService:
    def __init__(self, repo: UserRepositoryProtocol, welcome_points: int) -> None:
        self._repo = repo
        self._welcome_points = welcome_points
```

就这么简单！把“自己 `new` 依赖”改成“从外部传参接收依赖”，专业术语叫 **依赖注入（DI）**；而把“谁来负责把配置、数据库连接、仓储、Service 一层层拼装好再传给路由函数”的控制权交由 FastAPI 框架自动接管，就叫 **控制反转（Inversion of Control, IoC）**！

### 3.2 FastAPI 依赖图（Dependency Graph）与请求级缓存

在 FastAPI 中，只需要用 `Depends(某函数)` 声明你的路由“想要什么”，FastAPI 会像拼乐高一样自动解析整棵 **依赖图（Dependency Graph，多个依赖函数层层单向嵌套、绝不循环互指的调用树）**：

```mermaid
flowchart LR
    S["get_settings()<br/>(@lru_cache 单例配置)"] -->|"注入"| R["get_user_repo()<br/>(yield 打开/关闭连接)"]
    S -->|"注入（同请求自动复用）"| SVC["get_user_service()<br/>(拼装 UserService)"]
    R -->|"注入"| SVC
    S -->|"注入（同请求自动复用）"| AUTH["verify_demo_api_key()<br/>(校验 X-API-Key)"]
    SVC -->|"注入"| ENDPOINT["POST /api/v1/users<br/>路由函数执行"]
    AUTH -->|"注入"| ENDPOINT
```

> **一个超贴心的内置细节——请求级缓存（`use_cache=True`）**：  
> 注意上图里 `get_user_repo`、`get_user_service`、`verify_demo_api_key` 三个依赖都依赖了 `get_settings`！在**同一次 HTTP 请求**生命周期内，FastAPI 默认开启 `use_cache=True`——同一个依赖函数只会被调用 **1 次**，结果自动缓存并共享给本次请求的所有下游依赖（例如 `get_current_user` 鉴权依赖在一个请求里被多处声明时，绝不会重复查 3 次数据库！）。

### 3.3 `yield` 依赖：比 `try/finally` 更优雅的数据库连接守卫！

回顾 `M03-L03`（上下文管理器防连接泄漏）：如果一个接口申请了数据库连接，结果业务代码执行到一半抛出 `DuplicateUserError` 报错退出，忘了关连接就会把数据库连接池彻底耗尽打死！

FastAPI 为此原生支持 **`yield` 依赖（Yield Dependency，带有“请求前准备 + 请求后必执行清理”两阶段生命周期的生成器依赖）**：

```python
def get_user_repo(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[UserRepositoryProtocol]:
    conn = sqlite3.connect(db_path, check_same_thread=False)  # ① 请求到达时执行：打开连接
    try:
        yield SqlUserRepository(conn)                         # ② 把仓储交给 Service 和路由干活
    finally:
        conn.close()                                          # ③ 无论路由成功返回还是半路抛异常，必定关连接！
```

**执行时序铁律**：
1. 请求进入 → 运行 `yield` **之前**的代码（打开连接 / 开启数据库会话）；
2. 暂停在 `yield` → 把产出的对象注入给下游 `Service` 和路由函数执行；
3. 路由执行完毕（**哪怕中途抛出了 `409` / `404` / `500` 异常！**）→ 自动回到 `yield` **之后**执行 `finally` 块关闭连接，100% 杜绝连接泄漏！

---

## 4. `pydantic-settings` 多环境配置管理（12-Factor 原则，L1）

工业界云原生应用设计圣经 **12-Factor App（十二要素应用规范）** 第 3 条明确规定：**配置必须与代码彻底分离，通过环境变量注入不同环境（开发 `development` / 测试 `testing` / 生产 `production`）的参数！**

使用 `pydantic-settings` 继承 `BaseSettings` 有三大杀手锏：
1. **自动强类型校验与转换**：环境变量永远是字符串（如 `"250"`），`pydantic-settings` 自动把它强转成 `int` 并校验 `ge=0, le=10_000`——如果运维手抖把 `.env` 里的积分配成了 `"abc"` 或 `"-50"`，**服务在启动第 0.1 秒就立刻报错拒绝启动（Fail Fast，快速失败）**，绝不带着错误配置上线埋雷！
2. **清晰的 3 层覆盖优先级（从高到低）**：
   - **第 1 优先级（最高）**：操作系统环境变量（如 Docker Compose 的 `environment:` 或 PowerShell 的 `$env:STORAGE_BACKEND = "sql"`）；
   - **第 2 优先级**：本地 `.env` 文件（仅用于本地开发，已入 `.gitignore` 绝不提交）；
   - **第 3 优先级（兜底）**：`Settings` 类字段上写的默认值。
3. **配合 `@lru_cache(maxsize=1)`**：**`@lru_cache`（Python 标准库 `functools` 提供的结果缓存装饰器）** 确保 `.env` 文件只在首次调用时读 1 次磁盘并常驻内存，后续每秒 10,000 次请求直接命中内存零磁盘 I/O；而在单元测试需要切换配置时，只需调一行 `get_settings.cache_clear()` 即可立刻刷新！

---

## 5. 完整工业级分层工程落地与逐文件精读（零省略）

先总览 `demos/M05/L02/layered_di_demo/` 的标准目录树（其中各子目录内的 `__init__.py` 仅含一行包说明文档字符串，用于将目录标识为合法 Python 包）：

```text
demos/M05/L02/layered_di_demo/
├── .env.example                 # 环境变量安全模板（可提交到 Git）
├── verify_di_demo.py            # 一键 4 大核心实证脚本
└── app/
    ├── __init__.py
    ├── config.py                # pydantic-settings 多环境配置 + @lru_cache
    ├── exceptions.py            # 纯领域业务异常（零 FastAPI 依赖）
    ├── dependencies.py          # Depends 依赖图 + yield 连接守卫 + 鉴权守卫
    ├── main.py                  # 应用工厂 create_app() 总装配入口
    ├── models/
    │   ├── __init__.py
    │   └── user.py              # 内部领域实体 UserRecord (dataclass)
    ├── schemas/
    │   ├── __init__.py
    │   └── user.py              # 对外 Pydantic v2 契约 (from_attributes=True)
    ├── repositories/
    │   ├── __init__.py
    │   ├── base.py              # UserRepositoryProtocol 抽象协议
    │   ├── memory_repo.py       # 纯内存字典实现
    │   └── sql_repo.py          # 真实 SQL 持久化实现（sqlite3）
    ├── services/
    │   ├── __init__.py
    │   └── user_service.py      # 纯业务逻辑层（零 SQL、零 HTTPException）
    └── routers/
        ├── __init__.py
        └── users.py             # APIRouter HTTP 路由层与异常翻译
```

> **多文件工程阅读顺序指南（从底向上，绝不迷路）**：  
> ① 先看 `.env.example` 与 `config.py`（全局配置从哪来）→ ② 再看 `exceptions.py`、`models/`、`schemas/`（异常与数据长什么样）→ ③ 接着看 `repositories/`（抽象协议 + 内存/SQL 两种实现）→ ④ 再读 `services/user_service.py`（核心业务如何做到零 SQL、零 FastAPI）→ ⑤ 最后看 `dependencies.py`、`routers/users.py` 与 `main.py`（FastAPI 如何把一切拼装成 HTTP 服务）。

### 5.1 环境配置模板与强类型配置模块

> **文件路径**：`demos/M05/L02/layered_di_demo/.env.example`

```ini
# ==============================================================================
# M05-L02 分层架构与依赖注入示例配置模板
# 路径：demos/M05/L02/layered_di_demo/.env.example
# 使用方式（Windows 11 PowerShell）：
#   Copy-Item .\demos\M05\L02\layered_di_demo\.env.example .\demos\M05\L02\layered_di_demo\.env
# 安全铁律：真实 .env 文件已加入 .gitignore，绝不提交到 Git！
# ==============================================================================
APP_NAME=M05-L02 分层架构与依赖注入实战服务
APP_ENV=development
# 切换底层存储实现：memory（纯内存，单测/开发）或 sql（本地 SQLite 持久化模拟关系库）
STORAGE_BACKEND=memory
SQL_DB_PATH=demo_users.sqlite3
# 新用户注册默认赠送积分（业务配置项，严禁硬编码在 Service 里）
DEFAULT_WELCOME_POINTS=100
# 演示用内部请求头鉴权密钥（生产环境绝不写默认值，且 M05-L04 将升级为标准 JWT）
DEMO_API_KEY=dev-secret-key-2026
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/config.py`

```python
"""多环境配置管理模块（基于 pydantic-settings）。

配置覆盖优先级（从高到低）：
    1. 操作系统环境变量（如 PowerShell `$env:STORAGE_BACKEND = "sql"`）
    2. 项目目录下的 `.env` 文件
    3. Settings 类字段上声明的默认值
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 定位到 layered_di_demo/.env（确保无论在仓库根目录还是子目录启动都能精准找到 .env）
BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "M05-L02 分层架构与依赖注入实战服务"
    app_env: Literal["development", "testing", "production"] = "development"
    storage_backend: Literal["memory", "sql"] = "memory"
    sql_db_path: str = "demo_users.sqlite3"
    default_welcome_points: int = Field(default=100, ge=0, le=10_000)
    demo_api_key: str = "dev-secret-key-2026"

    @property
    def resolved_sql_db_path(self) -> Path:
        path = Path(self.sql_db_path)
        return path if path.is_absolute() else BASE_DIR / path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """使用 @lru_cache 单例缓存配置对象，避免每次 HTTP 请求重复读取磁盘 .env 文件。"""
    return Settings()
```

### 5.2 纯领域异常、内部模型与对外契约（Model / Schema）

> **文件路径**：`demos/M05/L02/layered_di_demo/app/exceptions.py`

```python
"""纯领域业务异常定义（严禁依赖 FastAPI / HTTPException！）。

设计原则：
    Service 层只抛出与业务语义绑定的纯 Python 异常；
    由最外层的 Router 负责把业务异常翻译成对应的 HTTP 状态码（404 / 409 / 400）。
    这样同一套 Service 可以零修改复用到 CLI 工具、Celery 异步任务或单元测试中。
"""

from __future__ import annotations


class DomainError(Exception):
    """所有业务异常的基类。"""


class DuplicateUserError(DomainError):
    """用户名或邮箱已被占用时抛出。"""


class UserNotFoundError(DomainError):
    """目标用户不存在时抛出。"""


class ReservedUsernameError(DomainError):
    """尝试注册系统保留用户名（如 admin/root）时抛出。"""
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/models/user.py`

```python
"""内部领域实体模型（与对外 API Schema 严格隔离）。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class UserRecord:
    """系统内部流转的用户实体（含敏感字段 password_hash，严禁直接裸露给前端）。"""

    id: int
    username: str
    email: str
    password_hash: str
    points: int
    created_at: datetime
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/schemas/user.py`

```python
"""用户模块 API 数据契约（Pydantic v2 Schema）。"""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class UserCreate(BaseModel):
    """创建用户请求体契约。"""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    username: str = Field(..., min_length=3, max_length=20, pattern=r"^[a-zA-Z0-9_]+$")
    email: str = Field(..., examples=["alice@example.com"])
    password: str = Field(..., min_length=8, max_length=64, examples=["SecurePass2026"])

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不合法，请输入标准邮箱地址")
        return normalized


class UserPublic(BaseModel):
    """对外安全输出契约：开启 from_attributes=True 以兼容 dataclass / ORM 实体对象！"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    points: int
    created_at: datetime


class UserListResponse(BaseModel):
    """分页/全量用户列表响应契约（顺带回显当前注入的底层存储后端，方便观测 DI 效果）。"""

    storage_backend: str
    total: int
    items: list[UserPublic]
```

> **关键细节：`ConfigDict(from_attributes=True)` 是干嘛的？**  
> 默认情况下，Pydantic 只认字典（`{"id": 1, "username": "alice"}`）。加上 **`from_attributes=True`**（Pydantic v1 里旧名叫 `orm_mode=True`）后，FastAPI 就能直接读取普通 Python 对象属性（`record.id`、`record.username`，不管是今天的 `dataclass` 还是下一课 `M05-L03` 的 SQLAlchemy ORM 模型！），并自动按白名单裁剪掉 `password_hash`！

### 5.3 数据仓储层（Protocol 协议 + 内存实现 + SQL 实现）

> **文件路径**：`demos/M05/L02/layered_di_demo/app/repositories/base.py`

```python
"""用户仓储抽象协议（依赖倒置原则的核心：Service 只依赖接口契约，不依赖具体数据库！）。"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from app.models.user import UserRecord


class UserRepositoryProtocol(Protocol):
    """任何存储后端（内存 / SQLite / PostgreSQL）只要实现以下方法，即可无缝注入 UserService。"""

    backend_name: str

    def get_by_id(self, user_id: int) -> UserRecord | None: ...

    def get_by_username(self, username: str) -> UserRecord | None: ...

    def get_by_email(self, email: str) -> UserRecord | None: ...

    def list_all(self) -> list[UserRecord]: ...

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord: ...
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/repositories/memory_repo.py`

```python
"""内存版用户仓储实现：极速零依赖，专为本地开发与毫秒级单元测试而生。"""

from __future__ import annotations

from datetime import datetime

from app.models.user import UserRecord


class InMemoryUserRepository:
    """用 Python 字典模拟表存储（满足 UserRepositoryProtocol 协议）。"""

    backend_name: str = "memory"

    def __init__(self) -> None:
        self._store: dict[int, UserRecord] = {}
        self._next_id: int = 1

    def clear(self) -> None:
        self._store.clear()
        self._next_id = 1

    def get_by_id(self, user_id: int) -> UserRecord | None:
        return self._store.get(user_id)

    def get_by_username(self, username: str) -> UserRecord | None:
        target = username.lower()
        for record in self._store.values():
            if record.username.lower() == target:
                return record
        return None

    def get_by_email(self, email: str) -> UserRecord | None:
        target = email.lower()
        for record in self._store.values():
            if record.email.lower() == target:
                return record
        return None

    def list_all(self) -> list[UserRecord]:
        return list(self._store.values())

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord:
        record = UserRecord(
            id=self._next_id,
            username=username,
            email=email,
            password_hash=password_hash,
            points=points,
            created_at=created_at,
        )
        self._store[self._next_id] = record
        self._next_id += 1
        return record
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/repositories/sql_repo.py`

```python
"""SQL 关系型数据库版用户仓储实现（演示真实 SQL 持久化与连接生命周期管理）。

说明：
    本节使用 Python 标准库 `sqlite3` 执行标准参数化 SQL，让你无需启动 Docker 即可在
    Windows 11 秒级实测“从内存存储零侵入切换为真实关系型数据库存储”的完整流程。
    下一课（M05-L03）我们将把本类无缝替换为 SQLAlchemy 2.0 Async + PostgreSQL 16，
    而上层的 UserService 与 Router 代码几乎一行不用改！
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.models.user import UserRecord


def init_sql_schema(conn: sqlite3.Connection) -> None:
    """确保 users 表存在（幂等建表）。"""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            points INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


class SqlUserRepository:
    """基于标准 SQL 连接的持久化仓储实现（满足 UserRepositoryProtocol 协议）。"""

    backend_name: str = "sql"

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            id=int(row["id"]),
            username=str(row["username"]),
            email=str(row["email"]),
            password_hash=str(row["password_hash"]),
            points=int(row["points"]),
            created_at=datetime.fromisoformat(str(row["created_at"])),
        )

    def get_by_id(self, user_id: int) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def get_by_username(self, username: str) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at "
            "FROM users WHERE LOWER(username) = LOWER(?)",
            (username,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def get_by_email(self, email: str) -> UserRecord | None:
        row = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at "
            "FROM users WHERE LOWER(email) = LOWER(?)",
            (email,),
        ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_all(self) -> list[UserRecord]:
        rows = self._conn.execute(
            "SELECT id, username, email, password_hash, points, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def create(
        self,
        *,
        username: str,
        email: str,
        password_hash: str,
        points: int,
        created_at: datetime,
    ) -> UserRecord:
        cursor = self._conn.execute(
            """
            INSERT INTO users (username, email, password_hash, points, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, email, password_hash, points, created_at.isoformat()),
        )
        self._conn.commit()
        new_id = int(cursor.lastrowid)
        return UserRecord(
            id=new_id,
            username=username,
            email=email,
            password_hash=password_hash,
            points=points,
            created_at=created_at,
        )
```

### 5.4 纯业务逻辑层（Service）与依赖注入装配中心（Dependencies）

> **文件路径**：`demos/M05/L02/layered_di_demo/app/services/user_service.py`

```python
"""用户业务逻辑层（Service 层）。

铁律检查：
    1. 本文件严禁 `import fastapi`，严禁抛出 `HTTPException`；
    2. 本文件严禁出现任何 SQL 语句或具体数据库驱动（不关心底层是内存、SQLite 还是 PostgreSQL）；
    3. 所有外部依赖（repo、welcome_points）均通过构造函数注入，极度容易做单元测试！
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from app.exceptions import DuplicateUserError, ReservedUsernameError, UserNotFoundError
from app.models.user import UserRecord
from app.repositories.base import UserRepositoryProtocol
from app.schemas.user import UserCreate

RESERVED_USERNAMES = {"admin", "root", "system", "superuser"}


def _hash_password(raw_password: str) -> str:
    salt = secrets.token_hex(8)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        raw_password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"pbkdf2_sha256${salt}${digest}"


class UserService:
    """纯粹的用户领域业务编排器。"""

    def __init__(self, repo: UserRepositoryProtocol, welcome_points: int) -> None:
        self._repo = repo
        self._welcome_points = welcome_points

    @property
    def backend_name(self) -> str:
        return self._repo.backend_name

    def register_user(self, payload: UserCreate) -> UserRecord:
        if payload.username.lower() in RESERVED_USERNAMES:
            raise ReservedUsernameError(f"用户名 '{payload.username}' 为系统保留词，禁止注册")

        if self._repo.get_by_username(payload.username) is not None:
            raise DuplicateUserError(f"用户名 '{payload.username}' 已被注册")

        if self._repo.get_by_email(payload.email) is not None:
            raise DuplicateUserError(f"邮箱 '{payload.email}' 已被占用")

        return self._repo.create(
            username=payload.username,
            email=payload.email,
            password_hash=_hash_password(payload.password),
            points=self._welcome_points,
            created_at=datetime.now(timezone.utc),
        )

    def get_user(self, user_id: int) -> UserRecord:
        record = self._repo.get_by_id(user_id)
        if record is None:
            raise UserNotFoundError(f"用户 {user_id} 不存在")
        return record

    def list_users(self) -> list[UserRecord]:
        return self._repo.list_all()
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/dependencies.py`

```python
"""FastAPI 依赖注入装配中心（Dependencies）。

完整依赖链（Dependency Graph）：
    get_settings()
        ├──> get_user_repo()  (含 yield 生命周期：请求进入自动建连，请求退出/报错必关闭！)
        │        └──> get_user_service()  ──> 注入 Router
        └──> verify_demo_api_key()        ──> 演示请求头鉴权守卫（复用同一份 Settings）
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings
from app.repositories.base import UserRepositoryProtocol
from app.repositories.memory_repo import InMemoryUserRepository
from app.repositories.sql_repo import SqlUserRepository, init_sql_schema
from app.services.user_service import UserService

# 进程级共享内存仓储（仅在 STORAGE_BACKEND=memory 时使用，让多次 HTTP 请求能看到彼此写入的数据）
_SHARED_MEMORY_REPO = InMemoryUserRepository()

# 用于实验观测：忠实记录每次 SQL 连接的打开与关闭事件，证明 yield 依赖绝不泄漏连接！
DB_LIFECYCLE_EVENTS: list[str] = []


def get_shared_memory_repo() -> InMemoryUserRepository:
    return _SHARED_MEMORY_REPO


def get_user_repo(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[UserRepositoryProtocol]:
    """核心 `yield` 依赖：按配置动态决定注入哪种存储实现，并严格守护数据库连接生命周期。"""
    if settings.storage_backend == "memory":
        yield _SHARED_MEMORY_REPO
        return

    # SQL 模式：每次请求获取独立连接，请求结束后（无论成功还是抛异常）finally 必定关闭！
    db_path = settings.resolved_sql_db_path
    # check_same_thread=False：允许在 FastAPI AnyIO 线程池的同步依赖/路由中安全复用同一请求连接
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    init_sql_schema(conn)
    DB_LIFECYCLE_EVENTS.append(f"OPEN:{db_path.name}")
    try:
        yield SqlUserRepository(conn)
    finally:
        conn.close()
        DB_LIFECYCLE_EVENTS.append(f"CLOSE:{db_path.name}")


def get_user_service(
    repo: Annotated[UserRepositoryProtocol, Depends(get_user_repo)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserService:
    """组装业务层 UserService：FastAPI 自动先解析上游的 repo 与 settings 依赖。"""
    return UserService(repo=repo, welcome_points=settings.default_welcome_points)


def verify_demo_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header(description="演示管理密钥请求头（默认见 .env.example）")] = None,
) -> str:
    """演示鉴权依赖：可按需挂载到敏感写接口上，统一拦截未授权请求。"""
    if x_api_key != settings.demo_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少或无效的 X-API-Key 请求头（默认开发环境密钥见 .env.example）",
        )
    return x_api_key
```

### 5.5 HTTP 路由层（Router）与应用工厂入口（Main）

> **文件路径**：`demos/M05/L02/layered_di_demo/app/routers/users.py`

```python
"""用户 HTTP 路由层（Router）。

职责边界：
    1. 声明 URL 路径、HTTP 方法、请求/响应 Schema 与状态码；
    2. 通过 `Depends` 索取 `UserService` 与鉴权依赖；
    3. 把 Service 抛出的纯业务异常（DuplicateUserError / UserNotFoundError）翻译为 HTTP 状态码。
    严禁在本文件里直接写 SQL、写密码哈希或堆砌业务校验逻辑！
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.dependencies import get_user_service, verify_demo_api_key
from app.exceptions import DuplicateUserError, ReservedUsernameError, UserNotFoundError
from app.models.user import UserRecord
from app.schemas.user import UserCreate, UserListResponse, UserPublic
from app.services.user_service import UserService

router = APIRouter(prefix="/api/v1/users", tags=["用户管理（分层 DI 版）"])

UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post(
    "",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="注册新用户（需携带 X-API-Key，演示多依赖协作）",
)
def register_user(
    payload: UserCreate,
    service: UserServiceDep,
    _api_key: Annotated[str, Depends(verify_demo_api_key)],
) -> UserRecord:
    try:
        return service.register_user(payload)
    except ReservedUsernameError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DuplicateUserError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "",
    response_model=UserListResponse,
    summary="查询用户列表（回显当前注入的底层存储后端）",
)
def list_users(service: UserServiceDep) -> dict[str, object]:
    items = service.list_users()
    return {
        "storage_backend": service.backend_name,
        "total": len(items),
        "items": items,
    }


@router.get(
    "/{user_id}",
    response_model=UserPublic,
    summary="按 ID 查询用户",
)
def get_user(
    user_id: Annotated[int, Path(ge=1, description="用户 ID")],
    service: UserServiceDep,
) -> UserRecord:
    try:
        return service.get_user(user_id)
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
```

> **文件路径**：`demos/M05/L02/layered_di_demo/app/main.py`

```python
"""FastAPI 应用总装配入口。

启动方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    uvicorn app.main:app --app-dir .\\demos\\M05\\L02\\layered_di_demo --reload --port 8000
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI

from app.config import Settings, get_settings
from app.routers import users as users_router


def create_app() -> FastAPI:
    """应用工厂函数：组装元数据、探针与各业务子路由。"""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description="M05-L02 演示：Router -> Service -> Repository 分层、Depends + yield 依赖注入与 pydantic-settings。",
        version="1.0.0",
    )

    @application.get("/health", tags=["系统探针"], summary="健康检查与当前运行模式")
    def health(current_settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, object]:
        return {
            "status": "ok",
            "app_env": current_settings.app_env,
            "storage_backend": current_settings.storage_backend,
            "default_welcome_points": current_settings.default_welcome_points,
        }

    application.include_router(users_router.router)
    return application


app = create_app()
```

> **代码细节顺手科普（绝不留黑盒！）**：
> 1. **为什么 `users.py` 里的路由全部写了普通 `def` 而不是 `async def`？** 牢记 `M05-L01` 铁律！本节演示的 `sqlite3` 是同步阻塞库，写普通 `def` 会让 FastAPI 自动丢进 AnyIO 线程池执行，绝不阻塞主事件循环！等下一课 `M05-L03` 接入异步 `SQLAlchemy 2.0 Async + asyncpg` 后，再把整条链路升级为 `async def` + `await`！
> 2. **`Literal["memory", "sql"]`（在 `config.py` 中）**：Python 静态类型与 Pydantic 联合支持的**字面量枚举限定**——强制该配置项只能取 `"memory"` 或 `"sql"` 这两个精确值之一，如果运维手滑拼错成 `"memroy"`，服务启动瞬间即报错拒绝带病上线！
> 3. **`@dataclass(frozen=True, slots=True)`（在 `models/user.py` 中）**：`frozen=True` 让内部实体只读防意外篡改，`slots=True` 取消动态 `__dict__` 字典，既省内存又防止手误给实体塞未声明属性。
> 4. **`conn.row_factory = sqlite3.Row`（在 `dependencies.py` 中）**：默认情况下 `sqlite3` 查出来的每行是按数字下标取值的元组（如 `row[1]`，极难读且易错位）；设置 `sqlite3.Row` 后就可以按字段名优雅读取 `row["username"]`！
> 5. **`UserServiceDep = Annotated[UserService, Depends(get_user_service)]`**：把常用的依赖注入签名提炼成一个类型别名，后面 10 个路由只需写 `service: UserServiceDep` 就能优雅复用，代码极其清爽！
> 6. **应用工厂模式（Application Factory，`create_app()`）**：把创建和组装 FastAPI 实例放进函数里，而不是散落在模块顶层全局语句里，既方便多套配置初始化，也让 `M05-L06` 编写隔离集成测试更加灵活。
> 7. **为什么 `Header` 参数 `x_api_key` 能自动匹配 HTTP 请求头 `X-API-Key`？** FastAPI 会自动把参数名里的下划线 `_` 转换成连字符 `-` 并忽略大小写匹配标准 HTTP Header！

---

## 6. 一键跑通全链路实证与 Uvicorn 热切存储体验

### 6.1 自动化实证脚本：`verify_di_demo.py`（4 大硬核实验）

> **文件路径**：`demos/M05/L02/layered_di_demo/verify_di_demo.py`

```python
"""M05-L02 自动化验收脚本：一键实证分层架构、Depends 热切换、yield 防泄漏与依赖覆写。

4 大核心实证实验：
  实验 1：同一套 Router + UserService 代码零修改，通过配置无缝切换 InMemoryRepo <-> SqlUserRepository；
  实验 2：`yield` 依赖资源生命周期实证——即使接口抛出 409/404 异常，SQL 连接依然 100% 自动关闭（零泄漏）；
  实验 3：FastAPI `app.dependency_overrides` 在生产 SQL 模式下零侵入替换为测试用 InMemoryRepo；
  实验 4：`pydantic-settings` 配置覆盖优先级（系统环境变量 > .env 文件 > 代码默认值）与鉴权依赖拦截。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L02\\layered_di_demo\\verify_di_demo.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import httpx

DEMO_ROOT = Path(__file__).resolve().parent
if str(DEMO_ROOT) not in sys.path:
    sys.path.insert(0, str(DEMO_ROOT))

from app.config import get_settings  # noqa: E402
from app.dependencies import (  # noqa: E402
    DB_LIFECYCLE_EVENTS,
    get_shared_memory_repo,
    get_user_repo,
)
from app.main import app  # noqa: E402
from app.repositories.memory_repo import InMemoryUserRepository  # noqa: E402


async def main() -> None:
    print("=" * 78)
    print(" M05-L02 自动化实证：分层架构 + Depends 零侵入换存储 + yield 防泄漏 + 配置优先级")
    print("=" * 78)

    # 备份当前进程环境变量，实验结束还原，保证零副作用
    tracked_keys = ("STORAGE_BACKEND", "SQL_DB_PATH", "APP_ENV", "DEFAULT_WELCOME_POINTS", "DEMO_API_KEY")
    backup_env = {k: os.environ.get(k) for k in tracked_keys}

    try:
        with tempfile.TemporaryDirectory(prefix="m05_l02_") as tmp_dir:
            tmp_db_file = str(Path(tmp_dir) / "test_prod_sim.sqlite3")
            api_headers = {"X-API-Key": "dev-secret-key-2026"}
            transport = httpx.ASGITransport(app=app)

            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                # --------------------------------------------------------------
                # 实验 1A：STORAGE_BACKEND=memory（纯内存仓储）
                # --------------------------------------------------------------
                print("\n[实验 1A] 切换 STORAGE_BACKEND=memory（注入 InMemoryUserRepository）")
                os.environ["STORAGE_BACKEND"] = "memory"
                os.environ["DEFAULT_WELCOME_POINTS"] = "100"
                get_settings.cache_clear()
                get_shared_memory_repo().clear()

                r_create_mem = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "alice_mem", "email": "alice@example.com", "password": "StrongPass2026"},
                )
                assert r_create_mem.status_code == 201
                r_list_mem = await client.get("/api/v1/users")
                assert r_list_mem.status_code == 200
                list_mem = r_list_mem.json()
                assert list_mem["storage_backend"] == "memory" and list_mem["total"] == 1
                print(f"  -> 注册成功：{r_create_mem.json()}")
                print(f"  -> 列表查询：backend={list_mem['storage_backend']} | total={list_mem['total']}")

                # --------------------------------------------------------------
                # 实验 1B：不改 Router/Service 一行代码，切为 STORAGE_BACKEND=sql！
                # --------------------------------------------------------------
                print("\n[实验 1B] 零修改业务代码，切为 STORAGE_BACKEND=sql（注入 SqlUserRepository）")
                os.environ["STORAGE_BACKEND"] = "sql"
                os.environ["SQL_DB_PATH"] = tmp_db_file
                os.environ["DEFAULT_WELCOME_POINTS"] = "250"
                get_settings.cache_clear()
                DB_LIFECYCLE_EVENTS.clear()

                r_create_sql = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "bob_sql", "email": "bob@example.com", "password": "StrongPass2026"},
                )
                assert r_create_sql.status_code == 201
                sql_user = r_create_sql.json()
                assert sql_user["points"] == 250
                r_list_sql = await client.get("/api/v1/users")
                list_sql = r_list_sql.json()
                assert list_sql["storage_backend"] == "sql" and list_sql["total"] == 1
                print(f"  -> SQL 注册成功（赠送积分由配置驱动=250）：{sql_user}")
                print(f"  -> 列表查询：backend={list_sql['storage_backend']} | total={list_sql['total']}")
                print(f"  -> 连接生命周期轨迹：{DB_LIFECYCLE_EVENTS}")

                # --------------------------------------------------------------
                # 实验 2：yield 依赖防连接泄漏实证（故意触发 409 冲突与 404 异常）
                # --------------------------------------------------------------
                print("\n[实验 2] 故意触发 409 重名冲突与 404 不存在，验证 yield finally 100% 关连接")
                DB_LIFECYCLE_EVENTS.clear()
                r_dup = await client.post(
                    "/api/v1/users",
                    headers=api_headers,
                    json={"username": "bob_sql", "email": "bob2@example.com", "password": "StrongPass2026"},
                )
                r_404 = await client.get("/api/v1/users/999")
                assert r_dup.status_code == 409
                assert r_404.status_code == 404
                opens = [e for e in DB_LIFECYCLE_EVENTS if e.startswith("OPEN:")]
                closes = [e for e in DB_LIFECYCLE_EVENTS if e.startswith("CLOSE:")]
                assert len(opens) == 2 and len(closes) == 2
                print(f"  -> 重名注册返回：{r_dup.status_code} Conflict ({r_dup.json()['detail']})")
                print(f"  -> 查询 999 返回：{r_404.status_code} Not Found ({r_404.json()['detail']})")
                print(f"  -> 连接计数核对：打开={len(opens)} 次 | 关闭={len(closes)} 次（零泄漏！）")
                print(f"  -> 详细事件序列：{DB_LIFECYCLE_EVENTS}")

                # --------------------------------------------------------------
                # 实验 3：app.dependency_overrides 在生产 SQL 配置下零侵入替换为单测假库
                # --------------------------------------------------------------
                print("\n[实验 3] 生产配置仍为 STORAGE_BACKEND=sql，用 dependency_overrides 接管测试")
                isolated_test_repo = InMemoryUserRepository()
                app.dependency_overrides[get_user_repo] = lambda: isolated_test_repo
                try:
                    r_override = await client.post(
                        "/api/v1/users",
                        headers=api_headers,
                        json={"username": "ut_mock", "email": "ut@example.com", "password": "StrongPass2026"},
                    )
                    assert r_override.status_code == 201
                    r_list_override = await client.get("/api/v1/users")
                    assert r_list_override.json()["storage_backend"] == "memory"
                    assert r_list_override.json()["total"] == 1
                    print(
                        f"  -> 覆写期间查询：backend={r_list_override.json()['storage_backend']} | "
                        f"用户={[u['username'] for u in r_list_override.json()['items']]}"
                    )
                finally:
                    app.dependency_overrides.clear()

                # 解除覆写后，验证真实 SQL 库完全没被测试数据污染！
                r_after_clear = await client.get("/api/v1/users")
                sql_usernames = [u["username"] for u in r_after_clear.json()["items"]]
                assert r_after_clear.json()["storage_backend"] == "sql"
                assert sql_usernames == ["bob_sql"]
                print(f"  -> 解除覆写后恢复 SQL 真实库，数据干干净净未被污染：{sql_usernames}")

                # --------------------------------------------------------------
                # 实验 4：pydantic-settings 环境变量优先级 + 鉴权依赖守卫拦截
                # --------------------------------------------------------------
                print("\n[实验 4] pydantic-settings 环境变量覆盖 + X-API-Key 鉴权依赖拦截")
                os.environ["APP_ENV"] = "production"
                os.environ["DEFAULT_WELCOME_POINTS"] = "500"
                get_settings.cache_clear()

                r_health = await client.get("/health")
                assert r_health.status_code == 200
                health_data = r_health.json()
                assert health_data["app_env"] == "production"
                assert health_data["default_welcome_points"] == 500
                print(f"  -> GET /health 动态读取环境变量覆盖生效：{health_data}")

                r_unauth = await client.post(
                    "/api/v1/users",
                    json={"username": "no_key", "email": "nokey@example.com", "password": "StrongPass2026"},
                )
                assert r_unauth.status_code == 401
                print(f"  -> 不带 X-API-Key 调写接口被鉴权依赖拦截：{r_unauth.status_code} ({r_unauth.json()['detail']})")

    finally:
        for k, v in backup_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        get_settings.cache_clear()

    print("\n" + "=" * 78)
    print(" 全部 4 大项 M05-L02 分层架构与依赖注入自动化实证 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
```

#### 运行实测命令

```powershell
python .\demos\M05\L02\layered_di_demo\verify_di_demo.py
```

**预期终端输出（Windows 11 本地真实运行结果）**：

```text
==============================================================================
 M05-L02 自动化实证：分层架构 + Depends 零侵入换存储 + yield 防泄漏 + 配置优先级
==============================================================================

[实验 1A] 切换 STORAGE_BACKEND=memory（注入 InMemoryUserRepository）
  -> 注册成功：{'id': 1, 'username': 'alice_mem', 'email': 'alice@example.com', 'points': 100, 'created_at': '2026-12-27T02:46:18.580055Z'}
  -> 列表查询：backend=memory | total=1

[实验 1B] 零修改业务代码，切为 STORAGE_BACKEND=sql（注入 SqlUserRepository）
  -> SQL 注册成功（赠送积分由配置驱动=250）：{'id': 1, 'username': 'bob_sql', 'email': 'bob@example.com', 'points': 250, 'created_at': '2026-12-27T02:46:18.600414Z'}
  -> 列表查询：backend=sql | total=1
  -> 连接生命周期轨迹：['OPEN:test_prod_sim.sqlite3', 'CLOSE:test_prod_sim.sqlite3', 'OPEN:test_prod_sim.sqlite3', 'CLOSE:test_prod_sim.sqlite3']

[实验 2] 故意触发 409 重名冲突与 404 不存在，验证 yield finally 100% 关连接
  -> 重名注册返回：409 Conflict (用户名 'bob_sql' 已被注册)
  -> 查询 999 返回：404 Not Found (用户 999 不存在)
  -> 连接计数核对：打开=2 次 | 关闭=2 次（零泄漏！）
  -> 详细事件序列：['OPEN:test_prod_sim.sqlite3', 'CLOSE:test_prod_sim.sqlite3', 'OPEN:test_prod_sim.sqlite3', 'CLOSE:test_prod_sim.sqlite3']

[实验 3] 生产配置仍为 STORAGE_BACKEND=sql，用 dependency_overrides 接管测试
  -> 覆写期间查询：backend=memory | 用户=['ut_mock']
  -> 解除覆写后恢复 SQL 真实库，数据干干净净未被污染：['bob_sql']

[实验 4] pydantic-settings 环境变量覆盖 + X-API-Key 鉴权依赖拦截
  -> GET /health 动态读取环境变量覆盖生效：{'status': 'ok', 'app_env': 'production', 'storage_backend': 'sql', 'default_welcome_points': 500}
  -> 不带 X-API-Key 调写接口被鉴权依赖拦截：401 (缺少或无效的 X-API-Key 请求头（默认开发环境密钥见 .env.example）)

==============================================================================
 全部 4 大项 M05-L02 分层架构与依赖注入自动化实证 100% 通过！
==============================================================================
```

### 6.2 亲手启动 Uvicorn，体验“仅改 `.env` 零改代码”热切存储！

1. 从安全模板复制一份本地 `.env`（该文件已被 `.gitignore` 忽略，绝不会误提交）：

```powershell
Copy-Item .\demos\M05\L02\layered_di_demo\.env.example .\demos\M05\L02\layered_di_demo\.env
```

2. 启动开发服务器：

```powershell
uvicorn app.main:app --app-dir .\demos\M05\L02\layered_di_demo --reload --host 127.0.0.1 --port 8000
```

**预期终端输出**：

```text
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started server process [39500]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

3. 另开一个 PowerShell 窗口用 `curl.exe` 探查（也可以直接打开 `http://127.0.0.1:8000/docs` 点按钮测试，记得在 `POST /api/v1/users` 的 Header 栏填 `dev-secret-key-2026`）：

```powershell
curl.exe -s http://127.0.0.1:8000/health
```

**预期终端输出**：

```text
{"status":"ok","app_env":"development","storage_backend":"memory","default_welcome_points":100}
```

4. 现在按 `Ctrl+C` 停止 Uvicorn，把 `.env` 里的 `STORAGE_BACKEND=memory` 改成 `STORAGE_BACKEND=sql` 后重新启动——再次访问 `/health`，`storage_backend` 立刻变为 `"sql"`，并在 `layered_di_demo/` 下自动生成 `demo_users.sqlite3` 持久化数据，**重启服务器后注册的用户依然稳稳存在！** 实验完毕后可用一条命令清理本地临时文件：

```powershell
Remove-Item .\demos\M05\L02\layered_di_demo\.env, .\demos\M05\L02\layered_di_demo\demo_users.sqlite3 -ErrorAction SilentlyContinue
```

---

## 7. Windows 11 与分层工程常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 照搬 Linux 教程在 PowerShell 里敲 `export STORAGE_BACKEND=sql` 或 `STORAGE_BACKEND=sql uvicorn ...` 直接报红错！ | Windows PowerShell 5.1 不支持 bash 的 `export` 或前缀赋值语法！ | PowerShell 设置当前窗口环境变量必须写：`$env:STORAGE_BACKEND = "sql"`，随后另起一行运行 `uvicorn ...`；清除用 `Remove-Item Env:STORAGE_BACKEND`。 |
| **坑 2** | 改了 `.env` 文件里的配置，刷新浏览器发现 `/health` 返回的还是旧值！ | ① `get_settings()` 加了 `@lru_cache`，进程内只读一次；② Uvicorn `--reload` 默认只监控 `.py` 文件变化，改 `.env` 不会自动重启！ | 修改 `.env` 后必须 `Ctrl+C` 手动重启 Uvicorn；在单元测试里改环境变量后，务必调用 `get_settings.cache_clear()` 刷新缓存！ |
| **坑 3** | 拆目录后启动报 `ImportError: cannot import name '...' from partially initialized module (most likely due to a circular import)` | 发生了 **循环导入（Circular Import，模块 A 导入模块 B、模块 B 又反过来导入模块 A 形成的死锁）**！常见于 `services` 反手导入了 `routers`，或 `models` 导入了 `services`。 | 死守**单向依赖箭头铁律**：`routers → services → repositories → models`，共享异常放独立 `exceptions.py`，彻底消灭循环导入！ |
| **坑 4** | 用同步 `sqlite3` 写 `yield` 依赖时报错：`sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread` | FastAPI 的 AnyIO 线程池可能会在线程 A 执行 `yield` 建连、线程 B 执行路由函数，触发 `sqlite3` 默认同线程检查！ | 演示 `sqlite3` 时传 `check_same_thread=False`；真实生产（`M05-L03`）接入 `SQLAlchemy 2.0 Async + asyncpg` 后全链路单线程协程运行，彻底无此问题！ |
| **坑 5** | 把含真实密码的 `.env` 误用 `git add -f .env` 推送到了 GitHub！ | 一旦密钥进过 Git 提交历史，即便下次提交删掉文件，历史快照里依然永久留痕！ | 每次提交前先看 `git status` 并用 `git check-ignore -v .env`（检查指定文件是否命中 `.gitignore` 及命中行号）确认 `.env` 被牢牢拦截；仓库里永远只存脱敏模板 `.env.example`！ |
| **坑 6** | 写测试时改了 `app.dependency_overrides[get_user_repo] = ...` 忘了清理，结果后面所有测试全部串台！ | `app.dependency_overrides` 是挂在全局 `app` 单例上的字典，不会自动复原！ | 必须用 `try ... finally: app.dependency_overrides.clear()`（或 `pytest` 的 `yield` Fixture 自动清理，见 `M05-L06`）保证零污染！ |

---

## 8. 分层练习、参考答案与自测验收清单（DoD）

### 8.1 基础巩固题（3 题）

**题 1（四层越界代码捉虫）**：  
以下是新人写的三段代码，请指出每一段分别违反了哪一层边界铁律，以及正确的归属层是什么：
1. 在 `app/services/user_service.py` 中写：`raise HTTPException(status_code=409, detail="邮箱已存在")`
2. 在 `app/routers/users.py` 中写：`conn.execute("SELECT * FROM users WHERE email = ?", (email,))`
3. 在 `app/repositories/sql_repo.py` 的 `create()` 方法里写：`if username == "admin": raise ValueError("禁止注册管理员"); points = 100`

**题 2（配置优先级判断）**：  
已知三处同时配置了 `DEFAULT_WELCOME_POINTS`：
- `app/config.py` 字段默认值：`100`
- `.env` 文件：`DEFAULT_WELCOME_POINTS=200`
- Windows PowerShell 执行了 `$env:DEFAULT_WELCOME_POINTS = "350"`  
请问启动应用后 `get_settings().default_welcome_points` 的值是多少？如果此时运维手抖设置了 `$env:DEFAULT_WELCOME_POINTS = "-10"`，会发生什么？

**题 3（`yield` 依赖异常路径追踪）**：  
在 `get_user_repo()` 中，若我们在 `yield SqlUserRepository(conn)` 之后没有包 `try ... finally`，而是直接平铺写：
```python
yield SqlUserRepository(conn)
conn.close()
```
当路由函数抛出 `HTTPException(409)` 时，`conn.close()` 还会执行吗？为什么？

---

### 8.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展：给 `layered_di_demo` 加一个“管理员送积分”接口 + 脱离 HTTP 写纯 Service 单测）**：  
1. 在 `UserRepositoryProtocol`、`InMemoryUserRepository`、`SqlUserRepository` 中新增方法 `add_points(self, user_id: int, delta: int) -> UserRecord | None`；
2. 在 `UserService` 中新增业务方法 `grant_bonus_points(self, user_id: int, delta: int) -> UserRecord`（要求 `delta > 0`，用户不存在抛 `UserNotFoundError`）；
3. **重点体验分层威力**：不启动 Uvicorn、甚至不导入 `fastapi`，直接用 10 行纯 Python 代码 `svc = UserService(InMemoryUserRepository(), welcome_points=100)` 测通注册与加积分业务！

**题 5（架构深思：依赖链中的 `use_cache=True` 什么时候需要主动关掉 `use_cache=False`？）**：  
在 `dependencies.py` 中，默认 `Depends(fn)` 在同一次 HTTP 请求内会缓存结果（`use_cache=True`）。请思考一个真实业务场景：什么情况下你会希望同一次请求里两个依赖**不要共享同一个返回值**，而必须显式传 `Depends(fn, use_cache=False)`？

---

### 8.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **Service 越界耦合了 HTTP 协议**：Service 层绝不能出现 `HTTPException`！正确做法是 Service 抛出纯领域异常 `DuplicateUserError`，由 **Router 层**捕获并翻译为 `409 Conflict`；
2. **Router 越界直接操作了底层 SQL**：Router 只管 HTTP 协议，查库必须下沉到 **Repository 层**，由 Router 调用 Service、Service 再调用 Repository；
3. **Repository 越界混入了业务规则**：禁止注册保留词和赠送 100 初始积分属于**业务规则**，必须上移到 **Service 层**（积分值从 `Settings` 注入），Repository 只忠实执行 `INSERT`。

#### 题 2 参考答案
- 最终值为 **`350`**（严格遵循 **操作系统环境变量 > `.env` 文件 > 代码默认值** 优先级）；
- 若设为 `"-10"`，因 `Settings` 定义了 `Field(default=100, ge=0, le=10_000)`，`pydantic-settings` 会在初始化配置时**立刻抛出 `ValidationError` 拒绝启动（Fail Fast）**，防止非法负数配置溜进线上！

#### 题 3 参考答案
**不会执行！会导致致命的连接泄漏！**  
因为当路由抛出 `HTTPException(409)`（或任何未捕获异常）时，FastAPI 会把该异常通过生成器的 `.throw()` 机制抛进 `yield` 暂停的位置；如果没有 `try ... finally` 兜底，代码会直接在 `yield` 那一行异常中断退出，下面的 `conn.close()` 永远不会被执行！因此 **`yield` 依赖里的资源清理代码必须 100% 放进 `finally:` 块中**！

#### 题 4 参考答案（纯 Service 零 FastAPI 单元测试片段）
```python
from app.repositories.memory_repo import InMemoryUserRepository
from app.schemas.user import UserCreate
from app.services.user_service import UserService

# 零 FastAPI、零数据库、零网络：毫秒级直接测业务逻辑！
repo = InMemoryUserRepository()
svc = UserService(repo=repo, welcome_points=100)

u = svc.register_user(UserCreate(username="test_hero", email="hero@example.com", password="StrongPass2026"))
assert u.points == 100

updated = svc.grant_bonus_points(u.id, delta=50)
assert updated.points == 150
```
（其中 `InMemoryUserRepository.add_points` 用 `dataclasses.replace(record, points=record.points + delta)` 更新写回；`SqlUserRepository.add_points` 执行 `UPDATE users SET points = points + ? WHERE id = ?` 并提交返回最新行。）

#### 题 5 参考答案
典型场景是**审计日志独立事务**或**需要独立短生命周期令牌/随机 Trace 子 ID**：
- 例如某核心下单接口在主数据库事务里扣库存，同时要求哪怕主事务回滚，风控审计记录也必须独立落库保留——此时审计依赖需要申请一条**独立的数据库会话**，而不是复用主业务那条待回滚的会话，就必须声明 `Depends(get_db_session, use_cache=False)`！

</details>

---

### 8.4 本节自测验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M05-L02` 验收标准，全部打勾即可自信迈向 `M05-L03`：

- [ ] 能清晰画出 `Router → Service → Repository → Model/Schema` 单向依赖图，并准确说出每层的职责边界与绝对禁忌。
- [ ] 在本地成功跑通 `python .\demos\M05\L02\layered_di_demo\verify_di_demo.py`，亲眼验证同一套 Service 零修改切换 `memory`/`sql`、`409`/`404` 异常下 `yield` 零连接泄漏以及 `app.dependency_overrides` 零污染接管。
- [ ] 复制 `.env.example` 为 `.env` 启动 Uvicorn，亲手修改 `STORAGE_BACKEND=sql` 并重启验证配置生效，且用 `git check-ignore -v .env` 确认密钥绝不入库。

> **下一单元预告（`M05-L03` · 异步数据持久层：SQLAlchemy 2.0 Async 与 Alembic 迁移 + 完成 P2 短链服务最终版）**：  
> 今天我们已经用 `Protocol` + `Depends` 把仓库层的“Type-C 插槽”留得漂漂亮亮！下一课，我们将正式插上工业界最强动力心脏——**SQLAlchemy 2.0 Async + `asyncpg` + PostgreSQL 16 + Alembic 版本化迁移**，手撕异步 ORM 头号陷阱 **N+1 查询与 `MissingGreenlet` 懒加载报错**，并交付 **项目 2（`P2-mini-url-shortener`）完整异步 FastAPI 最终版**！
