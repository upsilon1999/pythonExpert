"""订单下单、状态机流转、游标分页与水平越权（IDOR）防御服务（零 FastAPI 耦合）。"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from flash_commerce.core.exceptions import OrderAccessDeniedError, OrderNotFoundError
from flash_commerce.models.order import OrderStatus
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import (
    AsyncOrderRepositoryProtocol,
    OrderDTO,
    ProductCacheProtocol,
)
from flash_commerce.schemas.order import OrderCreateRequest, OrderPublic
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor


class OrderService:
    def __init__(
        self,
        order_repo: AsyncOrderRepositoryProtocol,
        product_cache: ProductCacheProtocol | None = None,
    ) -> None:
        self._orders = order_repo
        self._product_cache = product_cache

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
    def _assert_owner_or_admin(
        order: OrderDTO,
        *,
        actor_user_id: int,
        actor_role: str,
    ) -> None:
        """安全红线：水平越权（IDOR）防线——普通买家与运营不可窥视或操作他人订单！"""
        if order.user_id != actor_user_id and actor_role != UserRole.ADMIN.value:
            raise OrderAccessDeniedError(f"无权访问或操作他人订单（order_id={order.id}）")

    async def create_order(
        self,
        *,
        user_id: int,
        payload: OrderCreateRequest,
    ) -> OrderDTO:
        # 合并同单重复商品并按 product_id 升序排列：既消除重复明细，又确保行锁顺序一致防死锁！
        merged_quantities: dict[int, int] = {}
        for item in payload.items:
            merged_quantities[item.product_id] = (
                merged_quantities.get(item.product_id, 0) + item.quantity
            )
        sorted_items = sorted(merged_quantities.items(), key=lambda pair: pair[0])

        order = await self._orders.create_order_with_stock_deduction(
            user_id=user_id,
            order_no=self._generate_order_no(),
            items_by_product_id=sorted_items,
        )
        await self._invalidate_product_caches([pid for pid, _ in sorted_items])
        return order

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
