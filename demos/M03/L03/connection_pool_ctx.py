"""
M03-L03 核心 Demo 2：数据库连接池泄漏事故复现 vs 上下文管理器自动兜底归还

业务背景：
  生产环境的数据库连接是极其昂贵的有限资源（连接池通常只有几十个槽位）。
  本 Demo 模拟一个只有 3 个连接槽位的微型连接池（MiniConnectionPool）：
  1. 事故复现（不用 with）：手写 acquire / release，业务中途抛异常跳过 release -> 仅 3 次报错就彻底耗尽连接池，
     第 4 个完全正常的请求也无法获得连接，整个后端服务雪崩假死！
  2. 工业正解 A（类上下文管理器）：用 __enter__ / __exit__ 封装租约，即使频繁报错也 100% 自动归还连接！
  3. 工业正解 B（@contextmanager 事务边界）：同时管理“借还连接”与“成功自动 COMMIT / 异常自动 ROLLBACK”。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L03\\connection_pool_ctx.py
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import TracebackType


class PoolExhaustedError(RuntimeError):
    """连接池耗尽异常：所有槽位都被占满且未归还，新请求彻底卡死！"""


class QueryExecutionError(RuntimeError):
    """模拟 SQL 执行中途报错（如唯一键冲突、网络超时）。"""


@dataclass
class FakeDBConnection:
    """模拟一条底层数据库连接，记录事务提交与回滚次数。"""

    conn_id: str
    in_transaction: bool = False
    commits: int = 0
    rollbacks: int = 0
    executed_sqls: list[str] = field(default_factory=list)

    def begin(self) -> None:
        self.in_transaction = True

    def execute(self, sql: str) -> None:
        self.executed_sqls.append(sql)
        if "BAD_SQL" in sql:
            raise QueryExecutionError(f"[{self.conn_id}] SQL 语法/约束错误: {sql}")

    def commit(self) -> None:
        if self.in_transaction:
            self.commits += 1
            self.in_transaction = False

    def rollback(self) -> None:
        if self.in_transaction:
            self.rollbacks += 1
            self.in_transaction = False


class PooledConnectionLease:
    """方式 A：用类协议（__enter__ / __exit__）封装单次连接租约，离开 with 必归还。"""

    def __init__(self, pool: MiniConnectionPool) -> None:
        self._pool = pool
        self._conn: FakeDBConnection | None = None

    def __enter__(self) -> FakeDBConnection:
        self._conn = self._pool.acquire()
        return self._conn

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool:
        if self._conn is not None:
            self._pool.release(self._conn)
            self._conn = None
        return False  # 绝不吞掉业务异常，归还连接后继续向外抛出


class MiniConnectionPool:
    """只有 max_size 个槽位的微型数据库连接池。"""

    def __init__(self, max_size: int = 3) -> None:
        self.max_size = max_size
        self._idle: deque[FakeDBConnection] = deque(
            FakeDBConnection(conn_id=f"PG-CONN-{i}") for i in range(1, max_size + 1)
        )
        self._in_use: set[str] = set()

    @property
    def idle_count(self) -> int:
        return len(self._idle)

    @property
    def in_use_count(self) -> int:
        return len(self._in_use)

    def acquire(self) -> FakeDBConnection:
        if not self._idle:
            raise PoolExhaustedError(
                f"连接池已耗尽！(可用 0 / 总数 {self.max_size}，已泄漏占用的连接: {sorted(self._in_use)})"
            )
        conn = self._idle.popleft()
        self._in_use.add(conn.conn_id)
        return conn

    def release(self, conn: FakeDBConnection) -> None:
        if conn.conn_id not in self._in_use:
            raise ValueError(f"重复归还或非法连接: {conn.conn_id}")
        self._in_use.remove(conn.conn_id)
        self._idle.append(conn)

    def connection(self) -> PooledConnectionLease:
        """返回类实现的上下文管理器（用于 `with pool.connection() as conn:`）。"""
        return PooledConnectionLease(self)

    @contextmanager
    def transaction(self) -> Iterator[FakeDBConnection]:
        """
        方式 B：用 @contextmanager 同时托管“连接借还”+“事务提交/回滚”！
        - 正常离开 with 块 -> 自动 commit()
        - 中途抛出任意异常 -> 自动 rollback() 并原样 re-raise
        - 无论成功或失败 -> finally 中 100% release() 归还连接给连接池！
        """
        conn = self.acquire()
        try:
            conn.begin()
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            self.release(conn)


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


# ==============================================================================
# 实验 1：事故复现 —— 不用 with，中途异常导致连接池 3 个槽位全部泄漏死锁！
# ==============================================================================
def demo_connection_leak_disaster() -> None:
    section("实验 1（线上事故复现）：不用 with 时，3 次异常直接打穿连接池！")

    pool = MiniConnectionPool(max_size=3)

    def naive_handle_request(order_id: int, sql: str) -> None:
        conn = pool.acquire()
        # ❌ 致命写法：若下面这行抛异常，pool.release(conn) 根本执行不到！
        conn.execute(sql)
        pool.release(conn)

    for order_id in range(1, 4):
        try:
            naive_handle_request(order_id, f"INSERT BAD_SQL order={order_id}")
        except QueryExecutionError as err:
            print(
                f"  [请求 #{order_id} 报错] {err} | "
                f"当前池状态: 可用={pool.idle_count}, 占用中={pool.in_use_count}"
            )

    # 第 4 个完全正常的查询进来：连接池已经彻底枯竭！
    try:
        naive_handle_request(4, "SELECT * FROM products WHERE id = 1")
    except PoolExhaustedError as err:
        print(f"\n  [请求 #4 彻底瘫痪！] 哪怕 SQL 完全合法，也直接炸裂 -> {err}")
        assert pool.idle_count == 0
        assert pool.in_use_count == 3
    else:
        raise AssertionError("预期应触发 PoolExhaustedError")


# ==============================================================================
# 实验 2：类上下文管理器修复 —— 报错 6 次依然 0 泄漏，正常请求稳如泰山！
# ==============================================================================
def demo_safe_pool_with_class_ctx() -> None:
    section("实验 2（方式 A - 类协议修复）：with pool.connection() 零连接泄漏")

    pool = MiniConnectionPool(max_size=3)
    sql_batch = [
        "INSERT BAD_SQL #1",
        "SELECT 1",
        "INSERT BAD_SQL #2",
        "INSERT BAD_SQL #3",
        "INSERT BAD_SQL #4",
        "SELECT 2",
    ]

    succeeded = 0
    failed = 0
    for idx, sql in enumerate(sql_batch, start=1):
        try:
            with pool.connection() as conn:
                conn.execute(sql)
                succeeded += 1
        except QueryExecutionError:
            failed += 1
        print(
            f"  [请求 #{idx}] sql={sql:<20} | "
            f"处理后池状态: 可用={pool.idle_count}/{pool.max_size}, 占用中={pool.in_use_count}"
        )

    assert succeeded == 2 and failed == 4
    assert pool.idle_count == 3 and pool.in_use_count == 0
    print("  结论：经历 4 次中途异常，连接池依然 3/3 满血健康，0 连接泄漏！")


# ==============================================================================
# 实验 3：@contextmanager 事务边界 —— 自动 COMMIT / ROLLBACK + 必归还连接
# ==============================================================================
def demo_transaction_contextmanager() -> None:
    section("实验 3（方式 B - @contextmanager）：自动事务提交/回滚 + 连接归还")

    pool = MiniConnectionPool(max_size=3)

    # 场景 1：正常下单 -> 自动 COMMIT + 归还连接
    with pool.transaction() as conn1:
        conn1.execute("UPDATE inventory SET stock = stock - 1 WHERE sku = 'SKU-1'")
        conn1.execute("INSERT INTO orders VALUES ('ORD-100')")
    print(
        f"  [正常下单后] {conn1.conn_id}: commits={conn1.commits}, "
        f"rollbacks={conn1.rollbacks}, 池可用={pool.idle_count}/{pool.max_size}"
    )
    assert conn1.commits == 1 and conn1.rollbacks == 0 and pool.idle_count == 3

    # 场景 2：扣完库存写订单时报错 -> 自动 ROLLBACK + 归还连接 + 原样抛异常
    failed_conn: FakeDBConnection | None = None
    try:
        with pool.transaction() as conn2:
            failed_conn = conn2
            conn2.execute("UPDATE inventory SET stock = stock - 1 WHERE sku = 'SKU-2'")
            conn2.execute("INSERT BAD_SQL duplicate_order")
    except QueryExecutionError as err:
        print(f"  [异常下单捕获] {err}")

    assert failed_conn is not None
    print(
        f"  [异常回滚后] {failed_conn.conn_id}: commits={failed_conn.commits}, "
        f"rollbacks={failed_conn.rollbacks}, 池可用={pool.idle_count}/{pool.max_size}"
    )
    assert failed_conn.commits == 0 and failed_conn.rollbacks == 1 and pool.idle_count == 3


def main() -> None:
    demo_connection_leak_disaster()
    demo_safe_pool_with_class_ctx()
    demo_transaction_contextmanager()
    print("\n[OK] Demo 2 全部连接池与事务上下文实验通过！")


if __name__ == "__main__":
    main()
