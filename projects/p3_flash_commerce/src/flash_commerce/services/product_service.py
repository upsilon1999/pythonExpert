"""商品管理、游标分页与 MS-2 防穿透/防击穿/防雪崩缓存业务服务（零 FastAPI 耦合）。"""

from __future__ import annotations

import asyncio
import random
import uuid

from flash_commerce.core.config import Settings, get_settings
from flash_commerce.core.exceptions import (
    DuplicateSkuError,
    FlashSaleNotActiveError,
    ProductNotFoundError,
)
from flash_commerce.repositories.base import (
    AsyncProductRepositoryProtocol,
    CacheLookupStatus,
    FlashSaleStoreProtocol,
    ProductCacheProtocol,
    ProductDTO,
)
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor
from flash_commerce.schemas.product import ProductCreateRequest, ProductPublic


class ProductService:
    def __init__(
        self,
        product_repo: AsyncProductRepositoryProtocol,
        product_cache: ProductCacheProtocol | None = None,
        flash_sale_store: FlashSaleStoreProtocol | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._products = product_repo
        self._cache = product_cache
        self._flash_sale = flash_sale_store
        self._settings = settings or get_settings()

    def _compute_jittered_ttl(self) -> int:
        """防缓存雪崩：基础 TTL + 随机抖动，打散热点商品集体过期尖峰。"""
        base = self._settings.product_cache_ttl_sec
        jitter = self._settings.product_cache_jitter_sec
        return base + (random.randint(0, jitter) if jitter > 0 else 0)

    async def create_product(self, payload: ProductCreateRequest) -> ProductDTO:
        if await self._products.get_by_sku(payload.sku) is not None:
            raise DuplicateSkuError(f"商品 SKU '{payload.sku}' 已存在")
        created = await self._products.create_product(
            sku=payload.sku,
            name=payload.name,
            description=payload.description,
            price=payload.price,
            stock=payload.stock,
        )
        # 清理可能残留的空值占位缓存，确保新商品立即可见
        if self._cache is not None:
            await self._cache.delete_product(created.id)
        return created

    async def get_product(self, product_id: int) -> ProductDTO:
        # 防缓存穿透第一道闸门：非法非正整数 ID 直接拒绝，绝不碰 Redis 和 PG！
        if product_id <= 0:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

        if self._cache is None:
            product = await self._products.get_by_id(product_id)
            if product is None:
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
            return product

        # 工业级防穿透 + 防击穿（分布式互斥锁 + Double-Check）+ 防雪崩读取链路
        for _attempt in range(40):
            lookup = await self._cache.get_product(product_id)
            if lookup.status is CacheLookupStatus.HIT and lookup.product is not None:
                return lookup.product
            if lookup.status is CacheLookupStatus.NULL_HIT:
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

            token = uuid.uuid4().hex
            acquired = await self._cache.acquire_rebuild_lock(
                product_id,
                token=token,
                ttl_ms=self._settings.product_cache_lock_ttl_ms,
            )
            if acquired:
                try:
                    # Double-Check：防止抢锁前 1ms 刚被上一个持锁协程重建完毕
                    second_lookup = await self._cache.get_product(product_id)
                    if (
                        second_lookup.status is CacheLookupStatus.HIT
                        and second_lookup.product is not None
                    ):
                        return second_lookup.product
                    if second_lookup.status is CacheLookupStatus.NULL_HIT:
                        raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

                    product = await self._products.get_by_id(product_id)
                    if product is None:
                        await self._cache.set_null(
                            product_id,
                            ttl_sec=self._settings.product_cache_null_ttl_sec,
                        )
                        raise ProductNotFoundError(f"商品 ID={product_id} 不存在")

                    await self._cache.set_product(
                        product,
                        ttl_sec=self._compute_jittered_ttl(),
                    )
                    return product
                finally:
                    await self._cache.release_rebuild_lock(product_id, token=token)

            # 未抢到锁：错峰短暂退避后重读缓存，等待持锁者重建
            await asyncio.sleep(0.015 + random.uniform(0.0, 0.015))

        # 极端兜底：超过最大等待轮次回源查库，确保高可用不无限阻塞
        product = await self._products.get_by_id(product_id)
        if product is None:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在")
        return product

    async def adjust_stock(self, product_id: int, *, delta: int) -> ProductDTO:
        # 双写一致性铁律（Cache-Aside Write-Invalidate）：先更新 DB 提交，再删除缓存！
        updated = await self._products.adjust_stock(product_id, delta=delta)
        if self._cache is not None:
            await self._cache.delete_product(product_id)
        return updated

    async def preload_flash_sale_stock(self, product_id: int) -> int:
        """运营开启秒杀活动前，将 PostgreSQL 当前实时库存预热灌入 Redis 秒杀库存池。"""
        if self._flash_sale is None:
            raise FlashSaleNotActiveError("未配置秒杀库存存储")
        product = await self._products.get_by_id(product_id)
        if product is None or not product.is_active:
            raise ProductNotFoundError(f"商品 ID={product_id} 不存在或已下架")
        await self._flash_sale.preload_stock(product.id, stock=product.stock)
        return product.stock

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
