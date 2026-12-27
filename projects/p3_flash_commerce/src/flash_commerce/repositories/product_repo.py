"""商品异步仓储：SQLAlchemy 2.0 PostgreSQL 实现 + 纯内存单测实现。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from flash_commerce.core.exceptions import (
    DuplicateSkuError,
    InsufficientStockError,
    ProductNotFoundError,
)
from flash_commerce.models.product import Product
from flash_commerce.repositories.base import ProductDTO


class SqlAlchemyProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_dto(row: Product) -> ProductDTO:
        return ProductDTO(
            id=row.id,
            sku=row.sku,
            name=row.name,
            description=row.description,
            price=row.price,
            stock=row.stock,
            is_active=row.is_active,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def get_by_id(self, product_id: int) -> ProductDTO | None:
        row = await self._session.scalar(select(Product).where(Product.id == product_id))
        return self._to_dto(row) if row is not None else None

    async def get_by_sku(self, sku: str) -> ProductDTO | None:
        row = await self._session.scalar(select(Product).where(Product.sku == sku))
        return self._to_dto(row) if row is not None else None

    async def create_product(
        self,
        *,
        sku: str,
        name: str,
        description: str,
        price: Decimal,
        stock: int,
    ) -> ProductDTO:
        entity = Product(
            sku=sku,
            name=name,
            description=description,
            price=price,
            stock=stock,
            is_active=True,
        )
        self._session.add(entity)
        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise DuplicateSkuError(f"商品 SKU '{sku}' 已存在") from exc
        return self._to_dto(entity)

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO:
        stmt = select(Product).where(Product.id == product_id).with_for_update()
        row = await self._session.scalar(stmt)
        if row is None:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
        if row.stock + delta < 0:
            raise InsufficientStockError(
                f"商品 '{row.sku}' 当前库存仅剩 {row.stock} 件，无法扣减 {abs(delta)} 件"
            )
        row.stock += delta
        await self._session.commit()
        return self._to_dto(row)

    async def list_cursor(
        self,
        *,
        cursor_id: int | None,
        limit: int,
        active_only: bool = True,
    ) -> tuple[list[ProductDTO], bool]:
        """游标分页核心技巧：多查 1 条（limit + 1）精准判定 has_more，无需昂贵的 COUNT(*)！"""
        stmt = select(Product)
        if active_only:
            stmt = stmt.where(Product.is_active.is_(True))
        if cursor_id is not None:
            stmt = stmt.where(Product.id < cursor_id)
        stmt = stmt.order_by(Product.id.desc()).limit(limit + 1)

        rows = list((await self._session.scalars(stmt)).all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        return [self._to_dto(r) for r in page_rows], has_more


class InMemoryProductRepository:
    """毫秒级单元测试专用纯内存商品仓储（支持与 InMemoryOrderRepository 共享库存状态）。"""

    def __init__(self) -> None:
        self._next_id = 1
        self._by_id: dict[int, ProductDTO] = {}

    async def get_by_id(self, product_id: int) -> ProductDTO | None:
        return self._by_id.get(product_id)

    async def get_by_sku(self, sku: str) -> ProductDTO | None:
        for p in self._by_id.values():
            if p.sku == sku:
                return p
        return None

    async def create_product(
        self,
        *,
        sku: str,
        name: str,
        description: str,
        price: Decimal,
        stock: int,
    ) -> ProductDTO:
        if await self.get_by_sku(sku) is not None:
            raise DuplicateSkuError(f"商品 SKU '{sku}' 已存在")
        pid = self._next_id
        self._next_id += 1
        now = datetime.now(UTC)
        dto = ProductDTO(
            id=pid,
            sku=sku,
            name=name,
            description=description,
            price=price,
            stock=stock,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        self._by_id[pid] = dto
        return dto

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO:
        product = self._by_id.get(product_id)
        if product is None:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
        if product.stock + delta < 0:
            raise InsufficientStockError(
                f"商品 '{product.sku}' 当前库存仅剩 {product.stock} 件，无法扣减 {abs(delta)} 件"
            )
        product.stock += delta
        product.updated_at = datetime.now(UTC)
        return product

    async def list_cursor(
        self,
        *,
        cursor_id: int | None,
        limit: int,
        active_only: bool = True,
    ) -> tuple[list[ProductDTO], bool]:
        candidates = [
            p
            for p in self._by_id.values()
            if (not active_only or p.is_active) and (cursor_id is None or p.id < cursor_id)
        ]
        candidates.sort(key=lambda p: p.id, reverse=True)
        has_more = len(candidates) > limit
        return candidates[:limit], has_more
