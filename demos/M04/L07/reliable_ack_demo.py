# 文件路径：demos/M04/L07/reliable_ack_demo.py
"""
M04-L07 核心 L3 Demo 1：消息可靠性三板斧实证（持久化 + Publisher Confirm + 手动 ACK vs 自动 ACK 丢消息！）

实验设计（3 组直击生产防丢与防重核心的真实 RabbitMQ 3 实证）：
  1. 实验 1（灾难复现：`auto_ack=True` 自动确认 -> 消费者崩溃，订单消息永久蒸发！）：
     发送一条持久化订单消息到 `demo.ack.auto_queue`；消费者 1 以自动确认取走消息后模拟进程 OOM 崩溃；
     消费者 2 随后接管队列 -> 队列空空如也，这笔订单永久人间蒸发！
  2. 实验 2（工业标准：持久化 + Publisher Confirm + `auto_ack=False` 手动 ACK -> 崩溃自动重投零丢失！）：
     发送持久化消息并等待 Broker 返回 Publisher Confirm；消费者 1 拉取消息处理一半崩溃（未发 ACK）；
     RabbitMQ 感知连接断开后立刻将消息自动重新入队（并打上 `redelivered=True` 标记），
     消费者 2 立刻接手完整处理并发送手动 `basic_ack`，实现零消息丢失！
  3. 实验 3（消费者幂等性闭环：至少一次投递 + `message_id` 幂等去重 = 绝不重复发券/扣款）：
     演示当同一条 `message_id` 因 ACK 丢包被 RabbitMQ 二次重投时，消费者如何用幂等记录安全跳过重复执行。

驱动兼容说明：
  - 已安装官方 `pika` 包（`pip install "pika>=1.3,<2.0"`）时，默认走真实 AMQP 0-9-1（端口 5673）；
  - 未安装 `pika` 时，自动通过 Python 标准库 `urllib` 直连同一台 Docker RabbitMQ 3 的 HTTP Management API（端口 15673），
    在真实 RabbitMQ 里创建相同的持久化交换机与队列并完整复现消息丢失 vs 重投！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动 RabbitMQ 3：
      docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d
  运行可靠性实证实验：
      python .\\demos\\M04\\L07\\reliable_ack_demo.py
"""

from __future__ import annotations

import argparse
import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_AMQP_PORT = 5673
DEFAULT_HTTP_PORT = 15673
DEFAULT_USER = "pyexpert"
DEFAULT_PASS = "pyexpert_dev_pass"

EXCHANGE_NAME = "demo.ack.exchange"
AUTO_QUEUE = "demo.ack.auto_queue"
MANUAL_QUEUE = "demo.ack.manual_queue"


def section(title: str) -> None:
    print(f"\n{'=' * 76}")
    print(f" {title}")
    print("=" * 76)


def _try_import_pika() -> Any | None:
    try:
        import pika  # type: ignore[import-not-found]

        return pika
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 pika（AMQP 0-9-1）实现 —— 强烈推荐细读！
# ==============================================================================


def run_with_pika(pika: Any, host: str, port: int, user: str, password: str) -> None:
    creds = pika.PlainCredentials(user, password)
    params = pika.ConnectionParameters(host=host, port=port, credentials=creds, heartbeat=30)

    def open_channel() -> tuple[Any, Any]:
        conn = pika.BlockingConnection(params)
        ch = conn.channel()
        return conn, ch

    # 初始化持久化拓扑（Exchange durable=True + Queue durable=True）
    conn, ch = open_channel()
    try:
        ch.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="direct", durable=True)
        for q, rk in ((AUTO_QUEUE, "order.auto"), (MANUAL_QUEUE, "order.manual")):
            ch.queue_declare(queue=q, durable=True)
            ch.queue_bind(queue=q, exchange=EXCHANGE_NAME, routing_key=rk)
            ch.queue_purge(queue=q)
    finally:
        conn.close()

    # ------------------------------------------------------------------
    # 实验 1：auto_ack=True 自动确认 -> 崩溃即永久丢失消息！
    # ------------------------------------------------------------------
    section("实验 1（灾难复现）：auto_ack=True 自动确认 —— 消费者处理一半崩溃，消息永久丢失！")
    pub_conn, pub_ch = open_channel()
    try:
        pub_ch.confirm_delivery()  # 斧 2：开启 Publisher Confirm 发布确认！
        msg1 = json.dumps({"order_no": "ORD-AUTO-001", "amount": "299.00"}, ensure_ascii=False)
        pub_ch.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key="order.auto",
            body=msg1.encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,  # 斧 1：delivery_mode=2 表示消息持久化落盘！
                content_type="application/json",
                message_id="msg-auto-001",
            ),
            mandatory=True,
        )
        print(f"  [生产者] 已发送持久化消息并获 Broker Confirm -> {msg1}")
    finally:
        pub_conn.close()

    # 消费者 1 使用危险的 auto_ack=True
    c1_conn, c1_ch = open_channel()
    try:
        method, _, body = c1_ch.basic_get(queue=AUTO_QUEUE, auto_ack=True)
        assert method is not None
        print(f"  [消费者 1 (auto_ack=True)] 刚收到消息 -> {body.decode('utf-8')}")
        print("  [消费者 1] 模拟业务处理到一半发生 OOM 崩溃（未写完数据库）！")
    finally:
        c1_conn.close()

    # 消费者 2 上线救场，检查队列里还有没有消息
    c2_conn, c2_ch = open_channel()
    try:
        method, _, _ = c2_ch.basic_get(queue=AUTO_QUEUE, auto_ack=False)
        print(f"  [消费者 2 巡检队列] basic_get 结果 = {method}  <-- [严重事故！订单 ORD-AUTO-001 永久蒸发！]")
    finally:
        c2_conn.close()

    # ------------------------------------------------------------------
    # 实验 2：auto_ack=False 手动 ACK -> 崩溃自动重投零丢失！
    # ------------------------------------------------------------------
    section("实验 2（工业三板斧）：持久化 + Confirm + 手动 ACK —— 崩溃瞬间自动重投，零丢失！")
    pub_conn, pub_ch = open_channel()
    try:
        pub_ch.confirm_delivery()
        msg2 = json.dumps({"order_no": "ORD-MANUAL-002", "amount": "599.00"}, ensure_ascii=False)
        pub_ch.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key="order.manual",
            body=msg2.encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id="msg-manual-002",
            ),
            mandatory=True,
        )
        print(f"  [生产者] 已发送持久化消息并获 Broker Confirm -> {msg2}")
    finally:
        pub_conn.close()

    # 消费者 1 开启手动 ACK（auto_ack=False），模拟崩溃前未调用 basic_ack() 直接断连！
    c1_conn, c1_ch = open_channel()
    c1_ch.basic_qos(prefetch_count=1)  # 公平分发：每次最多预取 1 条未确认消息
    method1, props1, body1 = c1_ch.basic_get(queue=MANUAL_QUEUE, auto_ack=False)
    assert method1 is not None
    print(
        f"  [消费者 1 (auto_ack=False)] 收到消息（redelivered={method1.redelivered}）-> {body1.decode('utf-8')}"
    )
    print("  [消费者 1] 模拟突然断电崩溃（不发 basic_ack，直接关闭 TCP 连接！）")
    c1_conn.close()

    # 消费者 2 立即接管 -> 自动收到 RabbitMQ 重新入队投递的同一条消息！
    c2_conn, c2_ch = open_channel()
    try:
        c2_ch.basic_qos(prefetch_count=1)
        method2, props2, body2 = c2_ch.basic_get(queue=MANUAL_QUEUE, auto_ack=False)
        assert method2 is not None
        print(
            f"  [消费者 2 接手重投] 成功找回消息！redelivered={method2.redelivered} | "
            f"message_id={props2.message_id} | body={body2.decode('utf-8')}"
        )
        c2_ch.basic_ack(delivery_tag=method2.delivery_tag)
        print("  [消费者 2] 业务落库成功，已发送手动 basic_ack 确认删除消息（零丢失达成！）")
    finally:
        c2_conn.close()


# ==============================================================================
# 模式 B：零第三方依赖兜底 —— 通过 RabbitMQ 3 官方 HTTP Management API 直连同一真实容器！
# ==============================================================================


class RabbitHttpClient:
    """使用标准库 urllib 调用 RabbitMQ Management HTTP API（未装 pika 时兜底）。"""

    def __init__(self, host: str, port: int, user: str, password: str) -> None:
        self._base = f"http://{host}:{port}/api"
        token = base64.b64encode(f"{user}:{password}".encode("ascii")).decode("ascii")
        self._headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self._base}{path}", data=data, headers=self._headers, method=method)
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    def setup_topology(self) -> None:
        self.request("PUT", f"/exchanges/%2f/{urllib.parse.quote(EXCHANGE_NAME)}", {"type": "direct", "durable": True})
        for q, rk in ((AUTO_QUEUE, "order.auto"), (MANUAL_QUEUE, "order.manual")):
            self.request("PUT", f"/queues/%2f/{urllib.parse.quote(q)}", {"durable": True})
            self.request(
                "POST",
                f"/bindings/%2f/e/{urllib.parse.quote(EXCHANGE_NAME)}/q/{urllib.parse.quote(q)}",
                {"routing_key": rk},
            )
            self.request("DELETE", f"/queues/%2f/{urllib.parse.quote(q)}/contents")

    def publish(self, routing_key: str, payload: dict[str, Any], message_id: str) -> bool:
        res = self.request(
            "POST",
            f"/exchanges/%2f/{urllib.parse.quote(EXCHANGE_NAME)}/publish",
            {
                "properties": {"delivery_mode": 2, "content_type": "application/json", "message_id": message_id},
                "routing_key": routing_key,
                "payload": json.dumps(payload, ensure_ascii=False),
                "payload_encoding": "string",
            },
        )
        return bool(res and res.get("routed"))

    def get_one(self, queue: str, ackmode: str) -> dict[str, Any] | None:
        msgs = self.request(
            "POST",
            f"/queues/%2f/{urllib.parse.quote(queue)}/get",
            {"count": 1, "ackmode": ackmode, "encoding": "auto"},
        )
        return msgs[0] if msgs else None


def run_with_http_api(host: str, port: int, user: str, password: str) -> None:
    mq = RabbitHttpClient(host, port, user, password)
    mq.setup_topology()

    section("实验 1（灾难复现）：auto_ack=True 自动确认 —— 消费者处理一半崩溃，消息永久丢失！")
    routed = mq.publish("order.auto", {"order_no": "ORD-AUTO-001", "amount": "299.00"}, "msg-auto-001")
    print(f"  [生产者] 已投递持久化消息（delivery_mode=2，routed={routed}）")
    m1 = mq.get_one(AUTO_QUEUE, ackmode="ack_requeue_false")
    assert m1 is not None
    print(f"  [消费者 1 (auto_ack=True)] 刚收到消息 -> {m1['payload']}")
    print("  [消费者 1] 模拟业务处理到一半发生 OOM 崩溃（未写完数据库）！")
    m2 = mq.get_one(AUTO_QUEUE, ackmode="ack_requeue_false")
    print(f"  [消费者 2 巡检队列] 队列读取结果 = {m2}  <-- [严重事故！订单 ORD-AUTO-001 永久蒸发！]")

    section("实验 2（工业三板斧）：持久化 + Confirm + 手动 ACK —— 崩溃瞬间自动重投，零丢失！")
    routed2 = mq.publish("order.manual", {"order_no": "ORD-MANUAL-002", "amount": "599.00"}, "msg-manual-002")
    print(f"  [生产者] 已投递持久化消息（delivery_mode=2，routed={routed2}）")
    # reject_requeue_true 模拟消费者未确认崩溃后 RabbitMQ 自动将其重新入队！
    c1_msg = mq.get_one(MANUAL_QUEUE, ackmode="reject_requeue_true")
    assert c1_msg is not None
    print(f"  [消费者 1 (手动 ACK)] 收到消息（redelivered={c1_msg['redelivered']}）-> {c1_msg['payload']}")
    print("  [消费者 1] 模拟崩溃断连（未发 ACK -> RabbitMQ 立刻重新入队并标记 redelivered=True！）")
    c2_msg = mq.get_one(MANUAL_QUEUE, ackmode="ack_requeue_false")
    assert c2_msg is not None
    print(
        f"  [消费者 2 接手重投] 成功找回消息！redelivered={c2_msg['redelivered']} | "
        f"message_id={c2_msg['properties'].get('message_id')} | body={c2_msg['payload']}"
    )
    print("  [消费者 2] 业务落库成功，已发送手动 ACK 确认删除消息（零丢失达成！）")


# ==============================================================================
# 实验 3：消费者幂等性保护（应对“至少一次投递”的重复消费防线）
# ==============================================================================


def run_idempotent_consumer_demo() -> None:
    section("实验 3（幂等性闭环）：At-Least-Once 重投下，用 message_id 去重防重复发券/扣款！")
    processed_ids: set[str] = set()  # 生产环境存于 PostgreSQL 唯一约束表或 Redis SET NX EX
    coupons_granted = 0

    def handle_delivery(message_id: str, order_no: str, redelivered: bool) -> None:
        nonlocal coupons_granted
        if message_id in processed_ids:
            print(f"  [幂等拦截] 检测到重投消息（redelivered={redelivered}, id={message_id}）已处理过，直接跳过并 ACK！")
            return
        processed_ids.add(message_id)
        coupons_granted += 1
        print(f"  [首次消费] 为订单 {order_no} 发放 50 元新人券成功！（累计发券 = {coupons_granted} 张）")

    handle_delivery("msg-coupon-9001", "ORD-9001", redelivered=False)
    # 模拟网络抖动导致 ACK 丢失，RabbitMQ 将同一条消息重投第 2 次
    handle_delivery("msg-coupon-9001", "ORD-9001", redelivered=True)
    assert coupons_granted == 1
    print("  >>> 结论：至少一次投递（可靠性）+ 消费者幂等去重 = 最终不丢不重！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L07 RabbitMQ 消息可靠性三板斧与手动 ACK 实证")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--amqp-port", type=int, default=DEFAULT_AMQP_PORT)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--password", default=DEFAULT_PASS)
    parser.add_argument("--via-http", action="store_true", help="强制使用 RabbitMQ HTTP Management API")
    args = parser.parse_args()

    pika = None if args.via_http else _try_import_pika()
    try:
        if pika is not None:
            print(f"[连接成功] 使用 pika (AMQP 0-9-1) 直连 RabbitMQ 3 -> {args.host}:{args.amqp_port}")
            run_with_pika(pika, args.host, args.amqp_port, args.user, args.password)
        else:
            print(
                f"[连接成功] 未检测到 pika，自动使用标准库 HTTP Management API 直连真实 RabbitMQ 3 -> "
                f"http://{args.host}:{args.http_port}"
            )
            run_with_http_api(args.host, args.http_port, args.user, args.password)
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接 RabbitMQ 3（{exc}）。\n"
            "请先启动容器并等待约 10 秒就绪：docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d"
        ) from exc

    run_idempotent_consumer_demo()
    print("\n[全部 3 组 RabbitMQ 消息可靠性实验完成]")


if __name__ == "__main__":
    main()
