# 文件路径：demos/M04/L02/sql_injection_demo.py
"""
M04-L02 核心 L2 Demo：SQL 注入攻击复现、参数化查询免疫、白名单防动态列注入与连接池实测

实验设计（3 个递进式真实后端安全与性能实验）：
  1. 实验 1（高危漏洞复现）：
     使用 f-string 拼接 SQL 实现登录校验，黑客输入 `admin' -- ` 或 `' OR '1'='1' -- `，
     直接注释掉密码判断条件，在完全不知道密码的情况下以超级管理员（admin）身份绕过登录！
  2. 实验 2（工业界防线）：
     改用【参数化查询（Parameterized Query）】（PostgreSQL 占位符 `%s` / SQLite 占位符 `?`），
     使用完全相同的攻击载荷再次攻击——数据库将输入严格视为“纯数据字面量”，攻击 100% 彻底失效！
     并顺带演示动态排序字段（ORDER BY）不能用占位符时的【白名单校验】标准写法。
  3. 实验 3（连接池性能实证）：
     连续执行 100 次查询，对比“每次新建/关闭数据库连接”与“连接池（Connection Pool）复用连接”
     的耗时差距，直观理解为什么生产级后端绝不裸连数据库。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  推荐（连接本节 Docker 启动的 PostgreSQL 16，需先安装 psycopg[binary] 与 psycopg-pool）：
      python .\\demos\\M04\\L02\\sql_injection_demo.py
  强制指定使用标准库 SQLite 离线快速复现相同 SQL 注入与防御原理（零第三方依赖）：
      python .\\demos\\M04\\L02\\sql_injection_demo.py --backend sqlite
"""

from __future__ import annotations

import argparse
import queue
import sqlite3
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from typing import Any

# PostgreSQL 连接默认参数（与 demos/M04/L02/docker-compose.yml 完全对齐）
DEFAULT_PG_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15432/shop_lab"


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


# ------------------------------------------------------------------------------
# 后端适配器：优先使用真实 PostgreSQL 16 (psycopg v3 + psycopg_pool)，
# 若本机未安装 psycopg 或 Docker PG 未启动，则清晰提示并支持用内置 sqlite3 演示核心原理。
# ------------------------------------------------------------------------------


def _try_import_psycopg() -> tuple[Any | None, Any | None]:
    try:
        import psycopg  # type: ignore[import-not-found]
        from psycopg_pool import ConnectionPool  # type: ignore[import-not-found]

        return psycopg, ConnectionPool
    except ImportError:
        return None, None


def init_demo_table(conn: Any, is_postgres: bool) -> None:
    """准备干净的实验用账号表 demo_users（避免干扰业务表 users）。"""
    with closing(conn.cursor()) as cur:
        cur.execute("DROP TABLE IF EXISTS demo_users")
        if is_postgres:
            cur.execute(
                """
                CREATE TABLE demo_users (
                    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    username      VARCHAR(50)  NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    role          VARCHAR(20)  NOT NULL
                )
                """
            )
            cur.executemany(
                "INSERT INTO demo_users (username, password_hash, role) VALUES (%s, %s, %s)",
                [
                    ("alice", "alice_secret_hash", "customer"),
                    ("bob", "bob_secret_hash", "customer"),
                    ("admin", "ultra_strong_admin_hash_999", "admin"),
                ],
            )
        else:
            cur.execute(
                """
                CREATE TABLE demo_users (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    username      TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role          TEXT NOT NULL
                )
                """
            )
            cur.executemany(
                "INSERT INTO demo_users (username, password_hash, role) VALUES (?, ?, ?)",
                [
                    ("alice", "alice_secret_hash", "customer"),
                    ("bob", "bob_secret_hash", "customer"),
                    ("admin", "ultra_strong_admin_hash_999", "admin"),
                ],
            )
    conn.commit()


# ==============================================================================
# 实验 1（反面教材）：天真的 f-string 字符串拼接 SQL -> 致命 SQL 注入！
# ==============================================================================


def vulnerable_login(conn: Any, username: str, password: str) -> tuple[int, str, str] | None:
    """
    【绝对禁止写入生产代码！】
    错误根源：把不可信的用户输入直接拼进 SQL 字符串，导致用户输入里的单引号 ' 与注释符 --
    直接改写了原本的 SQL 语法树结构！
    """
    bad_sql = (
        "SELECT id, username, role FROM demo_users "
        f"WHERE username = '{username}' AND password_hash = '{password}'"
    )
    print(f"    [危险 SQL 实际执行] {bad_sql}")
    with closing(conn.cursor()) as cur:
        cur.execute(bad_sql)
        row = cur.fetchone()
    return tuple(row) if row else None


# ==============================================================================
# 实验 2（工业标准）：参数化查询（Parameterized Query）-> 100% 免疫 SQL 注入！
# ==============================================================================


def safe_login(
    conn: Any,
    username: str,
    password: str,
    *,
    is_postgres: bool,
) -> tuple[int, str, str] | None:
    """
    【工业界铁律】SQL 代码骨架与用户数据彻底分离：
      - PostgreSQL (psycopg) 使用 `%s` 作为参数占位符（不是 Python 字符串格式化！）
      - SQLite (sqlite3) 使用 `?` 作为参数占位符
    数据库先编译固定 SQL 语法树，再把 params 当成纯文本字面量代入，单引号和 -- 永远不可能变成 SQL 指令！
    """
    placeholder = "%s" if is_postgres else "?"
    safe_sql = (
        f"SELECT id, username, role FROM demo_users "
        f"WHERE username = {placeholder} AND password_hash = {placeholder}"
    )
    with closing(conn.cursor()) as cur:
        cur.execute(safe_sql, (username, password))
        row = cur.fetchone()
    return tuple(row) if row else None


# 动态排序字段无法用参数化占位符，必须用【严格白名单映射】防御注入！
ALLOWED_ORDER_COLUMNS: dict[str, str] = {
    "id": "id",
    "username": "username",
    "role": "role",
}
ALLOWED_ORDER_DIRS: dict[str, str] = {
    "asc": "ASC",
    "desc": "DESC",
}


def safe_list_users_sorted(conn: Any, sort_by: str, sort_dir: str) -> list[tuple[int, str, str]]:
    """演示 ORDER BY 动态字段的安全白名单写法。"""
    col = ALLOWED_ORDER_COLUMNS.get(sort_by.lower())
    direction = ALLOWED_ORDER_DIRS.get(sort_dir.lower())
    if col is None or direction is None:
        raise ValueError(f"拦截到非法排序参数：sort_by={sort_by!r}, sort_dir={sort_dir!r}")

    # 经过白名单查表得到的 col 与 direction 完全源自后端硬编码常量，绝不混入用户输入！
    sql = f"SELECT id, username, role FROM demo_users ORDER BY {col} {direction}"
    with closing(conn.cursor()) as cur:
        cur.execute(sql)
        return [tuple(r) for r in cur.fetchall()]


def run_injection_experiments(conn: Any, *, is_postgres: bool) -> None:
    section("实验 1（触目惊心）：字符串拼接 SQL 被万能密码直接攻破！")

    print("  [场景 A：正常用户输入错误密码]")
    res_normal = vulnerable_login(conn, "alice", "wrong_password")
    print(f"    登录结果：{res_normal}（符合预期：密码错，拒绝登录）")

    print("\n  [场景 B：黑客攻击载荷 1 -> 精准冒充管理员 admin' -- ]")
    # 末尾的 `-- ` 是 SQL 单行注释（注意 -- 后面带空格），直接把后面的 AND password_hash = ... 整段注释掉！
    payload_admin = "admin' -- "
    res_hack1 = vulnerable_login(conn, payload_admin, "随便瞎填的密码")
    print(f"    登录结果：{res_hack1}  <-- [严重事故！黑客零密码直接以 admin 管理员身份登录成功！]")

    print("\n  [场景 C：黑客攻击载荷 2 -> 恒真条件绕过 ' OR '1'='1' -- ]")
    payload_or = "' OR '1'='1' -- "
    res_hack2 = vulnerable_login(conn, payload_or, "xxx")
    print(f"    登录结果：{res_hack2}  <-- [严重事故！WHERE 条件恒为真，直接吐出表中第一条账号！]")

    section("实验 2（终极防线）：改用参数化查询 + 动态列白名单，攻击 100% 失效！")

    for name, payload in [("载荷 1 (admin' -- )", payload_admin), ("载荷 2 (' OR '1'='1' -- )", payload_or)]:
        res_safe = safe_login(conn, payload, "随便瞎填的密码", is_postgres=is_postgres)
        print(f"  [参数化查询拦截 {name}] 登录结果 = {res_safe}（安全！系统老实寻找字面用户名，查无此人）")

    res_ok = safe_login(conn, "admin", "ultra_strong_admin_hash_999", is_postgres=is_postgres)
    print(f"  [参数化查询正常登录 admin]      登录结果 = {res_ok}（合法凭据正常放行）")

    print("\n  [进阶防线：ORDER BY 动态排序字段白名单校验]")
    print(f"    合法请求 (username, desc) -> {safe_list_users_sorted(conn, 'username', 'desc')}")
    try:
        safe_list_users_sorted(conn, "id; DROP TABLE demo_users; --", "asc")
    except ValueError as exc:
        print(f"    恶意排序载荷已被白名单秒拒 -> {exc}")


# ==============================================================================
# 实验 3（工程必知）：每次裸建连接 vs 连接池（Connection Pool）性能对比
# ==============================================================================


class MiniSqlitePool:
    """仅用于离线 SQLite 模式的教学极简连接池，直观演示“预建 + 借出 + 归还”原理。"""

    def __init__(self, db_path: str, pool_size: int = 4) -> None:
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=pool_size)
        for _ in range(pool_size):
            self._pool.put(sqlite3.connect(db_path, check_same_thread=False))

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._pool.get()
        try:
            yield conn
        finally:
            self._pool.put(conn)

    def close(self) -> None:
        while not self._pool.empty():
            self._pool.get().close()


def run_pool_benchmark_postgres(psycopg: Any, pool_cls: Any, dsn: str, queries: int = 100) -> None:
    section(f"实验 3（PostgreSQL 16 实测）：裸建连接 vs 连接池执行 {queries} 次查询")

    # 模式 A：每次查询都重新建立 TCP + PG 认证 + 进程分配 + 断开
    t0 = time.perf_counter()
    for _ in range(queries):
        with psycopg.connect(dsn) as conn:
            with closing(conn.cursor()) as cur:
                cur.execute("SELECT id, username FROM demo_users WHERE username = %s", ("alice",))
                assert cur.fetchone() is not None
    raw_ms = (time.perf_counter() - t0) * 1000

    # 模式 B：使用工业级 psycopg_pool.ConnectionPool 复用已建立的长连接
    with pool_cls(conninfo=dsn, min_size=2, max_size=4, open=True) as pool:
        pool.wait()  # 等待连接池预热完成
        t0 = time.perf_counter()
        for _ in range(queries):
            with pool.connection() as conn:
                with closing(conn.cursor()) as cur:
                    cur.execute("SELECT id, username FROM demo_users WHERE username = %s", ("alice",))
                    assert cur.fetchone() is not None
        pool_ms = (time.perf_counter() - t0) * 1000

    speedup = raw_ms / pool_ms if pool_ms > 0 else 0.0
    print(f"  [模式 A：每次裸建 PG 连接] {queries} 次查询总耗时 = {raw_ms:>7.2f} ms（反复握手 + 认证 + 创建后端进程）")
    print(f"  [模式 B：ConnectionPool]   {queries} 次查询总耗时 = {pool_ms:>7.2f} ms（零新建开销，直接借用热连接！）")
    print(f"  >>> 实测结论：连接池提速约 {speedup:.1f}x，并避免高并发下瞬间打爆 PostgreSQL 的 max_connections 上限！")


def run_pool_benchmark_sqlite(db_path: str, queries: int = 200) -> None:
    section(f"实验 3（SQLite 离线模拟）：反复开关文件连接 vs 连接池复用执行 {queries} 次查询")

    t0 = time.perf_counter()
    for _ in range(queries):
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, username FROM demo_users WHERE username = ?", ("alice",))
            assert cur.fetchone() is not None
        finally:
            conn.close()
    raw_ms = (time.perf_counter() - t0) * 1000

    pool = MiniSqlitePool(db_path, pool_size=4)
    try:
        t0 = time.perf_counter()
        for _ in range(queries):
            with pool.connection() as conn:
                cur = conn.cursor()
                cur.execute("SELECT id, username FROM demo_users WHERE username = ?", ("alice",))
                assert cur.fetchone() is not None
        pool_ms = (time.perf_counter() - t0) * 1000
    finally:
        pool.close()

    speedup = raw_ms / pool_ms if pool_ms > 0 else 0.0
    print(f"  [模式 A：每次重新 connect] {queries} 次查询总耗时 = {raw_ms:>7.2f} ms")
    print(f"  [模式 B：连接池借用复用]   {queries} 次查询总耗时 = {pool_ms:>7.2f} ms")
    print(f"  >>> 实测结论：即使无网络开销也提速 {speedup:.1f}x；在真实 PostgreSQL（含 TCP 握手 + 认证）下提速更悬殊（通常 10x~50x）！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L02 SQL 注入攻击复现、参数化防御与连接池实测")
    parser.add_argument(
        "--backend",
        choices=["auto", "postgres", "sqlite"],
        default="auto",
        help="选择数据库引擎：auto（优先连 Docker PG，不可用时回退 SQLite）/ postgres / sqlite",
    )
    parser.add_argument(
        "--dsn",
        default=DEFAULT_PG_DSN,
        help=f"PostgreSQL 连接串（默认 {DEFAULT_PG_DSN}）",
    )
    parser.add_argument(
        "--queries",
        type=int,
        default=100,
        help="实验 3 连接池压测查询次数（默认 100）",
    )
    args = parser.parse_args()

    psycopg, pool_cls = _try_import_psycopg()
    use_postgres = False

    if args.backend in ("auto", "postgres"):
        if psycopg is not None and pool_cls is not None:
            try:
                with psycopg.connect(args.dsn, connect_timeout=3) as test_conn:
                    with closing(test_conn.cursor()) as cur:
                        cur.execute("SELECT version()")
                        pg_ver = cur.fetchone()[0].split(",")[0]
                use_postgres = True
                print(f"[数据库引擎] 已成功连接真实 Docker PostgreSQL -> {pg_ver}")
            except Exception as exc:
                if args.backend == "postgres":
                    raise SystemExit(
                        f"[错误] 无法连接 PostgreSQL（{exc}）。\n"
                        "请先运行：docker compose -f .\\demos\\M04\\L02\\docker-compose.yml up -d"
                    ) from exc
                print(f"[提示] 未检测到运行中的 Docker PostgreSQL（{exc}），自动切换至内置 SQLite 演示核心原理。")
        else:
            if args.backend == "postgres":
                raise SystemExit(
                    "[错误] 当前环境尚未安装 psycopg 驱动。\n"
                    '请先运行：pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"'
                )
            print(
                "[提示] 当前环境尚未安装 psycopg/psycopg-pool，自动切换至内置 SQLite 演示核心原理。\n"
                '       安装驱动后即可直连 Docker PG 16：pip install "psycopg[binary]>=3.2,<4.0" "psycopg-pool>=3.2,<4.0"'
            )

    if use_postgres:
        assert psycopg is not None and pool_cls is not None
        with psycopg.connect(args.dsn) as conn:
            init_demo_table(conn, is_postgres=True)
            run_injection_experiments(conn, is_postgres=True)
        run_pool_benchmark_postgres(psycopg, pool_cls, args.dsn, queries=args.queries)
    else:
        import os
        import tempfile

        tmp_fd, tmp_db = tempfile.mkstemp(prefix="m04_l02_demo_", suffix=".sqlite3")
        os.close(tmp_fd)
        try:
            conn = sqlite3.connect(tmp_db)
            try:
                init_demo_table(conn, is_postgres=False)
                run_injection_experiments(conn, is_postgres=False)
            finally:
                conn.close()
            run_pool_benchmark_sqlite(tmp_db, queries=max(args.queries, 200))
        finally:
            if os.path.exists(tmp_db):
                os.remove(tmp_db)

    print("\n[M04-L02 SQL 安全与连接池实证实验全部完成]")


if __name__ == "__main__":
    main()
