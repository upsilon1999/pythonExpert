# 文件路径：demos/M04/L04/oversell_reproduce.py
"""
M04-L04 核心 L3 Demo 1：双连接并发超卖复现、悲观锁/乐观锁修复与 MVCC 隔离级别对比

实验设计（4 个硬核并发一致性实验，全部直连真实 PostgreSQL 16 执行）：
  1. 实验 1（触目惊心：无锁“先查后改”并发超卖至 -1！）：
     最后仅剩 1 件限量显卡，买家 A 和买家 B 并发读到 stock=1 后各自扣减 1，
     双方都以为抢购成功，数据库库存跌穿成 -1！
  2. 实验 2（解法一：悲观行锁 `SELECT ... FOR UPDATE`）：
     买家 A 先抢到排他行锁，买家 B 被阻塞等待；A 提交后库存变为 0，
     B 被唤醒并读到最新已提交值 stock=0，优雅失败，最终库存精准停在 0！
  3. 实验 3（解法二：乐观锁版本号 CAS `WHERE id=1 AND version=1 AND stock>=1`）：
     不加读锁，双方同时读到 version=1 后各自发起原子条件更新；
     只有先到的 1 人影响行数 rowcount=1 成功，另 1 人影响行数 rowcount=0 检测到冲突失败！
  4. 实验 4（MVCC 快照透视：`READ COMMITTED` vs `REPEATABLE READ`）：
     同一事务内连续读两次库存，中途由另一事务提交修改：
     - READ COMMITTED（PG 默认）：两次读到不同值（100 -> 80，不可重复读）；
     - REPEATABLE READ：两次始终读到同一事务快照值（100 -> 100，可重复读）。

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节数据库：
      docker compose -f .\\demos\\M04\\L04\\docker-compose.yml up -d
  运行全部 4 组并发实验（已装 psycopg 自动直连；未装时自动切 Docker psql 双会话模式）：
      python .\\demos\\M04\\L04\\oversell_reproduce.py
"""

from __future__ import annotations

import argparse
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

DEFAULT_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15434/tx_lab"
COMPOSE_FILE = Path("demos") / "M04" / "L04" / "docker-compose.yml"

SCHEMA_SQL = """
DROP TABLE IF EXISTS flash_products CASCADE;
CREATE TABLE flash_products (
    id      INTEGER PRIMARY KEY,
    name    VARCHAR(60) NOT NULL,
    stock   INTEGER     NOT NULL,
    version INTEGER     NOT NULL DEFAULT 1
);
INSERT INTO flash_products (id, name, stock, version)
VALUES (1, '限量版 RTX 显卡', 1, 1);
"""


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


def _try_import_psycopg() -> Any | None:
    try:
        import psycopg  # type: ignore[import-not-found]

        return psycopg
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 psycopg v3 多线程双连接实现（强烈推荐阅读！）
# ==============================================================================


def _pg_reset(psycopg: Any, dsn: str, stock: int = 1) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
            cur.execute("UPDATE flash_products SET stock = %s, version = 1 WHERE id = 1", (stock,))


def _pg_read_state(psycopg: Any, dsn: str) -> tuple[int, int]:
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT stock, version FROM flash_products WHERE id = 1")
            row = cur.fetchone()
            return int(row[0]), int(row[1])


def run_psycopg_demos(psycopg: Any, dsn: str) -> None:
    # ------------------------------------------------------------------
    # 实验 1：无锁并发超卖至 -1
    # ------------------------------------------------------------------
    section("实验 1（触目惊心）：无锁“先查后改” —— 双连接同时抢最后 1 件库存，超卖至 -1！")
    _pg_reset(psycopg, dsn, stock=1)
    barrier = threading.Barrier(2)

    def naive_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT stock FROM flash_products WHERE id = 1")
                stock = int(cur.fetchone()[0])
                print(f"  [{buyer}] 读到库存 stock = {stock}")
                # 等待两位买家都读完 stock=1，精准放大并发竞态窗口！
                barrier.wait()
                if stock >= 1:
                    time.sleep(0.15)
                    cur.execute("UPDATE flash_products SET stock = stock - 1 WHERE id = 1")
                    conn.commit()
                    return f"[{buyer}] 抢购成功！(扣减了 1 件)"
                conn.rollback()
                return f"[{buyer}] 库存不足，抢购失败。"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(naive_buy, "买家 A")
        f2 = pool.submit(naive_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, _ = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终库存 stock = {final_stock}  <-- [严重事故！仅 1 件库存卖出了 2 件，跌穿为 -1！]")

    # ------------------------------------------------------------------
    # 实验 2：悲观行锁 SELECT ... FOR UPDATE 修复超卖
    # ------------------------------------------------------------------
    section("实验 2（解法一：悲观行锁）：SELECT ... FOR UPDATE 排队串行扣减，彻底零超卖！")
    _pg_reset(psycopg, dsn, stock=1)
    start_gate = threading.Barrier(2)

    def pessimistic_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                start_gate.wait()
                t0 = time.perf_counter()
                # FOR UPDATE 对 id=1 这一行加上排他行锁，另一连接必须阻塞等待直到本事务提交/回滚！
                cur.execute("SELECT stock FROM flash_products WHERE id = 1 FOR UPDATE")
                wait_ms = (time.perf_counter() - t0) * 1000
                stock = int(cur.fetchone()[0])
                print(f"  [{buyer}] 拿到行锁（等待 {wait_ms:.0f} ms），看到最新库存 stock = {stock}")
                if stock >= 1:
                    time.sleep(0.25)  # 模拟扣款与创建订单耗时
                    cur.execute("UPDATE flash_products SET stock = stock - 1 WHERE id = 1")
                    conn.commit()
                    return f"[{buyer}] 抢购成功并释放行锁！"
                conn.rollback()
                return f"[{buyer}] 看到 stock=0，优雅失败（无超卖）。"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(pessimistic_buy, "买家 A")
        f2 = pool.submit(pessimistic_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, _ = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终库存 stock = {final_stock}（精准为 0，1 胜 1 败，绝对零超卖！）")

    # ------------------------------------------------------------------
    # 实验 3：乐观锁（版本号 CAS）无读锁防超卖
    # ------------------------------------------------------------------
    section("实验 3（解法二：乐观锁 CAS）：不加读锁，靠 WHERE version = old_ver 原子比对防超卖！")
    _pg_reset(psycopg, dsn, stock=1)
    read_barrier = threading.Barrier(2)

    def optimistic_buy(buyer: str) -> str:
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT stock, version FROM flash_products WHERE id = 1")
                stock, ver = cur.fetchone()
                print(f"  [{buyer}] 无锁读到 stock = {stock}, version = {ver}")
                read_barrier.wait()
                if stock < 1:
                    conn.rollback()
                    return f"[{buyer}] 库存不足。"

                cur.execute(
                    """
                    UPDATE flash_products
                    SET stock = stock - 1, version = version + 1
                    WHERE id = 1 AND version = %s AND stock >= 1
                    """,
                    (ver,),
                )
                affected = cur.rowcount
                conn.commit()
                if affected == 1:
                    return f"[{buyer}] CAS 更新成功（rowcount=1，版本号升至 {ver + 1}）！"
                return f"[{buyer}] 乐观锁冲突失败（rowcount=0，数据已被他人抢先改写）！"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(optimistic_buy, "买家 A")
        f2 = pool.submit(optimistic_buy, "买家 B")
        print(f"  {f1.result()}")
        print(f"  {f2.result()}")

    final_stock, final_ver = _pg_read_state(psycopg, dsn)
    print(f"  >>> 数据库最终状态：stock = {final_stock}, version = {final_ver}（精准防超卖！）")

    # ------------------------------------------------------------------
    # 实验 4：MVCC 快照对比（READ COMMITTED vs REPEATABLE READ）
    # ------------------------------------------------------------------
    section("实验 4（L3 底层透视）：PostgreSQL READ COMMITTED vs REPEATABLE READ MVCC 行为对比")
    for iso_level in ("READ COMMITTED", "REPEATABLE READ"):
        _pg_reset(psycopg, dsn, stock=100)
        tx1 = psycopg.connect(dsn)
        tx2 = psycopg.connect(dsn)
        try:
            with tx1.cursor() as c1, tx2.cursor() as c2:
                c1.execute(f"SET TRANSACTION ISOLATION LEVEL {iso_level}")
                c1.execute("SELECT stock FROM flash_products WHERE id = 1")
                first_read = int(c1.fetchone()[0])

                # 事务 2 并发将库存从 100 改为 80 并立即提交！
                c2.execute("UPDATE flash_products SET stock = 80 WHERE id = 1")
                tx2.commit()

                # 事务 1 在【同一个事务内】再次读取库存
                c1.execute("SELECT stock FROM flash_products WHERE id = 1")
                second_read = int(c1.fetchone()[0])
                tx1.commit()

            phenomenon = (
                "发生【不可重复读】（每条语句取新快照）"
                if first_read != second_read
                else "实现【可重复读】（全程锁定事务启动瞬间的一致 MVCC 快照！）"
            )
            print(
                f"  [{iso_level:<15}] 事务 1 第 1 次读 = {first_read} -> 事务 2 提交改为 80 -> "
                f"事务 1 第 2 次读 = {second_read} | {phenomenon}"
            )
        finally:
            tx1.close()
            tx2.close()


# ==============================================================================
# 模式 B：零 Python 第三方依赖兜底 —— 编排两个真实容器内 psql 并发连接执行完全相同 SQL！
# ==============================================================================


def _run_psql(sql: str) -> str:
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
        "-At",
        "-U",
        "pyexpert",
        "-d",
        "tx_lab",
    ]
    res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or "psql 执行失败")
    return res.stdout.strip()


def run_docker_psql_demos() -> None:
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请在仓库根目录执行。")

    # 实验 1：无锁并发超卖至 -1
    section("实验 1（触目惊心）：无锁“先查后改” —— 双连接同时抢最后 1 件库存，超卖至 -1！")
    _run_psql(SCHEMA_SQL)
    naive_sql = """
    BEGIN;
    DO $$
    DECLARE v_stock INT;
    BEGIN
        SELECT stock INTO v_stock FROM flash_products WHERE id = 1;
        RAISE NOTICE '读到库存 stock = %', v_stock;
        PERFORM pg_sleep(0.35);
        IF v_stock >= 1 THEN
            UPDATE flash_products SET stock = stock - 1 WHERE id = 1;
            RAISE NOTICE '抢购成功！(扣减了 1 件)';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", naive_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", naive_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终库存 stock = {final_state}  <-- [严重事故！仅 1 件库存卖出了 2 件，跌穿为 -1！]")

    # 实验 2：悲观行锁 SELECT ... FOR UPDATE
    section("实验 2（解法一：悲观行锁）：SELECT ... FOR UPDATE 排队串行扣减，彻底零超卖！")
    _run_psql(SCHEMA_SQL)
    pess_sql = """
    BEGIN;
    DO $$
    DECLARE v_stock INT;
    BEGIN
        SELECT stock INTO v_stock FROM flash_products WHERE id = 1 FOR UPDATE;
        RAISE NOTICE '拿到行锁，看到最新库存 stock = %', v_stock;
        IF v_stock >= 1 THEN
            PERFORM pg_sleep(0.35);
            UPDATE flash_products SET stock = stock - 1 WHERE id = 1;
            RAISE NOTICE '抢购成功并即将释放行锁！';
        ELSE
            RAISE NOTICE '看到 stock=0，优雅失败（无超卖）。';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", pess_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", pess_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终库存 stock = {final_state}（精准为 0，1 胜 1 败，绝对零超卖！）")

    # 实验 3：乐观锁版本号 CAS
    section("实验 3（解法二：乐观锁 CAS）：不加读锁，靠 WHERE version = old_ver 原子比对防超卖！")
    _run_psql(SCHEMA_SQL)
    opt_sql = """
    BEGIN;
    DO $$
    DECLARE
        v_stock INT;
        v_ver   INT;
        v_rows  INT;
    BEGIN
        SELECT stock, version INTO v_stock, v_ver FROM flash_products WHERE id = 1;
        RAISE NOTICE '无锁读到 stock = %, version = %', v_stock, v_ver;
        PERFORM pg_sleep(0.35);
        UPDATE flash_products
        SET stock = stock - 1, version = version + 1
        WHERE id = 1 AND version = v_ver AND stock >= 1;
        GET DIAGNOSTICS v_rows = ROW_COUNT;
        IF v_rows = 1 THEN
            RAISE NOTICE 'CAS 更新成功（rowcount=1，版本号升至 %）！', v_ver + 1;
        ELSE
            RAISE NOTICE '乐观锁冲突失败（rowcount=0，数据已被他人抢先改写）！';
        END IF;
    END $$;
    COMMIT;
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_run_psql_with_notices, "买家 A", opt_sql)
        f2 = pool.submit(_run_psql_with_notices, "买家 B", opt_sql)
        print(f1.result())
        print(f2.result())
    final_state = _run_psql("SELECT stock || ', version=' || version FROM flash_products WHERE id = 1;")
    print(f"  >>> 数据库最终状态：stock = {final_state}（精准防超卖！）")

    # 实验 4：MVCC 快照对比（READ COMMITTED vs REPEATABLE READ）
    section("实验 4（L3 底层透视）：PostgreSQL READ COMMITTED vs REPEATABLE READ MVCC 行为对比")
    for iso_level in ("READ COMMITTED", "REPEATABLE READ"):
        _run_psql(SCHEMA_SQL + "UPDATE flash_products SET stock = 100 WHERE id = 1;")
        tx1_sql = f"""
        BEGIN TRANSACTION ISOLATION LEVEL {iso_level};
        SELECT stock FROM flash_products WHERE id = 1;
        SELECT pg_sleep(0.5);
        SELECT stock FROM flash_products WHERE id = 1;
        COMMIT;
        """
        tx2_sql = """
        SELECT pg_sleep(0.2);
        UPDATE flash_products SET stock = 80 WHERE id = 1;
        """
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_run_psql, tx1_sql)
            f2 = pool.submit(_run_psql, tx2_sql)
            out1 = f1.result()
            f2.result()
        nums = [line for line in out1.splitlines() if line.isdigit()]
        first_read, second_read = int(nums[0]), int(nums[-1])
        phenomenon = (
            "发生【不可重复读】（每条语句取新快照）"
            if first_read != second_read
            else "实现【可重复读】（全程锁定事务启动瞬间的一致 MVCC 快照！）"
        )
        print(
            f"  [{iso_level:<15}] 事务 1 第 1 次读 = {first_read} -> 事务 2 提交改为 80 -> "
            f"事务 1 第 2 次读 = {second_read} | {phenomenon}"
        )


def _run_psql_with_notices(label: str, sql: str) -> str:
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
        "-q",
        "-U",
        "pyexpert",
        "-d",
        "tx_lab",
    ]
    res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
    lines = []
    for line in res.stderr.splitlines():
        if "NOTICE:" in line:
            msg = line.split("NOTICE:", 1)[1].strip()
            lines.append(f"  [{label}] {msg}")
    return "\n".join(lines) if lines else f"  [{label}] {res.stderr.strip()}"


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L04 并发超卖、悲观锁/乐观锁与 MVCC 实证")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument("--via-docker", action="store_true", help="强制使用容器内双 psql 会话执行")
    args = parser.parse_args()

    psycopg = None if args.via_docker else _try_import_psycopg()
    if psycopg is not None:
        print("[连接模式] 使用 psycopg v3 直连真实 Docker PostgreSQL 16")
        run_psycopg_demos(psycopg, args.dsn)
    else:
        print("[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）")
        run_docker_psql_demos()

    print("\n[全部 4 组并发一致性实证实验完成]")


if __name__ == "__main__":
    main()
