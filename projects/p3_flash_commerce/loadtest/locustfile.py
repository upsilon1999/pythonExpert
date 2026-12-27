"""P3-flash-commerce MS-2 Locust 高并发阶梯压测脚本（支持 MS-1 直连 DB vs MS-2 Redis Lua 对比）。

前置条件（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. 启动中间件并初始化表：
       docker compose up -d --wait
       alembic upgrade head
    2. 启动后端服务：
       uvicorn flash_commerce.main:app --app-dir src --host 127.0.0.1 --port 8000
    3. 准备秒杀商品与预热库存（或直接运行 loadtest/ms1_vs_ms2_benchmark.py 一键自动对比！）
    4. 启动 Locust Web 压测控制台（打开浏览器 http://127.0.0.1:8089）：
       locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000
    5. 或无头模式命令行一键压测 20 秒（50 并发用户，每秒递增 10 人）：
       locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000 --headless -u 50 -r 10 -t 20s

环境变量可调：
    - TARGET_PRODUCT_ID：被压测秒杀商品 ID（默认 1）
    - LOADTEST_MODE    ：ms2（默认，走缓存详情 + Lua 秒杀 + 限流429）或 ms1（直连 DB /api/v1/orders）
"""

from __future__ import annotations

import os
import uuid

from locust import HttpUser, between, task

TARGET_PRODUCT_ID = int(os.getenv("TARGET_PRODUCT_ID", "1"))
LOADTEST_MODE = os.getenv("LOADTEST_MODE", "ms2").lower()


class FlashCommerceBuyer(HttpUser):
    """仿真秒杀买家：注册登录领 JWT -> 高频刷新商品详情（读）+ 抢购下单（写）。"""

    wait_time = between(0.05, 0.2)

    def on_start(self) -> None:
        uid = uuid.uuid4().hex[:10]
        username = f"lt_{uid}"
        password = "LoadTest2026"
        self.client.post(
            "/api/v1/auth/register",
            json={"username": username, "email": f"{username}@load.test", "password": password},
            name="/api/v1/auth/register",
        )
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            name="/api/v1/auth/login",
        )
        token = resp.json().get("access_token", "") if resp.status_code == 200 else ""
        self.auth_headers = {"Authorization": f"Bearer {token}"}

    @task(4)
    def view_hot_product(self) -> None:
        """高频刷商品详情（权重 4：验证 Redis 防击穿缓存读吞吐与低 P99 延迟）。"""
        self.client.get(
            f"/api/v1/products/{TARGET_PRODUCT_ID}",
            name="/api/v1/products/{id}",
        )

    @task(2)
    def attempt_purchase(self) -> None:
        """抢购下单（权重 2：验证 201 中签、409 售罄/一人一单、429 优雅限流均无 5xx 崩溃！）。"""
        headers = {
            **self.auth_headers,
            "Idempotency-Key": f"lt-idem-{uuid.uuid4().hex}",
        }
        if LOADTEST_MODE == "ms1":
            with self.client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": TARGET_PRODUCT_ID, "quantity": 1}]},
                name="MS1:/api/v1/orders (DB锁)",
                catch_response=True,
            ) as resp:
                if resp.status_code in (201, 409):
                    resp.success()
                else:
                    resp.failure(f"意外状态码 {resp.status_code}")
            return

        with self.client.post(
            "/api/v1/orders/flash-sale",
            headers=headers,
            json={"product_id": TARGET_PRODUCT_ID, "quantity": 1},
            name="MS2:/api/v1/orders/flash-sale (Lua+限流)",
            catch_response=True,
        ) as resp:
            # 201=抢购成功, 409=售罄或一人一单拦截, 429=令牌桶优雅限流 —— 均属预期业务防护！
            if resp.status_code in (201, 409, 429):
                resp.success()
            else:
                resp.failure(f"意外状态码 {resp.status_code}: {resp.text[:120]}")
