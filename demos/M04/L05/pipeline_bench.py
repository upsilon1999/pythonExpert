# 文件路径：demos/M04/L05/pipeline_bench.py
"""
M04-L05 核心 L2 Demo 2：RTT 网络往返延迟杀手实测 —— 10,000 条逐条 SET vs Pipeline 批量加速

实验目的：
  Redis 单核每秒能处理 10 万+ 条命令，但为什么新手写 `for i in range(10000): r.set(...)`
  却慢得像蜗牛？
  真相不是 Redis 慢，而是你的循环白白等待了 **10,000 次网络往返延迟（RTT）**！
  使用 **Pipeline（管道批量发送）** 把每 1,000 条命令打包进一次 TCP 写入，仅需 **10 次往返**，
  吞吐瞬间暴涨数十倍！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 Redis 7：
      docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d
  运行 10,000 条 SET 基准对比测试：
      python .\\demos\\M04\\L05\\pipeline_bench.py
"""

from __future__ import annotations

import argparse
import socket
import time
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16385


class MiniRespPipelineClient:
    """内置纯标准库 RESP2 TCP 客户端（支持单发与真实 TCP 批量 Pipeline 发送）。"""

    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    @staticmethod
    def encode_cmd(*args: object) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for arg in args:
            raw = str(arg).encode("utf-8")
            parts.append(f"${len(raw)}\r\n".encode("ascii"))
            parts.append(raw + b"\r\n")
        return b"".join(parts)

    def read_one_reply(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接中断")
        prefix = line[:1]
        payload = line[1:-2]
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
        raise RuntimeError(f"未预期响应前缀: {prefix!r}")

    def send_single(self, *args: object) -> Any:
        self._sock.sendall(self.encode_cmd(*args))
        return self.read_one_reply()

    def send_pipeline_batch(self, commands: list[tuple[object, ...]]) -> list[Any]:
        # 核心秘密：把整批命令拼接成一个大字节块一次性 sendall()，只花 1 次网络往返 RTT！
        payload = b"".join(self.encode_cmd(*c) for c in commands)
        self._sock.sendall(payload)
        return [self.read_one_reply() for _ in range(len(commands))]


def bench_with_redis_py(host: str, port: int, total: int, batch_size: int) -> tuple[float, float]:
    import redis  # type: ignore[import-not-found]

    r = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=5.0)
    try:
        r.ping()

        # 模式 A：逐条同步发送（每次 SET 都苦等 1 次 RTT）
        t0 = time.perf_counter()
        for i in range(total):
            r.set(f"bench:serial:{i}", f"val-{i}", ex=60)
        serial_sec = time.perf_counter() - t0

        # 模式 B：Pipeline 批量打包（每 batch_size 条合并为 1 次网络往返！）
        # transaction=False 表示只做网络打包优化，不额外加 MULTI/EXEC 事务包裹，速度更快！
        t0 = time.perf_counter()
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            with r.pipeline(transaction=False) as pipe:
                for i in range(start, end):
                    pipe.set(f"bench:pipe:{i}", f"val-{i}", ex=60)
                pipe.execute()
        pipe_sec = time.perf_counter() - t0

        # 顺手用非阻塞 UNLINK 分批清理压测 Key，不给 Redis 留垃圾
        for prefix in ("bench:serial:", "bench:pipe:"):
            for start in range(0, total, batch_size):
                keys = [f"{prefix}{i}" for i in range(start, min(start + batch_size, total))]
                r.unlink(*keys)

        return serial_sec, pipe_sec
    finally:
        r.close()


def bench_with_raw_resp(host: str, port: int, total: int, batch_size: int) -> tuple[float, float]:
    client = MiniRespPipelineClient(host, port)
    try:
        assert client.send_single("PING") == "PONG"

        # 模式 A：逐条同步发送
        t0 = time.perf_counter()
        for i in range(total):
            client.send_single("SET", f"bench:serial:{i}", f"val-{i}", "EX", 60)
        serial_sec = time.perf_counter() - t0

        # 模式 B：Pipeline 批量打包发送
        t0 = time.perf_counter()
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            batch = [("SET", f"bench:pipe:{i}", f"val-{i}", "EX", 60) for i in range(start, end)]
            client.send_pipeline_batch(batch)
        pipe_sec = time.perf_counter() - t0

        # 非阻塞 UNLINK 批量清理
        for prefix in ("bench:serial:", "bench:pipe:"):
            for start in range(0, total, batch_size):
                keys = [f"{prefix}{i}" for i in range(start, min(start + batch_size, total))]
                client.send_single("UNLINK", *keys)

        return serial_sec, pipe_sec
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L05 Redis 逐条 SET vs Pipeline 批量加速压测")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--count", type=int, default=10_000, help="写入命令总数（默认 10,000）")
    parser.add_argument("--batch-size", type=int, default=1_000, help="Pipeline 每批打包命令数（默认 1,000）")
    parser.add_argument("--raw", action="store_true", help="强制使用内置原生 RESP2 客户端")
    args = parser.parse_args()

    use_redis_py = False
    if not args.raw:
        try:
            import redis  # noqa: F401  # type: ignore[import-not-found]

            use_redis_py = True
        except ImportError:
            use_redis_py = False

    driver_name = "redis-py 官方客户端" if use_redis_py else "内置 RESP2 原生 TCP 客户端（零第三方依赖）"
    print("=" * 74)
    print(f" Redis 7 吞吐对决：{args.count:,} 条 SET —— 逐条发送 vs Pipeline（每批 {args.batch_size:,} 条）")
    print(f" 目标服务：{args.host}:{args.port} | 驱动：{driver_name}")
    print("=" * 74)

    try:
        if use_redis_py:
            serial_sec, pipe_sec = bench_with_redis_py(args.host, args.port, args.count, args.batch_size)
        else:
            serial_sec, pipe_sec = bench_with_raw_resp(args.host, args.port, args.count, args.batch_size)
    except OSError as exc:
        raise SystemExit(
            f"[错误] 无法连接 Redis 7（{args.host}:{args.port} -> {exc}）。\n"
            "请先启动本节容器：docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d"
        ) from exc

    serial_ops = args.count / serial_sec
    pipe_ops = args.count / pipe_sec
    speedup = serial_sec / pipe_sec if pipe_sec > 0 else 0.0
    pipe_rtts = (args.count + args.batch_size - 1) // args.batch_size

    print(
        f"  [模式 A：逐条同步 SET]  网络往返 = {args.count:>6,} 次 | "
        f"总耗时 = {serial_sec * 1000:>8.2f} ms | 吞吐 = {serial_ops:>10,.0f} ops/s"
    )
    print(
        f"  [模式 B：Pipeline 批量] 网络往返 = {pipe_rtts:>6,} 次 | "
        f"总耗时 = {pipe_sec * 1000:>8.2f} ms | 吞吐 = {pipe_ops:>10,.0f} ops/s"
    )
    print(f"  >>> 本机实测结论：Pipeline 提速 {speedup:.1f}x（已自动 UNLINK 清理全部压测 Key）！")

    # 真实生产机房内网推演（假设 Web 服务器与 Redis 机房内网 RTT = 1 ms）
    lan_rtt_ms = 1.0
    print(
        f"  >>> 生产机房推演（假设内网 RTT = {lan_rtt_ms:.1f} ms）："
        f"{args.count:,} 条逐条发仅网络等待就需 {args.count * lan_rtt_ms / 1000:.1f} 秒，"
        f"而 Pipeline（{pipe_rtts} 批）仅需约 {pipe_rtts * lan_rtt_ms:.0f} 毫秒（差近千倍！）"
    )


if __name__ == "__main__":
    main()
