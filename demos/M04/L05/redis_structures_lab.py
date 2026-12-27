# 文件路径：demos/M04/L05/redis_structures_lab.py
"""
M04-L05 核心 L2 Demo 1：Redis 五大核心数据结构实战选型、TTL 过期与 ZSet 实时热榜

实验内容（直连真实 Docker Redis 7，覆盖 6 组高频后端场景）：
  1. String：原子阅读计数器（INCR/INCRBY） + 带过期时间的互斥防重（SET NX EX）与 TTL 观测；
  2. Hash  ：用户资料/购物车对象缓存（HSET/HINCRBY/HGETALL），单字段精准读写免整包序列化；
  3. List  ：最近浏览历史定长队列（LPUSH + LTRIM 0 2）与轻量任务消费（RPOP）；
  4. Set   ：标签自动去重（SADD） + 社交共同关注/推荐关注（SINTER 交集 / SDIFF 差集）；
  5. ZSet  ：短链服务 Top-5 实时点击排行榜（ZINCRBY + ZREVRANGE WITHSCORES + ZREVRANK）；
  6. 内存淘汰与持久化实证：实时查询 Redis 7 的 maxmemory-policy 与 appendonly 运行参数。

驱动兼容说明：
  - 若环境已安装官方 `redis` 包（`pip install "redis>=5.0,<6.0"`），优先使用 `redis-py`；
  - 若尚未安装，自动降级为内置极简纯标准库 RESP2 TCP 客户端直连同一台 Docker Redis 7，零阻力开箱运行！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节 Redis 7：
      docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d
  运行全部 6 组数据结构实验：
      python .\\demos\\M04\\L05\\redis_structures_lab.py
"""

from __future__ import annotations

import argparse
import socket
import time
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16385


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


# ------------------------------------------------------------------------------
# 极简 RESP2 协议客户端（仅在未安装 redis-py 时兜底启用，顺带呼应 M04-L01 文本协议！）
# ------------------------------------------------------------------------------


class MiniRespClient:
    """用 Python 原生 TCP socket 直接说 Redis RESP2 协议的极简客户端。"""

    def __init__(self, host: str, port: int, timeout: float = 3.0) -> None:
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    def _encode_cmd(self, *args: object) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for arg in args:
            raw = str(arg).encode("utf-8")
            parts.append(f"${len(raw)}\r\n".encode("ascii"))
            parts.append(raw + b"\r\n")
        return b"".join(parts)

    def _read_resp(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接已断开")
        prefix = line[:1]
        payload = line[1:-2]
        if prefix == b"+":
            return payload.decode("utf-8")
        if prefix == b"-":
            raise RuntimeError(f"Redis Error: {payload.decode('utf-8')}")
        if prefix == b":":
            return int(payload)
        if prefix == b"$":
            length = int(payload)
            if length == -1:
                return None
            data = self._reader.read(length)
            self._reader.read(2)  # 跳过末尾 \r\n
            return data.decode("utf-8")
        if prefix == b"*":
            count = int(payload)
            if count == -1:
                return None
            return [self._read_resp() for _ in range(count)]
        raise RuntimeError(f"未知 RESP 前缀: {prefix!r}")

    def execute_command(self, *args: object) -> Any:
        self._sock.sendall(self._encode_cmd(*args))
        return self._read_resp()


def _create_client(host: str, port: int, *, force_raw: bool = False) -> tuple[Any, str]:
    if not force_raw:
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=3.0)
            client.ping()
            return client, "redis-py 官方客户端"
        except ImportError:
            pass
    raw = MiniRespClient(host, port)
    assert raw.execute_command("PING") == "PONG"
    return raw, "内置 RESP2 原生 TCP 客户端（零第三方依赖）"


def cmd(client: Any, *args: object) -> Any:
    """统一执行单条 Redis 命令，屏蔽 redis-py 与兜底客户端的细微接口差异。"""
    return client.execute_command(*args)


def run_labs(client: Any) -> None:
    # 清理本实验命名空间下的历史测试 Key（切勿在生产环境用 FLUSHALL！）
    demo_keys = [
        "demo:pv:short:abc123",
        "demo:sms:code:13800138000",
        "demo:user:1001",
        "demo:recent:1001",
        "demo:tags:alice",
        "demo:tags:bob",
        "demo:rank:short_clicks",
    ]
    cmd(client, "UNLINK", *demo_keys)

    # ==========================================================================
    # 1. String：原子计数器 + 带 TTL 的互斥防重（SET NX EX）
    # ==========================================================================
    section("实验 1（String）：原子阅读计数（INCR）与带 TTL 的防重复发送（SET NX EX）")
    pv1 = cmd(client, "INCR", "demo:pv:short:abc123")
    pv2 = cmd(client, "INCRBY", "demo:pv:short:abc123", 9)
    print(f"  [原子计数] 第 1 次 INCR = {pv1} -> 再 INCRBY 9 = {pv2}（单线程原子执行，高并发绝不错账！）")

    # SET key value EX 2 NX：仅当 key 不存在时才写入，并设置 2 秒自动过期！
    first_set = cmd(client, "SET", "demo:sms:code:13800138000", "849201", "EX", 2, "NX")
    second_set = cmd(client, "SET", "demo:sms:code:13800138000", "999999", "EX", 2, "NX")
    ttl_now = cmd(client, "TTL", "demo:sms:code:13800138000")
    print(f"  [SET NX EX] 首次发验证码结果 = {first_set!r} | 2 秒内重复发送被拒 = {second_set!r} | 剩余 TTL = {ttl_now} s")

    print("  等待 2.2 秒观察自动过期...")
    time.sleep(2.2)
    after_expire = cmd(client, "GET", "demo:sms:code:13800138000")
    print(f"  [过期验证] 2.2 秒后再次 GET = {after_expire!r}（已自动失效清除！）")

    # ==========================================================================
    # 2. Hash：对象缓存（精准读写单个字段）
    # ==========================================================================
    section("实验 2（Hash）：用户会话与资料对象缓存 —— 精准改单个字段，无需整包重写！")
    cmd(
        client,
        "HSET",
        "demo:user:1001",
        "username",
        "alice",
        "tier",
        "VIP-黄金",
        "points",
        "1200",
    )
    new_points = cmd(client, "HINCRBY", "demo:user:1001", "points", 150)
    raw_hash = cmd(client, "HGETALL", "demo:user:1001")
    user_dict = raw_hash if isinstance(raw_hash, dict) else dict(zip(raw_hash[0::2], raw_hash[1::2], strict=True))
    print(f"  [单字段原子加积分] HINCRBY points +150 -> {new_points}")
    print(f"  [读取整个 Hash]    HGETALL demo:user:1001 -> {user_dict}")

    # ==========================================================================
    # 3. List：定长最近浏览历史（LPUSH + LTRIM）与 FIFO 队列
    # ==========================================================================
    section("实验 3（List）：用户最近浏览记录（只留最新 3 条）与轻量 FIFO 消费")
    for item in ["item:键盘", "item:鼠标", "item:显示器", "item:支架", "item:音响"]:
        cmd(client, "LPUSH", "demo:recent:1001", item)
        cmd(client, "LTRIM", "demo:recent:1001", 0, 2)  # 永远只保留最左边最新的 3 条！
    recent_3 = cmd(client, "LRANGE", "demo:recent:1001", 0, -1)
    popped = cmd(client, "RPOP", "demo:recent:1001")
    print(f"  [LPUSH + LTRIM] 连续浏览 5 件商品后，列表严格定长最新 3 件 -> {recent_3}")
    print(f"  [RPOP 队尾弹出] 取出最早进入的那一条 -> {popped!r}")

    # ==========================================================================
    # 4. Set：标签自动去重 + 共同关注（交集 SINTER）/ 推荐关注（差集 SDIFF）
    # ==========================================================================
    section("实验 4（Set）：兴趣标签去重与社交推荐（SINTER 交集 / SDIFF 差集）")
    cmd(client, "SADD", "demo:tags:alice", "Python", "PostgreSQL", "Redis", "Docker", "Python")
    cmd(client, "SADD", "demo:tags:bob", "Python", "Redis", "Go", "Kubernetes")
    alice_tags = sorted(cmd(client, "SMEMBERS", "demo:tags:alice"))
    common = sorted(cmd(client, "SINTER", "demo:tags:alice", "demo:tags:bob"))
    recommend_for_bob = sorted(cmd(client, "SDIFF", "demo:tags:alice", "demo:tags:bob"))
    print(f"  [自动去重] Alice 标签（重复加 Python 自动去重）-> {alice_tags}")
    print(f"  [SINTER 交集] Alice 与 Bob 共同兴趣 -> {common}")
    print(f"  [SDIFF  差集] Alice 有但 Bob 还没有（推荐给 Bob）-> {recommend_for_bob}")

    # ==========================================================================
    # 5. ZSet（核心亮点）：短链服务 Top-5 实时点击排行榜！
    # ==========================================================================
    section("实验 5（ZSet 核心实战）：短链服务 Top-5 实时点击热榜（为项目 2 铺路！）")
    clicks = [
        ("short:py312", 1580),
        ("short:pg16", 2430),
        ("short:redis7", 3120),
        ("short:fastapi", 4890),
        ("short:docker", 1920),
        ("short:k8s", 980),
    ]
    for code, count in clicks:
        cmd(client, "ZINCRBY", "demo:rank:short_clicks", count, code)

    # 模拟突然爆发一波流量：short:pg16 瞬间新增 3000 次点击，实时反超登顶！
    updated_score = cmd(client, "ZINCRBY", "demo:rank:short_clicks", 3000, "short:pg16")
    print(f"  [突发流量] short:pg16 新增 3000 次点击 -> 实时总点击 = {updated_score}")

    raw_top5 = cmd(client, "ZREVRANGE", "demo:rank:short_clicks", 0, 4, "WITHSCORES")
    if raw_top5 and isinstance(raw_top5[0], tuple):
        top5 = [(str(m), float(s)) for m, s in raw_top5]
    else:
        top5 = [(str(raw_top5[i]), float(raw_top5[i + 1])) for i in range(0, len(raw_top5), 2)]

    print("  [实时 Top-5 热榜（按点击量从高到低 O(log N + K) 秒级出榜）]：")
    for rank, (code, score) in enumerate(top5, start=1):
        print(f"    第 {rank} 名：{code:<16} | 点击量 = {int(score):,}")

    rank_pg = cmd(client, "ZREVRANK", "demo:rank:short_clicks", "short:pg16")
    print(f"  [ZREVRANK 查名次] short:pg16 当前实时排名 = 第 {int(rank_pg) + 1} 名（0-indexed 为 {rank_pg}）")

    # ==========================================================================
    # 6. 运行态内存淘汰策略与持久化配置体检
    # ==========================================================================
    section("实验 6（底层配置实证）：查看当前 Redis 7 的内存淘汰策略与 AOF 持久化开关")
    policy_res = cmd(client, "CONFIG", "GET", "maxmemory-policy")
    aof_res = cmd(client, "CONFIG", "GET", "appendonly")
    maxmem_res = cmd(client, "CONFIG", "GET", "maxmemory")

    def _extract_cfg(val: Any, key: str) -> str:
        if isinstance(val, dict):
            return str(val.get(key, val))
        return str(val[1]) if isinstance(val, list) and len(val) >= 2 else str(val)

    print(f"  maxmemory        = {_extract_cfg(maxmem_res, 'maxmemory')} bytes（64 MB 上限）")
    print(f"  maxmemory-policy = {_extract_cfg(policy_res, 'maxmemory-policy')}（内存满时淘汰最近最少使用的 Key）")
    print(f"  appendonly (AOF) = {_extract_cfg(aof_res, 'appendonly')}（已开启 AOF 追加日志持久化）")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L05 Redis 7 五大核心数据结构实战实验")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--raw", action="store_true", help="强制使用内置原生 RESP2 TCP 客户端")
    args = parser.parse_args()

    try:
        client, mode_name = _create_client(args.host, args.port, force_raw=args.raw)
    except OSError as exc:
        raise SystemExit(
            f"[错误] 无法连接 Redis 7（{args.host}:{args.port} -> {exc}）。\n"
            "请先启动本节容器：docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d"
        ) from exc

    print(f"[连接成功] 目标 Redis = {args.host}:{args.port} | 驱动 = {mode_name}")
    try:
        run_labs(client)
    finally:
        client.close()
    print("\n[全部 6 组 Redis 核心数据结构实验完成]")


if __name__ == "__main__":
    main()
