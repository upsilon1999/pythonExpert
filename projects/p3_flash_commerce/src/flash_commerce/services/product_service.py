"""商品管理与游标分页业务服务（零 FastAPI 框架耦合）。"""

from __future__ import annotations

from flash_commerce.core.exceptions import DuplicateSkuError, ProductNotFoundError
from flash_commerce.repositories.base import AsyncProductRepositoryProtocol, ProductDTO
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor
from flash_commerce.schemas.product import ProductCreateRequest, ProductPublic


class ProductService:
    def __init__(self, product_repo: AsyncProductRepositoryProtocol) -> None:
        self._products = product_repo

    async def create_product(self, payload: ProductCreateRequest) -> ProductDTO:
        if await self._products.get_by_sku(payload.sku) is not None:
            raise DuplicateSkuError(f"商品 SKU '{payload.sku}' 已存在")
        return await self._products.create_product(
            sku=payload.sku,
            name=payload.name,
            description=payload.description,
            price=payload.price,
            stock=payload.stock,
        )

    async def get_product(self, product_id: int) -> ProductDTO:
        product = await self._products.get_by_id(product_id)
        if product is None:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
        return product

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO:
        return await self._products.adjust_stock(product_id, delta=delta)

    async def list_products(
        self,
        *,
        cursor: str | None,
        limit: int,
    ) -> CursorPage[ProductPublic]:
        cursor_id = decode_id_cursor(cursor) if cursor is not None else None
        rows, has_more = await self._products.list_cursor(
            cursor_id=cursor_id,
            limit=limit,
            active_only=True,
        )
        next_cursor = encode_id_cursor(rows[-1].id) if has_more and rows else None
        return CursorPage[ProductPublic](
            items=[ProductPublic.model_validate(r) for r in rows],
            next_cursor=next_cursor,
            has_more=has_more,
            limit=limit,
        )
