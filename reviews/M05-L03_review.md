# M05-L03 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L03_sqlalchemy_async_alembic_and_p2.md`、`demos/M05/L03/async_orm_n_plus_1/`、`projects/p2_url_shortener/`（v1.0.0 最终版）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`Cython`、`笛卡尔积行膨胀`、`lifespan`/`app.state`、以及代码中的 `cascade`/`ondelete="CASCADE"`/`sync_engine`/`server_default`/`NullPool`/`DBA`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 5.3 节清理步骤补充说明本地 `.env` 已被 `.gitignore` 忽略） | 低 | 已补充说明 |
| 3. 认知跨度检查 | 1 处（第 4 节 Alembic 命令表后补充一张 Mermaid 完整迁移与回滚工作流图，直观建立“数据库 Git”心智模型） | 低 | 已增补 Mermaid 图 |
| 4. 深度与原理检查 | 0 处（深度讲透连接池 5 参数、`expire_on_commit=False`、`MissingGreenlet` 根因、`selectinload` vs `joinedload`、`flush()` vs `commit()` 原子性、`302` vs `301` 短链重定向与中文 Windows 11 `alembic.ini` GBK 真坑） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 8 份内嵌磁盘文件与教学文档代码块经脚本逐字节比对 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 `MissingGreenlet` 捉虫、`selectinload`/`joinedload` 选型、`302` vs `301` 面试题、亲手跑 `alembic --autogenerate` 实战与 `flush()` 事务原子性深思） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0 节 & 第 3.1 节）**：`Cython` 与 `笛卡尔积行膨胀` 缺少首次白话解释。
   - **修复方案**：补齐 `Cython（把 Python 代码编译成 C 语言机器码以极大提速的编译器）` 与 `笛卡尔积行膨胀` 的通俗括号说明。
2. **问题 2（第 5.1 节）**：首次出现 `lifespan` 与 `app.state` 缺少概念定位。
   - **修复方案**：补充 `lifespan（官方应用启动初始化与优雅关闭生命周期钩子）` 与 `app.state（FastAPI 实例自带的全局共享状态容器，专门存放连接池等进程级长寿对象）`。
3. **问题 3（第 5.2 节末尾）**：Lab 与 P2 代码中出现了 `cascade="all, delete-orphan"`、`ondelete="CASCADE"`、`engine.sync_engine`、`server_default=text("true")`、`pool.NullPool` 与 `DBA`，容易让爱钻研的 0 基础自学者产生疑问。
   - **修复方案**：在 5.2 节末尾增补「异步 ORM & Alembic 代码细节顺手科普」5 条精解块，逐一扫清黑盒。

### 维度二 & 三：步骤连贯性与认知跨度检查
4. **问题 4（第 4.1 节）**：在 Alembic 命令表下方新增 Mermaid 工作流图，把 `orm_models.py` → `--autogenerate` → 人工审查 → `upgrade head` → `alembic_version` ↔ `downgrade -1` 串成一眼看透的闭环。
5. **问题 5（第 5.3 节末尾）**：清理容器时顺带提醒 `.env` 已在 `.gitignore` 忽略名单，避免自学者误以为忘删 `.env` 会泄露密钥。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **真实 Docker PostgreSQL 16 异步 ORM 实验室实测**：
  - `docker compose -f .\demos\M05\L03\async_orm_n_plus_1\docker-compose.yml up -d --wait`：顺利启动健康；
  - `python .\demos\M05\L03\async_orm_n_plus_1\n_plus_1_and_greenlet_lab.py`：退出码 `0`，精准复现 `MissingGreenlet`、21 条 SQL N+1 雪崩（`16.96 ms`）、`selectinload` 压缩为 2 条 SQL（`5.72 ms`，10.5 倍 SQL 削减）以及 `expire_on_commit=True` 报错 vs `False` 丝滑读取；验证完毕已 `down -v` 清理。
- **项目 2（`P2-mini-url-shortener` v1.0.0）全链路真实实测**：
  - `pytest -v`：**`9 passed in 0.71s`**（原有 7 条原型单测 + 2 条异步 FastAPI 全链路集成测试 100% 全绿）；
  - 真实 Docker PostgreSQL 16 + Redis 7 + Adminer 4 实测 Alembic 完整闭环：捕获并修复了中文 Windows 11 下 `alembic.ini` 含中文注释导致的 `UnicodeDecodeError: 'gbk'` 真坑（已改为纯 ASCII 并写入第 6 节踩坑清单！）；修复后 `alembic upgrade head` → `current` (`0002_add_desc_idx (head)`) → `downgrade -1` (`0001_create_short_links`) → `upgrade head` → `alembic check`（输出 **`No new upgrade operations detected.`**）全部退出码 `0`；
  - 真实 Uvicorn + PostgreSQL 16 (`asyncpg`) + Redis 7 (`redis.asyncio`) 端到端 HTTP 实测：`/health` (`200`) → `POST /api/v1/links` (`201`，生成短码 `13ynf`) → `GET /13ynf` × 3 (`302 Found`) → `GET /api/v1/stats/top` (`clicks: 3`) → `DELETE /api/v1/links/13ynf` (`204`) → `GET /13ynf` (`404`) 100% 验通；验证完毕已 `down -v` 清理容器与数据卷。
- **文码一致性与 `.gitignore` 检查**：全部 8 份内嵌磁盘文件与教学文档代码块逐字节比对 `exact_match=True`（100% 一致）；根目录 `.gitignore` 已完整覆盖 `.env`、`.pytest_cache/`、`__pycache__/` 等规则，无临时文件残留。
