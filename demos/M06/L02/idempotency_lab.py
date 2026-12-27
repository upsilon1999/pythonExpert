"""M06-L02 L3 核心实验二：接口幂等性全方案实证（支付回调 5 并发防重入账 + Idempotency-Key 下单防重）。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M06\L02\docker-compose.yml up -d --wait
    2. python .\demos\M06\L02\idempotency_lab.py
    3. docker compose -f .\demos\M06\L02\docker-compose.yml down -v

你将亲眼看到两组真实 PG 16 + Redis 7 幂等性攻防实验：
    1. 支付网关因超时重发 5 次相同回调（tx_id='PAY-2026-8888'，金额 ¥100.00）：
       - ❌ 无幂等保护：账户余额被重复入账 5 次（0 -> 500.00，严重财务资损！）
       - ✅ DB 唯一约束幂等表（payment_callbacks.tx_id UNIQUE）+ 状态机条件更新：
            5 次并发回调仅入账 1 次（0 -> 100.00），其余 4 次优雅幂等返回成功！
    2. 弱网用户连点 5 次下单携带同一请求头 Idempotency-Key：
       - 仅创建 1 笔订单，其余重放请求原样返回同一订单号；若篡改同 Key 的请求参数则直接拦截 409！
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from decimal import Decimal

import asyncpg
import redis.asyncio as aioredis

PG_DSN = os.getenv(
    "M06_L02_PG_DSN",
    "postgresql://idem_user:idem_pass@127.0.0.1:15462/idem_shop_db",
)
REDIS_URL = os.getenv("M06_L02_REDIS_URL", "redis://127.0.0.1:16402/0")


async def init_tables(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS merchant_wallets (
                merchant_id INTEGER PRIMARY KEY,
                balance NUMERIC(12, 2) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS payment_callbacks (
                id BIGSERIAL PRIMARY KEY,
                tx_id VARCHAR(64) NOT NULL UNIQUE,
                order_no VARCHAR(64) NOT NULL,
                amount NUMERIC(12, 2) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS demo_orders (
                order_no VARCHAR(64) PRIMARY KEY,
                status VARCHAR(20) NOT NULL,
                amount NUMERIC(12, 2) NOT NULL
            );
            TRUNCATE TABLE merchant_wallets, payment_callbacks, demo_orders RESTART IDENTITY;
            INSERT INTO merchant_wallets (merchant_id, balance) VALUES (1, 0.00);
            INSERT INTO demo_orders (order_no, status, amount) VALUES ('ORD-PAY-001', 'pending', 100.00);
            """
        )


async def exp1_payment_callback_idempotency(pool: asyncpg.Pool) -> None:
    print("=" * 78)
    print("实验一（核心 L3）：支付网关 5 次并发重复回调（无幂等资损 vs DB 唯一约束幂等表）")
    print("=" * 78)

    # --- 1A. 反面教材：无幂等表，直接读-改-写或直接叠加余额 ---
    await init_tables(pool)

    async def naive_callback(amount: Decimal) -> str:
        async with pool.acquire() as conn:
            await conn.execute(
                "UPDATE merchant_wallets SET balance = balance + $1 WHERE merchant_id = 1",
                amount,
            )
        return "credited"

    await asyncio.gather(*(naive_callback(Decimal("100.00")) for _ in range(5)))
    async with pool.acquire() as conn:
        bad_balance = await conn.fetchval("SELECT balance FROM merchant_wallets WHERE merchant_id = 1")
    print(f"  [❌ 无幂等保护  ] 支付网关连发 5 次 ¥100 回调 -> 商户余额 = ¥{bad_balance}  <-- 资损！多入账 ¥400！")
    assert bad_balance == Decimal("500.00")

    # --- 1B. 工业标准：同一事务内插入唯一约束幂等表 + 订单状态机条件更新 + 账务入账 ---
    await init_tables(pool)

    async def idempotent_callback(tx_id: str, order_no: str, amount: Decimal) -> str:
        async with pool.acquire() as conn:
            async with conn.transaction():
                # 核心防线 1：往唯一约束幂等表插流水（ON CONFLICT DO NOTHING 原子判重！）
                inserted = await conn.fetchval(
                    """
                    INSERT INTO payment_callbacks (tx_id, order_no, amount)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (tx_id) DO NOTHING
                    RETURNING id
                    """,
                    tx_id,
                    order_no,
                    amount,
                )
                if inserted is None:
                    # 已被其他并发请求处理过：直接幂等返回成功，告诉支付网关无需再重试！
                    return "duplicate_ignored_ok"

                # 核心防线 2：订单状态机条件更新（仅 pending 允许变为 paid）
                updated = await conn.execute(
                    "UPDATE demo_orders SET status = 'paid' WHERE order_no = $1 AND status = 'pending'",
                    order_no,
                )
                if updated == "UPDATE 1":
                    await conn.execute(
                        "UPDATE merchant_wallets SET balance = balance + $1 WHERE merchant_id = 1",
                        amount,
                    )
                return "credited_once"

    results = await asyncio.gather(
        *(idempotent_callback("PAY-2026-8888", "ORD-PAY-001", Decimal("100.00")) for _ in range(5))
    )
    async with pool.acquire() as conn:
        good_balance = await conn.fetchval("SELECT balance FROM merchant_wallets WHERE merchant_id = 1")
        order_status = await conn.fetchval("SELECT status FROM demo_orders WHERE order_no = 'ORD-PAY-001'")
    credited_cnt = results.count("credited_once")
    ignored_cnt = results.count("duplicate_ignored_ok")
    print(
        f"  [✅ 唯一约束幂等] 支付网关连发 5 次 ¥100 回调 -> 实际入账={credited_cnt} 次 | "
        f"幂等拦截={ignored_cnt} 次 | 商户余额=¥{good_balance} | 订单状态={order_status}\n"
    )
    assert good_balance == Decimal("100.00") and credited_cnt == 1 and ignored_cnt == 4


async def exp2_idempotency_key_api_replay(rds: aioredis.Redis) -> None:
    print("=" * 78)
    print("实验二（L3）：客户端 Idempotency-Key 请求头防弱网连点重复下单 + 指纹防篡改")
    print("=" * 78)
    await rds.flushdb()

    created_orders: list[dict[str, object]] = []

    def payload_fingerprint(payload: dict[str, object]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    async def create_order_with_idem_key(idem_key: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        redis_key = f"lab:idem:{idem_key}"
        fp = payload_fingerprint(payload)
        placeholder = json.dumps({"state": "processing", "fingerprint": fp})

        # 原子占位：首个请求抢到执行权，并发重复请求立刻感知
        claimed = await rds.set(redis_key, placeholder, nx=True, ex=3600)
        if not claimed:
            existing_raw = await rds.get(redis_key)
            existing = json.loads(existing_raw)
            if existing["fingerprint"] != fp:
                return 409, {"error": "IDEMPOTENCY_CONFLICT", "detail": "相同 Idempotency-Key 不允许复用在不同请求参数上！"}
            if existing["state"] == "processing":
                return 409, {"error": "IDEMPOTENCY_IN_PROGRESS", "detail": "请求正在处理中，请稍后重试"}
            return 201, existing["response"]

        # 模拟真正建单落库（耗时 40ms）
        await asyncio.sleep(0.04)
        order_resp: dict[str, object] = {
            "order_no": f"ORD-{uuid.uuid4().hex[:8].upper()}",
            "product_id": payload["product_id"],
            "quantity": payload["quantity"],
        }
        created_orders.append(order_resp)
        await rds.set(
            redis_key,
            json.dumps({"state": "completed", "fingerprint": fp, "response": order_resp}),
            ex=3600,
        )
        return 201, order_resp

    # 1. 弱网瞬间 3 并发连点同一个 Idempotency-Key
    req_body = {"product_id": 1, "quantity": 2}
    burst = await asyncio.gather(
        *(create_order_with_idem_key("idem-buyer-001", req_body) for _ in range(3))
    )
    ok_res = [body for status, body in burst if status == 201]
    in_prog = [body for status, body in burst if status == 409]
    print(f"  [1. 瞬间 3 并发连点] 建单成功={len(ok_res)} | 并发进行中拦截(409)={len(in_prog)} | 真实建单总数={len(created_orders)}")
    assert len(created_orders) == 1

    # 2. 网络恢复后客户端拿相同 Idempotency-Key 重试 -> 原样返回同一订单号，绝不重复建单！
    replay_status, replay_body = await create_order_with_idem_key("idem-buyer-001", req_body)
    print(f"  [2. 相同 Key 重放  ] HTTP {replay_status} -> 返回原订单号 {replay_body['order_no']}（真实建单总数仍为 {len(created_orders)}！）")
    assert replay_status == 201 and replay_body["order_no"] == created_orders[0]["order_no"] and len(created_orders) == 1

    # 3. 拿同一个 Idempotency-Key 偷偷把数量从 2 改成 99 -> 指纹不匹配直接 409 拒绝！
    tamper_status, tamper_body = await create_order_with_idem_key("idem-buyer-001", {"product_id": 1, "quantity": 99})
    print(f"  [3. 同 Key 篡改参数] HTTP {tamper_status} -> {tamper_body['error']}：{tamper_body['detail']}")
    assert tamper_status == 409 and tamper_body["error"] == "IDEMPOTENCY_CONFLICT"


async def main() -> None:
    pool = await asyncpg.create_pool(PG_DSN, min_size=5, max_size=20)
    rds = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        await exp1_payment_callback_idempotency(pool)
        await exp2_idempotency_key_api_replay(rds)
    finally:
        await rds.aclose()
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
