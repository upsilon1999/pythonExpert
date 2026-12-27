"""P3 FastAPI 依赖注入装配中心：AsyncSession、三大业务 Service、JWT 认证与 RBAC 角色守卫。"""

from __future__ import annotations

import math
from collections.abc import AsyncIterator, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.exceptions import InvalidTokenError, RateLimitExceededError
from flash_commerce.core.security import TokenClaims, decode_jwt_token
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import (
    AsyncOrderRepositoryProtocol,
    AsyncProductRepositoryProtocol,
    AsyncUserRepositoryProtocol,
    FlashSaleStoreProtocol,
    IdempotencyStoreProtocol,
    ProductCacheProtocol,
    RateLimiterProtocol,
    TokenBlacklistProtocol,
)
from flash_commerce.repositories.flash_sale_store import RedisFlashSaleStore
from flash_commerce.repositories.idempotency_store import RedisIdempotencyStore
from flash_commerce.repositories.order_repo import SqlAlchemyOrderRepository
from flash_commerce.repositories.product_cache import RedisProductCache
from flash_commerce.repositories.product_repo import SqlAlchemyProductRepository
from flash_commerce.repositories.rate_limiter import RedisTokenBucketLimiter
from flash_commerce.repositories.token_blacklist import RedisTokenBlacklist
from flash_commerce.repositories.user_repo import SqlAlchemyUserRepository
from flash_commerce.services.auth_service import AuthService
from flash_commerce.services.order_service import OrderService
from flash_commerce.services.product_service import ProductService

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


async def get_product_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncProductRepositoryProtocol:
    return SqlAlchemyProductRepository(session)


async def get_order_repo(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AsyncOrderRepositoryProtocol:
    return SqlAlchemyOrderRepository(session)


async def get_token_blacklist(request: Request) -> TokenBlacklistProtocol:
    return RedisTokenBlacklist(request.app.state.redis_client)


async def get_product_cache(request: Request) -> ProductCacheProtocol:
    return RedisProductCache(request.app.state.redis_client)


async def get_flash_sale_store(request: Request) -> FlashSaleStoreProtocol:
    return RedisFlashSaleStore(request.app.state.redis_client)


async def get_idempotency_store(request: Request) -> IdempotencyStoreProtocol:
    return RedisIdempotencyStore(request.app.state.redis_client)


async def get_rate_limiter(request: Request) -> RateLimiterProtocol:
    return RedisTokenBucketLimiter(request.app.state.redis_client)


async def get_auth_service(
    user_repo: Annotated[AsyncUserRepositoryProtocol, Depends(get_user_repo)],
    blacklist: Annotated[TokenBlacklistProtocol, Depends(get_token_blacklist)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(user_repo=user_repo, blacklist=blacklist, settings=settings)


async def get_product_service(
    product_repo: Annotated[AsyncProductRepositoryProtocol, Depends(get_product_repo)],
    product_cache: Annotated[ProductCacheProtocol, Depends(get_product_cache)],
    flash_sale_store: Annotated[FlashSaleStoreProtocol, Depends(get_flash_sale_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductService:
    return ProductService(
        product_repo=product_repo,
        product_cache=product_cache,
        flash_sale_store=flash_sale_store,
        settings=settings,
    )


async def get_order_service(
    order_repo: Annotated[AsyncOrderRepositoryProtocol, Depends(get_order_repo)],
    product_cache: Annotated[ProductCacheProtocol, Depends(get_product_cache)],
    flash_sale_store: Annotated[FlashSaleStoreProtocol, Depends(get_flash_sale_store)],
    idempotency_store: Annotated[IdempotencyStoreProtocol, Depends(get_idempotency_store)],
) -> OrderService:
    return OrderService(
        order_repo=order_repo,
        product_cache=product_cache,
        flash_sale_store=flash_sale_store,
        idempotency_store=idempotency_store,
    )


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


async def enforce_flash_sale_rate_limit(
    response: Response,
    claims: Annotated[TokenClaims, Depends(get_current_claims)],
    limiter: Annotated[RateLimiterProtocol, Depends(get_rate_limiter)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """秒杀接口用户级分布式令牌桶限流守卫：超限返回标准 HTTP 429 + Retry-After 响应头！"""
    if not settings.rate_limit_enabled:
        return
    decision = await limiter.allow(
        bucket_key=f"flash_sale:user:{claims.user_id}",
        capacity=settings.flash_sale_rate_capacity,
        refill_rate=settings.flash_sale_rate_refill_per_sec,
    )
    response.headers["X-RateLimit-Limit"] = str(decision.limit)
    response.headers["X-RateLimit-Remaining"] = str(decision.remaining)
    if not decision.allowed:
        retry_sec = max(1, math.ceil(decision.retry_after_ms / 1000.0))
        raise RateLimitExceededError(
            f"请求过于频繁，触发秒杀限流保护，请在 {retry_sec} 秒后重试",
            limit=decision.limit,
            remaining=decision.remaining,
            retry_after_sec=retry_sec,
        )
