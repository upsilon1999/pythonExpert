# 文件路径：demos/M04/L04/deadlock_lab.py
"""
M04-L04 核心 L3 Demo 2：交叉加锁制造 PostgreSQL 真实死锁（DeadlockDetected）与有序加锁根治方案

实验设计（2 组直击并发灵魂的真实 PostgreSQL 16 实证）：
  1. 实验 1（死锁复现 -> 真实触发 `SQLSTATE 40P01: deadlock detected`）：
     账户 #1（Alice，余额 1000）与账户 #2（Bob，余额 1000）同时互相转账：
     - 事务 A（Alice -> Bob 转 100）：先锁 #1，停 0.25s，再请求锁 #2；
     - 事务 B（Bob -> Alice 转 200）：先锁 #2，停 0.25s，再请求锁 #1；
     双方互不相让陷入循环等待！约 500ms（deadlock_timeout）后，PostgreSQL 死锁检测器精准介入，
     强行回滚其中一方并抛出 `DeadlockDetected`（SQLSTATE 40P01），另一方解除阻塞顺利提交！
  2. 实验 2（死锁根治铁律：按资源主键 ID 升序统一加锁顺序）：
     无论谁给谁转账，所有事务永远先锁 `min(from_id, to_id)`（#1），再锁 `max(from_id, to_id)`（#2）！
     彻底打破“循环等待”必要条件，双并发转账 0 死锁，最终余额精确守恒（Alice=1100, Bob=900, 总额=2000）！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 PostgreSQL 16：
      docker compose -f .\\demos\\M04\\L04\\docker-compose.yml up -d
  运行死锁复现与规避实验：
      python .\\demos\\M04\\L04\\deadlock_lab.py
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
DROP TABLE IF EXISTS bank_accounts CASCADE;
CREATE TABLE bank_accounts (
    id      INTEGER PRIMARY KEY,
    owner   VARCHAR(40)    NOT NULL,
    balance NUMERIC(10, 2) NOT NULL CHECK (balance >= 0)
);
INSERT INTO bank_accounts (id, owner, balance) VALUES
    (1, 'Alice', 1000.00),
    (2, 'Bob',   1000.00);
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
# 模式 A：生产标准 psycopg v3 实现
# ==============================================================================


def run_psycopg_deadlock_lab(psycopg: Any, dsn: str) -> None:
    def reset_accounts() -> None:
        with psycopg.connect(dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)

    def read_balances() -> list[tuple[int, str, str]]:
        with psycopg.connect(dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, owner, balance::text FROM bank_accounts ORDER BY id")
                return [(int(r[0]), str(r[1]), str(r[2])) for r in cur.fetchall()]

    # 实验 1：交叉加锁 -> 必现真实死锁！
    section("实验 1（制造真实死锁）：Tx A 锁 #1->#2 与 Tx B 锁 #2->#1 交叉等待触发 DeadlockDetected！")
    reset_accounts()
    barrier = threading.Barrier(2)

    def unsafe_transfer(name: str, from_id: int, to_id: int, amount: float) -> str:
        with psycopg.connect(dsn) as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT balance FROM bank_accounts WHERE id = %s FOR UPDATE", (from_id,))
                    print(f"  [{name}] 已锁住转出账户 #{from_id}")
                    barrier.wait()  # 确保双方都已拿住第一把锁，再同时去抢对方的锁！
                    cur.execute("SELECT balance FROM bank_accounts WHERE id = %s FOR UPDATE", (to_id,))
                    cur.execute("UPDATE bank_accounts SET balance = balance - %s WHERE id = %s", (amount, from_id))
                    cur.execute("UPDATE bank_accounts SET balance = balance + %s WHERE id = %s", (amount, to_id))
                conn.commit()
                return f"  [{name}] 幸运逃生！转账 {amount:.0f} 元提交成功。"
            except psycopg.errors.DeadlockDetected as exc:
                conn.rollback()
                first_line = str(exc).splitlines()[0]
                return f"  [{name}] 触发 PostgreSQL 真实死锁并自动回滚 -> DeadlockDetected: {first_line}"

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(unsafe_transfer, "事务 A (Alice->Bob)", 1, 2, 100.0)
        f2 = pool.submit(unsafe_transfer, "事务 B (Bob->Alice)", 2, 1, 200.0)
        print(f1.result())
        print(f2.result())
    print(f"  >>> 死锁检测与仲裁耗时：{(time.perf_counter() - t0) * 1000:.0f} ms | 当前余额：{read_balances()}")

    # 实验 2：统一按主键 ID 升序加锁 -> 彻底根治死锁！
    section("实验 2（根治死锁铁律）：所有事务统一按主键 ID 升序（先 #1 后 #2）加锁，零死锁！")
    reset_accounts()
    start_gate = threading.Barrier(2)

    def safe_transfer(name: str, from_id: int, to_id: int, amount: float) -> str:
        # 铁律：永远按固定全局顺序（主键升序）依次加锁，彻底消灭循环等待环！
        first_lock, second_lock = sorted((from_id, to_id))
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                start_gate.wait()
                cur.execute(
                    "SELECT id, balance FROM bank_accounts WHERE id IN (%s, %s) ORDER BY id ASC FOR UPDATE",
                    (first_lock, second_lock),
                )
                cur.execute("UPDATE bank_accounts SET balance = balance - %s WHERE id = %s", (amount, from_id))
                cur.execute("UPDATE bank_accounts SET balance = balance + %s WHERE id = %s", (amount, to_id))
            conn.commit()
        return f"  [{name}] 按升序锁 (#{first_lock} -> #{second_lock}) 转账 {amount:.0f} 元成功！"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(safe_transfer, "事务 A (Alice->Bob)", 1, 2, 100.0)
        f2 = pool.submit(safe_transfer, "事务 B (Bob->Alice)", 2, 1, 200.0)
        print(f1.result())
        print(f2.result())
    print(f"  >>> 最终账户余额（Alice 应为 1100.00，Bob 应为 900.00，总额守恒 2000.00）：{read_balances()}")


# ==============================================================================
# 模式 B：零 Python 第三方依赖兜底 —— 容器内双 psql 会话触发真实 PostgreSQL 死锁！
# ==============================================================================


def _run_psql(sql: str) -> tuple[int, str, str]:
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
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def run_docker_psql_deadlock_lab() -> None:
    if not COMPOSE_FILE.exists():
        raise SystemExit(f"[错误] 未找到 {COMPOSE_FILE}，请在仓库根目录执行。")

    # 实验 1：交叉加锁 -> 真实触发 PostgreSQL ERROR: deadlock detected
    section("实验 1（制造真实死锁）：Tx A 锁 #1->#2 与 Tx B 锁 #2->#1 交叉等待触发 DeadlockDetected！")
    _run_psql(SCHEMA_SQL)

    def run_unsafe(name: str, from_id: int, to_id: int, amount: int) -> str:
        sql = f"""
        BEGIN;
        SELECT balance FROM bank_accounts WHERE id = {from_id} FOR UPDATE;
        SELECT pg_sleep(0.3);
        SELECT balance FROM bank_accounts WHERE id = {to_id} FOR UPDATE;
        UPDATE bank_accounts SET balance = balance - {amount} WHERE id = {from_id};
        UPDATE bank_accounts SET balance = balance + {amount} WHERE id = {to_id};
        COMMIT;
        """
        rc, _, err = _run_psql(sql)
        if rc == 0:
            return f"  [{name}] 幸运逃生！转账 {amount} 元提交成功。"
        err_lines = [line.strip() for line in err.splitlines() if "ERROR:" in line or "DETAIL:" in line]
        return f"  [{name}] 触发 PostgreSQL 真实死锁并自动回滚 ->\n      " + "\n      ".join(err_lines)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_unsafe, "事务 A (Alice->Bob)", 1, 2, 100)
        f2 = pool.submit(run_unsafe, "事务 B (Bob->Alice)", 2, 1, 200)
        print(f1.result())
        print(f2.result())
    _, balances, _ = _run_psql("SELECT id || ':' || owner || '=' || balance FROM bank_accounts ORDER BY id;")
    print(f"  >>> 死锁检测与仲裁耗时：{(time.perf_counter() - t0) * 1000:.0f} ms | 当前余额：{balances.splitlines()}")

    # 实验 2：统一按主键升序加锁 -> 零死锁
    section("实验 2（根治死锁铁律）：所有事务统一按主键 ID 升序（先 #1 后 #2）加锁，零死锁！")
    _run_psql(SCHEMA_SQL)

    def run_safe(name: str, from_id: int, to_id: int, amount: int) -> str:
        first_id, second_id = sorted((from_id, to_id))
        sql = f"""
        BEGIN;
        SELECT id, balance FROM bank_accounts WHERE id IN ({first_id}, {second_id}) ORDER BY id ASC FOR UPDATE;
        SELECT pg_sleep(0.15);
        UPDATE bank_accounts SET balance = balance - {amount} WHERE id = {from_id};
        UPDATE bank_accounts SET balance = balance + {amount} WHERE id = {to_id};
        COMMIT;
        """
        rc, _, err = _run_psql(sql)
        if rc == 0:
            return f"  [{name}] 按升序锁 (#{first_id} -> #{second_id}) 转账 {amount} 元成功！"
        return f"  [{name}] 意外失败：{err}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_safe, "事务 A (Alice->Bob)", 1, 2, 100)
        f2 = pool.submit(run_safe, "事务 B (Bob->Alice)", 2, 1, 200)
        print(f1.result())
        print(f2.result())
    _, balances, _ = _run_psql("SELECT id || ':' || owner || '=' || balance FROM bank_accounts ORDER BY id;")
    print(f"  >>> 最终账户余额（Alice=1100.00, Bob=900.00，总额守恒 2000.00）：{balances.splitlines()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L04 PostgreSQL 真实死锁制造与有序加锁规避实验")
    parser.add_argument("--dsn", default=DEFAULT_DSN, help=f"PostgreSQL 连接串（默认 {DEFAULT_DSN}）")
    parser.add_argument("--via-docker", action="store_true", help="强制使用容器内双 psql 会话执行")
    args = parser.parse_args()

    psycopg = None if args.via_docker else _try_import_psycopg()
    if psycopg is not None:
        print("[连接模式] 使用 psycopg v3 直连真实 Docker PostgreSQL 16")
        run_psycopg_deadlock_lab(psycopg, args.dsn)
    else:
        print("[连接模式] 使用 Docker PG 16 双并发 psql 会话执行（零第三方依赖）")
        run_docker_psql_deadlock_lab()

    print("\n[全部 2 组死锁复现与规避实验完成]")


if __name__ == "__main__":
    main()
