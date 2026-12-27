r"""M06-L05 实验室自动验证脚本：Nginx 轮询负载均衡 + Gzip 压缩实测 + 节点宕机无感故障转移。

路径：demos/M06/L05/verify_lb_and_failover.py
运行前请先启动实验室容器：
    cd E:\workspace\pythonExpert\demos\M06\L05
    docker compose up -d --build --wait
    python .\verify_lb_and_failover.py --mode lb
    docker compose stop api-1
    python .\verify_lb_and_failover.py --mode failover
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import urllib.request
from collections import Counter

BASE_URL = "http://127.0.0.1:18085"


def fetch_json(path: str, accept_gzip: bool = False) -> tuple[int, dict[str, str], bytes, dict]:
    headers = {"Accept-Encoding": "gzip"} if accept_gzip else {"Accept-Encoding": "identity"}
    req = urllib.request.Request(f"{BASE_URL}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw_bytes = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        decoded = (
            gzip.decompress(raw_bytes)
            if resp_headers.get("content-encoding") == "gzip"
            else raw_bytes
        )
        return resp.status, resp_headers, raw_bytes, json.loads(decoded.decode("utf-8"))


def run_lb_and_gzip_check(requests_count: int) -> None:
    print("=" * 72)
    print(f"[实验 1] 验证 Nginx 双副本轮询负载均衡与非 root 安全用户（共 {requests_count} 次请求）")
    print("=" * 72)

    counter: Counter[str] = Counter()
    pids: set[tuple[str, int]] = set()
    os_users: set[str] = set()

    for idx in range(1, requests_count + 1):
        code, headers, _, data = fetch_json("/whoami")
        assert code == 200, f"期望 200，实际 {code}"
        instance = data["instance"]
        counter[instance] += 1
        pids.add((instance, data["pid"]))
        os_users.add(f"{data['os_user']}(uid={data['uid']})")
        print(
            f"  请求 #{idx:02d} -> HTTP {code} | instance={instance:<5} "
            f"| pid={data['pid']:<3} | user={data['os_user']} "
            f"| X-Upstream-Addr={headers.get('x-upstream-addr', '-')}"
        )

    print(f"\n  -> 流量分布统计：{dict(counter)}")
    print(f"  -> 观测到的运行用户：{sorted(os_users)}（安全基线：必须为非 root 的 appuser！）")
    print(f"  -> 观测到的多 Worker (instance, pid) 组合数：{len(pids)}")
    assert len(counter) >= 2, f"负载均衡未覆盖 2 个副本：{dict(counter)}"
    assert all("appuser" in u for u in os_users), f"检测到非预期的运行用户：{os_users}"

    print("\n" + "=" * 72)
    print("[实验 2] 验证 Nginx Gzip 压缩带宽收益（对比 identity vs gzip）")
    print("=" * 72)
    _, h_raw, raw_body, payload_raw = fetch_json("/large-json", accept_gzip=False)
    _, h_gz, gz_body, payload_gz = fetch_json("/large-json", accept_gzip=True)
    assert payload_raw["count"] == payload_gz["count"] == 150
    saving_pct = (1.0 - len(gz_body) / len(raw_body)) * 100.0
    print(f"  未压缩传输体积（identity）：{len(raw_body):>6} bytes | Content-Encoding={h_raw.get('content-encoding', 'none')}")
    print(f"  Gzip 压缩后体积（gzip）  ：{len(gz_body):>6} bytes | Content-Encoding={h_gz.get('content-encoding', 'none')}")
    print(f"  -> 带宽节省比例：{saving_pct:.1f}%！（Server 头：{h_gz.get('server', 'hidden')}，已隐藏版本号）")
    assert h_gz.get("content-encoding") == "gzip", "Gzip 未生效！"
    assert saving_pct > 70.0, f"压缩率过低：{saving_pct:.1f}%"
    print("\n✅ [通过] 双副本负载均衡 + 非 root 用户 + Gzip 压缩全项验证成功！")


def run_failover_check(requests_count: int) -> None:
    print("=" * 72)
    print(f"[实验 3] 验证单副本宕机后 Nginx 无感故障转移（共 {requests_count} 次请求）")
    print("=" * 72)

    counter: Counter[str] = Counter()
    errors = 0
    for idx in range(1, requests_count + 1):
        try:
            code, headers, _, data = fetch_json("/whoami")
            counter[data["instance"]] += 1
            print(
                f"  请求 #{idx:02d} -> HTTP {code} | instance={data['instance']:<5} "
                f"| X-Upstream-Addr={headers.get('x-upstream-addr', '-')}"
            )
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"  请求 #{idx:02d} -> ERROR: {exc}")

    print(f"\n  -> 故障期间结果：成功 {sum(counter.values())}/{requests_count}，失败 {errors}，节点分布 {dict(counter)}")
    assert errors == 0, f"故障转移期间出现 {errors} 次报错！"
    assert len(counter) == 1, f"期望全部流量切至存活单节点，实际：{dict(counter)}"
    print("✅ [通过] 单副本宕机期间客户端 0 报错，Nginx 自动摘除故障节点并无缝切流！")


def main() -> int:
    parser = argparse.ArgumentParser(description="M06-L05 Nginx 负载均衡与故障转移验证器")
    parser.add_argument("--mode", choices=["lb", "failover"], default="lb")
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()

    if args.mode == "lb":
        run_lb_and_gzip_check(args.count)
    else:
        run_failover_check(args.count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
