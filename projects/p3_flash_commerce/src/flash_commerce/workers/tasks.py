"""P3 MS-3 Celery 生产任务集：Outbox 中继投递 + 幂等超时自动关单回滚库存（含指数退避重试）。"""

from __future__ import annotations

import asyncio
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.logging import get_logger
from flash_commerce.repositories.base import ProductCacheProtocol
from flash_commerce.repositories.flash_sale_store import RedisFlashSaleStore
from flash_commerce.repositories.order_repo import SqlAlchemyOrderRepository
from flash_commerce.repositories.product_cache import RedisProductCache
from flash_commerce.workers.celery_app import celery_app
from flash_commerce.workers.outbox_relay import OutboxRelay, RabbitMQDelayPublisher

task_log = get_logger("flash_commerce.tasks")


async def execute_auto_cancel_unpaid_order(
    session: AsyncSession,
    *,
    order_id: int,
    product_cache: ProductCacheProtocol | None = None,
    flash_sale_store: Any | None = None,
) -> dict[str, Any]:
    """核心幂等关单执行器（可供 Celery Task、DLX 消费者与单元测试共享复用！）。"""
    order_repo = SqlAlchemyOrderRepository(session)
    cancelled = await order_repo.auto_cancel_if_pending(order_id)
    if cancelled is None:
        return {"order_id": order_id, "action": "skipped_not_pending"}

    # 关单提交成功后，联动清理商品详情缓存并回补 Redis 秒杀池库存（保留 buyers 集合防黄牛刷退）
    for item in cancelled.items:
        if product_cache is not None:
            await product_cache.delete_product(item.product_id)
        if flash_sale_store is not None:
            await flash_sale_store.restore_stock_only(item.product_id, quantity=item.quantity)

    task_log.info(
        "order.auto_cancelled_on_timeout",
        order_id=cancelled.id,
        order_no=cancelled.order_no,
        restored_items=len(cancelled.items),
    )
    return {
        "order_id": cancelled.id,
        "order_no": cancelled.order_no,
        "action": "cancelled_and_restored",
    }


async def _run_outbox_relay_batch(batch_size: int = 50) -> dict[str, int]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    session_factory = create_session_factory(engine)
    publisher = RabbitMQDelayPublisher(settings.rabbitmq_url)
    relay = OutboxRelay(publisher, delay_sec=settings.order_payment_timeout_sec)
    try:
        async with session_factory() as session:
            stats = await relay.relay_batch(session, batch_size=batch_size)
        return {
            "scanned": stats.scanned,
            "published": stats.published,
            "retried": stats.retried,
            "dead_lettered": stats.dead_lettered,
        }
    finally:
        await engine.dispose()


async def _run_auto_cancel_order(order_id: int) -> dict[str, Any]:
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


@celery_app.task(
    name="flash_commerce.dispatch_outbox_events",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=5,
)
def dispatch_outbox_events(batch_size: int = 50) -> dict[str, int]:
    """Celery 定时任务：扫描 PostgreSQL outbox_events 并可靠投递至 RabbitMQ 延迟队列。"""
    return asyncio.run(_run_outbox_relay_batch(batch_size=batch_size))


@celery_app.task(
    name="flash_commerce.auto_cancel_unpaid_order",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=120,
    retry_jitter=True,
    max_retries=5,
)
def auto_cancel_unpaid_order(order_id: int) -> dict[str, Any]:
    """Celery 幂等超时关单任务（指数退避 + 随机抖动重试）：关闭未支付订单并回滚双端库存。"""
    return asyncio.run(_run_auto_cancel_order(order_id=order_id))
