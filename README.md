# Python 后端体系化自学实战仓库（从 0 基础到资深工程师）

> 面向 **Windows 11 + PowerShell + Conda + Docker + VS Code** 的全栈式 Python 后端工程体系化学习仓库。  
> **核心理念**：拒绝低幼化敷衍科普，拒绝无铺垫的黑盒跳跃——所有新术语零黑盒解释、所有抽象难点配最小可运行 Demo 实证、所有代码与命令在本地完整可复现。

---

## 核心技术栈

| 层次 | 主线选型 |
| :--- | :--- |
| **语言与运行环境** | Python 3.12、Conda 环境隔离、Windows 11 PowerShell |
| **Web 与数据校验** | FastAPI、Uvicorn / Gunicorn、Pydantic v2 |
| **数据持久层** | PostgreSQL 16、SQLAlchemy 2.0 (Async)、Alembic、asyncpg |
| **缓存与消息队列** | Redis 7（Lua / 分布式锁 / 限流）、RabbitMQ 3、Celery |
| **工程质量与测试** | pytest、pytest-asyncio、httpx、Ruff、mypy、Locust |
| **部署与可观测性** | Docker / Docker Compose、Nginx、Prometheus、Grafana、OpenTelemetry、Jaeger |

---

## 学习路线图与三大实战项目

整个课程分为 **6 个递进阶段（M01 ~ M06），共 38 个独立单元**，详细大纲与教学标准见唯一权威总纲 [`MASTER_PLAN.md`](./MASTER_PLAN.md)，实时打卡进度见 [`PROGRESS.md`](./PROGRESS.md)。

| 阶段 | 主题 | 单元数 | 实战产出 |
| :--- | :--- | :---: | :--- |
| **M01** | 计算机通识与现代开发环境基石（PowerShell / Conda / Git / Docker） | 4 | 开发工作站与容器基础实验 |
| **M02** | Python 核心语法与工程化编程思维 | 7 | **P1 基础版**：命令行日志分析与异常诊断工具 |
| **M03** | Python 进阶特性与运行时底层原理（生成器 / GC / GIL / 并发 / asyncio） | 6 | **P1 最终版**：流式 + 多进程高性能日志引擎 |
| **M04** | 后端基石：网络协议、PostgreSQL、索引调优、事务锁、Redis、RabbitMQ | 7 | **P2 存储原型**：短链服务数据库与缓存原型 |
| **M05** | 现代 Python Web 工程化实战（FastAPI / 分层架构 / 异步 ORM / JWT / 集成测试） | 7 | **P2 最终版** + **P3 MS-1**：电商核心单体服务 |
| **M06** | 资深后端进阶（高并发缓存 / 分布式锁 / 限流压测 / 异步削峰 / 可观测性 / 安全） | 7 | **P3 MS-2 ~ MS-4**：生产级高并发秒杀与订单系统 |

---

## 仓库目录结构

```text
pythonExpert/
├── MASTER_PLAN.md          # 【总纲】课程路线图、技术栈选型、目录规范与“三步走”SOP
├── PROGRESS.md             # 【进度】38 单元跨会话学习进度与打卡状态表
├── .gitignore              # 全局 Git 忽略规则（缓存、虚拟环境、密钥、系统文件等）
├── env/                    # 全局基础环境模板与 Windows PowerShell 初始化脚本
│   └── init_powershell_profile.ps1
├── docs/                   # 【教学文档】按阶段分目录（M01_foundation ~ M06_senior_backend）
├── demos/                  # 【最小可运行 Demo】与课程单元 1:1 映射（demos/M0X/L0Y/）
├── reviews/                # 【审查档案】0 基础自学者视角 6 维挑刺清单与优化记录
└── projects/               # 【三大阶梯实战项目】独立环境、Docker Compose 与自动化测试
```

---

## 快速开始（Windows 11 PowerShell）

1. **打开 Windows 11 Terminal（PowerShell）并进入仓库目录**：
   ```powershell
   cd E:\workspace\pythonExpert
   ```
2. **（首次运行 `.ps1` 脚本）放开当前用户的本地脚本执行权限**：
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```
3. **加载 UTF-8 开发环境并运行第一节 `PATH` 寻址实证 Demo（无需预先安装 Python）**：
   ```powershell
   . .\env\init_powershell_profile.ps1
   .\demos\M01\L01\path_lookup_demo.ps1
   ```
4. **开始阅读第一课教学文档**：
   - [`docs/M01_foundation/M01-L01_powershell_and_env.md`](./docs/M01_foundation/M01-L01_powershell_and_env.md)

---

## 进度追踪与协作约定

- 每完成一个课程单元，均遵循 **「知识点难度分析与 Demo 实测 → 教学文档撰写 → 0 基础自学者视角 6 维审查定稿」** 的三步走协议，并同步更新 [`PROGRESS.md`](./PROGRESS.md)。
- **安全约定**：任何包含数据库密码、JWT Secret 或 API Key 的 `.env` 文件均已被 `.gitignore` 忽略，仓库中仅允许提交 `.env.example` 示例模板。
