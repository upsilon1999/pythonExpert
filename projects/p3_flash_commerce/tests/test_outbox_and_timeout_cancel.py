"""P3-flash-commerce MS-3 事务发件箱（Outbox）断点恢复、Celery 生产配置与幂等超时关单测试套件。"""

from __future__ import annotations

import json

import httpx
import pytest
from kombu import Connection, Consumer, Exchange, Queue
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from flash_commerce.core.config import get_settings
from flash_commerce.core.security import hash_password
from flash_commerce.models import Order, OrderStatus, OutboxEvent, OutboxEventStatus, Product, User, UserRole
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.workers.celery_app import celery_app
from flash_commerce.workers.outbox_relay import (
    ORDER_DLX_EXCHANGE,
    ORDER_TIMEOUT_QUEUE,
    ORDER_TIMEOUT_ROUTING_KEY,
    OutboxRelay,
    RabbitMQDelayPublisher,
)
from flash_commerce.workers.tasks import execute_auto_cancel_unpaid_order


def test_celery_production_reliability_settings() -> None:
    """校验 Celery 生产可靠性四大铁律配置无误（零 Broker 依赖毫秒验证）。"""
    assert celery_app.conf.task_acks_late is True
    assert celery_app.conf.task_reject_on_worker_lost is True
    assert celery_app.conf.worker_prefetch_multiplier == 1
    assert celery_app.conf.task_serializer == "json"
    assert "relay-pending-outbox-events-every-5s" in celery_app.conf.beat_schedule


class FlakyMemoryPublisher:
    """可控故障发布器：先模拟 RabbitMQ 宕机报错，恢复后记录全部发布事件。"""

    def __init__(self, *, fail_mode: bool = True) -> None:
        self.fail_mode = fail_mode
        self.published: list[tuple[str, int]] = []

    def publish_order_timeout_event(self, payload_json: str, *, delay_sec: int) -> None:
        if self.fail_mode:
            raise ConnectionError("simulated RabbitMQ broker outage")
        self.published.append((payload_json, delay_sec))


@pytest.mark.integration
async def test_pg_outbox_atomic_write_outage_recovery_and_timeout_cancel(
    pg_client: httpx.AsyncClient,
    pg_session: AsyncSession,
) -> None:
    """真实 PG 16 端到端实证：下单同事务写 Outbox -> MQ 宕机留存重试 -> 恢复补发 -> 超时关单回补双库存！"""
    ops = User(
        username="ms3_ops",
        email="ms3_ops@shop.com",
        password_hash=hash_password("FlashOps2026"),
        role=UserRole.OPERATOR.value,
    )
    pg_session.add(ops)
    await pg_session.commit()

    assert (
        await pg_client.post(
            "/api/v1/auth/register",
            json={"username": "ms3_buyer", "email": "ms3_buyer@shop.com", "password": "FlashBuy2026"},
        )
    ).status_code == 201

    ops_hdr = {
        "Authorization": f"Bearer {(await pg_client.post('/api/v1/auth/login', json={'username': 'ms3_ops', 'password': 'FlashOps2026'})).json()['access_token']}"
    }
    buyer_hdr = {
        "Authorization": f"Bearer {(await pg_client.post('/api/v1/auth/login', json={'username': 'ms3_buyer', 'password': 'FlashBuy2026'})).json()['access_token']}"
    }

    prod = (
        await pg_client.post(
            "/api/v1/products",
            headers=ops_hdr,
            json={"sku": "MS3-OUTBOX-01", "name": "MS3发件箱商品", "price": "299.00", "stock": 10},
        )
    ).json()
    pid = prod["id"]

    # 1. 创建 2 笔订单（订单 1 保持 pending 超时，订单 2 正常支付 paid）
    o1 = (
        await pg_client.post(
            "/api/v1/orders",
            headers=buyer_hdr,
            json={"items": [{"product_id": pid, "quantity": 2}]},
        )
    ).json()
    o2 = (
        await pg_client.post(
            "/api/v1/orders",
            headers=buyer_hdr,
            json={"items": [{"product_id": pid, "quantity": 1}]},
        )
    ).json()
    assert (await pg_client.post(f"/api/v1/orders/{o2['id']}/pay", headers=buyer_hdr)).status_code == 200

    # 核验同事务内已自动落盘 2 条 pending Outbox 事件！
    pending_cnt = await pg_session.scalar(
        select(func.count())
        .select_from(OutboxEvent)
        .where(OutboxEvent.status == OutboxEventStatus.PENDING.value)
    )
    assert pending_cnt == 2

    # 2. Outbox 断点恢复：RabbitMQ 宕机 -> Relay 失败留存（retry_count=1，零丢失）
    flaky_pub = FlakyMemoryPublisher(fail_mode=True)
    relay = OutboxRelay(flaky_pub, delay_sec=5, max_retries=5)
    s1 = await relay.relay_batch(pg_session)
    assert s1.scanned == 2 and s1.published == 0 and s1.retried == 2

    # 3. MQ 恢复 -> Relay 补发成功，全部标记 published！
    flaky_pub.fail_mode = False
    s2 = await relay.relay_batch(pg_session)
    assert s2.scanned == 2 and s2.published == 2 and s2.retried == 0
    assert len(flaky_pub.published) == 2

    # 4. 超时关单执行器实测（联动缓存失效 + Redis 秒杀池库存回补 + 幂等防重 + 已支付免疫！）
    mem_cache = InMemoryProductCache()
    mem_flash = InMemoryFlashSaleStore()
    await mem_flash.preload_stock(pid, stock=7)

    # 4a. 未支付订单 o1 自动关单并回补 PG 库存（7->9）与 Redis 秒杀池库存（7->9）
    res_o1 = await execute_auto_cancel_unpaid_order(
        pg_session,
        order_id=o1["id"],
        product_cache=mem_cache,
        flash_sale_store=mem_flash,
    )
    assert res_o1["action"] == "cancelled_and_restored"
    assert await mem_flash.get_remaining_stock(pid) == 9
    assert (await pg_session.scalar(select(Product.stock).where(Product.id == pid))) == 9
    assert (await pg_session.scalar(select(Order.status).where(Order.id == o1["id"]))) == OrderStatus.CANCELLED.value

    # 4b. 重复消费同一超时事件 -> 100% 幂等跳过，库存仍为 9 绝不多加！
    res_o1_dup = await execute_auto_cancel_unpaid_order(
        pg_session,
        order_id=o1["id"],
        product_cache=mem_cache,
        flash_sale_store=mem_flash,
    )
    assert res_o1_dup["action"] == "skipped_not_pending"
    assert await mem_flash.get_remaining_stock(pid) == 9

    # 4c. 已支付订单 o2 到期触发 -> 安全跳过，绝不误关已支付订单！
    res_o2 = await execute_auto_cancel_unpaid_order(
        pg_session,
        order_id=o2["id"],
        product_cache=mem_cache,
        flash_sale_store=mem_flash,
    )
    assert res_o2["action"] == "skipped_not_pending"
    assert (await pg_session.scalar(select(Order.status).where(Order.id == o2["id"]))) == OrderStatus.PAID.value


@pytest.mark.integration
def test_real_rabbitmq3_dlx_delay_roundtrip() -> None:
    """真实 RabbitMQ 3（--profile mq, 端口 5683）DLX 延迟队列端到端投递实测；未启 MQ 时优雅 skip！"""
    settings = get_settings()
    try:
        with Connection(settings.rabbitmq_url, connect_timeout=2) as conn:
            conn.ensure_connection(max_retries=1)
    except Exception as exc:
        pytest.skip(
            f"未检测到运行中的 P3 RabbitMQ 3 容器（{exc}），已跳过真 MQ 联调；"
            "启动命令：docker compose --profile mq up -d --wait"
        )

    publisher = RabbitMQDelayPublisher(settings.rabbitmq_url, connect_timeout=3.0)
    payload = json.dumps({"order_id": 999, "order_no": "ORD-MQ-PING-01"})
    publisher.publish_order_timeout_event(payload, delay_sec=1)

    dlx_ex = Exchange(ORDER_DLX_EXCHANGE, type="direct", durable=True)
    timeout_queue = Queue(
        name=ORDER_TIMEOUT_QUEUE,
        exchange=dlx_ex,
        routing_key=ORDER_TIMEOUT_ROUTING_KEY,
        durable=True,
    )
    received: list[dict[str, object]] = []

    def _cb(body, message) -> None:
        received.append(json.loads(body) if isinstance(body, str) else body)
        message.ack()

    with Connection(settings.rabbitmq_url, connect_timeout=3.0) as conn:
        with Consumer(conn, queues=[timeout_queue], callbacks=[_cb], accept=["json"]):
            for _ in range(10):
                if received:
                    break
                try:
                    conn.drain_events(timeout=0.5)
                except TimeoutError:
                    continue

    assert any(item.get("order_no") == "ORD-MQ-PING-01" for item in received)


@pytest.mark.integration
async def test_pg_outbox_table_clean_after_rollback(pg_engine: AsyncEngine) -> None:
    """直查真库验证 Savepoint 回滚后 outbox_events 同样 0 残留！"""
    async with pg_engine.connect() as fresh_conn:
        cnt = await fresh_conn.scalar(select(func.count()).select_from(OutboxEvent))
    assert cnt == 0
