# 文件路径：demos/M04/L03/seed_1m_orders.py
"""
M04-L03 核心 L3 Demo 前置造数器：3~5 秒向 PostgreSQL 16 极速灌入 100 万条模拟订单数据！

核心工程亮点：
  1. 为什么不用循环写 100 万次 `INSERT INTO ...`？（那样要跑十几分钟！）
     - 模式 A（已安装 `psycopg` 驱动时默认启用）：使用 PostgreSQL 核弹级流式批量导入协议
       `COPY bench_orders (...) FROM STDIN`，100 万行仅需约 3~5 秒（每秒 20 万+ 行）！
     - 模式 B（`--via-docker` 或未安装 `psycopg` 时自动切换）：通过 `docker compose exec -T postgres psql`
       直接调用 PostgreSQL 原生集合生成函数 `generate_series(1, 1000000)` 灌入完全同构的 100 万行，
       零 Python 第三方依赖，同样仅需约 2~4 秒！
  2. 灌完数据后立即执行 `VACUUM ANALYZE bench_orders`，刷新 PostgreSQL 统计信息与可见性映射（VM），
     确保后续 `EXPLAIN (ANALYZE, BUFFERS)` 的成本估算与 `Index Only Scan` 结果 100% 精准真实。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节数据库：
      docker compose -f .\\demos\\M04\\L03\\docker-compose.yml up -d
  灌入 100 万行模拟订单数据：
      python .\\demos\\M04\\L03\\seed_1m_orders.py
  自定义行数（如快速验证 20 万行）或强制使用 Docker psql 模式：
      python .\\demos\\M04\\L03\\seed_1m_orders.py --rows 1000000 --via-docker
"""

from __future__ import annotations

import argparse
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15433/index_lab"
COMPOSE_FILE = Path("demos") / "M04" / "L03" / "docker-compose.yml"

DDL_SQL = """
DROP TABLE IF EXISTS bench_orders CASCADE;

CREATE TABLE bench_orders (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_no     VARCHAR(32)    NOT NULL,
    user_id      INTEGER        NOT NULL,
    status       VARCHAR(16)    NOT NULL,
    total_amount NUMERIC(10, 2) NOT NULL,
    created_at   TIMESTAMPTZ    NOT NULL,
    note         VARCHAR(120)   NOT NULL
);
"""


def _try_import_psycopg() -> Any | None:
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg
    except ImportError:
        return None


def seed_via_psycopg_copy(psycopg: Any, dsn: str, total_rows: int) -> None:
    """模式 A：使用 psycopg v3 + PostgreSQL COPY FROM STDIN 高速流式灌入百万行。"""
    print(f"[模式 A：psycopg COPY 流式导入] 正在向 PostgreSQL 16 灌入 {total_rows:,} 条模拟订单...")
    t0 = time.perf_counter()

    # 状态分布刻意贴近真实电商：70% paid、20% pending、10% cancelled（高倾斜，便于实验 6 观测低选择性！）
    statuses = ("paid", "paid", "paid", "paid", "paid", "paid", "paid", "pending", "pending", "cancelled")
    # 预先生成 2026 年 365 天日期字符串表（精准覆盖全年且避免循环内重复构造日期对象）
    base_day = date(2026, 1, 1)
    date_table = [(base_day + timedelta(days=d)).isoformat() for d in range(365)]

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(DDL_SQL)

            copy_sql = (
                "COPY bench_orders (order_no, user_id, status, total_amount, created_at, note) "
                "FROM STDIN"
            )
            with cur.copy(copy_sql) as copy:
                for i in range(1, total_rows + 1):
                    # 50,000 个用户，每人平均约 20 笔订单（确保查单用户时选择性极高！）
                    user_id = (i % 50_000) + 1
                    status = statuses[i % 10]
                    day_str = date_table[i % 365]
                    hour = (i // 365) % 24
                    minute = i % 60
                    created_at = f"{day_str} {hour:02d}:{minute:02d}:00+08"
                    amount = f"{((i * 37) % 19900 + 100) / 100:.2f}"
                    order_no = f"ORD-{i:010d}"
                    note = f"order-memo-batch-{i % 1000}"

                    copy.write_row((order_no, user_id, status, amount, created_at, note))

                    if i % 250_000 == 0:
                        elapsed = time.perf_counter() - t0
                        print(f"  进度：{i:>10,} / {total_rows:,} 行（已耗时 {elapsed:.2f} s）")
        conn.commit()

        print("  正在执行 VACUUM ANALYZE bench_orders 刷新表统计信息与可见性映射...")
        # VACUUM 不能运行在普通事务块中，必须临时切为 autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("VACUUM ANALYZE bench_orders;")
            cur.execute(
                "SELECT COUNT(*), pg_size_pretty(pg_total_relation_size('bench_orders')) FROM bench_orders;"
            )
            row_count, table_size = cur.fetchone()

    total_sec = time.perf_counter() - t0
    print(
        f"[灌数完成] 实际行数 = {row_count:,} | 表磁盘占用 = {table_size} | "
        f"总耗时 = {total_sec:.2f} s（约 {row_count / total_sec:,.0f} 行/秒）"
    )


def seed_via_docker_psql(total_rows: int) -> None:
    """模式 B：零第三方依赖，调用容器内 PostgreSQL 原生 generate_series() 极速灌入百万行。"""
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请先在仓库根目录 e:\\workspace\\pythonExpert 下执行。")

    print(f"[模式 B：Docker PG 原生 generate_series] 正在灌入 {total_rows:,} 条模拟订单...", flush=True)
    t0 = time.perf_counter()

    seed_sql = f"""
{DDL_SQL}

INSERT INTO bench_orders (order_no, user_id, status, total_amount, created_at, note)
SELECT
    'ORD-' || lpad(g::text, 10, '0') AS order_no,
    (g % 50000) + 1 AS user_id,
    CASE
        WHEN g % 10 < 7 THEN 'paid'
        WHEN g % 10 < 9 THEN 'pending'
        ELSE 'cancelled'
    END AS status,
    ROUND((((g * 37) % 19900 + 100) / 100.0)::numeric, 2) AS total_amount,
    TIMESTAMPTZ '2026-01-01 00:00:00+08'
        + ((g % 365) || ' days')::interval
        + (((g / 365) % 24) || ' hours')::interval
        + ((g % 60) || ' minutes')::interval AS created_at,
    'order-memo-batch-' || (g % 1000) AS note
FROM generate_series(1, {total_rows}) AS g;

VACUUM ANALYZE bench_orders;

SELECT
    COUNT(*) AS total_rows,
    pg_size_pretty(pg_relation_size('bench_orders')) AS heap_table_size,
    pg_size_pretty(pg_total_relation_size('bench_orders')) AS total_size_with_pk
FROM bench_orders;
"""

    cmd = [
        "docker",
        "compose",
        "-f",
        str(COMPOSE_FILE),
        "exec",
        "-T",
        "postgres",
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "pyexpert",
        "-d",
        "index_lab",
    ]
    result = subprocess.run(cmd, input=seed_sql, text=True, encoding="utf-8", check=False)
    if result.returncode != 0:
        raise SystemExit(
            "\n[错误] 灌入失败！请确认已启动本节 PostgreSQL 容器：\n"
            "  docker compose -f .\\demos\\M04\\L03\\docker-compose.yml up -d"
        )

    total_sec = time.perf_counter() - t0
    print(f"[灌数完成] 100 万行数据与统计信息已就绪，总耗时 = {total_sec:.2f} s！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L03 向 PostgreSQL 16 极速灌入 100 万条订单数据")
    parser.add_argument("--rows", type=int, default=1_000_000, help="灌入行数（默认 1,000,000）")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument(
        "--via-docker",
        action="store_true",
        help="强制通过 docker compose exec psql 原生 generate_series 极速灌入（无需 psycopg）",
    )
    args = parser.parse_args()

    if args.via_docker:
        seed_via_docker_psql(args.rows)
        return

    psycopg = _try_import_psycopg()
    if psycopg is not None:
        seed_via_psycopg_copy(psycopg, args.dsn, args.rows)
    else:
        print("[提示] 当前环境未检测到 psycopg 驱动，自动切换至 Docker PG 原生 generate_series 极速灌入模式...", flush=True)
        seed_via_docker_psql(args.rows)


if __name__ == "__main__":
    main()
