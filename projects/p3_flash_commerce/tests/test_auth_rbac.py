"""P3-flash-commerce MS-1 用户认证、双 Token 吊销与 RBAC 权限守卫异步测试套件。"""

from __future__ import annotations

import base64
import json

import httpx
import pytest

from flash_commerce.api.dependencies import get_token_blacklist, get_user_repo
from flash_commerce.core.security import hash_password
from flash_commerce.main import create_app
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


@pytest.fixture
def auth_test_env():
    app = create_app()
    user_repo = InMemoryUserRepository()
    blacklist = InMemoryTokenBlacklist()
    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist
    yield app, user_repo, blacklist
    app.dependency_overrides.clear()


async def test_register_login_profile_and_password_sanitization(auth_test_env) -> None:
    app, _repo, _bl = auth_test_env
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as c:
        # 禁止客户端注册时夹带 role="admin"（批量赋值防御）
        r_hack = await c.post(
            "/api/v1/auth/register",
            json={"username": "hacker", "email": "h@example.com", "password": "FlashBuy2026", "role": "admin"},
        )
        assert r_hack.status_code == 422

        # 正常注册 -> 201 且响应不含 password_hash
        r_reg = await c.post(
            "/api/v1/auth/register",
            json={"username": "alice", "email": "Alice@Example.com", "password": "FlashBuy2026"},
        )
        assert r_reg.status_code == 201
        reg_data = r_reg.json()
        assert reg_data["role"] == "user"
        assert "password_hash" not in reg_data

        # 错密码登录 -> 401
        r_bad_login = await c.post("/api/v1/auth/login", json={"username": "alice", "password": "WrongPassword1"})
        assert r_bad_login.status_code == 401

        # 正确登录 -> 双 Token
        r_login = await c.post("/api/v1/auth/login", json={"username": "alice", "password": "FlashBuy2026"})
        assert r_login.status_code == 200
        tokens = r_login.json()
        assert tokens["access_token"] and tokens["refresh_token"]

        # 持 Access Token 访问 /me -> 200
        r_me = await c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
        assert r_me.status_code == 200
        assert r_me.json()["username"] == "alice"


async def test_jwt_tampering_rejected(auth_test_env) -> None:
    app, _repo, _bl = auth_test_env
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as c:
        await c.post(
            "/api/v1/auth/register",
            json={"username": "eve", "email": "eve@example.com", "password": "FlashBuy2026"},
        )
        tokens = (await c.post("/api/v1/auth/login", json={"username": "eve", "password": "FlashBuy2026"})).json()

        # 篡改 Payload 将 role 改为 admin 但沿用原签名
        header_b64, payload_b64, sig_b64 = tokens["access_token"].split(".")
        raw_payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)))
        raw_payload["role"] = "admin"
        forged_b64 = base64.urlsafe_b64encode(
            json.dumps(raw_payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii").rstrip("=")
        forged_jwt = f"{header_b64}.{forged_b64}.{sig_b64}"

        r_admin = await c.get("/api/v1/auth/admin/ping", headers={"Authorization": f"Bearer {forged_jwt}"})
        assert r_admin.status_code == 401


async def test_dual_token_rotation_and_logout_revocation(auth_test_env) -> None:
    app, _repo, _bl = auth_test_env
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as c:
        await c.post(
            "/api/v1/auth/register",
            json={"username": "bob", "email": "bob@example.com", "password": "FlashBuy2026"},
        )
        tokens = (await c.post("/api/v1/auth/login", json={"username": "bob", "password": "FlashBuy2026"})).json()
        old_refresh = tokens["refresh_token"]

        # 禁止拿 Refresh Token 充当 Access Token 访问业务接口
        r_misuse = await c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_refresh}"})
        assert r_misuse.status_code == 401

        # 正常续期轮换
        r_ref = await c.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
        assert r_ref.status_code == 200
        new_refresh = r_ref.json()["refresh_token"]

        # 旧 Refresh Token 重放被拦截 401
        r_replay = await c.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
        assert r_replay.status_code == 401

        # 注销后新 Refresh Token 也被立即吊销
        r_out = await c.post("/api/v1/auth/logout", json={"refresh_token": new_refresh})
        assert r_out.status_code == 200
        r_after = await c.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert r_after.status_code == 401


async def test_rbac_role_guards_401_vs_403_vs_200(auth_test_env) -> None:
    app, repo, _bl = auth_test_env
    # 后台预置三种角色账号（模拟内部提权/初始化管理员）
    await repo.create_user(username="u_buyer", email="u@ex.com", password_hash=hash_password("Pass1234"), role=UserRole.USER.value)
    await repo.create_user(username="u_oper", email="o@ex.com", password_hash=hash_password("Pass1234"), role=UserRole.OPERATOR.value)
    await repo.create_user(username="u_admin", email="a@ex.com", password_hash=hash_password("Pass1234"), role=UserRole.ADMIN.value)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as c:
        # 未登录 -> 401
        assert (await c.get("/api/v1/auth/operator/ping")).status_code == 401

        buyer_tok = (await c.post("/api/v1/auth/login", json={"username": "u_buyer", "password": "Pass1234"})).json()["access_token"]
        oper_tok = (await c.post("/api/v1/auth/login", json={"username": "u_oper", "password": "Pass1234"})).json()["access_token"]
        admin_tok = (await c.post("/api/v1/auth/login", json={"username": "u_admin", "password": "Pass1234"})).json()["access_token"]

        # 普通买家：不可访运营与管理员接口（403 Forbidden）
        assert (await c.get("/api/v1/auth/operator/ping", headers={"Authorization": f"Bearer {buyer_tok}"})).status_code == 403
        assert (await c.get("/api/v1/auth/admin/ping", headers={"Authorization": f"Bearer {buyer_tok}"})).status_code == 403

        # 运营：可访运营接口（200），不可访管理员接口（403）
        assert (await c.get("/api/v1/auth/operator/ping", headers={"Authorization": f"Bearer {oper_tok}"})).status_code == 200
        assert (await c.get("/api/v1/auth/admin/ping", headers={"Authorization": f"Bearer {oper_tok}"})).status_code == 403

        # 管理员：全通（200）
        assert (await c.get("/api/v1/auth/operator/ping", headers={"Authorization": f"Bearer {admin_tok}"})).status_code == 200
        assert (await c.get("/api/v1/auth/admin/ping", headers={"Authorization": f"Bearer {admin_tok}"})).status_code == 200
