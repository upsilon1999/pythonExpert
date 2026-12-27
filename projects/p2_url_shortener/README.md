# P2-mini-url-shortener（v0.1.0 存储与缓存原型｜M04-L06 启动版）

高性能短链生成与点击分析服务（类似 Bitly / 微博短链）。本项目分两阶段演进：
- **v0.1.0（本阶段 · `M04-L06`）**：打通 **Base62 短码编解码 + PostgreSQL 16 持久化表结构 + Redis 7 Cache-Aside 缓存层 + 防穿透双重护栏 + ZSet 实时热门排行**；
- **v1.0.0（下一阶段 · `M05-L03`）**：无缝升级为 **FastAPI + SQLAlchemy 2.0 Async + Alembic 迁移 + 异步集成测试** 完整工业级 Web 服务！

## 目录结构

```text
projects/p2_url_shortener/
├── README.md
├── environment.yml              # 本项目独立 Conda 环境（含 M05 FastAPI/SQLAlchemy 依赖）
├── pyproject.toml               # src/ 标准布局 + Ruff / Mypy / pytest 配置
├── docker-compose.yml           # PostgreSQL 16 (15442) + Redis 7 (16392) + Adminer (18082)
├── .env.example                 # 环境变量模板（安全铁律：勿提交 .env）
├── sql/
│   └── init_schema.sql          # PostgreSQL 16 短链映射表与索引 DDL
├── src/url_shortener/
│   ├── __init__.py
│   ├── base62.py                # 自增 ID <-> Base62 短码编解码与合法性校验
│   ├── protocols.py             # StorageBackend / CacheBackend 抽象协议（解耦存储与业务）
│   ├── backends.py              # 内存测试后端 + PostgreSQL 16 / Redis 7 真实后端
│   ├── service.py               # ShortLinkService（Cache-Aside、防穿透、预热、热榜）
│   └── cli.py                   # v0.1.0 原型一键演示命令行入口
└── tests/
    └── test_prototype.py        # 自动化单元测试（同时兼容 pytest 与 unittest）
```

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p2_url_shortener
conda activate pyexpert          # 或按需创建独立环境：conda env create -f .\environment.yml

# 1. 运行自动化单元测试（纯内存零外部依赖，秒级验证核心逻辑）
python -m unittest discover -s tests -v
# （若已安装 pytest，也可运行：pytest -v）

# 2. 一键启动本项目专属 PostgreSQL 16 + Redis 7 + Adminer
docker compose up -d
docker compose ps

# 3. 直连真实 PostgreSQL 16 + Redis 7 跑通短链原型的创建、千次热点跳转、防穿透与热榜！
$env:PYTHONPATH = "src"
python -m url_shortener.cli --mode docker

# 4. 学完后清理容器（保留数据卷用 down，彻底清卷用 down -v）
docker compose down -v
```
