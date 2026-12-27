"""
P2 短链存储与缓存后端实现：
  1. InMemoryStorage / InMemoryCache：纯内存实现，供 pytest/unittest 毫秒级零依赖单测；
  2. PostgresStorage / RedisCache  ：真实 PostgreSQL 16 + Redis 7 后端（优先官方驱动，无驱动时自动容器直连兜底）。
"""

from __future__ import annotations

import socket
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from url_shortener.base62 import encode_base62
from url_shortener.protocols import ShortLinkRecord

# ==============================================================================
# 1. 纯内存后端（单元测试 & 离线演示专用）
# ==============================================================================


class InMemoryStorage:
    """模拟 PostgreSQL 持久层，精确计数每一次真实回源查询 db_read_count。"""

    def __init__(self) -> None:
        self._next_id = 1
        self._by_code: dict[str, ShortLinkRecord] = {}
        self.db_read_count = 0

    def find_active_by_hash(self, url_hash: str) -> ShortLinkRecord | None:
        now = datetime.now(UTC)
        for rec in self._by_code.values():
            if rec.url_hash == url_hash and rec.is_active:
                if rec.expires_at is None or rec.expires_at > now:
                    return rec
        return None

    def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
    ) -> ShortLinkRecord:
        new_id = self._next_id
        self._next_id += 1
        code = encode_base62(new_id)
        rec = ShortLinkRecord(
            id=new_id,
            short_code=code,
            original_url=original_url,
            url_hash=url_hash,
            is_active=True,
            expires_at=expires_at,
        )
        self._by_code[code] = rec
        return rec

    def get_by_code(self, short_code: str) -> ShortLinkRecord | None:
        self.db_read_count += 1
        return self._by_code.get(short_code)

    def deactivate(self, short_code: str) -> bool:
        rec = self._by_code.get(short_code)
        if rec is None:
            return False
        rec.is_active = False
        return True

    def list_recent_active(self, limit: int = 100) -> list[ShortLinkRecord]:
        active = [r for r in self._by_code.values() if r.is_active]
        return sorted(active, key=lambda r: r.id, reverse=True)[:limit]


class InMemoryCache:
    """模拟 Redis 缓存（支持 TTL 过期判定与 ZSet 排行榜）。"""

    def __init__(self) -> None:
        self._kv: dict[str, tuple[str, float]] = {}
        self._zsets: dict[str, dict[str, float]] = {}

    def get(self, key: str) -> str | None:
        item = self._kv.get(key)
        if item is None:
            return None
        val, expire_at = item
        if time.monotonic() >= expire_at:
            del self._kv[key]
            return None
        return val

    def set(self, key: str, value: str, *, ttl_sec: int) -> None:
        self._kv[key] = (value, time.monotonic() + ttl_sec)

    def delete(self, *keys: str) -> None:
        for k in keys:
            self._kv.pop(k, None)

    def zincrby(self, key: str, amount: float, member: str) -> float:
        board = self._zsets.setdefault(key, {})
        board[member] = board.get(member, 0.0) + amount
        return board[member]

    def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]:
        board = self._zsets.get(key, {})
        ordered = sorted(board.items(), key=lambda kv: (-kv[1], kv[0]))
        return ordered[start : end + 1]


# ==============================================================================
# 2. 真实 PostgreSQL 16 + Redis 7 后端（直连 projects/p2_url_shortener/docker-compose.yml）
# ==============================================================================


class _StdlibRespClient:
    """无 redis-py 时的纯标准库 RESP2 兜底客户端。"""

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
        if prefix == b"*":
            cnt = int(payload)
            return None if cnt == -1 else [self._read() for _ in range(cnt)]
        raise RuntimeError(f"未知 RESP 前缀: {prefix!r}")


class RedisCache:
    """真实 Redis 7 缓存后端。"""

    def __init__(self, host: str = "127.0.0.1", port: int = 16392) -> None:
        try:
            import redis  # type: ignore[import-not-found]

            self._redis: Any = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=3.0)
            self._redis.ping()
            self._raw: _StdlibRespClient | None = None
            self.driver = "redis-py"
        except ImportError:
            self._redis = None
            self._raw = _StdlibRespClient(host, port)
            assert self._raw.execute("PING") == "PONG"
            self.driver = "stdlib-RESP2"

    def get(self, key: str) -> str | None:
        if self._redis is not None:
            return self._redis.get(key)
        assert self._raw is not None
        return self._raw.execute("GET", key)

    def set(self, key: str, value: str, *, ttl_sec: int) -> None:
        if self._redis is not None:
            self._redis.set(key, value, ex=ttl_sec)
        else:
            assert self._raw is not None
            self._raw.execute("SET", key, value, "EX", ttl_sec)

    def delete(self, *keys: str) -> None:
        if not keys:
            return
        if self._redis is not None:
            self._redis.unlink(*keys)
        else:
            assert self._raw is not None
            self._raw.execute("UNLINK", *keys)

    def zincrby(self, key: str, amount: float, member: str) -> float:
        if self._redis is not None:
            return float(self._redis.zincrby(key, amount, member))
        assert self._raw is not None
        return float(self._raw.execute("ZINCRBY", key, amount, member))

    def zrevrange_withscores(self, key: str, start: int, end: int) -> list[tuple[str, float]]:
        if self._redis is not None:
            raw = self._redis.zrevrange(key, start, end, withscores=True)
            return [(str(m), float(s)) for m, s in raw]
        assert self._raw is not None
        raw = self._raw.execute("ZREVRANGE", key, start, end, "WITHSCORES") or []
        return [(str(raw[i]), float(raw[i + 1])) for i in range(0, len(raw), 2)]

    def close(self) -> None:
        if self._redis is not None:
            self._redis.close()
        elif self._raw is not None:
            self._raw.close()


class PostgresStorage:
    """真实 PostgreSQL 16 短链存储后端。"""

    def __init__(
        self,
        dsn: str = "postgresql://shortener:shortener_dev_pass@127.0.0.1:15442/shortener_db",
        compose_file: Path | None = None,
    ) -> None:
        self.db_read_count = 0
        self._compose_file = compose_file or (Path(__file__).resolve().parents[2] / "docker-compose.yml")
        try:
            import psycopg  # type: ignore[import-not-found]

            self._conn: Any = psycopg.connect(dsn, autocommit=True)
            self.driver = "psycopg-v3"
        except ImportError:
            self._conn = None
            self.driver = "docker-psql"

    def _psql(self, sql: str) -> str:
        cmd = [
            "docker",
            "compose",
            "-f",
            str(self._compose_file),
            "exec",
            "-T",
            "postgres",
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-F",
            "\t",
            "-U",
            "shortener",
            "-d",
            "shortener_db",
        ]
        res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        return res.stdout.strip()

    @staticmethod
    def _escape_sql_literal(text: str) -> str:
        return "'" + text.replace("'", "''") + "'"

    @staticmethod
    def _row_to_record(row: tuple[Any, ...]) -> ShortLinkRecord:
        exp = row[5]
        if isinstance(exp, str) and exp:
            expires_at: datetime | None = datetime.fromisoformat(exp.replace(" ", "T"))
        elif isinstance(exp, datetime):
            expires_at = exp
        else:
            expires_at = None
        is_active = row[4] in (True, "t", "true", "TRUE", "1")
        return ShortLinkRecord(
            id=int(row[0]),
            short_code=str(row[1]),
            original_url=str(row[2]),
            url_hash=str(row[3]),
            is_active=is_active,
            expires_at=expires_at,
            click_count=int(row[6]),
        )

    def ensure_schema(self) -> None:
        schema_path = Path(__file__).resolve().parents[2] / "sql" / "init_schema.sql"
        ddl = schema_path.read_text(encoding="utf-8")
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(ddl)
        else:
            self._psql(ddl)

    def find_active_by_hash(self, url_hash: str) -> ShortLinkRecord | None:
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, short_code, original_url, url_hash, is_active, expires_at, click_count
                    FROM short_links
                    WHERE url_hash = %s AND is_active = TRUE
                      AND (expires_at IS NULL OR expires_at > NOW())
                    ORDER BY id DESC LIMIT 1
                    """,
                    (url_hash,),
                )
                row = cur.fetchone()
                return self._row_to_record(row) if row else None
        out = self._psql(
            "SELECT id, short_code, original_url, url_hash, is_active, COALESCE(expires_at::text, ''), click_count "
            f"FROM short_links WHERE url_hash = {self._escape_sql_literal(url_hash)} "
            "AND is_active = TRUE AND (expires_at IS NULL OR expires_at > NOW()) "
            "ORDER BY id DESC LIMIT 1;"
        )
        return self._row_to_record(tuple(out.splitlines()[0].split("\t"))) if out else None

    def create_link(
        self,
        original_url: str,
        url_hash: str,
        *,
        expires_at: datetime | None = None,
    ) -> ShortLinkRecord:
        # 两步写入：先插入 <=16 字符临时占位短码拿到数据库唯一自增 ID，再按 Base62 编码回填（100% 零冲突！）
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO short_links (short_code, original_url, url_hash, expires_at)
                    VALUES ('_t' || left(md5(random()::text), 10), %s, %s, %s)
                    RETURNING id
                    """,
                    (original_url, url_hash, expires_at),
                )
                new_id = int(cur.fetchone()[0])
                code = encode_base62(new_id)
                cur.execute("UPDATE short_links SET short_code = %s WHERE id = %s", (code, new_id))
        else:
            exp_sql = "NULL" if expires_at is None else f"TIMESTAMPTZ {self._escape_sql_literal(expires_at.isoformat())}"
            new_id_str = self._psql(
                "INSERT INTO short_links (short_code, original_url, url_hash, expires_at) "
                f"VALUES ('_t' || left(md5(random()::text), 10), {self._escape_sql_literal(original_url)}, "
                f"{self._escape_sql_literal(url_hash)}, {exp_sql}) RETURNING id;"
            )
            new_id = int(new_id_str.splitlines()[0])
            code = encode_base62(new_id)
            self._psql(f"UPDATE short_links SET short_code = {self._escape_sql_literal(code)} WHERE id = {new_id};")

        return ShortLinkRecord(
            id=new_id,
            short_code=code,
            original_url=original_url,
            url_hash=url_hash,
            is_active=True,
            expires_at=expires_at,
            click_count=0,
        )

    def get_by_code(self, short_code: str) -> ShortLinkRecord | None:
        self.db_read_count += 1
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, short_code, original_url, url_hash, is_active, expires_at, click_count
                    FROM short_links WHERE short_code = %s
                    """,
                    (short_code,),
                )
                row = cur.fetchone()
                return self._row_to_record(row) if row else None
        out = self._psql(
            "SELECT id, short_code, original_url, url_hash, is_active, COALESCE(expires_at::text, ''), click_count "
            f"FROM short_links WHERE short_code = {self._escape_sql_literal(short_code)};"
        )
        return self._row_to_record(tuple(out.splitlines()[0].split("\t"))) if out else None

    def deactivate(self, short_code: str) -> bool:
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute("UPDATE short_links SET is_active = FALSE WHERE short_code = %s", (short_code,))
                return bool(cur.rowcount > 0)
        out = self._psql(
            f"UPDATE short_links SET is_active = FALSE WHERE short_code = {self._escape_sql_literal(short_code)} RETURNING id;"
        )
        return bool(out.strip())

    def list_recent_active(self, limit: int = 100) -> list[ShortLinkRecord]:
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, short_code, original_url, url_hash, is_active, expires_at, click_count
                    FROM short_links WHERE is_active = TRUE
                    ORDER BY id DESC LIMIT %s
                    """,
                    (limit,),
                )
                return [self._row_to_record(r) for r in cur.fetchall()]
        out = self._psql(
            "SELECT id, short_code, original_url, url_hash, is_active, COALESCE(expires_at::text, ''), click_count "
            f"FROM short_links WHERE is_active = TRUE ORDER BY id DESC LIMIT {int(limit)};"
        )
        if not out:
            return []
        return [self._row_to_record(tuple(line.split("\t"))) for line in out.splitlines() if line]

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
