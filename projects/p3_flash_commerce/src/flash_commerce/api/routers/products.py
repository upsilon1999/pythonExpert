"""商品管理与游标分页路由（/api/v1/products）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from flash_commerce.api.dependencies import get_product_service, require_roles
from flash_commerce.core.security import TokenClaims
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import ProductDTO
from flash_commerce.schemas.order import FlashSalePreloadResponse
from flash_commerce.schemas.pagination import CursorPage
from flash_commerce.schemas.product import (
    ProductCreateRequest,
    ProductPublic,
    ProductStockAdjustRequest,
)
from flash_commerce.services.product_service import ProductService

router = APIRouter(prefix="/api/v1/products", tags=["商品与库存管理"])
ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]


@router.get(
    "",
    response_model=CursorPage[ProductPublic],
    summary="游标分页浏览上架商品（高性能 Keyset Pagination，无深分页性能衰减）",
)
async def list_products(
    service: ProductServiceDep,
    cursor: Annotated[str | None, Query(description="上一页返回的 next_cursor 不透明游标")] = None,
    limit: Annotated[int, Query(ge=1, le=100, description="每页返回条数（1~100）")] = 20,
) -> CursorPage[ProductPublic]:
    return await service.list_products(cursor=cursor, limit=limit)


@router.get(
    "/{product_id}",
    response_model=ProductPublic,
    summary="查询单个商品详情与当前库存",
)
async def get_product(product_id: int, service: ProductServiceDep) -> ProductDTO:
    return await service.get_product(product_id)


@router.post(
    "",
    response_model=ProductPublic,
    status_code=status.HTTP_201_CREATED,
    summary="上架新商品（RBAC：仅限运营 operator 或管理员 admin）",
)
async def create_product(
    payload: ProductCreateRequest,
    service: ProductServiceDep,
    _claims: Annotated[TokenClaims, Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))],
) -> ProductDTO:
    return await service.create_product(payload)


@router.patch(
    "/{product_id}/stock",
    response_model=ProductPublic,
    summary="增量调整商品库存（RBAC：仅限 operator/admin；行锁保护防负库存）",
)
async def adjust_product_stock(
    product_id: int,
    payload: ProductStockAdjustRequest,
    service: ProductServiceDep,
    _claims: Annotated[TokenClaims, Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))],
) -> ProductDTO:
    return await service.adjust_stock(product_id, delta=payload.delta)


@router.post(
    "/{product_id}/flash-sale/preload",
    response_model=FlashSalePreloadResponse,
    summary="预热秒杀库存至 Redis（RBAC：仅限 operator/admin；开启 Lua 原子预扣防超卖）",
)
async def preload_flash_sale(
    product_id: int,
    service: ProductServiceDep,
    _claims: Annotated[TokenClaims, Depends(require_roles(UserRole.OPERATOR, UserRole.ADMIN))],
) -> FlashSalePreloadResponse:
    stock = await service.preload_flash_sale_stock(product_id)
    return FlashSalePreloadResponse(
        product_id=product_id,
        preloaded_stock=stock,
        message=f"已成功将商品 ID={product_id} 的 {stock} 件库存预热至 Redis 秒杀池",
    )
