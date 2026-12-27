"""M05-L06 L3 核心实证：5 个独立异步集成测试反复写入同一唯一主键，全绿且真库残留 0 行！"""

from __future__ import annotations

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from app import LabOrder, LabUser


async def test_01_create_alice_and_commit(async_client: httpx.AsyncClient) -> None:
    resp = await async_client.post("/users", json={"username": "same_alice"})
    assert resp.status_code == 201
    assert resp.json()["username"] == "same_alice"


async def test_02_create_identical_alice_again_no_conflict(async_client: httpx.AsyncClient) -> None:
    """如果上个用例没回滚，这里必定因为唯一索引触发 409！全绿证明已彻底隔离！"""
    resp = await async_client.post("/users", json={"username": "same_alice"})
    assert resp.status_code == 201

    # 同一个用例内故意重复插第 2 次：验证真实 PG 唯一约束与内部 rollback 依然正常工作！
    dup_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert dup_resp.status_code == 409


async def test_03_multi_commit_order_flow_still_rolls_back(async_client: httpx.AsyncClient) -> None:
    """同一个用例内连续触发 2 次业务 commit()（建用户 + 下单），用例结束依然全部回滚！"""
    u_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert u_resp.status_code == 201
    uid = u_resp.json()["id"]

    o_resp = await async_client.post(
        "/orders",
        json={"order_no": "ORD-SAME-001", "user_id": uid, "amount": "199.90"},
    )
    assert o_resp.status_code == 201

    list_resp = await async_client.get("/orders")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1
    assert list_resp.json()[0]["order_no"] == "ORD-SAME-001"


async def test_04_repeat_same_order_no_zero_pollution(async_client: httpx.AsyncClient) -> None:
    """再次写入完全相同的用户名与订单号，验证用例之间 0 顺序依赖、任意重跑全绿！"""
    u_resp = await async_client.post("/users", json={"username": "same_alice"})
    assert u_resp.status_code == 201
    o_resp = await async_client.post(
        "/orders",
        json={"order_no": "ORD-SAME-001", "user_id": u_resp.json()["id"], "amount": "299.00"},
    )
    assert o_resp.status_code == 201


async def test_05_verify_real_pg_tables_completely_empty(db_engine: AsyncEngine) -> None:
    """硬核终极验真：绕过测试会话，直接连真实 PostgreSQL 16 核查两张表行数为 0！"""
    async with db_engine.connect() as fresh_conn:
        user_count = await fresh_conn.scalar(select(func.count()).select_from(LabUser))
        order_count = await fresh_conn.scalar(select(func.count()).select_from(LabOrder))
    assert user_count == 0
    assert order_count == 0
