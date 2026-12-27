"""订单下单、秒杀 Redis Lua 原子预扣、Idempotency-Key 幂等防重与 IDOR 防御服务（零 FastAPI 耦合）。"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from flash_commerce.core.exceptions import (
    DuplicateFlashPurchaseError,
    FlashSaleNotActiveError,
    IdempotencyConflictError,
    IdempotencyInProgressError,
    InsufficientStockError,
    OrderAccessDeniedError,
    OrderNotFoundError,
)
from flash_commerce.models.order import OrderStatus
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import (
    AsyncOrderRepositoryProtocol,
    FlashDeductStatus,
    FlashSaleStoreProtocol,
    IdempotencyClaimStatus,
    IdempotencyStoreProtocol,
    OrderDTO,
    ProductCacheProtocol,
)
from flash_commerce.schemas.order import (
    FlashSaleOrderRequest,
    OrderCreateRequest,
    OrderPublic,
)
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor


class OrderService:
    def __init__(
        self,
        order_repo: AsyncOrderRepositoryProtocol,
        product_cache: ProductCacheProtocol | None = None,
        flash_sale_store: FlashSaleStoreProtocol | None = None,
        idempotency_store: IdempotencyStoreProtocol | None = None,
    ) -> None:
        self._orders = order_repo
        self._product_cache = product_cache
        self._flash_sale = flash_sale_store
        self._idempotency = idempotency_store

    async def _invalidate_product_caches(self, product_ids: list[int]) -> None:
        """双写一致性联动：下单扣库存或取消回补库存提交后，主动失效受影响商品详情缓存。"""
        if self._product_cache is None:
            return
        for pid in product_ids:
            await self._product_cache.delete_product(pid)

    @staticmethod
    def _generate_order_no() -> str:
        stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        return f"ORD-{stamp}-{secrets.token_hex(4).upper()}"

    @staticmethod
    def _fingerprint_payload(payload_dict: dict[str, object]) -> str:
        raw = json.dumps(payload_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _assert_owner_or_admin(
        order: OrderDTO,
        *,
        actor_user_id: int,
        actor_role: str,
    ) -> None:
        """安全红线：水平越权（IDOR）防线——普通买家与运营不可窥视或操作他人订单！"""
        if order.user_id != actor_user_id and actor_role != UserRole.ADMIN.value:
            raise OrderAccessDeniedError(f"无权访问或操作他人订单（order_id={order.id}）")

    async def _run_with_idempotency(
        self,
        *,
        scope_key: str | None,
        fingerprint: str,
        producer: Callable[[], Awaitable[OrderDTO]],
    ) -> OrderPublic:
        """通用幂等执行外壳：支持重放返回原结果、并发进行中拦截与参数指纹防篡改。"""
        if scope_key is None or self._idempotency is None:
            return OrderPublic.model_validate(await producer())

        claim = await self._idempotency.claim(scope_key=scope_key, fingerprint=fingerprint)
        if claim.status is IdempotencyClaimStatus.REPLAY and claim.cached_body is not None:
            return OrderPublic.model_validate(claim.cached_body)
        if claim.status is IdempotencyClaimStatus.FINGERPRINT_MISMATCH:
            raise IdempotencyConflictError(
                "相同的 Idempotency-Key 不能用于不同的请求参数，请更换新的幂等键"
            )
        if claim.status is IdempotencyClaimStatus.IN_PROGRESS:
            raise IdempotencyInProgressError("相同幂等键的请求正在处理中，请稍后重试")

        try:
            dto = await producer()
        except Exception:
            # 业务校验失败或系统异常时释放占位键，允许客户端修正参数后安全重试
            await self._idempotency.release(scope_key=scope_key)
            raise

        public_order = OrderPublic.model_validate(dto)
        await self._idempotency.complete(
            scope_key=scope_key,
            fingerprint=fingerprint,
            response_body=public_order.model_dump(mode="json"),
        )
        return public_order

    async def create_order(
        self,
        *,
        user_id: int,
        payload: OrderCreateRequest,
        idempotency_key: str | None = None,
    ) -> OrderPublic:
        # 合并同单重复商品并按 product_id 升序排列：既消除重复明细，又确保行锁顺序一致防死锁！
        merged_quantities: dict[int, int] = {}
        for item in payload.items:
            merged_quantities[item.product_id] = (
                merged_quantities.get(item.product_id, 0) + item.quantity
            )
        sorted_items = sorted(merged_quantities.items(), key=lambda pair: pair[0])

        scope_key = f"order:{user_id}:{idempotency_key}" if idempotency_key else None
        fingerprint = self._fingerprint_payload({"items": sorted_items})

        async def _produce() -> OrderDTO:
            order = await self._orders.create_order_with_stock_deduction(
                user_id=user_id,
                order_no=self._generate_order_no(),
                items_by_product_id=sorted_items,
            )
            await self._invalidate_product_caches([pid for pid, _ in sorted_items])
            return order

        return await self._run_with_idempotency(
            scope_key=scope_key,
            fingerprint=fingerprint,
            producer=_produce,
        )

    async def create_flash_sale_order(
        self,
        *,
        user_id: int,
        payload: FlashSaleOrderRequest,
        idempotency_key: str | None = None,
    ) -> OrderPublic:
        """MS-2 秒杀核心下单链路：Idempotency-Key 幂等 + Redis Lua 原子预扣抗洪峰 + DB 异常精准回滚！"""
        if self._flash_sale is None:
            raise FlashSaleNotActiveError("当前未启用 Redis 秒杀库存引擎")

        scope_key = f"flash:{user_id}:{idempotency_key}" if idempotency_key else None
        fingerprint = self._fingerprint_payload(
            {"product_id": payload.product_id, "quantity": payload.quantity}
        )

        async def _produce() -> OrderDTO:
            # 第一道高并发抗写铁闸：Redis 单线程 Lua 原子预扣 + 一人一单防刷（绝不打穿 PG 行锁！）
            deduct = await self._flash_sale.try_deduct(  # type: ignore[union-attr]
                product_id=payload.product_id,
                user_id=user_id,
                quantity=payload.quantity,
            )
            if deduct.status is FlashDeductStatus.NOT_ACTIVE:
                raise FlashSaleNotActiveError(
                    f"商品 ID={payload.product_id} 尚未开启秒杀预热，请先由运营预热库存"
                )
            if deduct.status is FlashDeductStatus.DUPLICATE_BUYER:
                raise DuplicateFlashPurchaseError(
                    f"您已成功抢购过商品 ID={payload.product_id}（秒杀商品限购 1 单）"
                )
            if deduct.status is FlashDeductStatus.INSUFFICIENT_STOCK:
                raise InsufficientStockError(
                    f"商品 ID={payload.product_id} 秒杀库存已抢光"
                )

            # 仅极少数中签者进入 PostgreSQL 落单；若 DB 落单失败，必须原子回滚 Redis 预扣防少卖！
            try:
                order = await self._orders.create_order_with_stock_deduction(
                    user_id=user_id,
                    order_no=self._generate_order_no(),
                    items_by_product_id=[(payload.product_id, payload.quantity)],
                )
            except Exception:
                await self._flash_sale.rollback_deduct(  # type: ignore[union-attr]
                    product_id=payload.product_id,
                    user_id=user_id,
                    quantity=payload.quantity,
                )
                raise

            await self._invalidate_product_caches([payload.product_id])
            return order

        return await self._run_with_idempotency(
            scope_key=scope_key,
            fingerprint=fingerprint,
            producer=_produce,
        )

    async def get_order(
        self,
        *,
        order_id: int,
        actor_user_id: int,
        actor_role: str,
    ) -> OrderDTO:
        order = await self._orders.get_by_id(order_id)
        if order is None:
            raise OrderNotFoundError(f"订单 ID={order_id} 不存在")
        self._assert_owner_or_admin(
            order, actor_user_id=actor_user_id, actor_role=actor_role
        )
        return order

    async def list_my_orders(
        self,
        *,
        user_id: int,
        cursor: str | None,
        limit: int,
    ) -> CursorPage[OrderPublic]:
        cursor_id = decode_id_cursor(cursor) if cursor is not None else None
        rows, has_more = await self._orders.list_by_user_cursor(
            user_id=user_id,
            cursor_id=cursor_id,
            limit=limit,
        )
        next_cursor = encode_id_cursor(rows[-1].id) if has_more and rows else None
        return CursorPage[OrderPublic](
            items=[OrderPublic.model_validate(r) for r in rows],
            next_cursor=next_cursor,
            has_more=has_more,
            limit=limit,
        )

    async def pay_order(
        self,
        *,
        order_id: int,
        actor_user_id: int,
        actor_role: str,
    ) -> OrderDTO:
        await self.get_order(
            order_id=order_id, actor_user_id=actor_user_id, actor_role=actor_role
        )
        return await self._orders.transition_status(
            order_id=order_id,
            target_status=OrderStatus.PAID,
            restore_stock=False,
        )

    async def cancel_order(
        self,
        *,
        order_id: int,
        actor_user_id: int,
        actor_role: str,
    ) -> OrderDTO:
        await self.get_order(
            order_id=order_id, actor_user_id=actor_user_id, actor_role=actor_role
        )
        cancelled = await self._orders.transition_status(
            order_id=order_id,
            target_status=OrderStatus.CANCELLED,
            restore_stock=True,
        )
        await self._invalidate_product_caches(
            sorted({item.product_id for item in cancelled.items})
        )
        return cancelled

    async def ship_order(self, *, order_id: int) -> OrderDTO:
        """运营/管理员发货操作（RBAC 已在路由层守卫）。"""
        return await self._orders.transition_status(
            order_id=order_id,
            target_status=OrderStatus.SHIPPED,
            restore_stock=False,
        )

    async def complete_order(
        self,
        *,
        order_id: int,
        actor_user_id: int,
        actor_role: str,
    ) -> OrderDTO:
        await self.get_order(
            order_id=order_id, actor_user_id=actor_user_id, actor_role=actor_role
        )
        return await self._orders.transition_status(
            order_id=order_id,
            target_status=OrderStatus.COMPLETED,
            restore_stock=False,
        )
