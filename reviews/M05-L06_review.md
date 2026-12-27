# M05-L06 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L06_async_integration_testing_and_rollback.md`、`demos/M05/L06/async_integration_test/`、`projects/p3_flash_commerce/`（MS-1 v0.3.0 异步集成测试体系升级）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`Mock`、`CI`、`conftest.py`/`scope="session"` vs `"function"`/`pytestmark` 以及 `TRUNCATE TABLE ... RESTART IDENTITY CASCADE`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 0 处（从安装到 L3 实验室两遍连跑再到 P3 11 条全绿与无 Docker 优雅 skip 全部顺畅连贯） | — | 通过 |
| 3. 认知跨度检查 | 0 处（配齐“RPG 总存档 + 子保存点”类比与 PostgreSQL `BEGIN / SAVEPOINT / RELEASE SAVEPOINT / ROLLBACK` Mermaid 完整时序图） | — | 通过 |
| 4. 深度与原理检查 | 0 处（深度讲透 `join_transaction_mode="create_savepoint"`、`pytest-asyncio` `session` 级循环防 `attached to a different loop`、`ASGITransport` 不触发 `lifespan`、PG 自增序列不随回滚回退以及双连接并发锁测试的 Savepoint 适用边界） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 6 份内嵌磁盘文件与教学文档代码块经脚本逐字节比对 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 PG 自增跳号辨析、事件循环排雷、测试金字塔分层、真实 PG 邮箱大小写查重动手题与双连接并发锁测试隔离思考） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0.1 节 & 第 2.1 节）**：`Mock` 与 `CI` 缺少首次白话括号释义。
   - **修复方案**：补齐 `Mock（内存模拟替代对象）` 与 `CI（持续集成，每次提交代码自动跑测试的流水线）`。
2. **问题 2（第 3.2 节末尾）**：`conftest.py` 自动发现机制、`scope="session"` vs `"function"` 与 `pytestmark = pytest.mark.integration` 对初学者易形成小疑惑。
   - **修复方案**：增补「pytest 夹具细节顺手科普」3 条简明说明，彻底扫清 pytest 约定黑盒。
3. **问题 3（第 6.3 节 题 5 答案）**：`TRUNCATE TABLE ... RESTART IDENTITY CASCADE` 缺少一句大白话功能说明。
   - **修复方案**：补充括号释义“PostgreSQL 毫秒级整表清空并同步重置自增序列的命令”。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **L3 Savepoint 隔离实验室（真实 Docker PostgreSQL 16，端口 `15456`）**：
  - 连续两遍执行 `pytest .\demos\M05\L06\async_integration_test -v`：第 1 遍 **`5 passed in 0.17s`**，第 2 遍 **`5 passed in 0.16s`**；
  - 5 条用例反复写入完全相同的唯一用户名 `same_alice` 与订单号 `ORD-SAME-001`，零冲突，且第 5 条用例绕过测试会话直查真实 PG 16 断言 `it_users` 与 `it_orders` 行数均为 `0`；验证后已 `down -v` 清理。
- **旗舰项目 3（`P3-flash-commerce` MS-1 v0.3.0）全套实测**：
  - 启动 PG 16 后 `alembic upgrade head` + `pytest -v`：**`11 passed in 0.91s`**（7 条高速内存测试 + 4 条真实 PG 16 Savepoint 回滚集成测试全绿，直查真库 `pg_alice` 行数为 `0`）；
  - 停掉 Docker 容器后复测 `pytest -v`：**`7 passed, 4 skipped in 2.80s`**（优雅跳过 PG 集成测试且附清晰提示，绝不崩溃）。
- **文码一致性与 `.gitignore` 检查**：全部 6 份内嵌源码与磁盘文件逐字节校验 `exact_match=True`（100% 一致）；根目录 `.gitignore` 已覆盖 `.pytest_cache/`、`.coverage`、`htmlcov/`、`__pycache__/`，无需增补规则。
