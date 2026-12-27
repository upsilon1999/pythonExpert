-- =============================================================================
-- M04-L02 配套完整实战脚本：电商核心四表建模（DDL + DML + 核心查询全通关）
-- 路径：demos/M04/L02/schema_and_queries.sql
-- 适用数据库：PostgreSQL 16
--
-- 运行方式（Windows 11 PowerShell，确保已启动 M04-L02 的 docker-compose.yml）：
--   Get-Content .\demos\M04\L02\schema_and_queries.sql -Raw -Encoding UTF8 |
--     docker compose -f .\demos\M04\L02\docker-compose.yml exec -T postgres psql -U pyexpert -d shop_lab
-- =============================================================================

\echo '>>> [1/3] 清理旧表并创建 4 张核心电商业务表（DDL）...'

-- 幂等重建：按外键依赖的逆序清理，确保脚本可任意次重复执行
DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS users CASCADE;

-- 1. 用户表（实体 1）
CREATE TABLE users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      VARCHAR(50)  NOT NULL UNIQUE,
    email         VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL DEFAULT 'customer'
                  CHECK (role IN ('customer', 'admin')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 2. 商品表（实体 2）
-- 注意：金额严禁使用 FLOAT/REAL（回忆 M02-L01 浮点精度陷阱），必须使用精确十进制 NUMERIC(10, 2)！
CREATE TABLE products (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku        VARCHAR(32)    NOT NULL UNIQUE,
    name       VARCHAR(120)   NOT NULL,
    category   VARCHAR(50)    NOT NULL,
    price      NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    stock      INTEGER        NOT NULL CHECK (stock >= 0),
    created_at TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

-- 3. 订单主表（实体 3：与 users 形成 1:N 一对多关系）
-- 设计亮点：total_amount 属于【适度反范式冗余字段】，避免每次列表展示都去 SUM 整张明细表
CREATE TABLE orders (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_no     VARCHAR(32)    NOT NULL UNIQUE,
    user_id      BIGINT         NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status       VARCHAR(20)    NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'paid', 'cancelled')),
    total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
    created_at   TIMESTAMPTZ    NOT NULL DEFAULT NOW()
);

-- 4. 订单明细表（拆解 orders 与 products 的 M:N 多对多关系）
-- 设计亮点：product_name_snapshot 与 unit_price_snapshot 属于【业务必需快照反范式】——
--           即使商品未来涨价或改名，历史订单里的成交价绝不能跟着被篡改！
CREATE TABLE order_items (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id              BIGINT         NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id            BIGINT         NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    product_name_snapshot VARCHAR(120)   NOT NULL,
    unit_price_snapshot   NUMERIC(10, 2) NOT NULL CHECK (unit_price_snapshot >= 0),
    quantity              INTEGER        NOT NULL CHECK (quantity > 0),
    UNIQUE (order_id, product_id)
);

\echo '>>> [2/3] 灌入模拟电商业务数据（DML）...'

INSERT INTO users (username, email, password_hash, role) VALUES
    ('alice', 'alice@example.com', 'hash_demo_alice_123', 'customer'),
    ('bob',   'bob@example.com',   'hash_demo_bob_456',   'customer'),
    ('carol', 'carol@example.com', 'hash_demo_carol_789', 'customer'),
    ('diana', 'diana@example.com', 'hash_demo_diana_000', 'customer'), -- 刻意安排 0 订单的新用户，验证 LEFT JOIN！
    ('admin', 'admin@example.com', 'hash_demo_admin_999', 'admin');

INSERT INTO products (sku, name, category, price, stock) VALUES
    ('SKU-KB-001', '机械键盘 Pro 87',   '外设', 499.00, 50),
    ('SKU-MS-002', '静音无线鼠标 Air',  '外设', 199.00, 120),
    ('SKU-MN-003', '27寸 4K 显示器',    '显示', 1899.00, 25),
    ('SKU-BK-004', 'PostgreSQL 实战指南', '图书', 89.00,  200),
    ('SKU-BK-005', 'Python 后端架构演进', '图书', 108.00, 150);

-- 插入 6 笔订单（覆盖 paid / pending / cancelled 三种状态）
INSERT INTO orders (order_no, user_id, status, total_amount, created_at) VALUES
    ('ORD-20260101-001', 1, 'paid',      698.00,  '2026-12-01 10:15:00+08'),
    ('ORD-20260102-002', 1, 'paid',      1988.00, '2026-12-05 14:30:00+08'),
    ('ORD-20260103-003', 2, 'paid',      998.00,  '2026-12-08 09:20:00+08'),
    ('ORD-20260104-004', 2, 'cancelled', 1899.00, '2026-12-10 18:00:00+08'),
    ('ORD-20260105-005', 3, 'paid',      305.00,  '2026-12-12 20:45:00+08'),
    ('ORD-20260106-006', 3, 'pending',   499.00,  '2026-12-20 11:00:00+08');

-- 插入 9 条订单明细
INSERT INTO order_items (order_id, product_id, product_name_snapshot, unit_price_snapshot, quantity) VALUES
    (1, 1, '机械键盘 Pro 87',     499.00, 1),
    (1, 2, '静音无线鼠标 Air',    199.00, 1),
    (2, 3, '27寸 4K 显示器',      1899.00, 1),
    (2, 4, 'PostgreSQL 实战指南', 89.00,  1),
    (3, 1, '机械键盘 Pro 87',     499.00, 2),
    (4, 3, '27寸 4K 显示器',      1899.00, 1),
    (5, 2, '静音无线鼠标 Air',    199.00, 1),
    (5, 5, 'Python 后端架构演进', 108.00, 1), -- 模拟当年做活动减了 2 元或订单另有优惠，见快照价
    (6, 1, '机械键盘 Pro 87',     499.00, 1);

-- 修正第 5 笔订单明细总和与主表对齐（199 + 106 = 305）以体现快照单价可以与当前商品目录价 108 不同！
UPDATE order_items
SET unit_price_snapshot = 106.00
WHERE order_id = 5 AND product_id = 5;

\echo '>>> [3/3] 执行 6 组核心业务 SQL 查询实证...'

\echo ''
\echo '=== 查询 1（INNER JOIN 多表联查）：所有已支付订单的完整购买明细 ==='
SELECT
    o.order_no,
    u.username,
    oi.product_name_snapshot AS product_name,
    oi.unit_price_snapshot   AS unit_price,
    oi.quantity,
    (oi.unit_price_snapshot * oi.quantity) AS line_subtotal
FROM orders AS o
INNER JOIN users AS u       ON o.user_id = u.id
INNER JOIN order_items AS oi ON oi.order_id = o.id
WHERE o.status = 'paid'
ORDER BY o.id, oi.id;

\echo ''
\echo '=== 查询 2（LEFT JOIN 防漏人）：统计所有普通用户的已支付订单数与总消费（包含 0 单的 diana！） ==='
-- 关键技巧：过滤右表状态的条件 o.status = 'paid' 必须写在 ON 中！
-- 如果错写进 WHERE o.status = 'paid'，会把右表为 NULL 的 diana 过滤掉，LEFT JOIN 退化为 INNER JOIN！
SELECT
    u.username,
    COUNT(o.id)                       AS paid_order_count,
    COALESCE(SUM(o.total_amount), 0)  AS paid_total_amount
FROM users AS u
LEFT JOIN orders AS o
    ON u.id = o.user_id AND o.status = 'paid'
WHERE u.role = 'customer'
GROUP BY u.id, u.username
ORDER BY paid_total_amount DESC, u.id ASC;

\echo ''
\echo '=== 查询 3（GROUP BY + HAVING）：按商品类目统计已支付销量与营收，筛选营收 >= 500 的热门类目 ==='
SELECT
    p.category,
    SUM(oi.quantity)                          AS total_qty_sold,
    SUM(oi.unit_price_snapshot * oi.quantity) AS category_revenue
FROM order_items AS oi
INNER JOIN orders AS o   ON oi.order_id = o.id
INNER JOIN products AS p ON oi.product_id = p.id
WHERE o.status = 'paid'
GROUP BY p.category
HAVING SUM(oi.unit_price_snapshot * oi.quantity) >= 500
ORDER BY category_revenue DESC;

\echo ''
\echo '=== 查询 4（子查询 Subquery）：找出当前定价高于全店平均价的高客单价商品 ==='
SELECT
    sku,
    name,
    price,
    ROUND((SELECT AVG(price) FROM products), 2) AS store_avg_price
FROM products
WHERE price > (SELECT AVG(price) FROM products)
ORDER BY price DESC;

\echo ''
\echo '=== 查询 5（CTE WITH 公用表表达式）：像写模块化代码一样分级统计用户消费等级 ==='
WITH paid_user_stats AS (
    SELECT
        u.id AS user_id,
        u.username,
        COUNT(o.id)                      AS order_cnt,
        COALESCE(SUM(o.total_amount), 0) AS total_spent
    FROM users AS u
    LEFT JOIN orders AS o
        ON u.id = o.user_id AND o.status = 'paid'
    WHERE u.role = 'customer'
    GROUP BY u.id, u.username
)
SELECT
    username,
    order_cnt,
    total_spent,
    CASE
        WHEN total_spent >= 1500 THEN 'VIP-黄金'
        WHEN total_spent >= 500  THEN 'VIP-白银'
        WHEN total_spent > 0     THEN '普通买家'
        ELSE '沉默新客'
    END AS customer_tier
FROM paid_user_stats
ORDER BY total_spent DESC, user_id ASC;

\echo ''
\echo '=== 查询 6（窗口函数 Window Function）：不折叠明细，同时算每类目销量冠军 + 每单占该用户消费占比 ==='
WITH product_sales AS (
    SELECT
        p.category,
        p.name,
        SUM(oi.quantity)                          AS qty_sold,
        SUM(oi.unit_price_snapshot * oi.quantity) AS revenue
    FROM order_items AS oi
    INNER JOIN orders AS o   ON oi.order_id = o.id
    INNER JOIN products AS p ON oi.product_id = p.id
    WHERE o.status = 'paid'
    GROUP BY p.category, p.id, p.name
),
ranked_products AS (
    SELECT
        category,
        name,
        qty_sold,
        revenue,
        ROW_NUMBER() OVER (PARTITION BY category ORDER BY revenue DESC, qty_sold DESC) AS rank_in_category
    FROM product_sales
)
SELECT
    category,
    name             AS top_product_name,
    qty_sold,
    revenue,
    rank_in_category
FROM ranked_products
WHERE rank_in_category = 1
ORDER BY revenue DESC;

\echo ''
\echo '=== 查询 6 补充（窗口函数 SUM OVER）：查看每笔已支付订单占该用户历史总消费的百分比 ==='
SELECT
    u.username,
    o.order_no,
    o.total_amount,
    SUM(o.total_amount) OVER (PARTITION BY o.user_id) AS user_total_spent,
    ROUND(
        o.total_amount * 100.0 / SUM(o.total_amount) OVER (PARTITION BY o.user_id),
        1
    ) AS pct_of_user_total
FROM orders AS o
INNER JOIN users AS u ON o.user_id = u.id
WHERE o.status = 'paid'
ORDER BY u.username, o.created_at;
