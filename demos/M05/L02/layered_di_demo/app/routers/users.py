"""用户 HTTP 路由层（Router）。

职责边界：
    1. 声明 URL 路径、HTTP 方法、请求/响应 Schema 与状态码；
    2. 通过 `Depends` 索取 `UserService` 与鉴权依赖；
    3. 把 Service 抛出的纯业务异常（DuplicateUserError / UserNotFoundError）翻译为 HTTP 状态码。
    严禁在本文件里直接写 SQL、写密码哈希或堆砌业务校验逻辑！
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.dependencies import get_user_service, verify_demo_api_key
from app.exceptions import DuplicateUserError, ReservedUsernameError, UserNotFoundError
from app.models.user import UserRecord
from app.schemas.user import UserCreate, UserListResponse, UserPublic
from app.services.user_service import UserService

router = APIRouter(prefix="/api/v1/users", tags=["用户管理（分层 DI 版）"])

UserServiceDep = Annotated[UserService, Depends(get_user_service)]


@router.post(
    "",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="注册新用户（需携带 X-API-Key，演示多依赖协作）",
)
def register_user(
    payload: UserCreate,
    service: UserServiceDep,
    _api_key: Annotated[str, Depends(verify_demo_api_key)],
) -> UserRecord:
    try:
        return service.register_user(payload)
    except ReservedUsernameError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DuplicateUserError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "",
    response_model=UserListResponse,
    summary="查询用户列表（回显当前注入的底层存储后端）",
)
def list_users(service: UserServiceDep) -> dict[str, object]:
    items = service.list_users()
    return {
        "storage_backend": service.backend_name,
        "total": len(items),
        "items": items,
    }


@router.get(
    "/{user_id}",
    response_model=UserPublic,
    summary="按 ID 查询用户",
)
def get_user(
    user_id: Annotated[int, Path(ge=1, description="用户 ID")],
    service: UserServiceDep,
) -> UserRecord:
    try:
        return service.get_user(user_id)
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
