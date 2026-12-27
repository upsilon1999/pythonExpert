# M04-L02 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L02_relational_modeling_and_postgres_sql.md`、`demos/M04/L02/docker-compose.yml`、`demos/M04/L02/schema_and_queries.sql`、`demos/M04/L02/sql_injection_demo.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`雪花 ID/UUID`/`UK`/`SKU`、`\echo`/`CASCADE`/`IDENTITY`/`CASE WHEN`、`OWASP`/`UNION SELECT`、`SCRAM-SHA-256`/`fork`/`DSN`、`Connection`/`Cursor`/`commit`/`closing`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 2 处（Demo 2 实验 3 预期输出偏笼统；缺少交互式进出 `psql` 做练习的快捷命令） | 中 | 已全部修复 |
| 3. 认知跨度检查 | 1 处（窗口函数 `ROW_NUMBER` / `RANK` / `DENSE_RANK` 缺少直观同分并列对比例子） | 低 | 已补充一行对比示例 |
| 4. 深度与原理检查 | 1 处（补充 `psycopg` v3 与后续 `M05` `SQLAlchemy + asyncpg` 架构层次关系） | 低 | 已优化增强 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块 100% 逐字节一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 `LEFT JOIN` 排错、注入识别、`WHERE/HAVING` 辨析、`NOT EXISTS` 实战与优惠券 ER 建模） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 2.1 / 2.2 节）**：ER 图出现 `UK`、`SKU`，正文出现 `雪花 ID / UUID`，未作首次大白话解释。
   - **修复方案**：在 2.1 节解释 `雪花 ID / UUID` 与 `UK`（唯一约束键），在 2.2 节 ER 图下方解释 `PK/FK/UK` 与 `SKU` 业务含义。
2. **问题 2（第 3.3 节 SQL 脚本）**：脚本内出现 `\echo`、`DROP TABLE ... CASCADE`、`GENERATED ALWAYS AS IDENTITY` 与 `CASE WHEN`，0 基础自学者可能一头雾水。
   - **修复方案**：紧接 SQL 脚本后增补「SQL 语法细节顺手科普」块，逐项通俗拆解。
3. **问题 3（第 4.1 节）**：出现 `OWASP` 与 `UNION SELECT` 未解释。
   - **修复方案**：括号补齐 `OWASP`（全球权威 Web 安全组织）与 `UNION SELECT`（拼接注入结果拖库）通俗说明。
4. **问题 4（第 4.3 节）**：提到 `SCRAM-SHA-256`、`fork` 未展开解释。
   - **修复方案**：在 4.3 节补充 `SCRAM-SHA-256`（PG 16 默认质询握手认证协议）与 `fork`（操作系统克隆新进程系统调用）。
5. **问题 5（第 4.4 节 Python DB-API）**：代码中首次出现 `DSN`、`cursor()`、`fetchone()/fetchall()`、`conn.commit()` 与 `contextlib.closing()`，需要当场搭桥解释。
   - **修复方案**：紧接 Demo 2 代码后增补「Python 操作数据库（DB-API 2.0）核心概念顺手科普」块，同时为下一课 `M04-L04` 事务埋下自然伏笔。

### 维度二：步骤连贯性检查
6. **问题 6（第 4.4 节 Demo 2 预期输出）**：初稿实验 3 预期输出写成笼统区间描述，不如直接给出本地实测完整原始输出。
   - **修复方案**：替换为本地实测真实输出（`38.35 ms` vs `6.29 ms`，提速 `6.1x`），并注明直连 Docker PG 16 时输出结构一致、提速更悬殊（`10x~50x`）。
7. **问题 7（第 3.3 节做题连贯性）**：缺少交互式进入 `psql`（及 `\dt`、`\d`、`\q`）指引，做第 6.2 节题 4 时不便手动验证。
   - **修复方案**：在 3.3 节末尾补充「随时进出 `psql` 交互命令行速查」。

### 维度三：认知跨度检查
8. **问题 8（第 3.2 节窗口函数）**：补齐 `ROW_NUMBER()`（`1,2,3`）、`RANK()`（`1,1,3`）、`DENSE_RANK()`（`1,1,2`）针对成绩 `100, 100, 90` 的一行对比示例，瞬间消除概念混淆。

### 维度四：深度与原理检查
9. **问题 9（第 1.1 节技术栈脉络）**：增补 `psycopg` v3 与后续 `M05` `SQLAlchemy 2.0 + asyncpg` 的上下游架构关系答疑，帮自学者建立清晰全貌视角。

### 维度五：文码一致性检查
- 实测中提前修复了 `sqlite3.Cursor` 不支持直接 `with`（改用 `contextlib.closing` 兼容双引擎）及一处注释笔误（`恒真永假` → `恒真条件`）；经脚本逐字节比对，文档内嵌的 3 份源码与 `demos/M04/L02/` 磁盘文件 **100% 完全一致**。**本维度审查通过。**

### 维度六：验收有效性检查
- 3 道基础题 + 2 道进阶实战题（含 `NOT EXISTS` 查滞销商品实操 + 优惠券两表 ER 建模与 `UNIQUE` 防重复核销约束）+ 4 项 DoD 验收清单，直击后端面试与工程核心。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **Docker Compose 与真实 PostgreSQL 16 实测**：
  - `docker compose -f .\demos\M04\L02\docker-compose.yml config -q`：校验通过（退出码 `0`）；
  - 启动 `postgres:16-alpine` 容器并通过 `pg_isready` 健康检查；
  - 将 `demos/M04/L02/schema_and_queries.sql` 通过 `psql -v ON_ERROR_STOP=1` 完整灌入真实 PostgreSQL 16 执行（退出码 `0`），4 表建表、25 条数据灌入及全部 6 组业务查询结果 100% 准确无误；
  - 验证完毕后已执行 `docker compose -f .\demos\M04\L02\docker-compose.yml down -v` 清理临时容器与数据卷，未在宿主机残留垃圾。
- **`sql_injection_demo.py` 本地实测**：
  - 退出码 `0`，成功复现 `admin' -- ` 与 `' OR '1'='1' -- ` 绕过密码攻破登录，验证参数化查询 100% 拦截与 `ORDER BY` 白名单防御，并实测连接池复用提速 `6.1x`（`38.35 ms` → `6.29 ms`）。
- **`.gitignore` 与 `git status` 检查**：
  - 本单元的临时 SQLite 演示库在系统 `tempfile` 目录创建并在 `finally` 中清理，Docker 数据卷由 Docker 引擎托管；根目录 `.gitignore` 已覆盖 `*.sqlite3` / `pgdata/` / `__pycache__/`，无需增补。
