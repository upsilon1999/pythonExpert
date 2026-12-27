# 文件路径：demos/M04/L07/dlx_delay_demo.py
"""
M04-L07 核心 L3 Demo 2：TTL + 死信交换机（DLX）实现电商“超时未支付自动关单”延迟消息！

拓扑架构（真实电商 15 分钟超时关单的缩小版，默认演示 5 秒，支持 `--delay 10` 体验 10 秒）：
  生产者（下单成功）
    --> [order.delay.exchange] (direct)
    --> [order.delay.queue]（无人消费的“计时沙漏”，配 x-message-ttl 与 x-dead-letter-exchange）
    ---(等待 N 秒到期成为死信！)--->
    --> [order.dlx.exchange] (死信交换机 DLX)
    --> [order.close.queue]（真正的关单消费队列）
    --> 关单消费者（查 DB 若仍未支付 -> 关单 + 回滚库存 -> 手动 ACK！）

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 RabbitMQ 3：
      docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d
  运行 5 秒（或 10 秒）延迟关单实证：
      python .\\demos\\M04\\L07\\dlx_delay_demo.py --delay 5
"""

from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_AMQP_PORT = 5673
DEFAULT_HTTP_PORT = 15673
DEFAULT_USER = "pyexpert"
DEFAULT_PASS = "pyexpert_dev_pass"

DELAY_EXCHANGE = "order.delay.exchange"
DELAY_QUEUE = "order.delay.queue"
DLX_EXCHANGE = "order.dlx.exchange"
CLOSE_QUEUE = "order.close.queue"
DELAY_ROUTING_KEY = "order.created"
CLOSE_ROUTING_KEY = "order.close"


def now_str() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _try_import_pika() -> Any | None:
    try:
        import pika  # type: ignore[import-not-found]

        return pika
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 pika（AMQP 0-9-1）实现
# ==============================================================================


def run_dlx_with_pika(pika: Any, host: str, port: int, user: str, password: str, delay_sec: int) -> None:
    delay_ms = delay_sec * 1000
    creds = pika.PlainCredentials(user, password)
    conn = pika.BlockingConnection(pika.ConnectionParameters(host=host, port=port, credentials=creds))
    ch = conn.channel()

    try:
        # 1. 声明死信交换机（DLX）与真正的关单消费队列
        ch.exchange_declare(exchange=DLX_EXCHANGE, exchange_type="direct", durable=True)
        ch.queue_declare(queue=CLOSE_QUEUE, durable=True)
        ch.queue_bind(queue=CLOSE_QUEUE, exchange=DLX_EXCHANGE, routing_key=CLOSE_ROUTING_KEY)
        ch.queue_purge(queue=CLOSE_QUEUE)

        # 2. 声明延迟交换机与“无人消费”的延迟队列（重建以应用最新 --delay TTL 参数）
        ch.exchange_declare(exchange=DELAY_EXCHANGE, exchange_type="direct", durable=True)
        ch.queue_delete(queue=DELAY_QUEUE)
        ch.queue_declare(
            queue=DELAY_QUEUE,
            durable=True,
            arguments={
                "x-message-ttl": delay_ms,
                "x-dead-letter-exchange": DLX_EXCHANGE,
                "x-dead-letter-routing-key": CLOSE_ROUTING_KEY,
            },
        )
        ch.queue_bind(queue=DELAY_QUEUE, exchange=DELAY_EXCHANGE, routing_key=DELAY_ROUTING_KEY)

        # 3. 模拟用户下单成功但迟迟不付款 -> 发送持久化延迟检查消息
        ch.confirm_delivery()
        order_payload = {
            "order_no": "ORD-FLASH-20261227",
            "user": "alice",
            "sku": "RTX-5090",
            "sent_at": now_str(),
        }
        t0 = time.perf_counter()
        ch.basic_publish(
            exchange=DELAY_EXCHANGE,
            routing_key=DELAY_ROUTING_KEY,
            body=json.dumps(order_payload, ensure_ascii=False).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
            mandatory=True,
        )
        print(f"[{now_str()}] 下单服务已投递延迟检查消息 -> {DELAY_QUEUE}（TTL={delay_sec}s，无人消费静静计时）")
        print(f"             订单内容：{order_payload}")

        # 4. 每秒观察一次关单队列，直到消息过期并经由 DLX 自动投递至 order.close.queue！
        while True:
            method, props, body = ch.basic_get(queue=CLOSE_QUEUE, auto_ack=False)
            elapsed = time.perf_counter() - t0
            if method is not None:
                data = json.loads(body.decode("utf-8"))
                x_death = (props.headers or {}).get("x-death", [])
                reason = x_death[0].get("reason") if x_death else "expired"
                print(
                    f"\n[{now_str()}] 🎉 关单消费者精准触发！（实际延迟 = {elapsed:.2f} s | 死信原因 = {reason}）"
                )
                print(f"             收到待关单订单：{data}")
                print("             模拟查 DB 确认状态仍为 unpaid -> 执行关闭订单并回滚 1 件库存！")
                ch.basic_ack(delivery_tag=method.delivery_tag)
                print("             已发送手动 basic_ack，超时自动关单闭环圆满完成！")
                break
            print(f"[{now_str()}] ... 等待中（已过 {elapsed:.1f}s / {delay_sec}s），消息仍在 {DELAY_QUEUE} 内计时")
            if elapsed > delay_sec + 5:
                raise TimeoutError("等待死信消息超时")
            time.sleep(1.0)
    finally:
        conn.close()


# ==============================================================================
# 模式 B：零第三方依赖兜底 —— 通过 RabbitMQ 3 官方 HTTP Management API 搭建完全相同 DLX 拓扑！
# ==============================================================================


def run_dlx_with_http_api(host: str, port: int, user: str, password: str, delay_sec: int) -> None:
    base = f"http://{host}:{port}/api"
    token = base64.b64encode(f"{user}:{password}".encode("ascii")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    def req(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        r = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(r, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    delay_ms = delay_sec * 1000

    # 1. 声明 DLX 与关单队列
    req("PUT", f"/exchanges/%2f/{urllib.parse.quote(DLX_EXCHANGE)}", {"type": "direct", "durable": True})
    req("PUT", f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}", {"durable": True})
    req(
        "POST",
        f"/bindings/%2f/e/{urllib.parse.quote(DLX_EXCHANGE)}/q/{urllib.parse.quote(CLOSE_QUEUE)}",
        {"routing_key": CLOSE_ROUTING_KEY},
    )
    req("DELETE", f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}/contents")

    # 2. 重建延迟队列（绑定 x-message-ttl 与 x-dead-letter-exchange）
    req("PUT", f"/exchanges/%2f/{urllib.parse.quote(DELAY_EXCHANGE)}", {"type": "direct", "durable": True})
    try:
        req("DELETE", f"/queues/%2f/{urllib.parse.quote(DELAY_QUEUE)}")
    except Exception:
        pass
    req(
        "PUT",
        f"/queues/%2f/{urllib.parse.quote(DELAY_QUEUE)}",
        {
            "durable": True,
            "arguments": {
                "x-message-ttl": delay_ms,
                "x-dead-letter-exchange": DLX_EXCHANGE,
                "x-dead-letter-routing-key": CLOSE_ROUTING_KEY,
            },
        },
    )
    req(
        "POST",
        f"/bindings/%2f/e/{urllib.parse.quote(DELAY_EXCHANGE)}/q/{urllib.parse.quote(DELAY_QUEUE)}",
        {"routing_key": DELAY_ROUTING_KEY},
    )

    # 3. 发送持久化延迟订单消息
    order_payload = {
        "order_no": "ORD-FLASH-20261227",
        "user": "alice",
        "sku": "RTX-5090",
        "sent_at": now_str(),
    }
    t0 = time.perf_counter()
    req(
        "POST",
        f"/exchanges/%2f/{urllib.parse.quote(DELAY_EXCHANGE)}/publish",
        {
            "properties": {"delivery_mode": 2, "content_type": "application/json"},
            "routing_key": DELAY_ROUTING_KEY,
            "payload": json.dumps(order_payload, ensure_ascii=False),
            "payload_encoding": "string",
        },
    )
    print(f"[{now_str()}] 下单服务已投递延迟检查消息 -> {DELAY_QUEUE}（TTL={delay_sec}s，无人消费静静计时）")
    print(f"             订单内容：{order_payload}")

    # 4. 每秒轮询关单队列，亲眼观测 TTL 到期瞬间死信自动流转进 order.close.queue！
    while True:
        msgs = req(
            "POST",
            f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}/get",
            {"count": 1, "ackmode": "ack_requeue_false", "encoding": "auto"},
        )
        elapsed = time.perf_counter() - t0
        if msgs:
            m = msgs[0]
            data = json.loads(m["payload"])
            x_death = (m.get("properties", {}).get("headers") or {}).get("x-death", [])
            reason = x_death[0].get("reason") if x_death else "expired"
            print(f"\n[{now_str()}] 🎉 关单消费者精准触发！（实际延迟 = {elapsed:.2f} s | 死信原因 = {reason}）")
            print(f"             收到待关单订单：{data}")
            print("             模拟查 DB 确认状态仍为 unpaid -> 执行关闭订单并回滚 1 件库存！")
            print("             已确认消费，超时自动关单闭环圆满完成！")
            break
        print(f"[{now_str()}] ... 等待中（已过 {elapsed:.1f}s / {delay_sec}s），消息仍在 {DELAY_QUEUE} 内计时")
        if elapsed > delay_sec + 5:
            raise TimeoutError("等待死信消息超时")
        time.sleep(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L07 RabbitMQ TTL + 死信队列（DLX）延迟关单实验")
    parser.add_argument("--delay", type=int, default=5, help="模拟超时关单延迟秒数（默认 5 秒，可设 10 秒）")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--amqp-port", type=int, default=DEFAULT_AMQP_PORT)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--password", default=DEFAULT_PASS)
    parser.add_argument("--via-http", action="store_true", help="强制使用 RabbitMQ HTTP Management API")
    args = parser.parse_args()

    print("=" * 76)
    print(f" M04-L07 死信队列（DLX）延迟关单实证：模拟下单 {args.delay} 秒未支付自动关单")
    print("=" * 76)

    pika = None if args.via_http else _try_import_pika()
    try:
        if pika is not None:
            print(f"[连接模式] pika (AMQP 0-9-1) -> {args.host}:{args.amqp_port}")
            run_dlx_with_pika(pika, args.host, args.amqp_port, args.user, args.password, args.delay)
        else:
            print(f"[连接模式] 标准库 HTTP Management API -> http://{args.host}:{args.http_port}")
            run_dlx_with_http_api(args.host, args.http_port, args.user, args.password, args.delay)
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接 RabbitMQ 3（{exc}）。\n"
            "请先启动容器并等待约 10 秒就绪：docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d"
        ) from exc


if __name__ == "__main__":
    main()
