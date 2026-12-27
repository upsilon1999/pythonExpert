"""用户认证、双 Token 轮换与注销吊销业务服务（零 FastAPI 耦合）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from flash_commerce.core.config import Settings
from flash_commerce.core.exceptions import (
    DuplicateUserError,
    InvalidCredentialsError,
    TokenRevokedError,
    UserNotFoundError,
)
from flash_commerce.core.security import (
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import (
    AsyncUserRepositoryProtocol,
    TokenBlacklistProtocol,
    UserDTO,
)
from flash_commerce.schemas.auth import TokenPairResponse, UserRegisterRequest


class AuthService:
    def __init__(
        self,
        user_repo: AsyncUserRepositoryProtocol,
        blacklist: TokenBlacklistProtocol,
        settings: Settings,
    ) -> None:
        self._users = user_repo
        self._blacklist = blacklist
        self._settings = settings

    def _issue_token_pair(self, user: UserDTO) -> TokenPairResponse:
        access_token, _, expires_in = create_jwt_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
            token_type="access",
            expires_delta=timedelta(minutes=self._settings.jwt_access_expire_minutes),
            settings=self._settings,
        )
        refresh_token, _, _ = create_jwt_token(
            user_id=user.id,
            username=user.username,
            role=user.role,
            token_type="refresh",
            expires_delta=timedelta(days=self._settings.jwt_refresh_expire_days),
            settings=self._settings,
        )
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
        )

    async def register(
        self,
        payload: UserRegisterRequest,
        *,
        role: UserRole = UserRole.USER,
    ) -> UserDTO:
        if await self._users.get_by_username(payload.username) is not None:
            raise DuplicateUserError(f"用户名 '{payload.username}' 已被注册")
        if await self._users.get_by_email(payload.email) is not None:
            raise DuplicateUserError(f"邮箱 '{payload.email}' 已被占用")
        return await self._users.create_user(
            username=payload.username,
            email=payload.email,
            password_hash=hash_password(payload.password),
            role=role.value,
        )

    async def login(self, username: str, password: str) -> TokenPairResponse:
        user = await self._users.get_by_username(username)
        # 安全铁律：无论用户不存在还是密码错误，统一抛出相同的模糊错误，防攻击者探测有效账号！
        if user is None or not user.is_active or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError("用户名或密码错误")
        return self._issue_token_pair(user)

    async def refresh(self, refresh_token: str) -> TokenPairResponse:
        claims = decode_jwt_token(refresh_token, expected_type="refresh", settings=self._settings)
        if await self._blacklist.is_revoked(claims.jti):
            raise TokenRevokedError("Refresh Token 已被吊销或已使用，请重新登录")

        user = await self._users.get_by_id(claims.user_id)
        if user is None or not user.is_active:
            raise UserNotFoundError("账户不存在或已被禁用")

        # Refresh Rotation：旧 Refresh Token 立即写入黑名单（按剩余有效期自动过期）
        remaining = max(1, claims.exp_timestamp - int(datetime.now(UTC).timestamp()))
        await self._blacklist.revoke(claims.jti, ttl_sec=remaining)
        return self._issue_token_pair(user)

    async def logout(self, refresh_token: str) -> None:
        claims = decode_jwt_token(refresh_token, expected_type="refresh", settings=self._settings)
        remaining = max(1, claims.exp_timestamp - int(datetime.now(UTC).timestamp()))
        await self._blacklist.revoke(claims.jti, ttl_sec=remaining)

    async def get_profile(self, user_id: int) -> UserDTO:
        user = await self._users.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UserNotFoundError("账户不存在或已被禁用")
        return user
