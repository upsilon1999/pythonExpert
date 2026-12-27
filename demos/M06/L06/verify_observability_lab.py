r"""M06-L06 实验室自动验真脚本：一秒揪出慢请求真凶（Prometheus P99 + Jaeger Span 瀑布图实证）。

路径：demos/M06/L06/verify_observability_lab.py
运行命令（Windows 11 PowerShell）：
    cd E:\workspace\pythonExpert\demos\M06\L06
    docker compose up -d --build --wait
    python .\verify_observability_lab.py
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

APP_URL = "http://127.0.0.1:18086"
PROM_URL = "http://127.0.0.1:19096"
JAEGER_URL = "http://127.0.0.1:16687"


def http_get(url: str) -> tuple[int, dict[str, str], str]:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, headers, resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        headers = {k.lower(): v for k, v in err.headers.items()}
        return err.code, headers, err.read().decode("utf-8")


def query_promql(expr: str) -> list[dict[str, Any]]:
    qs = urllib.parse.urlencode({"query": expr})
    code, _, body = http_get(f"{PROM_URL}/api/v1/query?{qs}")
    assert code == 200, f"Prometheus API 异常：{code} {body}"
    data = json.loads(body)
    assert data["status"] == "success", f"PromQL 查询失败：{data}"
    return data["data"]["result"]


def main() -> int:
    print("=" * 76)
    print("[阶段 1] 模拟真实线上流量：15 次正常请求 + 5 次慢查询注入 + 2 次 500 故障")
    print("=" * 76)

    slow_trace_ids: list[str] = []

    # 1. 发送不同 item_id 的正常请求（顺带验证防高基数：全部聚合到 /api/items/{item_id}！）
    for item_id in range(1001, 1016):
        code, headers, _ = http_get(f"{APP_URL}/api/items/{item_id}?slow_db=0")
        assert code == 200
    print("  -> 15 次正常请求已完成（item_id=1001..1015，全部 HTTP 200）")

    # 2. 发送 5 次注入隐蔽慢查询请求，并记录响应头 X-Trace-ID
    for item_id in range(2001, 2006):
        code, headers, body = http_get(f"{APP_URL}/api/items/{item_id}?slow_db=1")
        assert code == 200
        trace_id = headers.get("x-trace-id", "-")
        slow_trace_ids.append(trace_id)
        print(f"  -> 慢查询请求 item_id={item_id} | HTTP {code} | X-Trace-ID={trace_id}")

    # 3. 发送 2 次下游 500 故障请求
    for item_id in (3001, 3002):
        code, headers, _ = http_get(f"{APP_URL}/api/items/{item_id}?fail=1")
        assert code == 500
        print(f"  -> 故障请求   item_id={item_id} | HTTP {code} | X-Trace-ID={headers.get('x-trace-id', '-')}")

    print("\n" + "=" * 76)
    print("[阶段 2] 校验 /metrics 防高基数（Cardinality Protection）与 Prometheus P99 飙升")
    print("=" * 76)
    code, _, raw_metrics = http_get(f"{APP_URL}/metrics")
    assert code == 200
    assert 'route="/api/items/{item_id}"' in raw_metrics, "未聚合到路由模板！"
    assert 'route="/api/items/1001"' not in raw_metrics, "检测到高基数原始路径泄露！"
    print("  ✅ /metrics 路由标签已收敛为低基数模板 route=\"/api/items/{item_id}\"（防内存爆炸！）")

    # 等待 Prometheus 完成至少 2 轮抓取（scrape_interval=3s）与 Jaeger BatchSpanProcessor 刷新
    print("  -> 等待 5 秒让 Prometheus 完成抓取、Jaeger 完成 Span 落盘...")
    time.sleep(5)

    req_totals = query_promql('sum by (route, status_code) (lab_http_requests_total{route="/api/items/{item_id}"})')
    print("  -> Prometheus 累计请求分布（Traffic & Errors）：")
    for row in req_totals:
        print(f"     route={row['metric']['route']} status={row['metric']['status_code']} -> count={row['value'][1]}")

    p99_res = query_promql(
        'histogram_quantile(0.99, sum by (le) (lab_http_request_duration_seconds_bucket{route="/api/items/{item_id}"}))'
    )
    p50_res = query_promql(
        'histogram_quantile(0.50, sum by (le) (lab_http_request_duration_seconds_bucket{route="/api/items/{item_id}"}))'
    )
    p50_ms = float(p50_res[0]["value"][1]) * 1000
    p99_ms = float(p99_res[0]["value"][1]) * 1000
    print(f"  -> Prometheus Histogram 实测分位数：P50 = {p50_ms:.1f} ms | P99 = {p99_ms:.1f} ms（长尾飙升！）")
    assert p99_ms > 250.0, f"期望 P99 > 250ms，实际 {p99_ms:.1f}ms"

    print("\n" + "=" * 76)
    print("[阶段 3] 查询 Jaeger 分布式链路 API：按 Trace-ID 一秒揪出慢查询真凶！")
    print("=" * 76)
    target_trace_id = slow_trace_ids[-1]
    code, _, jaeger_body = http_get(f"{JAEGER_URL}/api/traces/{target_trace_id}")
    assert code == 200, f"Jaeger 未查到 Trace {target_trace_id}：{code}"
    trace_data = json.loads(jaeger_body)["data"][0]
    spans = sorted(trace_data["spans"], key=lambda s: s["startTime"])
    print(f"  -> 命中完整链路 TraceID = {target_trace_id}（共 {len(spans)} 个 Span 瀑布段）：")
    found_culprit = False
    for sp in spans:
        dur_ms = sp["duration"] / 1000.0
        op = sp["operationName"]
        tags = {t["key"]: t["value"] for t in sp.get("tags", [])}
        marker = "  <-- 🔥 慢查询真凶！" if "slow" in op and dur_ms > 300 else ""
        if marker:
            found_culprit = True
        extra = f" | scan={tags['db.scan_type']}" if "db.scan_type" in tags else ""
        print(f"     • {op:<40} 耗时 {dur_ms:>6.2f} ms{extra}{marker}")

    assert found_culprit, "未在 Jaeger 瀑布图中找到耗时 >300ms 的慢查询子 Span！"
    print("\n✅ [全部通过] Metrics (P50/P99) + Logs (trace_id) + Tracing (Jaeger 瀑布图) 三大支柱全链路验通！")
    print(f"   浏览器直达 Jaeger UI 查看可视化瀑布图：{JAEGER_URL}/trace/{target_trace_id}")
    print(f"   浏览器直达 Prometheus UI：{PROM_URL}")
    print("   浏览器直达 Grafana UI：http://127.0.0.1:13006 (admin / admin)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
