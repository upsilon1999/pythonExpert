"""用户认证（注册/登录/刷新/注销）与 RBAC 演示守卫路由。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from flash_commerce.api.dependencies import (
    get_auth_service,
    get_current_claims,
    require_roles,
)
from flash_commerce.core.exceptions import (
    DuplicateUserError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenRevokedError,
    UserNotFoundError,
)
from flash_commerce.core.security import TokenClaims
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import UserDTO
from flash_commerce.schemas.auth import (
    RefreshTokenRequest,
    TokenPairResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from flash_commerce.services.auth_service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["用户认证与 RBAC"])
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="注册普通买家账号（强密码校验 + 慢哈希存库）",
)
async def register(payload: UserRegisterRequest, service: AuthServiceDep) -> UserDTO:
    try:
        return await service.register(payload, role=UserRole.USER)
    except DuplicateUserError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post(
    "/login",
    response_model=TokenPairResponse,
    summary="登录并签发双 Token（短命 Access + 长命 Refresh）",
)
async def login(payload: UserLoginRequest, service: AuthServiceDep) -> TokenPairResponse:
    try:
        return await service.login(payload.username, payload.password)
    except InvalidCredentialsError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    summary="使用 Refresh Token 轮换新双 Token（旧 jti 自动进黑名单防重放）",
)
async def refresh_token(payload: RefreshTokenRequest, service: AuthServiceDep) -> TokenPairResponse:
    try:
        return await service.refresh(payload.refresh_token)
    except (InvalidTokenError, TokenRevokedError, UserNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="注销登录（吊销当前 Refresh Token）",
)
async def logout(payload: RefreshTokenRequest, service: AuthServiceDep) -> dict[str, str]:
    try:
        await service.logout(payload.refresh_token)
    except InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    return {"message": "注销成功"}


@router.get(
    "/me",
    response_model=UserPublic,
    summary="获取当前登录用户资料（任意已认证角色）",
)
async def get_me(
    claims: Annotated[TokenClaims, Depends(get_current_claims)],
    service: AuthServiceDep,
) -> UserDTO:
    try:
        return await service.get_profile(claims.user_id)
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/operator/ping",
    summary="运营/管理员专属探针（演示 RBAC operator + admin 守卫）",
)
async def operator_only_ping(
    claims: Annotated[TokenClaims, Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))],
) -> dict[str, str]:
    return {"status": "ok", "operator": claims.username, "role": claims.role}


@router.get(
    "/admin/ping",
    summary="系统管理员专属探针（演示 RBAC admin 独占守卫）",
)
async def admin_only_ping(
    claims: Annotated[TokenClaims, Depends(require_roles(UserRole.ADMIN))],
) -> dict[str, str]:
    return {"status": "ok", "admin": claims.username, "role": claims.role}
