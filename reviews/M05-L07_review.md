# M05-L07 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L07_p3_ms1_ecommerce_monolith_and_review.md`、`demos/M05/L07/`、`projects/p3_flash_commerce/`（**P3 Milestone 1 规范单体完整版 v1.0.0**）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 6 处（`业务不变量 Invariant`、`URL-safe Base64`、`COPY 协议`、`Index Scan Backward`、`Generic[T]/TypeVar`、`批量赋值 Mass Assignment` 与 `决胜列 Tie-Breaker`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（公开 `/register` 出于安全固定创建 `role='user'`，自学者在 Swagger `/docs` 手动体验“上架商品”会直接遭遇 `403 Forbidden`，缺少 1 行 `psql` 提权命令衔接） | **高** | 已修复 |
| 3. 认知跨度检查 | 0 处（配齐 4 表 `erDiagram`、5 状态 `stateDiagram-v2`、单体三大秒杀瓶颈 `flowchart TD` 以及高铁闸机 / 50 万页辞典书签两大生活类比） | — | 通过 |
| 4. 深度与原理检查 | 0 处（深度讲透订单价格快照、按 `product_id` 升序加锁破除死锁环路、`Generic[T]` 泛型、`bool` 为 `int` 子类游标漏洞、`eager_defaults=True` + Python 端 `onupdate` 防 `MissingGreenlet`、以及 MS-1 面向秒杀的 3 大架构瓶颈） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 7 份内嵌磁盘文件经 PowerShell 脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖快照账单事故、复合排序 `price ASC` 元组游标比较、死锁加锁顺序、扩展 `REFUNDED` 状态机动手题，以及一段 10 行代码藏 7 个生产 Bug 的 Code Review 找茬实战题） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0.2 节）**：`业务不变量（Invariant）` 缺少大白话说明。
   - **修复方案**：补充释义“无论系统怎么运行都必须绝对成立的业务铁律，如‘库存绝不能小于 0’”。
2. **问题 2（第 2.2 节 & 第 2.3 节）**：`URL-safe Base64`、`COPY 协议`、`Index Scan Backward` 对 0 基础读者略显抽象。
   - **修复方案**：分别补充简明括号释义（`+`/`/` 替换为 `-`/`_` 的网址安全编码、PostgreSQL 原生高速批量导入协议、沿 B-Tree 索引从大到小倒序扫描）。
3. **问题 3（第 3.2 节 `schemas/pagination.py`）**：首次在实战代码中使用 `Generic[T]` 与 `TypeVar("T")`，0 基础学员容易卡在 `CursorPage[ProductPublic]` 的方括号语法上。
   - **修复方案**：增补“万能快递纸箱模板”类比说明，一眼看懂泛型如何复用于商品列表与订单列表。
4. **问题 4（第 3.1 节、第 4 节 & 第 7.3 节）**：`DTO`、`批量赋值（Mass Assignment）` 与 `决胜列（Tie-Breaker）` 缺少即时提醒释义。
   - **修复方案**：全部补齐简洁括号释义，实现全文零黑盒阅读。

### 维度二：步骤连贯性检查
5. **问题 5（第 3.3 节 Swagger 手工体验链路）**：由于 `POST /api/v1/auth/register` 严禁前端传入 `role` 且写死 `role='user'`，自学者按步骤启动 `uvicorn` 打开 `http://127.0.0.1:8000/docs` 注册账号后，直接调用 `POST /api/v1/products` 会遇到 `403 Forbidden` 卡壳！
   - **修复方案**：在第 3.3 节实操命令中新增 **第 4.1 步贴心提示**，直接给出单行 `docker compose exec postgres psql -U commerce -d commerce_db -c "UPDATE users SET role = 'admin' WHERE username = 'alice';"` 提权命令，并提醒提权后重新登录领取新 Token 即可顺畅体验全部 19 个接口！

---

## 3. 本地实测验证、Bug 现场抓获与 `.gitignore` 检查记录
- **L2 Demo 1（订单有限状态机 `order_state_machine_lab.py`）**：本地实测秒跑通过，清晰复现无守卫时 `cancelled -> paid` 资损事故，以及 FSM 拦截 3 类非法跳变。
- **L2 Demo 2（50 万行深分页对决 `pagination_benchmark_lab.py` + 真实 Docker PG 16 端口 `15457`）**：
  - `COPY` 协议 `1.91 s` 灌入 `500,000` 行商品；
  - 浅分页 `OFFSET=0`：`0.550 ms` vs Cursor `0.566 ms`；
  - 深分页 `OFFSET=400,000`：**`24.792 ms` vs Cursor `0.562 ms`（44.1x 端到端提速）**；
  - `EXPLAIN (ANALYZE, BUFFERS)` 实测：`OFFSET` 扫描 `400,020` 行、`Buffers: shared hit=6735`、`Execution Time: 37.096 ms`；游标分页仅扫 `20` 行、`Buffers: shared hit=4`、**`Execution Time: 0.033 ms`（引擎层 1,124x 提速）**；
  - 数据漂移实验实证：`OFFSET` 第 2 页重复出现 `[499996]`，游标分页 0 重复；验证后已 `down -v` 清理。
- **旗舰项目 3（`P3-flash-commerce` MS-1 v1.0.0）实测与真实生产 Bug 捕杀**：
  - 初测真实 PG 16 集成测试时，成功现场捕获 `Order.updated_at` 配置 `onupdate=func.now()` 在 `UPDATE` 提交后被 SQLAlchemy 标记过期进而触发 `MissingGreenlet` 的隐蔽异步坑！已为 `Product` 与 `Order` 补齐 `__mapper_args__ = {"eager_defaults": True}` 与 `onupdate=lambda: datetime.now(UTC)` 并写入第 6 节踩坑清单第 1 坑；
  - Alembic 全流程实测：`alembic upgrade head`（`0001 -> 0002`）→ `alembic check`（**`No new upgrade operations detected.`** 零漂移）→ `alembic downgrade -1` → `alembic upgrade head` 全部通过；
  - 全套测试（开启 Docker PG 16）：**`15 passed in 2.15s`**（10 条高速内存单测 + 5 条真实 PG 16 Savepoint 集成测试，真库 `users/products/orders` 全表残留均为 `0`）；
  - 降级测试（停掉 Docker 容器后）：**`10 passed, 5 skipped in 3.64s`**（优雅跳过 PG 集成测试零报错）。
- **文码一致性与 `.gitignore` 检查**：7 份内嵌源码文件逐字节核验 100% `exact_match=True`；检查 `git status`，根目录 `.gitignore` 已完整覆盖 `__pycache__/`、`.pytest_cache/`、`.env` 等规则，无需增补。
