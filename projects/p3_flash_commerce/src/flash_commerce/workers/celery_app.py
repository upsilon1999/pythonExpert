r"""P3 MS-3 Celery 5 生产级异步任务应用配置（RabbitMQ Broker + Redis Backend + 可靠性调优）。

Windows 11 PowerShell 启动 Celery Worker 命令（牢记 Windows 必须加 --pool=solo！）：
    cd E:\workspace\pythonExpert\projects\p3_flash_commerce
    $env:PYTHONPATH = "src"
    celery -A flash_commerce.workers.celery_app:celery_app worker --loglevel=info --pool=solo

启动 Celery Beat 定时调度器（每 5 秒触发一次 Outbox Relay 扫表补发）：
    celery -A flash_commerce.workers.celery_app:celery_app beat --loglevel=info
"""

from __future__ import annotations

from celery import Celery

from flash_commerce.core.config import get_settings


def create_celery_app() -> Celery:
    settings = get_settings()
    app = Celery(
        "flash_commerce",
        broker=settings.rabbitmq_url,
        backend=settings.celery_result_backend,
        include=["flash_commerce.workers.tasks"],
    )
    # 工业界四大生产可靠性调优铁律：
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        # 1. 任务真正执行完毕后再向 RabbitMQ 发送 ACK（防 Worker 崩溃丢任务！）
        task_acks_late=True,
        # 2. Worker 意外强杀（OOM / SIGKILL）时重新入队而非静默丢弃
        task_reject_on_worker_lost=True,
        # 3. 每次仅预取 1 条任务，防止慢任务饿死其他空闲 Worker
        worker_prefetch_multiplier=1,
        # 4. 限制任务结果在 Redis 中的保留时长，防止内存泄漏
        result_expires=3600,
        # 5. Celery Beat 定时驱动 Outbox Relay 扫表投递（默认每 5 秒）
        beat_schedule={
            "relay-pending-outbox-events-every-5s": {
                "task": "flash_commerce.dispatch_outbox_events",
                "schedule": 5.0,
            },
        },
    )
    return app


celery_app = create_celery_app()
