r"""P3 MS-3 RabbitMQ 死信队列（DLX）超时关单消费者进程（手动 ACK + 幂等关单回补双端库存）。

运行命令（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    docker compose --profile mq up -d --wait
    $env:PYTHONPATH = "src"
    python -m flash_commerce.workers.dlx_consumer
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import redis.asyncio as aioredis
from kombu import Connection, Consumer, Exchange, Queue

from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.logging import configure_logging, get_logger
from flash_commerce.repositories.flash_sale_store import RedisFlashSaleStore
from flash_commerce.repositories.product_cache import RedisProductCache
from flash_commerce.workers.outbox_relay import (
    ORDER_DLX_EXCHANGE,
    ORDER_TIMEOUT_QUEUE,
    ORDER_TIMEOUT_ROUTING_KEY,
)
from flash_commerce.workers.tasks import execute_auto_cancel_unpaid_order

dlx_log = get_logger("flash_commerce.dlx_consumer")


async def process_timeout_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """处理单条来自死信队列的超时关单消息（支持独立调用与测试）。"""
    order_id = int(payload["order_id"])
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    rds = aioredis.from_url(settings.redis_url, decode_responses=True, socket_timeout=3.0)
    try:
        async with session_factory() as session:
            return await execute_auto_cancel_unpaid_order(
                session,
                order_id=order_id,
                product_cache=RedisProductCache(rds),
                flash_sale_store=RedisFlashSaleStore(rds),
            )
    finally:
        await rds.aclose()
        await engine.dispose()


def run_dlx_consumer_forever() -> None:
    """长驻监听 RabbitMQ p3.order.timeout.q，收到到期订单后执行幂等关单并手动 ACK。"""
    configure_logging()
    settings = get_settings()
    dlx_ex = Exchange(ORDER_DLX_EXCHANGE, type="direct", durable=True)
    timeout_queue = Queue(
        name=ORDER_TIMEOUT_QUEUE,
        exchange=dlx_ex,
        routing_key=ORDER_TIMEOUT_ROUTING_KEY,
        durable=True,
    )

    def _on_message(body: Any, message: Any) -> None:
        payload = json.loads(body) if isinstance(body, str) else body
        try:
            result = asyncio.run(process_timeout_payload(payload))
            dlx_log.info("dlx.timeout_processed", **result)
            message.ack()
        except Exception as exc:
            dlx_log.error("dlx.timeout_failed_requeue", error=str(exc), payload=payload)
            message.reject(requeue=True)

    dlx_log.info("dlx.consumer_started", queue=ORDER_TIMEOUT_QUEUE)
    with Connection(settings.rabbitmq_url, connect_timeout=5) as conn:
        with Consumer(
            conn,
            queues=[timeout_queue],
            callbacks=[_on_message],
            accept=["json"],
            prefetch_count=1,
        ):
            while True:
                conn.drain_events()


if __name__ == "__main__":
    run_dlx_consumer_forever()
