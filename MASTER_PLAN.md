# 从 0 基础到资深 Python 后端工程师：总体课程规划与执行标准（Master Plan）

> **文档定位**：本文件是跨多会话持续推进 Python 后端体系化自学课程的**唯一权威总纲（Single Source of Truth）**。后续每一次独立会话生成课程单元、最小化 Demo 或实战项目代码时，都必须严格遵循本文件中的路线图、技术栈选型、目录规范与“三步走”教学协议（SOP）。

---

## 0. 学员画像、培养目标与环境约束

| 维度 | 设定标准 |
| :--- | :--- |
| **学员背景** | 编程完全 0 基础（默认不了解终端、环境变量、网络协议、数据库等前置概念），但**逻辑思维强、学习能力高、自律且目标明确**。 |
| **教学原则** | **拒绝低幼化敷衍科普，拒绝无铺垫的黑盒跳跃**。直面工业界真实标准，但坚持：① 新术语首次出现必有通俗解释；② 抽象难点必配可独立运行的最小化 Demo 实证；③ 所有代码与命令完整可复现。 |
| **最终目标** | 具备**资深 Python 后端工程师**的知识体系、工程素养与系统设计能力（不仅会写 CRUD，更精通底层原理、并发模型、数据库调优、高并发架构、容器化部署与可观测性）。 |
| **本地运行环境** | **Windows 11 + PowerShell + Conda（Python 3.12 环境隔离）+ Docker Desktop（Docker Compose 一键编排中间件）+ VS Code**。 |
| **统一主线技术栈** | **Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (Async) + Alembic + PostgreSQL 16 + Redis 7 + RabbitMQ 3 + Celery + pytest + Ruff + Docker + Nginx + Prometheus/Grafana/OpenTelemetry**。 |

---

## 1. 学习路线图与能力阶梯（Roadmap）

整个学习体系划分为 **6 个递进阶段（M01 ~ M06）**，共 **38 个独立会话单元**。按每周投入 15~20 小时估算，总周期约 **25 周（约 6 个月）**。

```mermaid
flowchart LR
    M01["M01 计算机与工具基石\n(2周 · 4单元)"] --> M02["M02 Python核心与工程思维\n(4周 · 7单元)"]
    M02 --> M03["M03 Python进阶与底层原理\n(4周 · 6单元)"]
    M03 --> M04["M04 后端基石与存储原理\n(5周 · 7单元)"]
    M04 --> M05["M05 现代Web工程化实战\n(5周 · 7单元)"]
    M05 --> M06["M06 资深后端高并发与架构\n(5周 · 7单元)"]
```

### 阶段全景表

| 阶段 | 阶段名称 | 预计周期 | 单元数 | 核心能力目标 | 阶段验收标准（Milestone Gate） |
| :--- | :--- | :---: | :---: | :--- | :--- |
| **M01** | **计算机通识与现代开发环境基石** | 2 周 | 4 | 彻底打破“黑框终端”与“环境配置”恐惧；掌握 Windows PowerShell 常用操作、环境变量、Git 分支协作、Conda 虚拟环境隔离、Docker 容器原理与 VS Code 断点调试。 | 能在 Windows 11 下独立创建隔离 Conda 环境，用 `docker compose` 一键拉起并连接容器服务，使用 Git 完成分支开发、冲突解决与回滚，并用 VS Code 断点单步追踪程序执行。 |
| **M02** | **Python 核心语法与工程化编程思维** | 4 周 | 7 | 建立扎实的编程直觉与“引用/内存模型”视角；精通核心数据结构、函数、OOP（组合优于继承）、异常处理、文件 I/O、类型注解（Type Hints）及 `pytest` 单元测试与 `ruff` 代码规范。 | 独立完成 **项目 1（P1 基础版）**：编写结构清晰、带完整类型注解、通过 `ruff` 零警告检查、且单元测试覆盖率 ≥ 80% 的命令行日志分析工具。 |
| **M03** | **Python 进阶特性与运行时底层原理** | 4 周 | 6 | 跨越“会写脚本”到“懂 Python 语言机制”的分水岭；精通迭代器/生成器、闭包/装饰器、上下文管理器、CPython 内存管理与 GIL、多进程/多线程并发模型、`asyncio` 事件循环与协程。 | 将 **项目 1（P1 进阶版）** 升级为支持流式处理 1GB+ 日志文件（内存占用恒定 < 50MB）并利用多进程加速的引擎；能用实测数据说清 CPU 密集与 I/O 密集任务为何选不同并发模型。 |
| **M04** | **后端基石：网络协议、数据库、缓存与消息队列** | 5 周 | 7 | 理解一次网络请求的完整物理与协议链路（DNS/TCP/HTTP/HTTPS）；掌握关系型数据库建模、SQL、B+Tree 索引与 `EXPLAIN ANALYZE` 调优、事务隔离级别与锁（MVCC/死锁）、Redis 核心结构与缓存模式、RabbitMQ 可靠消息投递。 | 能在本地 Docker 环境下复现并排查慢查询、死锁与缓存击穿；通过 SQL 执行计划优化将百万行表查询从秒级压至毫秒级；跑通 RabbitMQ 死信队列延迟消费 Demo。 |
| **M05** | **现代 Python Web 工程化实战** | 5 周 | 7 | 掌握工业级后端服务架构：FastAPI + Pydantic v2 + SQLAlchemy 2.0 Async + Alembic；精通分层架构、依赖注入、JWT/OAuth2/RBAC 鉴权、统一异常与结构化日志、异步集成测试与 OpenAPI 契约设计。 | 独立交付 **项目 2（短链服务）** 与 **项目 3 Milestone 1（电商后端核心单体）**：所有接口带完整鉴权、数据库迁移脚本、异步集成测试，可一条命令在本地启动并通过 Swagger 验通。 |
| **M06** | **资深后端进阶：高并发、分布式、容器化与可观测性** | 5 周 | 7 | 具备高并发与生产级系统设计能力：缓存一致性与防击穿/穿透/雪崩、分布式锁与接口幂等、限流与压测、Celery+RabbitMQ 异步削峰与 Outbox 模式、Docker 多阶段构建与 Nginx 网关、CI/CD、监控/链路追踪、性能剖析与 OWASP 安全防护。 | 交付 **项目 3 完整生产级演进版（Milestone 2~4）**：在 Locust 压测下实现秒杀零超卖、接口幂等、超时自动关单；具备 Grafana 指标大盘与 Jaeger 链路追踪，且通过安全基线检查。 |

### 现代 Python Web 主线技术栈选型说明（果断统一，拒绝选择困难）

| 层次 | 选定主线 | 选型理由 | 次要生态横向对比（仅作认知扩展） |
| :--- | :--- | :--- | :--- |
| **Web 框架** | **FastAPI** | 原生支持 `async/await`、基于类型注解自动完成校验与 OpenAPI 文档生成、性能处于 Python 生态第一梯队、最契合现代微服务与 AI/后端工程趋势。 | Django（大而全、同步生态深厚，适合传统后台/快速全栈）；Flask（微内核、高度自由但工程规范需自行拼装）。 |
| **数据校验** | **Pydantic v2** | Rust 内核驱动，极速序列化与严格类型校验，FastAPI 的原生搭档。 | Marshmallow / attrs（传统方案，类型集成度不如 Pydantic v2）。 |
| **ORM 与迁移** | **SQLAlchemy 2.0 (Async) + Alembic** | Python 生态工业事实标准，2.0 统一了同步/异步 API 且支持完整类型提示，既能写优雅 ORM 又能无缝下钻原生 SQL 调优。 | Django ORM（强绑定 Django）；Tortoise ORM / SQLModel（生态成熟度与复杂查询掌控力弱于 SQLAlchemy 2.0）。 |
| **关系型数据库** | **PostgreSQL 16** | 开源界功能最强的关系型数据库，对 JSONB、并发控制（MVCC）、索引类型（B-Tree/GIN/BRIN）支持极佳，是现代后端首选。 | MySQL 8.0（国内存量大，InnoDB 原理与 PG 高度相通，课程中会在锁与 MVCC 章节补充差异对照）。 |
| **缓存与状态** | **Redis 7** | 内存数据结构服务器，天然覆盖热点缓存、分布式锁（Lua 原子脚本）、滑动窗口限流、实时计数四大后端高频场景。 | Memcached（仅支持简单 KV，功能单一）。 |
| **消息队列与异步任务** | **RabbitMQ 3 + Celery** | RabbitMQ 原生支持 AMQP 协议、ACK 确认、死信队列（DLX）与延迟消息，非常适合讲透消息可靠性；Celery 是 Python 异步任务队列事实标准。 | Kafka（侧重海量日志与流式事件，运维较重，课程中会对比其与 RabbitMQ 的架构适用边界）；ARQ/Dramatiq（轻量替代品）。 |
| **代码质量与测试** | **Ruff + pytest + httpx + mypy** | Ruff（Rust 编写）一站式替代 Flake8/Black/isort；pytest 是 Python 测试绝对标准；httpx 原生支持异步 API 测试。 | unittest（标准库自带但样板代码冗长）。 |

---

## 2. 阶梯式实战项目设计（3 个递进式可运行项目）

采用 **“2 个前置专项小项目 + 1 个贯穿后期的旗舰演进项目”** 策略，确保每个阶段学完即用，且所有项目均可在 Windows 11 下通过 `conda` + `docker compose` 一键跑通。

### 项目 1：`P1-log-inspector`（高性能命令行日志分析与异常诊断引擎）
- **定位与周期**：M02 末期构建基础版 → M03 末期重构为流式 + 多进程高性能版。
- **业务场景**：运维与后端日常高频痛点——面对几百 MB 到数 GB 的模拟 Nginx/应用访问日志，快速统计总请求量、状态码分布、Top-N 慢接口、P95/P99 响应时间、高频异常 IP，并输出结构化诊断报告（JSON/Markdown）。
- **核心技术难点**：
  1. 工程化 CLI 参数解析、结构化模块拆分、类型安全与 `pytest` 单元测试。
  2. 大文件一次性读入导致内存溢出（OOM）→ 用**生成器管道（Generator Pipeline）**实现恒定内存流式处理。
  3. 单核解析耗时过长 → 利用**多进程分片（`multiprocessing`）**绕过 GIL 实现多核加速，并与多线程版本做实测性能对比。
- **本地环境配置**：
  - Conda 环境：`projects/p1_log_inspector/environment.yml`（Python 3.12, pytest, ruff, mypy）。
  - Docker 服务：无（纯 Python，聚焦语言本身与并发底层）。

### 项目 2：`P2-mini-url-shortener`（高性能短链生成与点击分析服务）
- **定位与周期**：M04 末期打通存储与缓存原型 → M05 中期升级为标准 FastAPI 异步工程。
- **业务场景**：类似 Bitly / 微博短链服务——将长 URL 映射为 6~7 位短码，支持高并发 302 跳转、防重复生成、自定义过期时间、访问频次统计与热门链接排行。
- **核心技术难点**：
  1. 短码生成策略（自增 ID + Base62 编码 vs 哈希冲突处理）。
  2. PostgreSQL 百万级映射表下的索引设计与 `EXPLAIN ANALYZE` 实测调优。
  3. 读多写少场景的 Redis Cache-Aside 缓存策略、防缓存穿透（空值缓存 / 合法性前置校验）与防缓存击穿。
  4. FastAPI + SQLAlchemy 2.0 异步连接池配置与并发压测验证。
- **本地环境配置**：
  - Conda 环境：`projects/p2_url_shortener/environment.yml`（Python 3.12, fastapi, uvicorn, sqlalchemy, asyncpg, alembic, pydantic-settings, redis, httpx, pytest）。
  - Docker Compose 服务清单：`postgres:16-alpine`、`redis:7-alpine`、`adminer`（轻量 Web 数据库查看器，方便 0 基础学员直观观察表结构与数据）。

### 项目 3（旗舰贯穿项目）：`P3-flash-commerce`（高并发秒杀与订单履约后端系统）
- **定位与周期**：贯穿 M05 后期至 M06 全程，按工业界真实系统演进逻辑分 **4 个里程碑（Milestone）** 迭代升级。
- **业务场景**：真实电商核心交易链路——商品与库存管理、用户注册登录与角色权限（普通用户/运营/管理员）、高并发限时秒杀下单、支付回调幂等处理、15 分钟超时未支付自动关单并回滚库存、全链路性能监控与故障排查。
- **架构演进路径与环境配置**：

| Milestone | 对应课程单元 | 架构演进形态 | 核心攻克难点 | 新增 Docker Compose 服务（按 `--profile` 按需启动，节省 Win11 内存） |
| :--- | :--- | :--- | :--- | :--- |
| **MS-1：规范单体** | M05-L04 ~ M05-L07 | 分层清晰的异步单体 Web 服务 | Router/Service/Repository 分层、JWT+RBAC 鉴权、Alembic 迁移、事务一致性、完整异步集成测试 | `postgres:16-alpine`、`redis:7-alpine`（默认 profile） |
| **MS-2：高并发防超卖** | M06-L01 ~ M06-L03 | 缓存抗读 + 分布式锁/Lua 抗写 + 限流防护 | 缓存双写一致性、Redis Lua 原子预扣库存防超卖、幂等键防重复下单、令牌桶限流、Locust 压测对比优化前后 QPS 与错误率 | 复用 MS-1 服务（本机 Conda 运行 Locust） |
| **MS-3：异步削峰与可靠事件** | M06-L04 | 事件驱动 + 异步任务解耦架构 | RabbitMQ 削峰填谷、Celery 异步创建订单、死信队列（DLX）实现 15 分钟超时自动关单、事务发件箱（Outbox）防消息丢失 | `--profile mq`：`rabbitmq:3-management-alpine` |
| **MS-4：生产容器化与可观测性** | M06-L05 ~ M06-L07 | 生产级可观测、可运维、安全加固交付物 | 多阶段 Dockerfile 瘦身、Nginx 反向代理与多实例负载均衡、Prometheus + Grafana 指标看板、OpenTelemetry + Jaeger 链路追踪、py-spy 性能剖析、OWASP 安全加固与 GitHub Actions CI | `--profile prod`：`nginx:alpine`、`app` 容器多副本；`--profile obs`：`prometheus`、`grafana`、`jaeger` |

---

## 3. 精细到“单次会话”的课程大纲（Curriculum Breakdown）

> **难度分级说明**：
> - `L1 简单`：概念直观、语法基础或工具常规用法，只需清晰演示即可掌握。
> - `L2 中等`：涉及抽象思维转换、底层机制或工程规范，**必须配最小化可运行 Demo 拆解**。
> - `L3 困难`：涉及并发竞态、内存/运行时原理、分布式一致性或系统级调优，**必须配“问题复现 + 原理可视化 + 解决方案对比”完整 Demo**。

---

### 阶段一（M01）：计算机通识与现代开发环境基石（4 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M01-L01**<br>破除黑框恐惧：Windows PowerShell、文件系统与环境变量 | 无（纯 0 基础起点） | • 进程、终端与 Shell 本质 (`L1`)<br>• 绝对路径/相对路径与 PowerShell 高频命令 (`L1`)<br>• 环境变量（`PATH` 等）与编码 UTF-8 (`L2`) | **L2 Demo（环境变量寻址）**：写一个极简脚本打印 `os.environ` 与 `PATH`，演示“为什么把程序目录加进 PATH 就能在任意目录敲名字运行”，直观揭开 `command not found` 的真相。 | • `demos/M01/L01/env_inspector.py`<br>• `env/init_powershell_profile.ps1`（配置 UTF-8 与常用别名提示） | 1. 仅用 PowerShell 命令完成目录创建、复制、查找与查看文件内容。<br>2. 能用自己的话解释“敲 `python` 时操作系统经历了哪几步”。 |
| **M01-L02**<br>环境隔离与工程纪律：Conda 与 VS Code 调试入门 | M01-L01 | • 为什么会“依赖地狱” (`L1`)<br>• Conda 环境创建/导出/切换 (`L1`)<br>• VS Code 解释器绑定与断点单步调试 (`L2`) | **L2 Demo（依赖冲突复现与断点透视）**：先演示同一项目依赖不同版本库为何冲突，再用 Conda 建两个隔离环境验证；随后在含循环与分支的小脚本上打断点，通过 Watch/Call Stack 实时透视变量变化。 | • `env/environment.base.yml`<br>• `demos/M01/L02/debug_playground.py` | 1. 独立通过 `environment.yml` 复现一个干净的 `pyexpert` Conda 环境。<br>2. 在 VS Code 中不靠 `print`，仅靠断点单步定位出脚本中预设的逻辑 Bug。 |
| **M01-L03**<br>代码时光机：Git 核心原理与分支协作工作流 | M01-L01 | • 工作区/暂存区/版本库三区模型 (`L2`)<br>• `init/add/commit/status/log/diff` (`L1`)<br>• 分支创建、合并与冲突解决 (`L2`)<br>• `.gitignore` 与安全提交（防密钥泄露） (`L1`) | **L2 Demo（手造并解决合并冲突）**：在本地沙盒仓库模拟两个分支修改同一文件同一行，触发真实 `CONFLICT`，逐行拆解 `<<<<<<< / ======= / >>>>>>>` 标记并完成优雅合并与 `git log --graph` 可视化。 | • `demos/M01/L03/git_conflict_lab.ps1`<br>• 仓库根目录 `.gitignore` 标准模板 | 1. 独立完成“建特性分支 → 提交 → 模拟冲突 → 解决冲突 → 合并回 main”全流程。<br>2. 能解释暂存区（Staging Area）为什么存在。 |
| **M01-L04**<br>一键拥有基础设施：Docker 核心概念与 Compose 入门 | M01-L01 | • 镜像（Image）vs 容器（Container） (`L2`)<br>• 端口映射、数据卷挂载与环境变量注入 (`L2`)<br>• `docker compose up/down/logs/exec` (`L1`) | **L2 Demo（容器“删库”与数据卷持久化对比）**：启动一个不挂卷的 Redis 容器写入数据，销毁重建后数据消失；再挂载命名卷（Volume）重复实验，直观证明“容器无状态、数据靠卷存”。 | • `demos/M01/L04/docker-compose.yml`<br>• `demos/M01/L04/verify_container.py` | 1. 能用 `docker compose` 一键启停服务、查看日志并进入容器内部执行命令。<br>2. 准确区分宿主机端口与容器内部端口。 |

---

### 阶段二（M02）：Python 核心语法与工程化编程思维（7 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M02-L01**<br>Python 的世界观：变量引用、基本类型与内存直觉 | M01-L02 | • 动态强类型与对象模型 (`L2`)<br>• 数值、字符串、布尔与 `None` (`L1`)<br>• 变量不是“盒子”而是“便利贴”（引用与 `id()`） (`L2`)<br>• 浮点精度陷阱与 `Decimal` (`L2`) | **L2 Demo（便利贴引用与 0.1+0.2 揭秘）**：用 `id()` 与 `is` 对比演示可变/不可变对象赋值时的内存指向；演示 `0.1 + 0.2 != 0.3` 导致的金融金额 Bug 及 `Decimal` 正确解法。 | • `demos/M02/L01/reference_model.py`<br>• `demos/M02/L01/float_trap_decimal.py` | 1. 能画出 `a = [1, 2]; b = a; b.append(3)` 的内存引用示意图。<br>2. 解释为何电商价格计算绝不能用 `float`。 |
| **M02-L02**<br>程序骨架：条件分支、循环控制与逻辑抽象 | M02-L01 | • `if/elif/else` 与真值测试（Truthy/Falsy） (`L1`)<br>• `for/while`、`break/continue/else` (`L1`)<br>• 卫语句（Guard Clause）消除深层嵌套 (`L2`)<br>• `enumerate` / `zip` 惯用法 (`L1`) | **L2 Demo（嵌套地狱重构）**：将一段 5 层嵌套的“订单折扣判定”代码，用卫语句 + 查表法重构为扁平易读的工业级代码，对比可读性与圈复杂度。 | • `demos/M02/L02/refactor_nesting.py` | 1. 独立写出带输入校验的简易命令行计算器/状态机循环。<br>2. 掌握用卫语句重构嵌套 `if` 的思维。 |
| **M02-L03**<br>四大容器数据结构与时间复杂度直觉 | M02-L02 | • `list` / `tuple` / `dict` / `set` 核心操作与推导式 (`L1`)<br>• 浅拷贝 vs 深拷贝 (`L2`)<br>• 哈希表直觉与 $O(1)$ vs $O(n)$ 查询性能差距 (`L2`) | **L2 Demo（10 万元素查找速度实测 + 浅拷贝踩坑）**：用 `time.perf_counter()` 对比在 10 万条数据中用 `list` 查找 vs `set/dict` 查找的耗时（百倍差距）；演示嵌套列表 `copy()` 后修改子元素引发的串改 Bug。 | • `demos/M02/L03/lookup_benchmark.py`<br>• `demos/M02/L03/shallow_vs_deep_copy.py` | 1. 能根据业务场景（有序/去重/键值映射/不可变）选出最合适容器。<br>2. 解释为何字典的 Key 必须是不可变（可哈希）对象。 |
| **M02-L04**<br>函数与作用域：模块化思维的起点 | M02-L03 | • 参数传递（位置/关键字/`*args`/`**kwargs`） (`L1`)<br>• **可变默认参数陷阱** (`L2`)<br>• LEGB 作用域规则与 `global`/`nonlocal` (`L2`)<br>• 一等函数与 `lambda` 合理边界 (`L2`) | **L2 Demo（默认参数 `def f(x=[])` 幽灵数据污染）**：连续调用三次带可变默认参数的函数，打印 `f.__defaults__` 揭露为何上次调用的数据会“幽灵般”残留到下次。 | • `demos/M02/L04/mutable_default_trap.py`<br>• `demos/M02/L04/legb_scope_lab.py` | 1. 彻底规避可变默认参数 Bug。<br>2. 能写出职责单一的纯函数并清晰区分参数解包用法。 |
| **M02-L05**<br>面向对象编程（OOP）与现代数据建模 | M02-L04 | • 类、实例、属性与方法 (`L1`)<br>• 封装、继承与**组合优于继承**原则 (`L2`)<br>• 魔术方法（`__repr__`/`__eq__`/`__hash__`） (`L2`)<br>• `dataclass` 与 `Protocol` 鸭子类型 (`L2`) | **L2 Demo（继承爆炸 vs 组合重构）**：模拟支付渠道（微信/支付宝 × 扫码/免密），展示多层继承如何失控，再改用“策略组合 + Protocol 接口”优雅解耦。 | • `demos/M02/L05/composition_over_inheritance.py`<br>• `demos/M02/L05/dataclass_magic.py` | 1. 熟练使用 `@dataclass` 建模业务实体。<br>2. 能说明何时该用组合而非继承。 |
| **M02-L06**<br>异常治理、文件 I/O 与模块化包管理 | M02-L05 | • `try/except/else/finally` 与自定义业务异常体系 (`L2`)<br>• 绝不吞异常（`except Exception: pass` 的危害） (`L2`)<br>• `pathlib` 跨平台路径与 `json/csv` 读写 (`L1`)<br>• 模块、包、`__init__.py` 与 `import` 搜索路径 (`L2`) | **L2 Demo（异常链路追踪与 `sys.path` 排错）**：演示 `raise CustomError(...) from e` 保留根因堆栈的价值；模拟常见的 `ModuleNotFoundError` 并用标准 `src/` 布局彻底解决。 | • `demos/M02/L06/exception_chaining.py`<br>• `demos/M02/L06/pathlib_io_demo.py` | 1. 能设计清晰的业务异常层次结构。<br>2. 用 `pathlib` 写出 Windows/Linux 通用文件处理脚本。 |
| **M02-L07**<br>工程化起手式：类型注解、Ruff 规范与 pytest 测试（+ P1 基础版） | M02-L06 | • 现代 Type Hints（`list[str]`、`str \| None`、`TypedDict`）与 `mypy` (`L2`)<br>• `ruff` 格式化与静态检查 (`L1`)<br>• `pytest` 单元测试、Fixture、参数化与 Mock (`L2`) | **L2 Demo（测试驱动防回归）**：为日志解析函数编写 `@pytest.mark.parametrize` 边界用例（空行、畸形日志、超大耗时），故意引入 Bug 观察测试秒级拦截。 | • `demos/M02/L07/pytest_patterns/`<br>• **启动项目 1**：`projects/p1_log_inspector/`（基础版框架与测试） | 1. 独立完成 **P1 基础版**，通过 `ruff check`、`mypy` 与 `pytest` 全绿。<br>2. 理解为什么测试是重构的安全网。 |

---

### 阶段三（M03）：Python 进阶特性与运行时底层原理（6 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M03-L01**<br>迭代器、生成器与惰性流式计算 | M02-L07 | • 可迭代对象（Iterable）vs 迭代器（Iterator） (`L2`)<br>• `yield` 生成器原理与状态挂起 (`L2`)<br>• 生成器表达式与 `itertools` (`L1`)<br>• 流式管道处理超大数据集 (`L2`) | **L2 Demo（500MB 日志文件内存占用对决）**：对比 `readlines()` 一次性加载（内存飙升数百 MB）与 `yield` 生成器管道逐行流式聚合（内存恒定 < 20MB），用 `tracemalloc` 实时打印峰值内存。 | • `demos/M03/L01/memory_pipeline_battle.py`<br>• **升级 P1**：流式读取重构 | 1. 能手写自定义迭代器类与生成器管道。<br>2. 用 `tracemalloc` 验证流式处理对内存的优化效果。 |
| **M03-L02**<br>闭包与装饰器：面向切面编程（AOP）思维 | M02-L04, M03-L01 | • 闭包（Closure）与自由变量捕获 (`L2`)<br>• 无参/带参装饰器执行时机 (`L2`)<br>• `functools.wraps` 保留元信息 (`L1`)<br>• 工程实战：耗时统计、自动重试、缓存装饰器 (`L2`) | **L2 Demo（循环闭包陷阱 + 指数退避重试装饰器）**：先展示循环创建 lambda 全部打印最后一个值的原因与修复；再从零手写一个带最大次数与指数退避的 `@retry(max_attempts=3)` 装饰器。 | • `demos/M03/L02/closure_late_binding.py`<br>• `demos/M03/L02/retry_decorator.py` | 1. 能不查资料写出带参数的通用装饰器。<br>2. 能清晰解释 `@dec` 语法糖在模块导入期还是调用期执行。 |
| **M03-L03**<br>上下文管理器与资源生命周期安全 | M02-L06, M03-L01 | • `with` 语句协议（`__enter__` / `__exit__`） (`L2`)<br>• `@contextlib.contextmanager` 简写 (`L2`)<br>• 异常发生时如何保证连接/锁/文件必释放 (`L2`) | **L2 Demo（连接泄漏模拟与自动兜底）**：模拟一个只有 3 个连接槽位的连接池，不用 `with` 时中途抛异常导致连接池耗尽死锁；改用上下文管理器后即使报错也能自动归还连接。 | • `demos/M03/L03/connection_pool_ctx.py` | 1. 能用类和 `@contextmanager` 两种方式编写上下文管理器。<br>2. 理解 `__exit__` 返回 `True` 与 `False` 对异常传播的影响。 |
| **M03-L04**<br>深入 CPython：内存管理、垃圾回收与 GIL 真相 | M02-L01, M03-L01 | • 引用计数（Reference Counting）实时回收 (`L2`)<br>• 循环引用与分代垃圾回收（GC） (`L3`)<br>• **GIL（全局解释器锁）的本质与历史成因** (`L3`)<br>• 对象池与小整数缓存细节 (`L2`) | **L3 Demo（循环引用内存泄漏实测 + GIL 线程争抢现象）**：① 构造两个互相引用的大对象，关闭 GC 观察内存无法释放，开启 GC 瞬间回收；② 跑纯 CPU 密集循环，对比单线程 vs 4 线程耗时不降反升，直观实证 GIL 存在。 | • `demos/M03/L04/gc_cycle_leak.py`<br>• `demos/M03/L04/gil_cpu_proof.py` | 1. 能清晰向面试官解释“引用计数 + 标记清除/分代回收”如何配合。<br>2. 准确说出 GIL 限制了什么、没限制什么（I/O 释放 GIL）。 |
| **M03-L05**<br>并发模型实战：多线程 vs 多进程与竞态条件 | M03-L04 | • 进程 vs 线程的 OS 级开销与内存隔离 (`L2`)<br>• `concurrent.futures`（线程池/进程池） (`L2`)<br>• **竞态条件（Race Condition）与线程锁（Lock）** (`L3`)<br>• Windows 下多进程 `spawn` 模式与 `if __name__ == "__main__":` 铁律 (`L2`) | **L3 Demo（多线程扣款错账复现 + CPU/IO 任务选型基准测试）**：① 10 个线程同时对余额做 10 万次加减，无锁时账目必然错乱，加 `Lock` 恢复准确；② 分别对 CPU 密集与网络 I/O 密集任务跑串行/多线程/多进程耗时对比。 | • `demos/M03/L05/race_condition_bank.py`<br>• `demos/M03/L05/thread_vs_process_bench.py`<br>• **完成 P1 最终版**：多进程加速日志分析 | 1. 独立完成 **P1 最终版**并输出单核 vs 多核基准测试数据。<br>2. 牢记 Windows 多进程 `spawn` 机制带来的坑与规避方案。 |
| **M03-L06**<br>现代 Python 并发核心：`asyncio` 事件循环与协程 | M03-L01, M03-L05 | • 同步阻塞 vs 异步非阻塞 I/O (`L2`)<br>• `async/await`、Task 与事件循环（Event Loop）调度 (`L3`)<br>• `asyncio.gather` / `TaskGroup` / `Semaphore` 并发控制 (`L2`)<br>• **致命误区：在协程中调用同步阻塞代码** (`L3`) | **L3 Demo（100 个慢 I/O 请求 1 秒完成 + 阻塞事件循环事故复现）**：① 对比同步 100 次 0.5s 请求（50s）与 `asyncio` 并发（~0.5s）；② 在协程里误用 `time.sleep(2)` 导致所有并发任务全部卡死，再用 `asyncio.to_thread` 修复。 | • `demos/M03/L06/async_vs_sync_io.py`<br>• `demos/M03/L06/blocking_loop_disaster.py` | 1. 能画图解释事件循环如何在单线程内切换上千个协程。<br>2. 敏锐识别出异步 Web 代码中的同步阻塞“毒药”。 |

---

### 阶段四（M04）：后端基石——网络协议、数据库、缓存与消息队列（7 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M04-L01**<br>从回车到响应：DNS、TCP 与 HTTP/HTTPS 协议全景 | M01-L04, M03-L06 | • IP、端口、DNS 解析与本机 `hosts` (`L1`)<br>• TCP 三次握手/四次挥手与连接复用（Keep-Alive） (`L2`)<br>• HTTP 报文结构（Method/Header/Body/Status Code） (`L1`)<br>• HTTPS TLS 加密握手的通俗本质 (`L2`) | **L2 Demo（手写极简 Socket HTTP 服务器）**：不用任何 Web 框架，用 Python 原生 `socket` 监听端口，直接打印浏览器发来的原始 HTTP 文本报文并返回手拼的 `HTTP/1.1 200 OK`，彻底打破 HTTP 神秘感。 | • `demos/M04/L01/raw_socket_http.py`<br>• `demos/M04/L01/http_client_probe.py` | 1. 能看懂原始 HTTP 请求/响应报文并准确区分常见状态码（200/201/302/400/401/403/404/429/500/502/504）。<br>2. 解释为何短连接比 Keep-Alive 慢。 |
| **M04-L02**<br>关系型数据库建模与 PostgreSQL 核心 SQL | M01-L04 | • 表、主键、外键、范式与适度反范式 (`L2`)<br>• DDL/DML 与 `SELECT/JOIN/GROUP BY/HAVING` (`L1`)<br>• 子查询、CTE（`WITH`）与窗口函数入门 (`L2`)<br>• 连接池与参数化查询防 SQL 注入 (`L2`) | **L2 Demo（Docker 一键 PG + SQL 注入攻击复现）**：用 `docker compose` 启动 PG 16 + Adminer；用字符串拼接 SQL 演示 `' OR '1'='1` 绕过登录验证，再改用参数化查询彻底免疫。 | • `demos/M04/L02/docker-compose.yml`<br>• `demos/M04/L02/schema_and_queries.sql`<br>• `demos/M04/L02/sql_injection_demo.py` | 1. 能为“用户-商品-订单-订单明细”设计合理的 ER 表结构。<br>2. 独立写出含多表 `JOIN` 与 `GROUP BY` 聚合的业务 SQL。 |
| **M04-L03**<br>数据库性能命脉：B+Tree 索引与执行计划调优 | M04-L02 | • 全表扫描 vs 索引查找、B+Tree 物理直觉 (`L2`)<br>• 联合索引与最左前缀原则、覆盖索引与回表 (`L3`)<br>• 读懂 `EXPLAIN ANALYZE` 关键指标 (`L3`)<br>• 常见索引失效场景（隐式转换/函数/前导 `%`） (`L2`) | **L3 Demo（100 万行数据慢查询百倍加速实测）**：用 Python 脚本向 PG 灌入 100 万条模拟订单数据；先无索引查（Seq Scan ~500ms），建联合索引后（Index Scan ~1ms），再故意对索引列套函数演示索引失效退化。 | • `demos/M04/L03/seed_1m_orders.py`<br>• `demos/M04/L03/index_tuning_lab.sql` | 1. 能读懂 `EXPLAIN ANALYZE` 输出中的 `Seq Scan`、`Index Scan`、`Index Only Scan` 与 `Actual Time`。<br>2. 针对给定查询设计出最优联合索引顺序。 |
| **M04-L04**<br>并发数据一致性：事务 ACID、隔离级别与锁机制 | M04-L03 | • 事务 ACID 与 `COMMIT/ROLLBACK` (`L1`)<br>• 脏读/不可重复读/幻读与 MVCC 多版本并发控制 (`L3`)<br>• 行锁（`SELECT ... FOR UPDATE`）、乐观锁（版本号） (`L3`)<br>• 死锁成因、复现与规避原则 (`L3`) | **L3 Demo（双连接并发超卖复现 + 死锁制造与排查）**：用 Python 开两个并发 DB 连接同时扣减最后 1 件库存，复现超卖至 `-1`；分别用悲观锁与乐观锁修复；再构造交叉加锁触发 PG 真实 `DeadlockDetected`。 | • `demos/M04/L04/oversell_reproduce.py`<br>• `demos/M04/L04/deadlock_lab.py` | 1. 能清晰对比 PostgreSQL `READ COMMITTED` 与 `REPEATABLE READ` 行为差异。<br>2. 说清悲观锁与乐观锁分别适用于高冲突还是低冲突场景。 |
| **M04-L05**<br>内存加速引擎：Redis 核心数据结构与典型应用场景 | M01-L04, M04-L01 | • Redis 为什么快（内存 + 单线程事件循环 + 高效数据结构） (`L2`)<br>• String / Hash / List / Set / ZSet 实战选型 (`L2`)<br>• TTL 过期策略与内存淘汰策略（LRU/LFU） (`L2`)<br>• 持久化机制：RDB vs AOF 取舍 (`L2`) | **L2 Demo（ZSet 实时热榜 + Pipeline 批量加速）**：用 Redis ZSet 实现短链点击 Top-10 实时排行榜；对比循环发 1 万条 `SET`（受 RTT 限制）与 `Pipeline` 批量发送的数十倍提速。 | • `demos/M04/L05/docker-compose.yml`<br>• `demos/M04/L05/redis_structures_lab.py`<br>• `demos/M04/L05/pipeline_bench.py` | 1. 能为计数器、排行榜、标签去重、会话存储选出最优 Redis 数据结构。<br>2. 理解网络往返延迟（RTT）对 Redis 吞吐的影响。 |
| **M04-L06**<br>缓存设计模式与初步防坑（+ 启动 P2 短链存储原型） | M04-L03, M04-L05 | • Cache-Aside（旁路缓存）标准读写流程 (`L2`)<br>• 缓存穿透（空值缓存/前置校验）初步实战 (`L2`)<br>• 热点 Key 过期策略与基础缓存预热 (`L2`) | **L2 Demo（Cache-Aside 读写命中率观测）**：在 PG + Redis 组合环境下，统计 1000 次热点查询的数据库回源次数，直观展示缓存如何将 DB 压力降低 95%+。 | • `demos/M04/L06/cache_aside_demo.py`<br>• **启动项目 2**：`projects/p2_url_shortener/`（数据库表 + Redis 缓存原型） | 1. 能手写标准 Cache-Aside 读/写代码。<br>2. 解释为何更新数据时通常是“更新 DB + 删除缓存”而非“更新缓存”。 |
| **M04-L07**<br>系统解耦与异步削峰：消息队列与 RabbitMQ 原理 | M01-L04, M04-L01 | • 为什么需要 MQ：解耦、异步、削峰填谷 (`L1`)<br>• AMQP 模型：Producer / Exchange / Binding / Queue / Consumer (`L2`)<br>• 消息可靠性三板斧：持久化 + Publisher Confirm + 手动 ACK (`L3`)<br>• 死信队列（DLX）与延迟消息原理 (`L3`) | **L3 Demo（消费者崩溃消息不丢 + DLX 延迟关单模拟）**：启动 RabbitMQ 管理后台；模拟消费者处理一半进程崩溃，对比自动 ACK（消息永久丢失）与手动 ACK（消息自动重投）；再演示 TTL + DLX 实现 10 秒延迟触发。 | • `demos/M04/L07/docker-compose.yml`<br>• `demos/M04/L07/reliable_ack_demo.py`<br>• `demos/M04/L07/dlx_delay_demo.py` | 1. 能在 RabbitMQ Web 管理界面观察队列堆积、消费速率与死信流转。<br>2. 能画出消息从发送到被可靠消费的全链路防丢机制。 |

---

### 阶段五（M05）：现代 Python Web 工程化实战（7 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M05-L01**<br>FastAPI 核心：ASGI、路由、Pydantic v2 校验与 OpenAPI | M03-L06, M04-L01 | • WSGI vs ASGI（Uvicorn）并发本质差异 (`L2`)<br>• 路径/查询/请求体参数与 Pydantic v2 强校验 (`L1`)<br>• 响应模型（`response_model`）防敏感字段泄露 (`L2`)<br>• 自动交互文档（Swagger UI）与 RESTful API 规范 (`L1`) | **L2 Demo（敏感字段脱敏 + 自定义校验器）**：演示未配 `response_model` 时数据库中的 `password_hash` 意外暴露给前端的事故，再用 Pydantic Schema 彻底隔离输入/输出模型。 | • `demos/M05/L01/fastapi_basics_app.py` | 1. 独立写出符合 RESTful 风格的 CRUD 接口并自动生成清晰 Swagger 文档。<br>2. 清楚区分 `def` 与 `async def` 路由在 FastAPI 中的线程池调度差异。 |
| **M05-L02**<br>企业级工程结构：分层架构与依赖注入（DI） | M02-L05, M05-L01 | • 为什么不能把所有代码全写在路由函数里 (`L1`)<br>• 分层职责：Router → Service → Repository → Model/Schema (`L2`)<br>• FastAPI `Depends` 依赖注入与生命周期（`yield` 依赖） (`L2`)<br>• `pydantic-settings` 多环境配置管理（`.env`） (`L1`) | **L2 Demo（依赖注入实现零侵入替换底层存储）**：同一套 Service 代码，通过切换 `Depends` 注入 `InMemoryRepo`（单元测试用）与 `PostgresRepo`（生产用），直观体会解耦威力。 | • `demos/M05/L02/layered_di_demo/` | 1. 能说清 Router、Service、Repository 三层各自的边界与禁忌。<br>2. 熟练使用 `Depends` 注入数据库连接、当前用户与配置对象。 |
| **M05-L03**<br>异步数据持久层：SQLAlchemy 2.0 Async 与 Alembic 迁移 | M04-L02, M05-L02 | • 异步引擎（`create_async_engine` + `asyncpg`）与连接池调参 (`L2`)<br>• SQLAlchemy 2.0 声明式模型（`Mapped`）与 `select()` 语句 (`L2`)<br>• **异步 ORM 最大坑：懒加载（Lazy Loading）报错与 `selectinload` 预加载 / N+1 查询问题** (`L3`)<br>• Alembic 版本化数据库迁移（`autogenerate` / `upgrade` / `downgrade`） (`L2`) | **L3 Demo（N+1 查询雪崩复现与修复）**：查 20 个用户及其订单，打开 `echo=True` 观察触发 21 条 SQL 与异步 `MissingGreenlet` 报错；改用 `selectinload` 瞬间压缩为 2 条 SQL。 | • `demos/M05/L03/async_orm_n_plus_1/`<br>• **完成 P2 最终版**：`projects/p2_url_shortener/`（完整异步 FastAPI 服务） | 1. 独立交付 **P2 短链服务最终版**。<br>2. 熟练使用 Alembic 完成加字段、建索引与回滚操作，拒绝手动改线上表。 |
| **M05-L04**<br>身份认证与权限控制：密码学基础、JWT 与 RBAC | M05-L02, M05-L03 | • 密码严禁明文/MD5：加盐慢哈希（Argon2 / bcrypt） (`L2`)<br>• Session vs JWT（Header/Payload/Signature 原理与优劣） (`L2`)<br>• 双 Token 机制（Access Token + Refresh Token 吊销思路） (`L3`)<br>• RBAC（基于角色的访问控制）依赖项封装 (`L2`) | **L2 Demo（JWT 伪造篡改实验）**：手动解码 JWT Payload 并尝试将 `role: user` 改为 `role: admin` 后重新提交，直观展示服务端签名校验如何秒拒篡改请求。 | • `demos/M05/L04/jwt_rbac_demo/`<br>• **启动项目 3（MS-1）**：`projects/p3_flash_commerce/` 用户与鉴权模块 | 1. 解释为何 JWT Payload 不能放敏感信息（它是 Base64 编码而非加密）。<br>2. 实现基于 `Depends` 的 `@require_roles("admin")` 权限守卫。 |
| **M05-L05**<br>可维护性基石：统一响应、全局异常治理与结构化日志 | M02-L06, M05-L02 | • 统一错误码与 RFC 7807 / 标准错误响应体 (`L1`)<br>• FastAPI 全局异常处理器（捕获业务异常与未知 500） (`L2`)<br>• 中间件（Middleware）注入 `Request-ID` (`L2`)<br>• `structlog` 输出 JSON 结构化日志（告别 `print`） (`L2`) | **L2 Demo（全链路 Request-ID 串联）**：模拟一次跨越 Router → Service → Repo 的并发请求报错，通过统一 JSON 日志中的 `request_id` 精准过滤出单次请求的完整轨迹。 | • `demos/M05/L05/observability_middleware/`<br>• **推进 P3（MS-1）**：接入全局异常与结构化日志 | 1. 绝不向客户端直接泄露 Python 原始 Traceback。<br>2. 能在并发请求日志中通过 `request_id` 快速定位异常。 |
| **M05-L06**<br>工业级测试体系：异步集成测试与事务回滚隔离 | M02-L07, M05-L03 | • 测试金字塔（单元 / 集成 / 端到端） (`L1`)<br>• `pytest-asyncio` + `httpx.AsyncClient`（ASGITransport） (`L2`)<br>• **测试数据库脏数据隔离**：每个用例结束自动回滚事务或独立测试库 (`L3`)<br>• 覆盖率统计（`pytest-cov`）与依赖覆写（`dependency_overrides`） (`L2`) | **L3 Demo（零脏数据高速集成测试）**：编写 5 个相互独立的下单/鉴权 API 集成测试，通过外层事务 + Savepoint 回滚，实现秒级跑完且数据库干干净净。 | • `demos/M05/L06/async_integration_test/`<br>• **推进 P3（MS-1）**：补齐商品与下单核心集成测试 | 1. 独立搭建 FastAPI 异步测试夹具（Fixture）。<br>2. 测试用例之间零顺序依赖、可任意次重复执行全绿。 |
| **M05-L07**<br>项目 3 里程碑 1 整合：电商核心单体（MS-1）设计与代码评审 | M05-L01 ~ M05-L06 | • 业务领域建模（用户/商品/库存/订单状态机） (`L2`)<br>• 接口版本管理（`/api/v1/...`）与分页规范（Offset vs Cursor 分页） (`L2`)<br>• 后端 Code Review 自查清单（安全/事务/性能/可读性） (`L2`) | **L2 Demo（深分页性能对比）**：在 50 万条商品数据上对比 `OFFSET 400000 LIMIT 20` 与游标分页（Keyset Pagination）的耗时差距。 | • **交付 P3 Milestone 1**：完整商品、用户鉴权、基础下单与测试套件 | 1. **P3 MS-1** 通过 `docker compose up` + `alembic upgrade head` + `pytest` 一键验通。<br>2. 能指出当前单体在秒杀高并发下的 3 个致命瓶颈（引出 M06）。 |

---

### 阶段六（M06）：资深后端进阶——高并发、分布式、容器化与可观测性（7 单元）

| 单元编号与标题 | 前置依赖 | 核心知识点与难度分级 | 难点 Demo 拆解构想（针对 L2/L3） | 本节配套代码 / 环境产出 | 自学自测验收标准（DoD） |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **M06-L01**<br>高并发缓存架构：三大灾难（穿透/击穿/雪崩）与双写一致性 | M04-L06, M05-L07 | • 缓存穿透（布隆过滤器/空值缓存）、击穿（互斥锁/逻辑过期）、雪崩（随机 TTL/多级兜底） (`L3`)<br>• **数据库与缓存双写一致性**（延迟双删、先更新 DB 再删缓存的竞态分析） (`L3`)<br>• 大 Key / 热 Key 识别与治理 (`L2`) | **L3 Demo（缓存击穿并发雪崩复现与 Singleflight/互斥锁修复）**：热点商品缓存过期瞬间发起 200 并发请求，观察 200 次全打穿到 PG；加分布式互斥重建锁后，仅 1 次回源 DB。 | • `demos/M06/L01/cache_stampede_lab.py`<br>• **推进 P3（MS-2）**：商品详情防击穿缓存改造 | 1. 能画图讲透穿透/击穿/雪崩的触发条件与标准解法。<br>2. 清楚“强一致”与“最终一致”在缓存架构中的取舍。 |
| **M06-L02**<br>分布式锁、原子 Lua 脚本与接口幂等性设计 | M04-L04, M06-L01 | • Redis 分布式锁（`SET NX PX` + 唯一令牌防误删 + Lua 原子释放） (`L3`)<br>• 锁续期（Watchdog 思路）与 Redlock 争议认知 (`L2`)<br>• **Redis Lua 原子预扣库存（秒杀零超卖核心）** (`L3`)<br>• **接口幂等性全方案**：幂等键（Idempotency-Key）、数据库唯一约束、状态机防重 (`L3`) | **L3 Demo（秒杀防超卖与重复支付回调防御）**：① 并发 500 请求抢 10 件库存，对比无原子控制（超卖）与 Redis Lua 原子扣减（精准扣至 0）；② 模拟支付网关连发 5 次相同回调，验证幂等表拦截确保只入账 1 次。 | • `demos/M06/L02/redis_lua_stock.py`<br>• `demos/M06/L02/idempotency_lab.py`<br>• **推进 P3（MS-2）**：秒杀预扣与幂等下单 | 1. 写出不会误删他人锁的 Redis 分布式锁代码。<br>2. 针对“创建订单”“扣减余额”“支付回调”分别给出正确幂等方案。 |
| **M06-L03**<br>系统自保与抗压验证：限流算法与 Locust 压测实战 | M06-L02 | • 限流算法对比：固定窗口、滑动窗口、令牌桶、漏桶 (`L2`)<br>• Redis + Lua 实现分布式滑动窗口/令牌桶限流中间件 (`L3`)<br>• 熔断、降级与超时控制（Timeout 铁律） (`L2`)<br>• **Locust 压测实战**：QPS、P50/P95/P99 延迟、错误率分析 (`L2`) | **L3 Demo（P3 秒杀接口压测对比报告）**：用 Locust 对 P3 秒杀接口施加阶梯压力，对比“直连 DB 版（MS-1）”与“Redis Lua + 限流版（MS-2）”的 QPS、P99 延迟与 DB CPU 占用。 | • `demos/M06/L03/rate_limiter_lua.py`<br>• **交付 P3 Milestone 2**：`projects/p3_flash_commerce/loadtest/locustfile.py` | 1. 独立完成压测并看懂 P99 长尾延迟的意义。<br>2. 验证 P3 MS-2 在高并发下**零超卖、超限请求优雅返回 `429 Too Many Requests`**。 |
| **M06-L04**<br>异步任务与可靠事件驱动：Celery + RabbitMQ + Outbox | M04-L07, M06-L02 | • Celery 架构（Producer / Broker / Worker / Backend）与生产调优 (`L2`)<br>• 任务幂等、指数退避重试与死信告警 (`L3`)<br>• **事务发件箱（Transactional Outbox）模式**解决“DB 写成功但发 MQ 失败”难题 (`L3`)<br>• 延迟队列实现 15 分钟超时未支付自动关单回滚库存 (`L3`) | **L3 Demo（Outbox 断点恢复 + 30 秒模拟超时关单）**：故意断开 RabbitMQ，下单仍成功写入 Outbox 表；恢复 MQ 后补偿任务自动投递消息；再演示超时未支付订单自动关闭并回补 Redis/DB 库存。 | • `demos/M06/L04/outbox_pattern_demo/`<br>• **交付 P3 Milestone 3**：异步落单 + 超时关单全链路 | 1. 跑通 P3 MS-3 的秒杀异步落单与超时关单闭环。<br>2. 说清为何不能在数据库事务内直接同步调用外部 MQ/HTTP 接口。 |
| **M06-L05**<br>生产级容器化部署：多阶段 Dockerfile、Nginx 网关与 CI/CD | M01-L04, M06-L04 | • **多阶段构建（Multi-stage Build）**镜像瘦身、非 root 安全用户、`.dockerignore` (`L2`)<br>• Uvicorn + Gunicorn 多 Worker 进程模型配置 (`L2`)<br>• Nginx 反向代理、负载均衡、Gzip 与健康检查（`/healthz` / `/readyz`） (`L2`)<br>• GitHub Actions CI 流水线（Lint + Typecheck + Test + Docker Build） (`L2`) | **L2 Demo（镜像体积从 1.2GB 瘦身至 ~180MB + Nginx 双副本负载均衡）**：对比单阶段与多阶段 Dockerfile 体积与安全扫描结果；用 Nginx 反代 2 个 P3 容器实例，停掉 1 个验证服务无感切换。 | • `projects/p3_flash_commerce/Dockerfile`<br>• `projects/p3_flash_commerce/deploy/nginx.conf`<br>• `.github/workflows/ci.yml` | 1. 写出符合生产安全标准的 Python 多阶段 Dockerfile。<br>2. 通过 Nginx 单入口访问后端多副本并验证健康检查与轮询负载。 |
| **M06-L06**<br>生产级可观测性三大支柱：Metrics、Logs 与 Tracing | M05-L05, M06-L05 | • 可观测性三大支柱及黄金信号（Latency/Traffic/Errors/Saturation） (`L2`)<br>• **Metrics**：Prometheus 指标暴露（Counter/Histogram）+ Grafana 看板 (`L2`)<br>• **Tracing**：OpenTelemetry 自动埋点 + Jaeger 跨服务/DB/Redis 链路追踪 (`L3`)<br>• 告警设计原则（防告警疲劳） (`L1`) | **L3 Demo（一秒揪出慢请求的真凶）**：在 P3 中人为注入一处隐蔽慢查询，在 Jaeger 火焰瀑布图中直观看到 FastAPI → Redis → PostgreSQL 每一段耗时，并在 Grafana 看板中观察 P99 飙升曲线。 | • `projects/p3_flash_commerce/deploy/prometheus.yml`<br>• `projects/p3_flash_commerce/deploy/grafana/`<br>• OpenTelemetry 接入代码 | 1. 启动 `--profile obs` 后在本地 Grafana 看到实时 QPS/延迟/错误率图表。<br>2. 在 Jaeger UI 中追踪到一次完整秒杀请求的全部 Span。 |
| **M06-L07**<br>资深后端终极素养：性能剖析、内存排障与 OWASP 安全加固 | M03-L04, M06-L06 | • CPU 性能剖析：`cProfile`、`py-spy` 火焰图定位热点函数 (`L3`)<br>• 内存泄漏排查：`tracemalloc` 对比快照 (`L3`)<br>• OWASP API Top 10 防护清单（注入/越权 IDOR/SSRF/CORS 误配/速率限制/密钥管理） (`L2`)<br>• 系统设计面试框架与架构演进复盘 (`L2`) | **L3 Demo（火焰图定位隐蔽 CPU 热点 + IDOR 水平越权修复）**：① 对故意埋雷的慢接口用 `py-spy` 生成 SVG 火焰图，一眼锁定热点代码；② 复现“用户 A 改 URL 订单 ID 偷看用户 B 订单”的水平越权漏洞并加权属校验修复。 | • `demos/M06/L07/profiling_flamegraph_lab.py`<br>• `demos/M06/L07/security_audit_checklist.md`<br>• **交付 P3 Milestone 4（完整毕业作品）** | 1. 能独立生成并解读 Python 性能火焰图。<br>2. 完成 P3 全项目安全自检清单，并能用架构图完整复述 P3 从 MS-1 到 MS-4 的演进逻辑。 |

---

## 4. 本地文档与代码仓库目录规范

为保证跨 38+ 次会话持续生成的文件**精准归位、零命名冲突、开箱即跑**，本工作区 `e:\workspace\pythonExpert` 严格采用以下目录树：

```text
e:\workspace\pythonExpert\
├── MASTER_PLAN.md                     # 【总纲】本规划文档（唯一权威基准）
├── PROGRESS.md                        # 【进度】跨会话学习进度与打卡状态表（后续首次开课时创建）
├── .gitignore                         # 全局忽略规则（.venv, __pycache__, .env, *.pyc 等）
├── env/                               # 全局基础环境模板与 Windows 辅助脚本
│   ├── environment.base.yml           # M01~M04 通用基础 Conda 环境
│   ├── docker-compose.base.yml        # 通用基础中间件（PG + Redis）模板
│   └── init_powershell_profile.ps1    # Windows 11 PowerShell UTF-8 与开发友好配置
├── docs/                              # 【教学文档】按阶段分目录，严格按单元编号命名
│   ├── M01_foundation/
│   │   ├── M01-L01_powershell_and_env.md
│   │   └── ...
│   ├── M02_python_core/
│   ├── M03_python_internals/
│   ├── M04_backend_infra/
│   ├── M05_web_engineering/
│   └── M06_senior_backend/
├── reviews/                           # 【第三步审查档案】每节自学者视角挑刺清单与优化记录
│   ├── M01-L01_review.md
│   └── ...
├── demos/                             # 【课上最小可运行 Demo】与课程单元 1:1 映射
│   ├── M01/
│   │   ├── L01/
│   │   └── ...
│   ├── M02/
│   ├── M03/
│   ├── M04/
│   ├── M05/
│   └── M06/
└── projects/                          # 【三大阶梯实战项目】各自完全独立，自带环境与测试
    ├── p1_log_inspector/              # 项目 1：CLI 日志分析引擎（M02~M03）
    │   ├── environment.yml
    │   ├── pyproject.toml
    │   ├── src/
    │   └── tests/
    ├── p2_url_shortener/              # 项目 2：高性能短链服务（M04~M05）
    │   ├── environment.yml
    │   ├── docker-compose.yml
    │   ├── alembic/
    │   ├── src/
    │   └── tests/
    └── p3_flash_commerce/             # 项目 3：高并发秒杀与订单系统（M05~M06）
        ├── environment.yml
        ├── docker-compose.yml         # 支持 --profile mq / prod / obs 按需启停
        ├── Dockerfile
        ├── deploy/                    # Nginx / Prometheus / Grafana 配置
        ├── loadtest/                  # Locust 压测脚本
        ├── alembic/
        ├── src/
        └── tests/
```

### 命名与跨会话防冲突铁律
1. **文档命名**：`docs/M0X_<stage_slug>/M0X-L0Y_<topic_slug>.md`（全小写英文下划线，避免 Windows 路径编码与空格问题）。
2. **Demo 目录**：`demos/M0X/L0Y/`，每个单元的 Demo 必须**自包含**（不依赖其他单元的 Demo 文件），如需 Docker 服务则在该目录下放独立 `docker-compose.yml` 并声明明确端口避免冲突。
3. **环境变量安全**：任何 `.env` 文件绝不提交真实密钥，只提供 `.env.example` 并在文档中说明复制命令。

---

## 5. 后续分会话的“三步走”固定教学协议（SOP）

未来每一次独立会话生成指定单元（如 `M03-L04`）时，AI **必须严格按以下三步顺序执行，不得跳步、不得敷衍合并**：

### 第一步：知识点难度分析与难点 Demo 拆解
1. **知识点盘点与分级**：对照 `MASTER_PLAN.md` 列出本节所有知识点，细化标注 `L1 简单` / `L2 中等` / `L3 困难`，并明确写出 **0 基础学员最容易卡壳的认知障碍点**。
2. **难点“四段式”Demo 设计卡**：对本节**每一个 `L2/L3` 知识点**，给出最小可运行 Demo 方案：
   - **生活类比引入**：用现实世界机制建立直觉（绝不用另一个专业术语解释专业术语）。
   - **最小可运行代码**：聚焦单一原理、去芜存菁（通常 20~60 行）。
   - **预期观测现象**：明确运行后在终端/日志/UI 里要盯住哪一行输出。
   - **揭示的底层原理**：把现象升华为计算机/后端工程原理。
3. **代码落地与实测验证**：将所有 Demo 写入 `demos/M0X/L0Y/`，在本地环境验证语法与逻辑可运行（若涉及 Docker/Conda，给出完整无误的 Windows 11 PowerShell 启动与验证命令）。

### 第二步：撰写详尽的适合自学的教学文档
将完整教程写入 `docs/M0X_<stage>/M0X-L0Y_<topic>.md`，必须满足以下 **6 条硬性写作标准**：
1. **零黑盒术语原则**：任何新术语首次出现时，必须用 `**术语名（English Term）**` 标出，并紧跟一句“大白话解释 + 它解决什么问题”。
2. **代码完整不省略**：严禁出现 `# ...此处省略...`；每个代码块必须标明**目标文件路径**与**运行命令**。
3. **命令必附预期输出**：每一条 PowerShell / Conda / Docker / SQL 命令下方，必须附带缩略但真实的**预期终端输出**，让自学者一眼确认自己跑对了。
4. **讲透 Why 而非仅讲 How**：涉及工程设计或最佳实践时，必须对比“天真写法会出什么线上事故” vs “工业界标准写法为什么能防住”。
5. **Windows 11 专属踩坑与排错清单**：每节结尾前必须配备「常见报错与排错指南（踩坑清单）」，覆盖 Windows 路径、PowerShell 引号、编码、端口占用、Conda 激活或 Docker Desktop 常见坑。
6. **分层练习与验收闭环**：结尾必须提供：
   - **基础巩固题（2~3 题）**：检验核心概念与动手能力。
   - **进阶思考/实战题（1~2 题）**：贴近真实后端场景，倒逼深度思考。
   - **参考答案（使用 `<details>` 折叠）与自测 DoD 清单**。

### 第三步：自学者视角审查与迭代优化
完成第二步初稿后，AI 必须**强制切换角色为“0 基础但爱钻研、极其较真的自学者”**，对文档和 Demo 进行逐项挑刺审查：
1. **6 维审查清单**：
   - [ ] **黑话泄露检查**：全文有没有突然冒出前序单元没讲过、本节也没解释的专业词汇？
   - [ ] **步骤连贯性检查**：如果完全照着文档从上到下复制粘贴，在 Windows 11 PowerShell 下会不会卡壳？
   - [ ] **认知跨度检查**：有没有一步跨太大、一次性抛出过多新概念的段落？是否需要拆成两步或补一张 Mermaid 流程图？
   - [ ] **深度与原理检查**：有没有流于“调包侠”表面，漏讲了底层原因或工程取舍？
   - [ ] **文码一致性检查**：文档里的代码、文件名、输出片段与 `demos/M0X/L0Y/` 中的真实文件是否 100% 一致？
   - [ ] **验收有效性检查**：练习题与 DoD 能否真正区分“看懂了”和“真会写”？
2. **输出审查报告、检查 `.gitignore` 并直接修复**：
   - 将具体挑出的问题清单与修改方案写入 `reviews/M0X-L0Y_review.md`。
   - **直接动手修改优化** `docs/` 中的教学文档与 `demos/` 中的代码，交付最终定稿。
   - **收尾 `.gitignore` 快速检查**：检查 `git status` 以及本单元新引入的工具链、缓存目录、数据卷、日志或密钥模板，确认根目录 `.gitignore` 是否需要同步补充规则，防止后续 `git commit` 误提交垃圾文件或敏感信息。
   - 更新 `PROGRESS.md` 中该单元的状态为 `已完成`。

---

## 6. 跨会话衔接提示词模板

每次开启新会话时，只需复制下方对应模板，填入**单元编号**（如 `M01-L01`）发送即可。

### 模板 A：单节课程单元生成（最常用）

```markdown
请先读取工作区根目录的 `MASTER_PLAN.md`（如存在 `PROGRESS.md` 也请一并读取了解当前进度）。

本次会话任务：请为我完整交付单元 **【填入单元编号，例如：M01-L01】** 的教学文档与配套代码。

执行要求：
1. 严格遵循 `MASTER_PLAN.md` 第 4 节的目录规范，将文件写入对应的 `demos/`、`docs/` 与 `reviews/` 目录。
2. 严格执行 `MASTER_PLAN.md` 第 5 节的“三步走”固定教学协议（SOP）：
   - 第一步：先输出知识点难度分析、0 基础认知障碍点及 L2/L3 难点“四段式”Demo 设计，并落地可运行 Demo 代码（尽量在本地实测验证）；
   - 第二步：撰写详尽的适合 Windows 11 + Conda + Docker 自学的教学文档（术语必解释、代码不省略、命令带预期输出、含踩坑清单与分层练习）；
   - 第三步：切换为“0 基础但爱钻研的自学者”视角严格挑刺审查，将审查清单写入 `reviews/` 并直接优化定稿教学文档，最后更新 `PROGRESS.md`。
3. 保持面向 0 基础、直达资深后端的高标准，绝不偷工减料。
```

### 模板 B：实战项目里程碑推进（用于 P1 / P2 / P3 里程碑整合）

```markdown
请先读取工作区根目录的 `MASTER_PLAN.md` 与 `PROGRESS.md`。

本次会话任务：推进实战项目 **【填入项目与里程碑，例如：P3 Milestone 1】**，对应单元 **【例如：M05-L07】**。

执行要求：
1. 先检查该项目已有目录结构与代码状态，确保增量演进不破坏已有测试。
2. 严格按照 `MASTER_PLAN.md` 第 2、4、5 节规范，完成本里程碑的代码实现、`docker-compose.yml` / `environment.yml` 更新、自动化测试，并按“三步走”协议交付对应的设计复盘与自学实战指南文档。
3. 所有代码和命令需在 Windows 11 + Conda + Docker 环境下可一键复现。
```
