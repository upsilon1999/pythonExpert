"""M05-L04 核心 L2/L3 Demo：密码慢哈希对比 + JWT 篡改攻击实证 + 双 Token 吊销 + FastAPI RBAC 守卫。

4 大安全核心实证：
  实验 1：MD5 裸哈希（同密码同密文、毫秒算万次）vs 加盐内存困难慢哈希（Argon2id / scrypt）；
  实验 2：Base64URL 无密钥解剖 JWT 明文 + 黑客篡改 `role: user -> admin` 被服务端签名秒拒 401；
  实验 3：双 Token（Access + Refresh）续期轮换 + `jti` 吊销黑名单 + 防 Refresh 冒充 Access；
  实验 4：FastAPI RBAC 角色守卫 `require_roles(...)` 精准区分 `401 未认证` 与 `403 无权限`。

运行方式（Windows 11 PowerShell，在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M05\\L04\\jwt_rbac_demo\\jwt_tamper_and_rbac_lab.py
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

# ==============================================================================
# 1. 密码慢哈希引擎（优先 Argon2id，未装 argon2-cffi 时无缝使用 OWASP 推荐标准库 scrypt）
# ==============================================================================
try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher()
except ImportError:
    _ARGON2 = None
    _Argon2Mismatch = Exception  # type: ignore[assignment,misc]


def hash_password_slow(raw_password: str) -> str:
    """使用加盐内存困难慢哈希（Argon2id 或 OpenSSL scrypt）生成不可逆密码摘要。"""
    if _ARGON2 is not None:
        return _ARGON2.hash(raw_password)
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(raw_password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"$scrypt$n={n},r={r},p={p}${salt.hex()}${dk.hex()}"


def verify_password_slow(raw_password: str, stored_hash: str) -> bool:
    """使用常量时间比对校验密码，防御时序侧信道攻击。"""
    if stored_hash.startswith("$argon2") and _ARGON2 is not None:
        try:
            return bool(_ARGON2.verify(stored_hash, raw_password))
        except _Argon2Mismatch:
            return False
    if stored_hash.startswith("$scrypt$"):
        _, _scheme, params_str, salt_hex, expected_hex = stored_hash.split("$", maxsplit=4)
        kv = dict(item.split("=") for item in params_str.split(","))
        actual = hashlib.scrypt(
            raw_password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(kv["n"]),
            r=int(kv["r"]),
            p=int(kv["p"]),
            dklen=32,
        )
        return hmac.compare_digest(actual.hex(), expected_hex)
    return False


# ==============================================================================
# 2. JWT 签发、验签与 Refresh Token 吊销黑名单（生产环境黑名单存 Redis 带 TTL！）
# ==============================================================================
JWT_SECRET_KEY = "demo-only-super-long-random-secret-key-at-least-32-bytes-2026"
JWT_ALGORITHM = "HS256"

# 模拟 Redis 吊销黑名单：记录被退出登录或已轮换作废的 Refresh Token jti
REVOKED_REFRESH_JTIS: set[str] = set()


def create_token(
    *,
    subject: str,
    username: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
) -> tuple[str, str]:
    now = datetime.now(UTC)
    jti = uuid.uuid4().hex
    payload = {
        "sub": subject,
        "username": username,
        "role": role,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    encoded = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded, jti


def decode_and_verify_token(token: str, *, expected_type: str) -> dict[str, object]:
    """严格校验签名、过期时间、算法白名单与 token_type，缺一不可！"""
    try:
        payload: dict[str, object] = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],  # 安全铁律：必须显式传算法白名单，防 alg=none 攻击！
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token 已过期，请刷新或重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"无效或被篡改的 Token（{type(exc).__name__}）",
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token 类型不匹配：预期 {expected_type!r}，实际 {payload.get('type')!r}",
        )
    return payload


def decode_jwt_payload_without_secret(token: str) -> dict[str, object]:
    """证明 JWT Payload 仅仅是 Base64URL 编码（透明玻璃信封，任何人无需密钥即可偷看！）。"""
    parts = token.split(".")
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))


# ==============================================================================
# 3. FastAPI RBAC 鉴权依赖与演示接口
# ==============================================================================
app = FastAPI(title="M05-L04 JWT 与 RBAC 安全实验室", version="1.0.0")
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class CurrentUser:
    user_id: str
    username: str
    role: str


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> CurrentUser:
    """身份认证依赖（Authentication）：验证你是谁，失败返回 401。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="未提供 Bearer Authorization 请求头",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_and_verify_token(credentials.credentials, expected_type="access")
    return CurrentUser(
        user_id=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
    )


def require_roles(*allowed_roles: str) -> Callable[[CurrentUser], CurrentUser]:
    """权限控制工厂（RBAC Authorization）：验证你有没有权，失败返回 403！"""

    def _checker(current_user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：当前角色 '{current_user.role}' 无权访问，仅允许 {list(allowed_roles)}",
            )
        return current_user

    return _checker


class RefreshRequest(BaseModel):
    refresh_token: str


@app.post("/api/v1/auth/refresh")
async def refresh_tokens(body: RefreshRequest) -> dict[str, str]:
    """双 Token 轮换（Rotation）：验证 Refresh Token 未被吊销后，吊销旧 jti 并签发新一对 Token！"""
    payload = decode_and_verify_token(body.refresh_token, expected_type="refresh")
    old_jti = str(payload["jti"])
    if old_jti in REVOKED_REFRESH_JTIS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh Token 已被吊销或已使用过，请重新登录！",
        )
    REVOKED_REFRESH_JTIS.add(old_jti)
    new_access, _ = create_token(
        subject=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
        token_type="access",
        expires_delta=timedelta(minutes=15),
    )
    new_refresh, _ = create_token(
        subject=str(payload["sub"]),
        username=str(payload["username"]),
        role=str(payload["role"]),
        token_type="refresh",
        expires_delta=timedelta(days=7),
    )
    return {"access_token": new_access, "refresh_token": new_refresh, "token_type": "bearer"}


@app.post("/api/v1/auth/logout")
async def logout(body: RefreshRequest) -> dict[str, str]:
    payload = decode_and_verify_token(body.refresh_token, expected_type="refresh")
    REVOKED_REFRESH_JTIS.add(str(payload["jti"]))
    return {"message": "已注销登录并吊销当前 Refresh Token"}


@app.get("/api/v1/me")
async def read_profile(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict[str, str]:
    return {"user_id": user.user_id, "username": user.username, "role": user.role}


@app.get("/api/v1/campaigns")
async def manage_campaigns(
    user: Annotated[CurrentUser, Depends(require_roles("operator", "admin"))],
) -> dict[str, str]:
    return {"message": f"欢迎运营/管理员 {user.username} 进入秒杀活动配置台"}


@app.get("/api/v1/admin/audit")
async def admin_audit_logs(
    user: Annotated[CurrentUser, Depends(require_roles("admin"))],
) -> dict[str, str]:
    return {"message": f"最高权限通行：管理员 {user.username} 正在查看核心财务审计日志"}


# ==============================================================================
# 4. 自动化 4 大安全实证主程序
# ==============================================================================
async def main() -> None:
    print("=" * 78)
    print(" M05-L04 安全实证：慢哈希 vs MD5 + JWT 篡改防御 + 双 Token 吊销 + RBAC 401/403")
    print("=" * 78)

    # --------------------------------------------------------------------------
    # 实验 1：MD5 裸哈希 vs 加盐内存困难慢哈希
    # --------------------------------------------------------------------------
    print("\n[实验 1] 密码学底线：MD5 裸哈希（危险！）vs 加盐慢哈希（Argon2id / scrypt）")
    raw = "Pass123456"
    t0 = time.perf_counter()
    md5_1 = hashlib.md5(raw.encode()).hexdigest()
    md5_2 = hashlib.md5(raw.encode()).hexdigest()
    for _ in range(10_000):
        hashlib.md5(raw.encode()).hexdigest()
    md5_10k_ms = (time.perf_counter() - t0) * 1000

    t1 = time.perf_counter()
    slow_1 = hash_password_slow(raw)
    slow_2 = hash_password_slow(raw)
    slow_single_ms = (time.perf_counter() - t1) * 1000 / 2
    algo_label = "Argon2id" if _ARGON2 is not None else "OpenSSL scrypt (OWASP 内存困难慢哈希)"

    print(f"  -> ❌ MD5 两次结果完全相同：{md5_1 == md5_2} ({md5_1[:16]}...) | 算 10,000 次仅需 {md5_10k_ms:.2f} ms！")
    print(f"  -> ✅ {algo_label} 两次随机盐密文完全不同：{slow_1 != slow_2} | 单次耗时 ≈ {slow_single_ms:.1f} ms")
    print(f"     密文 1：{slow_1[:56]}...")
    print(f"     密文 2：{slow_2[:56]}...")
    assert verify_password_slow(raw, slow_1) and verify_password_slow(raw, slow_2)
    assert not verify_password_slow("WrongPass", slow_1)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # ----------------------------------------------------------------------
        # 实验 2：JWT 明文解剖 + 篡改 role: user -> admin 攻击被秒拒 401！
        # ----------------------------------------------------------------------
        print("\n[实验 2] JWT 透明解剖 + 黑客伪造 role='admin' 篡改实验")
        alice_access, _ = create_token(
            subject="1001",
            username="alice",
            role="user",
            token_type="access",
            expires_delta=timedelta(minutes=15),
        )
        alice_refresh, _ = create_token(
            subject="1001",
            username="alice",
            role="user",
            token_type="refresh",
            expires_delta=timedelta(days=7),
        )
        unverified = decode_jwt_payload_without_secret(alice_access)
        print(f"  -> 无需密钥即可 Base64URL 看到明文 Payload：{unverified}")
        print("     ⚠️ 安全铁律：JWT 是防篡改的“透明封蜡信封”，绝不是加密保险箱！严禁塞入敏感隐私！")

        # 构造篡改后的 Token：把 Payload 的 role 改成 admin，但黑客没有密钥，只能保留原签名
        header_b64, _payload_b64, sig_b64 = alice_access.split(".")
        forged_payload = {**unverified, "role": "admin"}
        forged_b64 = base64.urlsafe_b64encode(
            json.dumps(forged_payload, separators=(",", ":")).encode("utf-8")
        ).decode("ascii").rstrip("=")
        tampered_token = f"{header_b64}.{forged_b64}.{sig_b64}"

        r_tampered = await client.get(
            "/api/v1/admin/audit",
            headers={"Authorization": f"Bearer {tampered_token}"},
        )
        assert r_tampered.status_code == 401
        print(f"  -> 🛡️ 提交篡改版 JWT（role=admin）访问管理员接口 => 秒拒 {r_tampered.status_code}：{r_tampered.json()['detail']}")

        # ----------------------------------------------------------------------
        # 实验 3：双 Token 机制（防 Refresh 冒充 Access + 轮换 + 吊销拦截）
        # ----------------------------------------------------------------------
        print("\n[实验 3] 双 Token 机制：防混用 + Refresh 轮换 + 注销吊销拦截")
        r_wrong_type = await client.get(
            "/api/v1/me",
            headers={"Authorization": f"Bearer {alice_refresh}"},
        )
        assert r_wrong_type.status_code == 401
        print(f"  -> 拿 Refresh Token 冒充 Access Token 访问 /me => 拦截 {r_wrong_type.status_code}：{r_wrong_type.json()['detail']}")

        r_refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": alice_refresh})
        assert r_refreshed.status_code == 200
        new_refresh = r_refreshed.json()["refresh_token"]
        print("  -> 使用 Refresh Token 续期成功，已颁发新 Access + Refresh，并自动作废旧 jti！")

        r_replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": alice_refresh})
        assert r_replay.status_code == 401
        print(f"  -> 攻击者重放旧 Refresh Token => 拦截 {r_replay.status_code}：{r_replay.json()['detail']}")

        r_logout = await client.post("/api/v1/auth/logout", json={"refresh_token": new_refresh})
        assert r_logout.status_code == 200
        r_after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
        assert r_after_logout.status_code == 401
        print(f"  -> 用户注销后再拿新 Refresh Token 续期 => 拦截 {r_after_logout.status_code}：{r_after_logout.json()['detail']}")

        # ----------------------------------------------------------------------
        # 实验 4：RBAC 权限守卫精准区分 401（未登录）vs 403（已登录但无权）
        # ----------------------------------------------------------------------
        print("\n[实验 4] RBAC 角色权限守卫：精准区分 401 Unauthorized vs 403 Forbidden")
        op_access, _ = create_token(
            subject="1002", username="op_bob", role="operator", token_type="access", expires_delta=timedelta(minutes=15)
        )
        admin_access, _ = create_token(
            subject="1003", username="root_carol", role="admin", token_type="access", expires_delta=timedelta(minutes=15)
        )

        r_no_auth = await client.get("/api/v1/me")
        r_user_me = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {alice_access}"})
        r_user_admin = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {alice_access}"})
        r_op_camp = await client.get("/api/v1/campaigns", headers={"Authorization": f"Bearer {op_access}"})
        r_op_admin = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {op_access}"})
        r_admin_ok = await client.get("/api/v1/admin/audit", headers={"Authorization": f"Bearer {admin_access}"})

        assert r_no_auth.status_code == 401
        assert r_user_me.status_code == 200
        assert r_user_admin.status_code == 403
        assert r_op_camp.status_code == 200
        assert r_op_admin.status_code == 403
        assert r_admin_ok.status_code == 200

        print(f"  -> 未带 Token 访 /me                 => {r_no_auth.status_code} Unauthorized")
        print(f"  -> 普通用户 alice 访 /me             => {r_user_me.status_code} OK ({r_user_me.json()})")
        print(f"  -> 普通用户 alice 访 /admin/audit    => {r_user_admin.status_code} Forbidden ({r_user_admin.json()['detail']})")
        print(f"  -> 运营 op_bob 访 /campaigns         => {r_op_camp.status_code} OK ({r_op_camp.json()['message']})")
        print(f"  -> 运营 op_bob 访 /admin/audit       => {r_op_admin.status_code} Forbidden")
        print(f"  -> 管理员 root_carol 访 /admin/audit => {r_admin_ok.status_code} OK ({r_admin_ok.json()['message']})")

    print("\n" + "=" * 78)
    print(" 全部 4 大项 M05-L04 安全与 RBAC 自动化实证 100% 通过！")
    print("=" * 78)


if __name__ == "__main__":
    asyncio.run(main())
