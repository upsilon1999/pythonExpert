# 文件路径：demos/M04/L06/cache_aside_demo.py
"""
M04-L06 核心 L2 Demo：PG 16 + Redis 7 组合实证 —— Cache-Aside 命中率观测、防穿透与写删策略

实验设计（4 个层层递进的真实缓存架构实证）：
  1. 实验 1（Cache-Aside 旁路缓存读：1,000 次热点查询将 DB 回源骤降 98%+！）：
     模拟电商 80/20 热点流量（90% 请求集中在 5 个爆款商品，10% 落在其余 15 个长尾商品），
     发 1,000 次查询，精准对比：无缓存（1,000 次直打 PG）vs Cache-Aside（仅回源 ~20 次，命中率 ~98%！）。
  2. 实验 2（Cache-Aside 写策略：为什么是“先更新 DB，再删除缓存”而不是“更新缓存”？）：
     修改商品价格后先提交 PostgreSQL，再 `UNLINK` 删除对应 Redis 缓存 Key，
     下次读取自动按需懒加载最新价格，既不浪费算力为无人访问的冷数据回写缓存，又大幅降低并发脏数据风险！
  3. 实验 3（缓存穿透攻击复现与双重防线：前置合法性校验 + 空值哨兵 `__NULL__` 短 TTL）：
     模拟恶意爬虫狂刷 200 次不存在的 ID（含负数 `-99` 与越界正数 `999999`）：
     - 无防护版：200 次查询全部穿透 Redis 狠砸 PostgreSQL（DB 回源 200 次！）；
     - 防护版  ：负数被前置校验 0 DB 消耗直接拦截；不存在的正数写入空值哨兵 `__NULL__`（30s 短 TTL），
                 剩余 100 次穿透请求 DB 回源从 100 次压至仅 **1 次**！
  4. 实验 4（基础缓存预热 + 随机抖动 TTL 防集体同时过期）：
     展示给热点商品批量预热缓存时，如何用 `base_ttl + random.randint(0, jitter)` 错开过期时间！

驱动兼容说明：
  - 优先使用官方 `psycopg` + `redis` 包直连本节 Docker PG 16 (15436) 与 Redis 7 (16386)；
  - 若尚未安装第三方包，自动降级为容器内 `psql` + 纯标准库 RESP2 客户端直连同一组真实容器，零依赖可跑！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动 PG 16 + Redis 7：
      docker compose -f .\\demos\\M04\\L06\\docker-compose.yml up -d
  运行全部 4 组实验：
      python .\\demos\\M04\\L06\\cache_aside_demo.py
"""

from __future__ import annotations

import argparse
import json
import random
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PG_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15436/cache_lab"
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 16386
COMPOSE_FILE = Path("demos") / "M04" / "L06" / "docker-compose.yml"

# 空值哨兵常量：专门用来把“数据库里确实不存在”也短暂缓存在 Redis 中，拦截缓存穿透！
NULL_SENTINEL = "__NULL__"


def section(title: str) -> None:
    print(f"\n{'=' * 76}")
    print(f" {title}")
    print("=" * 76)


# ==============================================================================
# 轻量适配层：统一封装 PostgreSQL 与 Redis（支持官方驱动或零依赖容器直连）
# ==============================================================================


class MiniResp:
    """极简纯标准库 RESP2 TCP 客户端（兜底模式使用）。"""

    def __init__(self, host: str, port: int) -> None:
        self._sock = socket.create_connection((host, port), timeout=3.0)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    def execute(self, *args: object) -> Any:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for a in args:
            b = str(a).encode("utf-8")
            parts.append(f"${len(b)}\r\n".encode("ascii"))
            parts.append(b + b"\r\n")
        self._sock.sendall(b"".join(parts))
        return self._read()

    def _read(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接已断开")
        prefix, payload = line[:1], line[1:-2]
        if prefix == b"+":
            return payload.decode("utf-8")
        if prefix == b":":
            return int(payload)
        if prefix == b"-":
            raise RuntimeError(payload.decode("utf-8"))
        if prefix == b"$":
            n = int(payload)
            if n == -1:
                return None
            data = self._reader.read(n)
            self._reader.read(2)
            return data.decode("utf-8")
        raise RuntimeError(f"未知 RESP 前缀: {prefix!r}")


class CacheAdapter:
    """统一 Redis 读写删接口。"""

    def __init__(self, host: str, port: int) -> None:
        try:
            import redis  # type: ignore[import-not-found]

            self._redis: Any = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=3.0)
            self._redis.ping()
            self._raw: MiniResp | None = None
            self.driver = "redis-py"
        except ImportError:
            self._redis = None
            self._raw = MiniResp(host, port)
            assert self._raw.execute("PING") == "PONG"
            self.driver = "stdlib-RESP2"

    def get(self, key: str) -> str | None:
        if self._redis is not None:
            return self._redis.get(key)
        assert self._raw is not None
        return self._raw.execute("GET", key)

    def set(self, key: str, value: str, *, ex: int) -> None:
        if self._redis is not None:
            self._redis.set(key, value, ex=ex)
        else:
            assert self._raw is not None
            self._raw.execute("SET", key, value, "EX", ex)

    def unlink(self, *keys: str) -> None:
        if not keys:
            return
        if self._redis is not None:
            self._redis.unlink(*keys)
        else:
            assert self._raw is not None
            self._raw.execute("UNLINK", *keys)

    def ttl(self, key: str) -> int:
        if self._redis is not None:
            return int(self._redis.ttl(key))
        assert self._raw is not None
        return int(self._raw.execute("TTL", key))

    def close(self) -> None:
        if self._redis is not None:
            self._redis.close()
        elif self._raw is not None:
            self._raw.close()


class PostgresAdapter:
    """统一 PostgreSQL 16 商品库读写接口（自动统计真实 DB 回源查询次数！）。"""

    def __init__(self, dsn: str) -> None:
        self.db_read_count = 0
        try:
            import psycopg  # type: ignore[import-not-found]

            self._conn: Any = psycopg.connect(dsn, autocommit=True)
            self.driver = "psycopg-v3"
        except ImportError:
            self._conn = None
            self.driver = "docker-psql"

    def _exec_psql(self, sql: str) -> str:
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
            "-F",
            "|",
            "-U",
            "pyexpert",
            "-d",
            "cache_lab",
        ]
        res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        return res.stdout.strip()

    def init_products(self) -> None:
        ddl = """
        DROP TABLE IF EXISTS cache_products CASCADE;
        CREATE TABLE cache_products (
            id    INTEGER PRIMARY KEY,
            name  VARCHAR(80)    NOT NULL,
            price NUMERIC(10, 2) NOT NULL
        );
        INSERT INTO cache_products (id, name, price)
        SELECT g, '精选商品 #' || g, ROUND((99 + g * 15.5)::numeric, 2)
        FROM generate_series(1, 20) AS g;
        """
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(ddl)
        else:
            self._exec_psql(ddl)
        self.db_read_count = 0

    def get_product(self, product_id: int) -> dict[str, Any] | None:
        """每次真正回源查 PostgreSQL 时，db_read_count 严格 +1！"""
        self.db_read_count += 1
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute("SELECT id, name, price::text FROM cache_products WHERE id = %s", (product_id,))
                row = cur.fetchone()
                return {"id": int(row[0]), "name": str(row[1]), "price": str(row[2])} if row else None
        out = self._exec_psql(
            f"SELECT id, name, price::text FROM cache_products WHERE id = {int(product_id)};"
        )
        if not out:
            return None
        pid, name, price = out.splitlines()[0].split("|", 2)
        return {"id": int(pid), "name": name, "price": price}

    def update_price(self, product_id: int, new_price: str) -> None:
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute("UPDATE cache_products SET price = %s WHERE id = %s", (new_price, product_id))
        else:
            self._exec_psql(
                f"UPDATE cache_products SET price = {float(new_price):.2f} WHERE id = {int(product_id)};"
            )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


# ==============================================================================
# 核心工业界标准：Cache-Aside（旁路缓存）服务实现
# ==============================================================================


@dataclass(slots=True)
class CacheStats:
    total_requests: int = 0
    cache_hits: int = 0
    null_cache_hits: int = 0
    rejected_invalid: int = 0

    @property
    def hit_rate(self) -> float:
        return (self.cache_hits / self.total_requests * 100.0) if self.total_requests else 0.0


class ProductCacheAsideService:
    """标准旁路缓存（Cache-Aside）读写封装，带防穿透与随机抖动 TTL。"""

    def __init__(self, db: PostgresAdapter, cache: CacheAdapter, *, base_ttl: int = 300, jitter_sec: int = 60) -> None:
        self._db = db
        self._cache = cache
        self._base_ttl = base_ttl
        self._jitter_sec = jitter_sec
        self.stats = CacheStats()

    @staticmethod
    def _key(product_id: int) -> str:
        return f"demo:product:{product_id}"

    def _ttl_with_jitter(self) -> int:
        # 在基础 TTL 上叠加随机抖动，避免成千上万热点 Key 在同一秒集体过期引发雪崩！
        return self._base_ttl + random.randint(0, self._jitter_sec)

    def get_product(
        self,
        product_id: int,
        *,
        enable_validation: bool = True,
        enable_null_cache: bool = True,
    ) -> dict[str, Any] | None:
        """
        标准 Cache-Aside 读路径：
          1. 前置合法性校验（拦掉负数/超范围非法 ID）；
          2. 查 Redis 缓存 -> 命中普通 JSON 直接返回；命中空值哨兵 `__NULL__` 直接返回 None；
          3. 未命中 -> 回源查 PostgreSQL；
          4. DB 查到则回写 Redis（带随机 TTL）；DB 也没查到则写入短 TTL 空值哨兵防穿透！
        """
        self.stats.total_requests += 1

        # 防线 1：前置参数合法性校验（0 成本挡掉明显非法请求！）
        if enable_validation and product_id <= 0:
            self.stats.rejected_invalid += 1
            return None

        key = self._key(product_id)
        cached = self._cache.get(key)
        if cached is not None:
            self.stats.cache_hits += 1
            if cached == NULL_SENTINEL:
                self.stats.null_cache_hits += 1
                return None
            return json.loads(cached)

        # 缓存未命中，回源查询 PostgreSQL
        record = self._db.get_product(product_id)
        if record is not None:
            self._cache.set(key, json.dumps(record, ensure_ascii=False), ex=self._ttl_with_jitter())
            return record

        # 防线 2：DB 也查无此人 -> 缓存空值哨兵 `__NULL__`（短 TTL=30s），挡住后续穿透轰炸！
        if enable_null_cache:
            self._cache.set(key, NULL_SENTINEL, ex=30)
        return None

    def update_product_price(self, product_id: int, new_price: str) -> None:
        """
        标准 Cache-Aside 写路径铁律：
          先更新数据库（保证权威数据源落盘成功），再删除缓存（UNLINK，让下次读按需重建最新值）！
        """
        self._db.update_price(product_id, new_price)
        self._cache.unlink(self._key(product_id))

    def warmup_hot_products(self, hot_ids: list[int]) -> list[tuple[int, int]]:
        """上线或大促前主动预热热点 Key，并各自赋予带随机抖动的错峰 TTL。"""
        result: list[tuple[int, int]] = []
        for pid in hot_ids:
            record = self._db.get_product(pid)
            if record is not None:
                ttl = self._ttl_with_jitter()
                self._cache.set(self._key(pid), json.dumps(record, ensure_ascii=False), ex=ttl)
                result.append((pid, ttl))
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L06 Cache-Aside 缓存命中率与防穿透实证")
    parser.add_argument("--requests", type=int, default=1000, help="实验 1 模拟查询总次数（默认 1000）")
    args = parser.parse_args()

    try:
        cache = CacheAdapter(REDIS_HOST, REDIS_PORT)
        db = PostgresAdapter(PG_DSN)
        db.init_products()
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接本节 PG 16 / Redis 7（{exc}）。\n"
            "请先启动容器：docker compose -f .\\demos\\M04\\L06\\docker-compose.yml up -d"
        ) from exc

    print(f"[环境就绪] PostgreSQL 驱动 = {db.driver} | Redis 驱动 = {cache.driver}")
    random.seed(2026)

    try:
        # 清理历史测试 Key
        cache.unlink(*(f"demo:product:{i}" for i in range(-10, 30)), "demo:product:999999")

        # ======================================================================
        # 实验 1：1,000 次热点查询观测 Cache-Aside 命中率与 DB 回源减压幅度
        # ======================================================================
        section(f"实验 1（Cache-Aside 读）：{args.requests:,} 次 90/10 热点商品查询 —— DB 回源减压 98%！")
        svc = ProductCacheAsideService(db, cache, base_ttl=300, jitter_sec=60)

        # 构造真实热点流量：90% 集中在爆款商品 1~5，10% 散布在 6~20
        traffic = [
            random.randint(1, 5) if random.random() < 0.90 else random.randint(6, 20)
            for _ in range(args.requests)
        ]

        t0 = time.perf_counter()
        for pid in traffic:
            prod = svc.get_product(pid)
            assert prod is not None
        elapsed_ms = (time.perf_counter() - t0) * 1000

        db_saved_pct = (1 - db.db_read_count / args.requests) * 100.0
        print(f"  总请求数        ：{svc.stats.total_requests:>6,} 次")
        print(f"  Redis 缓存命中数：{svc.stats.cache_hits:>6,} 次（命中率 = {svc.stats.hit_rate:.1f}%）")
        print(f"  实际回源 PG 次数：{db.db_read_count:>6,} 次（相比无缓存 1,000 次，DB 压力直降 {db_saved_pct:.1f}%！）")
        print(f"  1,000 次总耗时  ：{elapsed_ms:.2f} ms")

        # ======================================================================
        # 实验 2：Cache-Aside 写策略（先更新 DB，再删缓存）
        # ======================================================================
        section("实验 2（Cache-Aside 写）：更新商品 #1 价格 -> 先改 PG，再删 Redis，下次读自动刷新！")
        before = svc.get_product(1)
        print(f"  [改价前读缓存] 商品 #1 = {before}")
        db.db_read_count = 0
        svc.update_product_price(1, "888.00")
        print("  [执行改价写]   已更新 PostgreSQL 价格为 888.00，并 UNLINK 删除 demo:product:1 缓存！")
        after = svc.get_product(1)
        print(f"  [改价后首次读] 商品 #1 = {after}（自动回源 DB={db.db_read_count} 次并重建最新缓存！）")

        # ======================================================================
        # 实验 3：缓存穿透攻击复现 vs 双重防线（前置校验 + 空值哨兵）
        # ======================================================================
        section("实验 3（防缓存穿透）：恶意爬虫狂刷 200 次不存在 ID（-99 与 999999）攻防对比！")
        attack_ids = [-99] * 100 + [999999] * 100

        # 对照组：关闭前置校验与空值缓存
        cache.unlink("demo:product:-99", "demo:product:999999")
        db.db_read_count = 0
        unprotected = ProductCacheAsideService(db, cache)
        for pid in attack_ids:
            assert unprotected.get_product(pid, enable_validation=False, enable_null_cache=False) is None
        print(f"  [❌ 无防护对照组] 200 次恶意穿透请求 -> 实际穿透击中 PostgreSQL = {db.db_read_count} 次（100% 打穿！）")

        # 实验组：开启前置合法性校验 + 空值哨兵 __NULL__ (TTL=30s)
        cache.unlink("demo:product:-99", "demo:product:999999")
        db.db_read_count = 0
        protected = ProductCacheAsideService(db, cache)
        for pid in attack_ids:
            assert protected.get_product(pid, enable_validation=True, enable_null_cache=True) is None
        print(
            f"  [✅ 双重防线实验组] 200 次恶意穿透请求 -> "
            f"前置校验拦掉 {protected.stats.rejected_invalid} 次负数 | "
            f"空值哨兵挡住 {protected.stats.null_cache_hits} 次越界查 | "
            f"实际落到 PostgreSQL 仅 {db.db_read_count} 次！"
        )

        # ======================================================================
        # 实验 4：热点缓存预热 + 错峰随机 TTL 防雪崩
        # ======================================================================
        section("实验 4（大促前预热 + 错峰 TTL）：批量预热爆款 #1~#5，每个 Key 过期时间自动错开！")
        cache.unlink(*(f"demo:product:{i}" for i in range(1, 6)))
        warmed = svc.warmup_hot_products([1, 2, 3, 4, 5])
        for pid, assigned_ttl in warmed:
            print(f"  预热成功：demo:product:{pid} | 分配错峰 TTL = {assigned_ttl} s（300s 基础 + 随机抖动）")

        # 清理本实验 Key
        cache.unlink(*(f"demo:product:{i}" for i in range(1, 21)), "demo:product:999999")
    finally:
        cache.close()
        db.close()

    print("\n[全部 4 组 Cache-Aside 与缓存防穿透实验完成]")


if __name__ == "__main__":
    main()
