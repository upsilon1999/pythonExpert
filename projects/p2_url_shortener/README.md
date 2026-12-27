# P2-mini-url-shortener（v1.0.0 异步工程最终版｜M05-L03 正式交付）

高性能短链生成与点击分析服务（类似 Bitly / 微博短链），现已完成两阶段演进并正式交付 **v1.0.0 最终版**：
- **v0.1.0（`M04-L06` 原型版）**：Base62 无冲突短码 + PostgreSQL 16 + Redis 7 Cache-Aside + 双重防穿透 + ZSet 实时热榜；
- **v1.0.0（`M05-L03` 最终版）**：全面升级为 **FastAPI + SQLAlchemy 2.0 Async（`asyncpg` 连接池）+ Alembic 版本化迁移 + `redis.asyncio` + 异步集成测试** 完整工业级 Web 服务！

## 目录结构

```text
projects/p2_url_shortener/
├── README.md
├── environment.yml              # 本项目独立 Conda 环境（Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + Redis）
├── pyproject.toml               # src/ 标准布局 + Ruff / Mypy / pytest-asyncio 配置
├── docker-compose.yml           # PostgreSQL 16 (15442) + Redis 7 (16392) + Adminer (18082)
├── .env.example                 # 环境变量模板（安全铁律：绝不提交 .env）
├── alembic.ini                  # Alembic 配置（DSN 动态从环境变量加载，零硬编码密码）
├── alembic/
│   ├── env.py                   # 异步 Alembic 迁移入口（asyncpg + Base.metadata）
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_create_short_links.py          # 建表 + 部分索引 idx_short_links_active_url_hash
│       └── 0002_add_description_and_created_idx.py  # 新增 description 列 + created_at 索引
├── sql/
│   └── init_schema.sql          # v0.1.0 原型阶段参考 DDL（v1.0.0 已由 Alembic 接管）
├── src/url_shortener/
│   ├── config.py                # pydantic-settings 多环境与连接池配置
│   ├── db.py                    # create_async_engine + async_sessionmaker(expire_on_commit=False)
│   ├── orm_models.py            # SQLAlchemy 2.0 Mapped 声明式模型（Base / ShortLink）
│   ├── schemas.py               # Pydantic v2 请求/响应契约
│   ├── async_repo.py            # SQLAlchemy 2.0 Async 仓储 + redis.asyncio 缓存 + 内存测试实现
│   ├── async_service.py         # 异步 Cache-Aside + 双重防穿透 + ZSet 实时热榜业务层
│   ├── dependencies.py          # FastAPI yield AsyncSession + 依赖装配
│   ├── api.py                   # FastAPI 异步路由与 lifespan 连接池托管
│   └── (base62.py / protocols.py / backends.py / service.py / cli.py 保留兼容 v0.1.0)
└── tests/
    ├── test_prototype.py        # v0.1.0 核心算法与原型单元测试（7 条）
    └── test_async_api.py        # v1.0.0 FastAPI 异步集成测试
```

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p2_url_shortener
conda activate p2-url-shortener  # 若尚未创建：conda env create -f .\environment.yml

# 1. 运行全套自动化测试（原有 7 条 + 异步 API 集成测试，毫秒级零 Docker 全绿！）
pytest -v

# 2. 复制环境变量模板并一键启动 PostgreSQL 16 + Redis 7 + Adminer
Copy-Item .\.env.example .\.env
docker compose up -d --wait

# 3. 使用 Alembic 执行版本化建表与迁移（可演练 upgrade / downgrade 回滚！）
alembic upgrade head
alembic current

# 4. 启动 FastAPI 异步开发服务器，访问 http://127.0.0.1:8000/docs 体验完整短链与 302 跳转！
uvicorn url_shortener.api:app --app-dir src --reload --host 127.0.0.1 --port 8000

# 5. 学完后清理中间件容器
docker compose down -v
```
