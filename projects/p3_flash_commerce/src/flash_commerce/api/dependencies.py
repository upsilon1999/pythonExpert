"""P3 FastAPI 依赖注入装配中心：AsyncSession、AuthService、JWT 认证与 RBAC 角色守卫。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.exceptions import InvalidTokenError
from flash_commerce.core.security import TokenClaims, decode_jwt_token
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import AsyncUserRepositoryProtocol, TokenBlacklistProtocol
from flash_commerce.repositories.token_blacklist import RedisTokenBlacklist
from flash_commerce.repositories.user_repo import SqlAlchemyUserRepository
from flash_commerce.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_user_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncUserRepositoryProtocol:
    return SqlAlchemyUserRepository(session)


async def get_token_blacklist(request: Request) -> TokenBlacklistProtocol:
    return RedisTokenBlacklist(request.app.state.redis_client)


async def get_auth_service(
    user_repo: Annotated[AsyncUserRepositoryProtocol, Depends(get_user_repo)],
    blacklist: Annotated[TokenBlacklistProtocol, Depends(get_token_blacklist)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(user_repo=user_repo, blacklist=blacklist, settings=settings)


def get_current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenClaims:
    """身份认证依赖（Authentication）：验证 Bearer Access Token，失败返回 401。"""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 Bearer 身份认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_jwt_token(
            credentials.credentials,
            expected_type="access",
            settings=settings,
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_roles(*allowed_roles: UserRole | str) -> Callable[[TokenClaims], TokenClaims]:
    """RBAC 权限守卫工厂（Authorization）：验证角色权限，不足时返回 403 Forbidden！"""
    allowed = {r.value if isinstance(r, UserRole) else r for r in allowed_roles}

    def _guard(claims: Annotated[TokenClaims, Depends(get_current_claims)]) -> TokenClaims:
        if claims.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"权限不足：角色 '{claims.role}' 无权执行此操作（需要：{sorted(allowed)}）",
            )
        return claims

    return _guard
