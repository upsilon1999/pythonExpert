"""密码慢哈希（Argon2id 优先 + OWASP 标准库 scrypt 兜底）与 PyJWT 双 Token 引擎。"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from flash_commerce.core.config import Settings
from flash_commerce.core.exceptions import InvalidTokenError

try:
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import VerifyMismatchError as _Argon2Mismatch

    _ARGON2 = _Argon2Hasher()
except ImportError:
    _ARGON2 = None
    _Argon2Mismatch = Exception  # type: ignore[assignment,misc]


def hash_password(raw_password: str) -> str:
    """使用加盐内存困难慢哈希生成密码摘要（优先 Argon2id，无扩展包时自动使用 OpenSSL scrypt）。"""
    if _ARGON2 is not None:
        return _ARGON2.hash(raw_password)
    salt = secrets.token_bytes(16)
    n, r, p = 16384, 8, 1
    dk = hashlib.scrypt(raw_password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"$scrypt$n={n},r={r},p={p}${salt.hex()}${dk.hex()}"


def verify_password(raw_password: str, stored_hash: str) -> bool:
    """常量时间校验明文密码与存储哈希，防御时序攻击。"""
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


@dataclass(frozen=True, slots=True)
class TokenClaims:
    """验签通过后的结构化 JWT 声明载荷。"""

    user_id: int
    username: str
    role: str
    token_type: str
    jti: str
    exp_timestamp: int


def create_jwt_token(
    *,
    user_id: int,
    username: str,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    settings: Settings,
) -> tuple[str, str, int]:
    """签发带唯一 jti 与过期时间的 JWT，返回 (token_str, jti, expires_in_seconds)。"""
    now = datetime.now(UTC)
    exp = now + expires_delta
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "type": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    encoded = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded, jti, int(expires_delta.total_seconds())


def decode_jwt_token(token: str, *, expected_type: str, settings: Settings) -> TokenClaims:
    """严格验证签名、算法白名单、有效期与 token_type。"""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidTokenError("Token 已过期，请刷新或重新登录") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError(f"Token 无效或签名被篡改（{type(exc).__name__}）") from exc

    actual_type = str(payload.get("type", ""))
    if actual_type != expected_type:
        raise InvalidTokenError(f"Token 类型错误：预期 {expected_type!r}，实际 {actual_type!r}")

    try:
        return TokenClaims(
            user_id=int(payload["sub"]),
            username=str(payload["username"]),
            role=str(payload["role"]),
            token_type=actual_type,
            jti=str(payload["jti"]),
            exp_timestamp=int(payload["exp"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidTokenError("Token 载荷缺少必要声明字段") from exc
