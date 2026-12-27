# M04-L03 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L03_btree_index_and_explain_tuning.md`、`demos/M04/L03/docker-compose.yml`、`demos/M04/L03/seed_1m_orders.py`、`demos/M04/L03/index_tuning_lab.sql`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`shared_buffers/work_mem/maintenance_work_mem`、`OLTP`/`Bitmap Heap Scan`/`VACUUM`/`ANALYZE`、`loops=3` 并行进程、`COPY FROM STDIN`/`generate_series`/`autocommit`、`GIN`/`pg_trgm`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（`seed_1m_orders.py` 存在无用占位变量 `base_ts_epoch` 且日期拼接未精确覆盖 365 天） | 低 | 已重构为预生成 365 天日期表 |
| 3. 认知跨度检查 | 1 处（补充为何本地热缓存全表扫仅 `14 ms`，但线上并发/冷盘会雪崩至数百 ms，凸显 `Buffers` 核心价值） | 中 | 已补充硬核解读框 |
| 4. 深度与原理检查 | 0 处（覆盖 PostgreSQL 专属 `INCLUDE`、`varchar_pattern_ops`、`CONCURRENTLY`、部分索引及与 MySQL InnoDB 聚簇索引对比） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块经脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（涵盖最左前缀、慢 SQL 改写、`EXPLAIN` 读图、覆盖索引设计与部分索引体积实测） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 1 节 Compose 配置）**：`shared_buffers=256MB`、`work_mem=16MB`、`maintenance_work_mem=128MB` 三个 PG 参数缺少通俗解释。
   - **修复方案**：在 `docker-compose.yml` 代码块下方补齐 3 条大白话解释。
2. **问题 2（第 4 节执行计划表）**：表格内出现 `OLTP`、`Bitmap Heap Scan`、`VACUUM` 及并行 `loops=3` 计算逻辑，0 基础读者容易困惑“为何 100 万行只显示 `Rows Removed by Filter: 333327`”。
   - **修复方案**：在表格中补全 `OLTP`、`Bitmap Heap Scan`、`VACUUM` 解释，并明确说明 `loops=3` 代表 1 主 + 2 Worker 各扫 1/3（总淘汰行数 = 显示值 × `loops`）。
3. **问题 3（第 5.1 节造数脚本）**：首次出现 `COPY ... FROM STDIN`、`generate_series` 与 `conn.autocommit = True`，需要解释其高速原理与 PG 限制。
   - **修复方案**：紧接脚本后增补「百万行 2.5 秒极速灌数技巧顺手科普」块。
4. **问题 4（第 6 节第 2 条）**：`GIN` 与 `pg_trgm` 未作通俗说明。
   - **修复方案**：补充括号大白话解释。

### 维度二：步骤连贯性检查
5. **问题 5（`seed_1m_orders.py` 代码洁癖）**：清理了初稿中未使用的 `base_ts_epoch` 变量，改用预生成 365 天 ISO 日期表 `date_table`，既精准覆盖 2026 全年每一天又保持极速；同时在 `subprocess.run` 前为 `print` 补加 `flush=True` 保证终端输出顺序严格自然。

### 维度三：认知跨度检查
6. **问题 6（第 5.2 节实测数据解读）**：本地 99 MB 表完全躺在 `256 MB` 内存热缓存里（`shared hit=12773`），全表扫耗时仅 `14 ms`，容易让初学者误以为“全表扫好像也没多慢”。
   - **修复方案**：在实测对比表下方增补「为什么本机只要 `14 ms`，线上却会拖垮到 `500 ms+` 甚至超时」解读框，将注意力引向最硬核的 **`Buffers` 页读写量（`12,773` 页 vs `4~13` 页）**。

### 维度四、五、六审查结论
- 实测中主动发现并优化了实验 4（补加 `ORDER BY created_at DESC` 使其完整全表扫描 12,773 页）与实验 6（改为 `SELECT SUM(total_amount)` 避免 `COUNT(*)` 被 PG 自动走 `Index Only Scan`，并过滤 `relkind IN ('r', 'i')` 排除序列行）；
- 全部 3 份磁盘文件与文档内嵌代码经脚本逐字节比对 **100% 完全一致**。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **真实 PostgreSQL 16（100 万行）全流程实测**：
  - `python .\demos\M04\L03\seed_1m_orders.py`：退出码 `0`，**2.45 秒**灌入 `1,000,000` 行（堆表 `99 MB`，含主键 `120 MB`）；
  - `index_tuning_lab.sql`：退出码 `0`，全部 6 组实验精准复现：
    - 无索引 `Parallel Seq Scan`：`12,773` 页 / `14.023 ms` → 联合索引 `Index Scan`：**`13` 页 / `0.038 ms`（提速 369 倍，I/O 降 982 倍）**；
    - `INCLUDE` 覆盖索引：`Index Only Scan` + `Heap Fetches: 0` + **`4` 页**；
    - 跳过最左列 `user_id`：退化 `Parallel Seq Scan`（`12,773` 页 / `15.638 ms`）；
    - `LOWER(order_no)`（`56.640 ms` / `12,659` 页）vs `order_no = UPPER(...)`（**`0.031 ms` / `4` 页，1,827 倍差距**）；
    - `LIKE '%042000'`（`26.604 ms`）vs `LIKE 'ORD-0000042%'`（`0.185 ms`）；
    - `status='paid'`（占 70%）低选择性：PG 优化器放弃索引走 `Parallel Seq Scan`，5 个索引总占盘 `126.8 MB` > 主表 `99 MB`。
  - 验证完毕后已执行 `docker compose -f .\demos\M04\L03\docker-compose.yml down -v` 清理容器与数据卷。
- **`.gitignore` 与 `git status` 检查**：本单元未产生本地临时垃圾文件，根目录 `.gitignore` 规则完全适用，无需增补。
