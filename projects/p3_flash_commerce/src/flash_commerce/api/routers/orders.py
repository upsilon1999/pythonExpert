"""核心交易下单与订单状态机流转路由（/api/v1/orders）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status

from flash_commerce.api.dependencies import (
    enforce_flash_sale_rate_limit,
    get_current_claims,
    get_order_service,
    require_roles,
)
from flash_commerce.core.security import TokenClaims
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import OrderDTO
from flash_commerce.schemas.order import (
    FlashSaleOrderRequest,
    OrderCreateRequest,
    OrderPublic,
)
from flash_commerce.schemas.pagination import CursorPage
from flash_commerce.services.order_service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["订单与状态机履约"])
OrderServiceDep = Annotated[OrderService, Depends(get_order_service)]
CurrentUserDep = Annotated[TokenClaims, Depends(get_current_claims)]


@router.post(
    "",
    response_model=OrderPublic,
    status_code=status.HTTP_201_CREATED,
    summary="创建普通订单（支持 Idempotency-Key 幂等防重 + 按主键升序锁库存扣减）",
)
async def create_order(
    payload: OrderCreateRequest,
    claims: CurrentUserDep,
    service: OrderServiceDep,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=8, max_length=128),
    ] = None,
) -> OrderPublic:
    return await service.create_order(
        user_id=claims.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/flash-sale",
    response_model=OrderPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_flash_sale_rate_limit)],
    summary="高并发秒杀下单（令牌桶限流429 + Redis Lua 零超卖 + 一人一单 + Idempotency-Key 幂等）",
)
async def create_flash_sale_order(
    payload: FlashSaleOrderRequest,
    claims: CurrentUserDep,
    service: OrderServiceDep,
    idempotency_key: Annotated[
        str | None,
        Header(alias="Idempotency-Key", min_length=8, max_length=128),
    ] = None,
) -> OrderPublic:
    return await service.create_flash_sale_order(
        user_id=claims.user_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.get(
    "",
    response_model=CursorPage[OrderPublic],
    summary="游标分页查询当前用户的历史订单",
)
async def list_my_orders(
    claims: CurrentUserDep,
    service: OrderServiceDep,
    cursor: Annotated[str | None, Query(description="上一页返回的 next_cursor 不透明游标")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="每页返回条数（1~100）")] = 20,
) -> CursorPage[OrderPublic]:
    return await service.list_my_orders(user_id=claims.user_id, cursor=cursor, limit=limit)


@router.get(
    "/{order_id}",
    response_model=OrderPublic,
    summary="查询订单详情（严格 IDOR 权属校验：仅本人或管理员可见）",
)
async def get_order(
    order_id: int,
    claims: CurrentUserDep,
    service: OrderServiceDep,
) -> OrderDTO:
    return await service.get_order(
        order_id=order_id, actor_user_id=claims.user_id, actor_role=claims.role
    )


@router.post(
    "/{order_id}/pay",
    response_model=OrderPublic,
    summary="模拟支付订单（状态机：pending -> paid）",
)
async def pay_order(
    order_id: int,
    claims: CurrentUserDep,
    service: OrderServiceDep,
) -> OrderDTO:
    return await service.pay_order(
        order_id=order_id, actor_user_id=claims.user_id, actor_role=claims.role
    )


@router.post(
    "/{order_id}/cancel",
    response_model=OrderPublic,
    summary="取消待支付订单并原子回补库存（状态机：pending -> cancelled）",
)
async def cancel_order(
    order_id: int,
    claims: CurrentUserDep,
    service: OrderServiceDep,
) -> OrderDTO:
    return await service.cancel_order(
        order_id=order_id, actor_user_id=claims.user_id, actor_role=claims.role
    )


@router.post(
    "/{order_id}/ship",
    response_model=OrderPublic,
    summary="商家发货（RBAC：operator/admin；状态机：paid -> shipped）",
)
async def ship_order(
    order_id: int,
    service: OrderServiceDep,
    _claims: Annotated[TokenClaims, Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))],
) -> OrderDTO:
    return await service.ship_order(order_id=order_id)


@router.post(
    "/{order_id}/complete",
    response_model=OrderPublic,
    summary="买家确认收货完成订单（状态机：shipped -> completed）",
)
async def complete_order(
    order_id: int,
    claims: CurrentUserDep,
    service: OrderServiceDep,
) -> OrderDTO:
    return await service.complete_order(
        order_id=order_id, actor_user_id=claims.user_id, actor_role=claims.role
    )
