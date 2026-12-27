"""P3-flash-commerce 真实 PostgreSQL 16 异步集成测试（外层事务 + Savepoint 自动回滚零脏数据）。"""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from flash_commerce.models.user import User

pytestmark = pytest.mark.integration


async def test_pg_register_duplicate_and_rollback(pg_client: httpx.AsyncClient) -> None:
    payload = {"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"}
    r1 = await pg_client.post("/api/v1/auth/register", json=payload)
    assert r1.status_code == 201
    assert r1.json()["username"] == "pg_alice"

    # 同用例内重复注册 -> 命中真实 PG 查重，返回 RFC 7807 409
    r2 = await pg_client.post("/api/v1/auth/register", json=payload)
    assert r2.status_code == 409
    assert r2.json()["code"] == "AUTH_DUPLICATE_USER"


async def test_pg_repeat_same_username_zero_dirty_data(pg_client: httpx.AsyncClient) -> None:
    """再次注册完全相同的 pg_alice 与 pg_alice@example.com：全绿证明上个用例已彻底回滚！"""
    payload = {"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"}
    resp = await pg_client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201


async def test_pg_full_auth_and_refresh_lifecycle(pg_client: httpx.AsyncClient) -> None:
    reg = await pg_client.post(
        "/api/v1/auth/register",
        json={"username": "pg_alice", "email": "pg_alice@example.com", "password": "FlashBuy2026"},
    )
    assert reg.status_code == 201

    login = await pg_client.post(
        "/api/v1/auth/login",
        json={"username": "pg_alice", "password": "FlashBuy2026"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = await pg_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "pg_alice@example.com"

    ref = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    # 旧 Refresh Token 重放被拦截 401
    replay = await pg_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert replay.status_code == 401


async def test_pg_users_table_clean_after_rollbacks(pg_engine: AsyncEngine) -> None:
    """绕过测试夹具直查真实 PostgreSQL 16，证明 pg_alice 零残留！"""
    async with pg_engine.connect() as fresh_conn:
        cnt = await fresh_conn.scalar(
            select(func.count()).select_from(User).where(User.username == "pg_alice")
        )
    assert cnt == 0
