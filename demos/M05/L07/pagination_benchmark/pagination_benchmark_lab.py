"""M05-L07 L2 核心实验：50 万行真实 PostgreSQL 16 深分页对决（OFFSET vs 游标分页 Keyset Pagination）。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml up -d --wait
    2. python .\demos\M05\L07\pagination_benchmark\pagination_benchmark_lab.py
    3. docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml down -v

你将亲眼看到两大震撼事实：
    1. 性能鸿沟：跳过 40 万行（OFFSET 400000 LIMIT 20）耗时数十毫秒且狂扫数十万索引项；
       游标分页（WHERE is_active = true AND id < $cursor ORDER BY id DESC LIMIT 20）恒定 ~0.1ms（百倍级加速）！
    2. 正确性优势：翻页过程中插入 1 条新商品，OFFSET 分页第 2 页会“重复出现第 1 页最后一条商品”（数据漂移）；
       游标分页稳如泰山，零重复、零漏项！
"""

from __future__ import annotations

import asyncio
import os
import statistics
import time
from decimal import Decimal

import asyncpg

PG_DSN = os.getenv(
    "M05_L07_BENCH_DSN",
    "postgresql://bench_user:bench_pass@127.0.0.1:15457/bench_shop_db",
)
TOTAL_ROWS = 500_000
DEEP_OFFSET = 400_000
PAGE_SIZE = 20
BENCH_ROUNDS = 7

DDL_SQL = """
CREATE TABLE IF NOT EXISTS bench_products (
    id BIGSERIAL PRIMARY KEY,
    sku VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    stock INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS ix_bench_products_active_id
    ON bench_products (is_active, id);
"""


async def ensure_seeded(conn: asyncpg.Connection) -> None:
    """若表内行数不足 50 万，使用 asyncpg 原生 COPY 协议在数秒内灌入 50 万条仿真商品数据。"""
    await conn.execute(DDL_SQL)
    existing = await conn.fetchval("SELECT COUNT(*) FROM bench_products")
    if existing >= TOTAL_ROWS:
        print(f"[准备完成] 检测到已有 {existing:,} 条商品数据，跳过灌数。")
        return

    print(f"[灌数中] 正在用 PostgreSQL 原生 COPY 协议写入 {TOTAL_ROWS:,} 条商品数据，请稍候...")
    await conn.execute("TRUNCATE TABLE bench_products RESTART IDENTITY")

    t0 = time.perf_counter()
    batch_size = 50_000
    for start in range(1, TOTAL_ROWS + 1, batch_size):
        end = min(start + batch_size, TOTAL_ROWS + 1)
        records = [
            (
                f"SKU-{i:06d}",
                f"限量秒杀硬件 #{i:06d}",
                Decimal(f"{(i % 500) + 19}.90"),
                (i % 200) + 1,
                True,
            )
            for i in range(start, end)
        ]
        await conn.copy_records_to_table(
            "bench_products",
            records=records,
            columns=("sku", "name", "price", "stock", "is_active"),
        )
    await conn.execute("ANALYZE bench_products")
    elapsed = time.perf_counter() - t0
    print(f"[准备完成] 成功写入 {TOTAL_ROWS:,} 条商品并执行 ANALYZE，总耗时 {elapsed:.2f} s\n")


async def measure_median_ms(
    conn: asyncpg.Connection,
    sql: str,
    *args: object,
) -> tuple[float, list[asyncpg.Record]]:
    """预热 1 次后连续执行 BENCH_ROUNDS 轮，返回中位数耗时（毫秒）与最后一次查询结果。"""
    await conn.fetch(sql, *args)  # 预热 PostgreSQL 缓冲池
    timings_ms: list[float] = []
    rows: list[asyncpg.Record] = []
    for _ in range(BENCH_ROUNDS):
        t0 = time.perf_counter()
        rows = await conn.fetch(sql, *args)
        timings_ms.append((time.perf_counter() - t0) * 1000)
    return statistics.median(timings_ms), rows


async def explain_summary(conn: asyncpg.Connection, sql: str, *args: object) -> str:
    """提取 EXPLAIN (ANALYZE, BUFFERS) 的前 4 行与 Planning/Execution Time 摘要。"""
    plan_rows = await conn.fetch(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", *args)
    lines = [r[0] for r in plan_rows]
    important = [
        line
        for idx, line in enumerate(lines)
        if idx < 4 or "Buffers:" in line or "Execution Time:" in line
    ]
    return "\n".join(f"    {line}" for line in important)


async def demo_data_drift(conn: asyncpg.Connection) -> None:
    """演示翻页期间有新商品上架时：OFFSET 分页如何产生重复数据，而游标分页零重复！"""
    print("=" * 78)
    print("实验二：翻页过程中的“数据漂移（重复项）”现象实测对比")
    print("=" * 78)
    tx = conn.transaction()
    await tx.start()
    try:
        page1_sql = (
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE "
            "ORDER BY id DESC LIMIT 5"
        )
        page1 = await conn.fetch(page1_sql)
        page1_ids = [r["id"] for r in page1]
        cursor_id = page1_ids[-1]
        print(f"第 1 页拿到 5 条商品 ID：{page1_ids}（最后一条游标 cursor_id = {cursor_id}）")

        # 模拟翻页间隙：运营刚刚上架 1 件爆款新品！
        new_id = await conn.fetchval(
            "INSERT INTO bench_products (sku, name, price, stock, is_active) "
            "VALUES ('SKU-NEW-HOT', '刚上架新品', 299.00, 50, TRUE) RETURNING id"
        )
        print(f"--> 翻页瞬间，运营新上架 1 件商品，新 ID = {new_id}")

        # 反面教材：OFFSET 5 LIMIT 5
        offset_page2 = await conn.fetch(
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE "
            "ORDER BY id DESC LIMIT 5 OFFSET 5"
        )
        offset_p2_ids = [r["id"] for r in offset_page2]
        duplicates = set(page1_ids) & set(offset_p2_ids)
        print(f"[OFFSET 第 2 页] 返回 ID：{offset_p2_ids}  <-- 事故！重复出现了第 1 页的 {sorted(duplicates)}")

        # 工业标准：游标分页 WHERE id < cursor_id
        cursor_page2 = await conn.fetch(
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE AND id < $1 "
            "ORDER BY id DESC LIMIT 5",
            cursor_id,
        )
        cursor_p2_ids = [r["id"] for r in cursor_page2]
        cursor_dups = set(page1_ids) & set(cursor_p2_ids)
        print(f"[Cursor 第 2 页] 返回 ID：{cursor_p2_ids}  <-- 完美！与第 1 页重复数 = {len(cursor_dups)}")
    finally:
        # 自动回滚刚才插入的演示新品，保持 50 万行基准表干净！
        await tx.rollback()


async def main() -> None:
    conn = await asyncpg.connect(PG_DSN)
    try:
        await ensure_seeded(conn)

        offset_sql = """
            SELECT id, sku, name, price, stock
            FROM bench_products
            WHERE is_active = TRUE
            ORDER BY id DESC
            LIMIT $1 OFFSET $2
        """
        cursor_sql = """
            SELECT id, sku, name, price, stock
            FROM bench_products
            WHERE is_active = TRUE AND id < $1
            ORDER BY id DESC
            LIMIT $2
        """

        # 1. 浅分页对比（第 1 页）
        shallow_offset_ms, shallow_rows = await measure_median_ms(conn, offset_sql, PAGE_SIZE, 0)
        shallow_cursor_id = TOTAL_ROWS + 1
        shallow_cursor_ms, _ = await measure_median_ms(conn, cursor_sql, shallow_cursor_id, PAGE_SIZE)

        # 2. 深分页对比（跳过 400,000 行 -> 第 20,001 页）
        deep_offset_ms, deep_offset_rows = await measure_median_ms(
            conn, offset_sql, PAGE_SIZE, DEEP_OFFSET
        )
        # 游标紧接在 deep_offset_rows 第一条的前一位（即 id = deep_offset_rows[0]["id"] + 1）
        deep_cursor_anchor = deep_offset_rows[0]["id"] + 1
        deep_cursor_ms, deep_cursor_rows = await measure_median_ms(
            conn, cursor_sql, deep_cursor_anchor, PAGE_SIZE
        )

        # 断言两种写法在深分页下返回了完全一致的 20 条商品，确保对比 100% 公平！
        assert [r["id"] for r in deep_offset_rows] == [r["id"] for r in deep_cursor_rows]
        speedup = deep_offset_ms / max(deep_cursor_ms, 0.001)

        print("=" * 78)
        print(f"实验一：500,000 行商品分页性能对决（每页 {PAGE_SIZE} 条，{BENCH_ROUNDS} 轮中位数）")
        print("=" * 78)
        print(f"  [浅分页 OFFSET=0      ] OFFSET 耗时: {shallow_offset_ms:7.3f} ms | Cursor 耗时: {shallow_cursor_ms:7.3f} ms")
        print(f"  [深分页 OFFSET=400,000] OFFSET 耗时: {deep_offset_ms:7.3f} ms | Cursor 耗时: {deep_cursor_ms:7.3f} ms")
        print(f"  >>> 深分页游标提速倍数：{speedup:.1f}x（返回结果完全一致：ID {deep_cursor_rows[0]['id']}..{deep_cursor_rows[-1]['id']}）\n")

        print("--- EXPLAIN (ANALYZE, BUFFERS)：OFFSET 400000 LIMIT 20（白白扫描并丢弃 40 万行！）---")
        print(await explain_summary(conn, offset_sql, PAGE_SIZE, DEEP_OFFSET))
        print()
        print("--- EXPLAIN (ANALYZE, BUFFERS)：游标分页 WHERE id < $1 ORDER BY id DESC LIMIT 20 ---")
        print(await explain_summary(conn, cursor_sql, deep_cursor_anchor, PAGE_SIZE))
        print()

        await demo_data_drift(conn)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
