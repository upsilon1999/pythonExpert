"""M06-L04 L3 核心实验室：Transactional Outbox 断网断点恢复 + RabbitMQ DLX 超时未支付自动关单回滚库存。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml up -d --wait
    2. python .\demos\M06\L04\outbox_pattern_demo\outbox_and_dlx_lab.py --delay 3
       （注：也可传 --delay 30 体验 30 秒真实延迟并在 http://127.0.0.1:15674 观察队列堆积！）
    3. docker compose -f .\demos\M06\L04\outbox_pattern_demo\docker-compose.yml down -v

你将亲眼见证两大分布式可靠性核心闭环：
    1. Outbox 断点恢复：RabbitMQ 断网不可达时，下单仍 100% 成功提交订单 + Outbox 事件（同事务原子落盘）；
       Relay 首次投递失败仅递增 retry_count 绝不丢消息；MQ 恢复后自动扫描 FOR UPDATE SKIP LOCKED 补发成功！
    2. DLX 延迟自动关单：订单进入 RabbitMQ 延迟队列，到期自动转入死信队列触发超时关单消费者——
       未支付订单自动改为 cancelled 并双回补 PostgreSQL + Redis 库存；已支付订单被幂等保护绝不误关！
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from typing import Any

import asyncpg
import redis.asyncio as aioredis
from kombu import Connection, Consumer, Exchange, Producer, Queue

PG_DSN = os.getenv(
    "M06_L04_PG_DSN",
    "postgresql://outbox_user:outbox_pass@127.0.0.1:15464/outbox_shop_db",
)
REDIS_URL = os.getenv("M06_L04_REDIS_URL", "redis://127.0.0.1:16404/0")
REAL_AMQP_URL = os.getenv("M06_L04_AMQP_URL", "amqp://outbox:outbox_pass@127.0.0.1:5674//")
BROKEN_AMQP_URL = "amqp://outbox:outbox_pass@127.0.0.1:19999//"  # 故意指向不通端口模拟 MQ 宕机！


async def init_schema(pool: asyncpg.Pool, rds: aioredis.Redis) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ob_products (
                id INTEGER PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                stock INTEGER NOT NULL CHECK (stock >= 0)
            );
            CREATE TABLE IF NOT EXISTS ob_orders (
                order_no VARCHAR(40) PRIMARY KEY,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                status VARCHAR(20) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ob_outbox_events (
                id BIGSERIAL PRIMARY KEY,
                aggregate_id VARCHAR(40) NOT NULL,
                event_type VARCHAR(40) NOT NULL,
                payload TEXT NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_error TEXT
            );
            TRUNCATE TABLE ob_products, ob_orders, ob_outbox_events RESTART IDENTITY;
            INSERT INTO ob_products (id, name, stock) VALUES (1, '限量机械键盘', 10);
            """
        )
    await rds.flushdb()
    await rds.set("ob:flash:stock:1", "10")


async def place_order_with_outbox(
    pool: asyncpg.Pool,
    rds: aioredis.Redis,
    *,
    order_no: str,
    quantity: int,
    mark_paid: bool = False,
) -> None:
    """核心铁律：在同一个 PostgreSQL 事务内原子写入订单 + 扣库存 + 写 Outbox 事件，绝不在事务内连 MQ！"""
    await rds.decrby("ob:flash:stock:1", quantity)
    status = "paid" if mark_paid else "pending"
    payload = json.dumps({"order_no": order_no, "product_id": 1, "quantity": quantity})
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute("UPDATE ob_products SET stock = stock - $1 WHERE id = 1", quantity)
            await conn.execute(
                "INSERT INTO ob_orders (order_no, product_id, quantity, status) VALUES ($1, 1, $2, $3)",
                order_no,
                quantity,
                status,
            )
            await conn.execute(
                """
                INSERT INTO ob_outbox_events (aggregate_id, event_type, payload, status)
                VALUES ($1, 'order.timeout_check', $2, 'pending')
                """,
                order_no,
                payload,
            )


def publish_to_delay_queue(amqp_url: str, payload_json: str, *, delay_sec: int) -> None:
    """使用 RabbitMQ TTL + DLX（死信交换机）拓扑投递延迟消息（开启持久化与连接超时）。"""
    delay_ex = Exchange("demo.order.delay.ex", type="direct", durable=True)
    dlx_ex = Exchange("demo.order.dlx.ex", type="direct", durable=True)

    # 延迟队列不挂任何消费者，TTL 到期后由 RabbitMQ 自动转发到死信交换机 -> 超时关单队列！
    delay_queue = Queue(
        name=f"demo.order.delay.{delay_sec}s.q",
        exchange=delay_ex,
        routing_key=f"delay.{delay_sec}s",
        durable=True,
        queue_arguments={
            "x-message-ttl": delay_sec * 1000,
            "x-dead-letter-exchange": "demo.order.dlx.ex",
            "x-dead-letter-routing-key": "order.timeout",
        },
    )
    timeout_queue = Queue(
        name="demo.order.timeout.q",
        exchange=dlx_ex,
        routing_key="order.timeout",
        durable=True,
    )

    with Connection(amqp_url, connect_timeout=2) as conn:
        channel = conn.channel()
        delay_queue.maybe_bind(channel)
        delay_queue.declare()
        timeout_queue.maybe_bind(channel)
        timeout_queue.declare()
        producer = Producer(channel, exchange=delay_ex, routing_key=f"delay.{delay_sec}s")
        producer.publish(
            payload_json,
            content_type="application/json",
            delivery_mode=2,  # 2 = 磁盘持久化消息，防止 RabbitMQ 重启丢消息！
        )


async def run_outbox_relay_once(pool: asyncpg.Pool, *, amqp_url: str, delay_sec: int) -> tuple[int, int]:
    """Outbox 中继投递器：使用 FOR UPDATE SKIP LOCKED 并发安全扫描待发事件，失败重试绝不丢单！"""
    published = 0
    failed = 0
    async with pool.acquire() as conn:
        async with conn.transaction():
            rows = await conn.fetch(
                """
                SELECT id, aggregate_id, payload, retry_count
                FROM ob_outbox_events
                WHERE status = 'pending'
                ORDER BY id ASC
                LIMIT 20
                FOR UPDATE SKIP LOCKED
                """
            )
            for row in rows:
                try:
                    await asyncio.to_thread(
                        publish_to_delay_queue, amqp_url, row["payload"], delay_sec=delay_sec
                    )
                    await conn.execute(
                        "UPDATE ob_outbox_events SET status = 'published', last_error = NULL WHERE id = $1",
                        row["id"],
                    )
                    published += 1
                except Exception as exc:
                    await conn.execute(
                        """
                        UPDATE ob_outbox_events
                        SET retry_count = retry_count + 1, last_error = $2
                        WHERE id = $1
                        """,
                        row["id"],
                        str(exc)[:200],
                    )
                    failed += 1
    return published, failed


def consume_timeout_messages(amqp_url: str, *, expected_count: int, timeout_s: float) -> list[dict[str, Any]]:
    """消费 RabbitMQ 死信队列中的超时关单事件（手动 ACK 确保处理完再确认）。"""
    dlx_ex = Exchange("demo.order.dlx.ex", type="direct", durable=True)
    timeout_queue = Queue(
        name="demo.order.timeout.q",
        exchange=dlx_ex,
        routing_key="order.timeout",
        durable=True,
    )
    received: list[dict[str, Any]] = []

    def _on_message(body: Any, message: Any) -> None:
        data = json.loads(body) if isinstance(body, str) else body
        received.append(data)
        message.ack()  # 手动 ACK：绝不用自动 ACK！

    with Connection(amqp_url, connect_timeout=3) as conn:
        with Consumer(conn, queues=[timeout_queue], callbacks=[_on_message], accept=["json"]):
            deadline = time.monotonic() + timeout_s
            while len(received) < expected_count and time.monotonic() < deadline:
                try:
                    conn.drain_events(timeout=0.5)
                except TimeoutError:
                    continue
    return received


async def handle_timeout_cancel(pool: asyncpg.Pool, rds: aioredis.Redis, event: dict[str, Any]) -> str:
    """幂等超时关单处理器：仅当订单仍为 pending 时才关单并回补 PG + Redis 库存，已支付订单绝对安全！"""
    order_no = str(event["order_no"])
    product_id = int(event["product_id"])
    quantity = int(event["quantity"])

    async with pool.acquire() as conn:
        async with conn.transaction():
            updated = await conn.fetchval(
                """
                UPDATE ob_orders
                SET status = 'cancelled'
                WHERE order_no = $1 AND status = 'pending'
                RETURNING order_no
                """,
                order_no,
            )
            if updated is None:
                return f"跳过 {order_no}（非 pending 状态或已被处理，幂等保护生效！）"

            await conn.execute(
                "UPDATE ob_products SET stock = stock + $1 WHERE id = $2",
                quantity,
                product_id,
            )
    await rds.incrby(f"ob:flash:stock:{product_id}", quantity)
    return f"已超时自动关单 {order_no}（pending -> cancelled），并回补 PG & Redis 库存 +{quantity}！"


async def main(delay_sec: int) -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=2, max_size=10)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await init_schema(pool, rds)

        print("=" * 78)
        print("实验一（核心 L3）：Transactional Outbox 断点恢复（模拟 RabbitMQ 宕机期间正常下单）")
        print("=" * 78)
        # 下两笔单：ORD-UNPAID-001（未支付，买 2 件）与 ORD-PAID-002（已支付，买 1 件）
        await place_order_with_outbox(pool, rds, order_no="ORD-UNPAID-001", quantity=2, mark_paid=False)
        await place_order_with_outbox(pool, rds, order_no="ORD-PAID-002", quantity=1, mark_paid=True)

        async with pool.acquire() as conn:
            pg_stock_after_buy = await conn.fetchval("SELECT stock FROM ob_products WHERE id = 1")
        redis_stock_after_buy = int(await rds.get("ob:flash:stock:1") or 0)
        print(
            f"  [1. MQ 宕机状态下正常下单] 已写入 2 笔订单 + 2 条 Outbox 事件 | "
            f"PG库存={pg_stock_after_buy} | Redis库存={redis_stock_after_buy}"
        )

        # Relay 尝试向断网端口投递 -> 失败但 0 丢消息，retry_count 自动 +1
        pub1, fail1 = await run_outbox_relay_once(pool, amqp_url=BROKEN_AMQP_URL, delay_sec=delay_sec)
        print(f"  [2. Relay 首次投递断网 MQ] 成功={pub1} | 失败留存={fail1}（Outbox 仍为 pending，retry_count=1，零消息丢失！）")
        assert pub1 == 0 and fail1 == 2

        # MQ 恢复正常 -> Relay 自动扫描补发成功！
        pub2, fail2 = await run_outbox_relay_once(pool, amqp_url=REAL_AMQP_URL, delay_sec=delay_sec)
        print(f"  [3. MQ 恢复后 Relay 补发 ] 成功={pub2} | 失败={fail2}（全部 Outbox 已标记 published 并进入 {delay_sec}s 延迟队列！）\n")
        assert pub2 == 2 and fail2 == 0

        print("=" * 78)
        print(f"实验二（核心 L3）：RabbitMQ DLX {delay_sec} 秒超时自动关单并双回补 PG + Redis 库存")
        print("=" * 78)
        print(f"  [等待延迟到期] 消息正在 RabbitMQ 延迟队列倒计时 {delay_sec} 秒，到期自动路由至死信队列...")
        t0 = time.perf_counter()
        events = await asyncio.to_thread(
            consume_timeout_messages,
            REAL_AMQP_URL,
            expected_count=2,
            timeout_s=delay_sec + 8.0,
        )
        waited = time.perf_counter() - t0
        print(f"  [死信队列触发] {waited:.2f} s 后成功收到 {len(events)} 条超时关单事件（已手动 ACK）！")
        assert len(events) == 2

        for ev in events:
            msg = await handle_timeout_cancel(pool, rds, ev)
            print(f"    -> {msg}")

        # 幂等复测：故意重放一次 ORD-UNPAID-001 超时消息 -> 绝不重复回补库存！
        replay_msg = await handle_timeout_cancel(pool, rds, {"order_no": "ORD-UNPAID-001", "product_id": 1, "quantity": 2})
        print(f"    -> [重复消息幂等复测] {replay_msg}")

        async with pool.acquire() as conn:
            final_pg_stock = await conn.fetchval("SELECT stock FROM ob_products WHERE id = 1")
            statuses = dict(await conn.fetch("SELECT order_no, status FROM ob_orders ORDER BY order_no"))
        final_redis_stock = int(await rds.get("ob:flash:stock:1") or 0)
        print(
            f"\n  [最终一致性核验] 订单状态={statuses} | PG库存={final_pg_stock}（10-2-1+2=9）| "
            f"Redis库存={final_redis_stock}（严格一致！）"
        )
        assert statuses == {"ORD-PAID-002": "paid", "ORD-UNPAID-001": "cancelled"}
        assert final_pg_stock == 9 and final_redis_stock == 9
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="M06-L04 Outbox + RabbitMQ DLX 延迟关单实验室")
    parser.add_argument("--delay", type=int, default=3, help="模拟超时关单延迟秒数（默认 3 秒，可设 30 秒观察 UI）")
    args = parser.parse_args()
    asyncio.run(main(delay_sec=max(1, args.delay)))
