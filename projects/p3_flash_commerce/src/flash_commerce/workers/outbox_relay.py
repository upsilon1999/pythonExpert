"""P3 MS-3 事务发件箱中继器（Outbox Relay）与 RabbitMQ DLX 延迟队列发布器。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from kombu import Connection, Exchange, Producer, Queue
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.logging import get_logger
from flash_commerce.models.outbox import OutboxEvent, OutboxEventStatus

outbox_log = get_logger("flash_commerce.outbox")

ORDER_DELAY_EXCHANGE = "p3.order.delay.ex"
ORDER_DLX_EXCHANGE = "p3.order.dlx.ex"
ORDER_TIMEOUT_QUEUE = "p3.order.timeout.q"
ORDER_TIMEOUT_ROUTING_KEY = "order.timeout"


class EventPublisherProtocol(Protocol):
    """事件发布抽象协议（生产用 RabbitMQ DLX 发布器，单测用内存/故障注入发布器）。"""

    def publish_order_timeout_event(self, payload_json: str, *, delay_sec: int) -> None: ...


class RabbitMQDelayPublisher:
    """基于 kombu 的 RabbitMQ 3 DLX 延迟消息发布器（开启持久化 delivery_mode=2 与连接超时）。"""

    def __init__(self, amqp_url: str, *, connect_timeout: float = 3.0) -> None:
        self._amqp_url = amqp_url
        self._connect_timeout = connect_timeout

    def publish_order_timeout_event(self, payload_json: str, *, delay_sec: int) -> None:
        delay_ex = Exchange(ORDER_DELAY_EXCHANGE, type="direct", durable=True)
        dlx_ex = Exchange(ORDER_DLX_EXCHANGE, type="direct", durable=True)
        routing_key = f"delay.{delay_sec}s"

        delay_queue = Queue(
            name=f"p3.order.delay.{delay_sec}s.q",
            exchange=delay_ex,
            routing_key=routing_key,
            durable=True,
            queue_arguments={
                "x-message-ttl": delay_sec * 1000,
                "x-dead-letter-exchange": ORDER_DLX_EXCHANGE,
                "x-dead-letter-routing-key": ORDER_TIMEOUT_ROUTING_KEY,
            },
        )
        timeout_queue = Queue(
            name=ORDER_TIMEOUT_QUEUE,
            exchange=dlx_ex,
            routing_key=ORDER_TIMEOUT_ROUTING_KEY,
            durable=True,
        )

        with Connection(self._amqp_url, connect_timeout=self._connect_timeout) as conn:
            channel = conn.channel()
            delay_queue.maybe_bind(channel)
            delay_queue.declare()
            timeout_queue.maybe_bind(channel)
            timeout_queue.declare()
            producer = Producer(channel, exchange=delay_ex, routing_key=routing_key)
            producer.publish(
                payload_json,
                content_type="application/json",
                delivery_mode=2,  # 磁盘持久化，防止 RabbitMQ 节点重启丢消息
            )


@dataclass(slots=True)
class RelayBatchStats:
    scanned: int
    published: int
    retried: int
    dead_lettered: int


class OutboxRelay:
    """并发安全的 Outbox 中继投递器：利用 PostgreSQL FOR UPDATE SKIP LOCKED 支持多副本水平扩展！"""

    def __init__(
        self,
        publisher: EventPublisherProtocol,
        *,
        delay_sec: int = 900,
        max_retries: int = 5,
    ) -> None:
        self._publisher = publisher
        self._delay_sec = delay_sec
        self._max_retries = max_retries

    async def relay_batch(
        self,
        session: AsyncSession,
        *,
        batch_size: int = 50,
    ) -> RelayBatchStats:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == OutboxEventStatus.PENDING.value)
            .order_by(OutboxEvent.id.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        events = list((await session.scalars(stmt)).all())

        published = 0
        retried = 0
        dead_lettered = 0

        for ev in events:
            try:
                await asyncio.to_thread(
                    self._publisher.publish_order_timeout_event,
                    ev.payload,
                    delay_sec=self._delay_sec,
                )
                ev.status = OutboxEventStatus.PUBLISHED.value
                ev.published_at = datetime.now(UTC)
                ev.last_error = None
                published += 1
            except Exception as exc:
                ev.retry_count += 1
                ev.last_error = str(exc)[:500]
                if ev.retry_count >= self._max_retries:
                    ev.status = OutboxEventStatus.FAILED.value
                    dead_lettered += 1
                    outbox_log.error(
                        "outbox.event_dead_lettered",
                        event_id=ev.id,
                        aggregate_id=ev.aggregate_id,
                        retry_count=ev.retry_count,
                        error=ev.last_error,
                    )
                else:
                    retried += 1
                    outbox_log.warning(
                        "outbox.event_publish_retry",
                        event_id=ev.id,
                        aggregate_id=ev.aggregate_id,
                        retry_count=ev.retry_count,
                        error=ev.last_error,
                    )

        await session.commit()
        return RelayBatchStats(
            scanned=len(events),
            published=published,
            retried=retried,
            dead_lettered=dead_lettered,
        )
