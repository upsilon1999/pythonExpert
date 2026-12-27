-- =============================================================================
-- M04-L03 核心 L3 实战实验室：100 万行订单表 B+Tree 索引与 EXPLAIN ANALYZE 调优实证
-- 路径：demos/M04/L03/index_tuning_lab.sql
-- 适用数据库：PostgreSQL 16（需先运行 seed_1m_orders.py 灌入 100 万行 bench_orders）
--
-- 运行方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
--   Get-Content .\demos\M04\L03\index_tuning_lab.sql -Raw -Encoding UTF8 |
--     docker compose -f .\demos\M04\L03\docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U pyexpert -d index_lab
-- =============================================================================

\echo '>>> [准备阶段] 清理可能残留的二级索引，回到“只有主键”的裸表基线状态...'
DROP INDEX IF EXISTS idx_orders_user_status_created;
DROP INDEX IF EXISTS idx_orders_covering;
DROP INDEX IF EXISTS idx_orders_order_no;
DROP INDEX IF EXISTS idx_orders_order_no_prefix;
DROP INDEX IF EXISTS idx_orders_status_low_sel;
ANALYZE bench_orders;

-- =============================================================================
-- 实验 1：无索引裸查（基线灾难：Seq Scan 全表扫描 100 万行！）
-- 业务场景：用户 42 打开“我的已支付订单”，按时间倒序看最近 10 笔
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 1（无索引基线）：Seq Scan 全表扫描 100 万行 —— 盯住 Execution Time 与 Buffers！'
\echo '========================================================================='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- =============================================================================
-- 实验 2：建立科学顺序的联合索引（等值列在前 + 排序/范围列在后）-> 百倍加速！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 2（建联合索引）：(user_id, status, created_at DESC) -> 见证百倍加速！'
\echo '========================================================================='
CREATE INDEX idx_orders_user_status_created
    ON bench_orders (user_id, status, created_at DESC);
ANALYZE bench_orders;

EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- =============================================================================
-- 实验 3：覆盖索引（Index Only Scan + INCLUDE）彻底消灭回表（Heap Fetches: 0）！
-- 说明：普通索引叶子节点里没有 order_no 和 total_amount，必须拿指针去主表“回表”捞数据；
--       使用 PostgreSQL 专属 INCLUDE 语法顺便把这两个展示列捎带在叶子节点里，
--       查完索引直接返回结果，连主表（Heap）的门都不用敲！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 3（覆盖索引 vs 回表）：INCLUDE 捎带展示列 -> Index Only Scan (Heap Fetches: 0)！'
\echo '========================================================================='
CREATE INDEX idx_orders_covering
    ON bench_orders (user_id, status, created_at DESC)
    INCLUDE (order_no, total_amount);
VACUUM ANALYZE bench_orders;

\echo '--- 3A. 只查索引已覆盖的列（无需回表 -> Index Only Scan）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT order_no, total_amount, created_at
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

\echo '--- 3B. 多查了一个未覆盖的 note 列（被迫回表 -> Index Scan）---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT order_no, total_amount, created_at, note
FROM bench_orders
WHERE user_id = 42 AND status = 'paid'
ORDER BY created_at DESC
LIMIT 10;

-- 清理覆盖索引，保留单一联合索引便于观察后续最左前缀实验
DROP INDEX IF EXISTS idx_orders_covering;

-- =============================================================================
-- 实验 4：违反最左前缀原则（跳过最左列 user_id，直接查 status + created_at）-> 索引失效！
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 4（违反最左前缀）：索引是 (user_id, status, created_at)，跳过 user_id 直接退化全表扫！'
\echo '========================================================================='
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount, created_at
FROM bench_orders
WHERE status = 'paid' AND created_at >= TIMESTAMPTZ '2026-12-25 00:00:00+08'
ORDER BY created_at DESC
LIMIT 20;

-- =============================================================================
-- 实验 5：索引失效三大经典元凶实证（套函数 / 前导 % / 类型不匹配写法）
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 5（索引失效元凶）：对索引列套函数、前导 % 模糊匹配与改写提速对比'
\echo '========================================================================='
-- 注意：PostgreSQL 中若要让 B-Tree 同时支持等值与前缀 LIKE 'ORD-0000042%'，
-- 可使用 text_pattern_ops / varchar_pattern_ops（按字节序排序，不受 locale 影响）
CREATE INDEX idx_orders_order_no ON bench_orders (order_no);
CREATE INDEX idx_orders_order_no_prefix ON bench_orders (order_no varchar_pattern_ops);
ANALYZE bench_orders;

\echo '--- 5A-反面（对索引列套函数 LOWER(order_no)）-> 索引彻底失效，全表扫描！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE LOWER(order_no) = 'ord-0000042000';

\echo '--- 5A-正面（去掉列上的函数，把转换挪到右侧常量）-> 瞬间毫秒级 Index Scan！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no = UPPER('ord-0000042000');

\echo '--- 5B-反面（前导通配符 LIKE ''%042000''）-> 索引失效，全表扫描！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no LIKE '%042000';

\echo '--- 5B-正面（后缀通配符 LIKE ''ORD-0000042%'' + varchar_pattern_ops）-> 毫秒级命中！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE order_no LIKE 'ORD-0000042%';

\echo '--- 5C-反面（类型强转套在索引列上 user_id::text = ''42''）-> 索引彻底失效！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, order_no, total_amount
FROM bench_orders
WHERE user_id::text = '42'
LIMIT 10;

-- =============================================================================
-- 实验 6：为什么不能“给所有列都建索引”？（低选择性失效 + 索引磁盘空间膨胀实测）
-- =============================================================================
\echo ''
\echo '========================================================================='
\echo ' 实验 6（选择性与空间代价）：status 只有 3 种值（paid 占 70%），建了索引 PG 也不用！'
\echo '========================================================================='
CREATE INDEX idx_orders_status_low_sel ON bench_orders (status);
ANALYZE bench_orders;

\echo '--- 查占比 70% 的 paid 订单总金额（需读表内 total_amount）：PG 成本优化器主动放弃索引，选择顺序扫全表！---'
EXPLAIN (ANALYZE, BUFFERS)
SELECT SUM(total_amount) FROM bench_orders WHERE status = 'paid';

\echo '--- 盘点 100 万行主表与各个索引的真实磁盘占用（建越多索引，写越慢、占盘越大！）---'
SELECT
    relname AS object_name,
    CASE relkind WHEN 'r' THEN '主表(Table)' WHEN 'i' THEN '索引(Index)' END AS kind,
    pg_size_pretty(pg_relation_size(oid)) AS disk_size
FROM pg_class
WHERE relkind IN ('r', 'i')
  AND (relname LIKE 'bench_orders%' OR relname LIKE 'idx_orders%')
ORDER BY pg_relation_size(oid) DESC;
