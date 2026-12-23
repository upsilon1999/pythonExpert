r"""M01-L04 容器端口映射与数据卷持久化对比验证脚本。

设计特点：
1. 仅使用 Python 标准库（socket / argparse / pathlib），无需额外安装第三方依赖。
2. 直接通过 TCP Socket 发送最简 Redis 文本协议（RESP），向两个容器写入/读取同一份数据：
   - 对照组 A（默认 127.0.0.1:16379）：未挂载数据卷的 redis_ephemeral 容器
   - 实验组 B（默认 127.0.0.1:16380）：挂载了命名卷的 redis_persistent 容器

运行方式（Windows 11 PowerShell，工作区根目录）：
    # 第 1 步：向两个容器写入相同数据并验证
    python .\demos\M01\L04\verify_container.py write

    # 第 2 步：销毁并重建容器（依次执行 down 与 up -d --wait）后，再次读取对比
    python .\demos\M01\L04\verify_container.py read
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
from dataclasses import dataclass
from pathlib import Path

DEMO_KEY = "pyexpert:m01_l04:message"
DEMO_VALUE = "Hello from Docker Volume! (持久化验证数据)"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_EPHEMERAL_PORT = 16379
DEFAULT_PERSISTENT_PORT = 16380
DEFAULT_PASSWORD = "pyexpert_demo_123"


@dataclass(frozen=True)
class RedisTarget:
    """表示一个待连接的 Redis 容器目标。"""

    label: str
    host: str
    port: int
    password: str


def load_dotenv_file(env_path: Path) -> dict[str, str]:
    """轻量读取同目录 .env 文件（不依赖第三方 python-dotenv 库）。"""
    result: dict[str, str] = {}
    if not env_path.is_file():
        return result

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def encode_resp_command(*args: str) -> bytes:
    """将命令参数编码为 Redis RESP 协议字节流。

    例如 ("PING",) -> b"*1\r\n$4\r\nPING\r\n"
    """
    parts = [f"*{len(args)}\r\n".encode("utf-8")]
    for arg in args:
        encoded = arg.encode("utf-8")
        parts.append(f"${len(encoded)}\r\n".encode("utf-8"))
        parts.append(encoded + b"\r\n")
    return b"".join(parts)


def read_resp_reply(sock: socket.socket) -> str | None:
    """解析最基础的 Redis RESP 单行/批量字符串响应。"""
    reader = sock.makefile("rb")
    try:
        header = reader.readline()
        if not header:
            raise ConnectionError("连接被对端提前关闭，未收到任何响应。")

        prefix = header[:1]
        body = header[1:].rstrip(b"\r\n")

        if prefix == b"+":
            return body.decode("utf-8")
        if prefix == b"-":
            raise RuntimeError(f"Redis 返回错误：{body.decode('utf-8')}")
        if prefix == b":":
            return body.decode("utf-8")
        if prefix == b"$":
            length = int(body)
            if length == -1:
                return None
            payload = reader.read(length)
            reader.read(2)  # 丢弃末尾的 \r\n
            return payload.decode("utf-8")

        raise RuntimeError(f"无法识别的 Redis 响应头：{header!r}")
    finally:
        reader.close()


def send_redis_commands(target: RedisTarget, commands: list[tuple[str, ...]]) -> list[str | None]:
    """建立一次 TCP 连接，依次执行认证与多条命令并返回结果列表。"""
    replies: list[str | None] = []
    with socket.create_connection((target.host, target.port), timeout=3.0) as sock:
        if target.password:
            sock.sendall(encode_resp_command("AUTH", target.password))
            auth_reply = read_resp_reply(sock)
            if auth_reply != "OK":
                raise RuntimeError(f"AUTH 认证失败：{auth_reply}")

        for cmd in commands:
            sock.sendall(encode_resp_command(*cmd))
            replies.append(read_resp_reply(sock))
    return replies


def build_targets() -> list[RedisTarget]:
    """合并 .env 与系统环境变量，生成两个待检测容器的目标配置。"""
    env_file = Path(__file__).resolve().parent / ".env"
    file_env = load_dotenv_file(env_file)

    def get_setting(name: str, default: str) -> str:
        return os.environ.get(name) or file_env.get(name) or default

    password = get_setting("REDIS_PASSWORD", DEFAULT_PASSWORD)
    ephemeral_port = int(get_setting("EPHEMERAL_PORT", str(DEFAULT_EPHEMERAL_PORT)))
    persistent_port = int(get_setting("PERSISTENT_PORT", str(DEFAULT_PERSISTENT_PORT)))

    return [
        RedisTarget(
            label="对照组 A（无数据卷 redis_ephemeral）",
            host=DEFAULT_HOST,
            port=ephemeral_port,
            password=password,
        ),
        RedisTarget(
            label="实验组 B（挂命名卷 redis_persistent）",
            host=DEFAULT_HOST,
            port=persistent_port,
            password=password,
        ),
    ]


def handle_write(targets: list[RedisTarget]) -> int:
    """向两个容器写入相同的测试数据，并立刻读回确认。"""
    print("=== [阶段 1] 向两个 Redis 容器写入测试数据 ===\n")
    all_ok = True

    for target in targets:
        print(f"-> 正在连接 {target.label} [{target.host}:{target.port}] ...")
        try:
            ping_reply, set_reply, get_reply = send_redis_commands(
                target,
                [
                    ("PING",),
                    ("SET", DEMO_KEY, DEMO_VALUE),
                    ("GET", DEMO_KEY),
                ],
            )
            print(f"   PING 响应 : {ping_reply}")
            print(f"   SET  响应 : {set_reply}")
            print(f"   GET  回读 : {get_reply}")
            print("   状态      : [OK] 写入并验证成功！\n")
        except (OSError, RuntimeError) as exc:
            all_ok = False
            print(f"   状态      : [FAIL] 连接或写入失败 -> {exc}")
            print("   排错提示  : 请确认 Docker Desktop 已启动，且已运行：")
            print("               docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d\n")

    if all_ok:
        print("下一步实验操作（模拟“销毁并重建容器”）：")
        print("  1. docker compose -f .\\demos\\M01\\L04\\docker-compose.yml down")
        print("  2. docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d --wait")
        print("  3. python .\\demos\\M01\\L04\\verify_container.py read")
        return 0
    return 1


def handle_read(targets: list[RedisTarget]) -> int:
    """在容器销毁重建后，从两个容器读取数据并对比持久化结果。"""
    print("=== [阶段 2] 容器重建后，读取数据对比持久化效果 ===\n")
    results: dict[str, str | None] = {}

    for target in targets:
        print(f"-> 正在检查 {target.label} [{target.host}:{target.port}] ...")
        try:
            ping_reply, value = send_redis_commands(
                target,
                [
                    ("PING",),
                    ("GET", DEMO_KEY),
                ],
            )
            results[target.label] = value
            print(f"   PING 响应 : {ping_reply}")
            if value is None:
                print("   GET  结果 : None（数据已彻底丢失！）\n")
            else:
                print(f"   GET  结果 : {value}（数据完好无损！）\n")
        except (OSError, RuntimeError) as exc:
            print(f"   状态      : [FAIL] 连接失败 -> {exc}\n")
            return 1

    print("=== 实验结论汇总 ===")
    ephemeral_val = results[targets[0].label]
    persistent_val = results[targets[1].label]

    if ephemeral_val is None and persistent_val == DEMO_VALUE:
        print("[验证通过] 完美复现预期现象：")
        print("  - 无卷容器（16379）：容器销毁重建后数据归零（容器默认是无状态的）。")
        print("  - 挂卷容器（16380）：数据安全保存在命名卷中，重建容器后完整保留！")
    elif ephemeral_val == DEMO_VALUE and persistent_val == DEMO_VALUE:
        print("[提示] 两个容器里的数据都还在，说明你还没有执行 down 销毁重建容器。")
        print("       请先运行 docker compose -f .\\demos\\M01\\L04\\docker-compose.yml down")
        print("       再运行   docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d --wait")
    else:
        print(f"[异常状态] 对照组={ephemeral_val!r}，实验组={persistent_val!r}")
        print("           如果是首次运行，请先执行 write 子命令写入测试数据。")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="M01-L04 Docker 端口映射与数据卷持久化对比验证工具"
    )
    parser.add_argument(
        "action",
        choices=["write", "read"],
        help="write: 向两个容器写入测试数据；read: 重建容器后读取并对比数据",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    # 兼容 Windows PowerShell 控制台 UTF-8 输出
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args(argv if argv is not None else sys.argv[1:])
    targets = build_targets()

    if args.action == "write":
        return handle_write(targets)
    return handle_read(targets)


if __name__ == "__main__":
    raise SystemExit(main())
