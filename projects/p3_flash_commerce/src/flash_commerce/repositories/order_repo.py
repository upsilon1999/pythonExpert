"""订单异步仓储：同一事务内按主键升序锁库存落单、selectinload 预加载防 N+1、取消自动回补库存。"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from flash_commerce.core.exceptions import (
    InsufficientStockError,
    OrderNotFoundError,
    ProductNotFoundError,
)
from flash_commerce.models.order import Order, OrderItem, OrderStatus
from flash_commerce.models.outbox import OutboxEvent, OutboxEventStatus
from flash_commerce.models.product import Product
from flash_commerce.repositories.base import OrderDTO, OrderItemDTO
from flash_commerce.repositories.product_repo import InMemoryProductRepository
from flash_commerce.services.order_state_machine import assert_can_transition


class SqlAlchemyOrderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_dto(row: Order) -> OrderDTO:
        return OrderDTO(
            id=row.id,
            order_no=row.order_no,
            user_id=row.user_id,
            status=OrderStatus(row.status),
            total_amount=row.total_amount,
            items=[
                OrderItemDTO(
                    id=item.id,
                    product_id=item.product_id,
                    product_name_snapshot=item.product_name_snapshot,
                    unit_price=item.unit_price,
                    quantity=item.quantity,
                    subtotal=item.subtotal,
                )
                for item in row.items
            ],
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def get_by_id(self, order_id: int) -> OrderDTO | None:
        # 显式 selectinload 预加载订单明细，彻底杜绝异步懒加载 MissingGreenlet 与 N+1！
        stmt = select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
        row = await self._session.scalar(stmt)
        return self._to_dto(row) if row is not None else None

    async def list_by_user_cursor(
        self,
        *,
        user_id: int,
        cursor_id: int | None,
        limit: int,
    ) -> tuple[list[OrderDTO], bool]:
        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.user_id == user_id)
        )
        if cursor_id is not None:
            stmt = stmt.where(Order.id < cursor_id)
        stmt = stmt.order_by(Order.id.desc()).limit(limit + 1)

        rows = list((await self._session.scalars(stmt)).all())
        has_more = len(rows) > limit
        return [self._to_dto(r) for r in rows[:limit]], has_more

    async def create_order_with_stock_deduction(
        self,
        *,
        user_id: int,
        order_no: str,
        items_by_product_id: list[tuple[int, int]],
    ) -> OrderDTO:
        """单事务原子下单：按 product_id 升序加行锁（防交叉死锁）-> 校验并扣库存 -> 写入订单快照。"""
        product_ids = [pid for pid, _ in items_by_product_id]
        stmt = (
            select(Product)
            .where(Product.id.in_(product_ids))
            .order_by(Product.id.asc())
            .with_for_update()
        )
        products = {p.id: p for p in (await self._session.scalars(stmt)).all()}

        # 第一遍：只读全量校验，确保任一商品缺货/下架时不留半截修改
        for product_id, qty in items_by_product_id:
            product = products.get(product_id)
            if product is None or not product.is_active:
                await self._session.rollback()
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在或已下架")
            if product.stock < qty:
                # 铁律：必须在 rollback() 之前读取 ORM 属性，因为 rollback() 会让所有实例属性立刻过期！
                err_msg = (
                    f"商品 '{product.name}'（SKU={product.sku}）库存不足："
                    f"需要 {qty} 件，仅剩 {product.stock} 件"
                )
                await self._session.rollback()
                raise InsufficientStockError(err_msg)

        # 第二遍：原子扣减库存并生成订单与价格快照
        order_items: list[OrderItem] = []
        total_amount = Decimal("0.00")
        for product_id, qty in items_by_product_id:
            product = products[product_id]
            product.stock -= qty
            subtotal = (product.price * qty).quantize(Decimal("0.01"))
            total_amount += subtotal
            order_items.append(
                OrderItem(
                    product_id=product.id,
                    product_name_snapshot=product.name,
                    unit_price=product.price,
                    quantity=qty,
                    subtotal=subtotal,
                )
            )

        order = Order(
            order_no=order_no,
            user_id=user_id,
            status=OrderStatus.PENDING.value,
            total_amount=total_amount,
            items=order_items,
        )
        self._session.add(order)
        # 先 flush 获取数据库分配的 order.id，再在同一事务内原子写入 Transactional Outbox 事件！
        await self._session.flush()
        outbox_payload = json.dumps(
            {
                "order_id": order.id,
                "order_no": order.order_no,
                "user_id": user_id,
                "items": [
                    {"product_id": pid, "quantity": qty}
                    for pid, qty in items_by_product_id
                ],
            },
            separators=(",", ":"),
        )
        self._session.add(
            OutboxEvent(
                aggregate_type="order",
                aggregate_id=order.order_no,
                event_type="order.created",
                payload=outbox_payload,
                status=OutboxEventStatus.PENDING.value,
            )
        )
        await self._session.commit()
        return self._to_dto(order)

    async def auto_cancel_if_pending(self, order_id: int) -> OrderDTO | None:
        """幂等超时自动关单：仅当订单仍处于 pending 态时关单并回补 PG 库存，已支付/已取消安全返回 None。"""
        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = await self._session.scalar(stmt)
        if order is None or order.status != OrderStatus.PENDING.value:
            return None

        product_ids = sorted({item.product_id for item in order.items})
        if product_ids:
            p_stmt = (
                select(Product)
                .where(Product.id.in_(product_ids))
                .order_by(Product.id.asc())
                .with_for_update()
            )
            products = {p.id: p for p in (await self._session.scalars(p_stmt)).all()}
            for item in order.items:
                if item.product_id in products:
                    products[item.product_id].stock += item.quantity

        order.status = OrderStatus.CANCELLED.value
        await self._session.commit()
        return self._to_dto(order)

    async def transition_status(
        self,
        *,
        order_id: int,
        target_status: OrderStatus,
        restore_stock: bool = False,
    ) -> OrderDTO:
        """在行锁保护下推进订单状态机；若为取消订单则在同事务内回补全部商品库存。"""
        stmt = (
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .with_for_update()
        )
        order = await self._session.scalar(stmt)
        if order is None:
            raise OrderNotFoundError(f"订单 ID={order_id} 不存在")

        current_status = OrderStatus(order.status)
        assert_can_transition(
            order_no=order.order_no,
            current=current_status,
            target=target_status,
        )

        if restore_stock:
            product_ids = sorted({item.product_id for item in order.items})
            if product_ids:
                p_stmt = (
                    select(Product)
                    .where(Product.id.in_(product_ids))
                    .order_by(Product.id.asc())
                    .with_for_update()
                )
                products = {p.id: p for p in (await self._session.scalars(p_stmt)).all()}
                for item in order.items:
                    if item.product_id in products:
                        products[item.product_id].stock += item.quantity

        order.status = target_status.value
        await self._session.commit()
        return self._to_dto(order)


class InMemoryOrderRepository:
    """毫秒级单元测试专用纯内存订单仓储（与 InMemoryProductRepository 联动验证库存扣减与回补）。"""

    def __init__(self, product_repo: InMemoryProductRepository) -> None:
        self._products = product_repo
        self._next_order_id = 1
        self._next_item_id = 1
        self._by_id: dict[int, OrderDTO] = {}

    async def get_by_id(self, order_id: int) -> OrderDTO | None:
        return self._by_id.get(order_id)

    async def list_by_user_cursor(
        self,
        *,
        user_id: int,
        cursor_id: int | None,
        limit: int,
    ) -> tuple[list[OrderDTO], bool]:
        candidates = [
            o
            for o in self._by_id.values()
            if o.user_id == user_id and (cursor_id is None or o.id < cursor_id)
        ]
        candidates.sort(key=lambda o: o.id, reverse=True)
        has_more = len(candidates) > limit
        return candidates[:limit], has_more

    async def create_order_with_stock_deduction(
        self,
        *,
        user_id: int,
        order_no: str,
        items_by_product_id: list[tuple[int, int]],
    ) -> OrderDTO:
        # 第一遍校验（模拟原子回滚：任一项不足都不修改任何商品库存）
        resolved = []
        for product_id, qty in items_by_product_id:
            product = await self._products.get_by_id(product_id)
            if product is None or not product.is_active:
                raise ProductNotFoundError(f"商品 ID={product_id} 不存在或已下架")
            if product.stock < qty:
                raise InsufficientStockError(
                    f"商品 '{product.name}'（SKU={product.sku}）库存不足："
                    f"需要 {qty} 件，仅剩 {product.stock} 件"
                )
            resolved.append((product, qty))

        now = datetime.now(UTC)
        order_items: list[OrderItemDTO] = []
        total_amount = Decimal("0.00")
        for product, qty in resolved:
            product.stock -= qty
            product.updated_at = now
            subtotal = (product.price * qty).quantize(Decimal("0.01"))
            total_amount += subtotal
            item_id = self._next_item_id
            self._next_item_id += 1
            order_items.append(
                OrderItemDTO(
                    id=item_id,
                    product_id=product.id,
                    product_name_snapshot=product.name,
                    unit_price=product.price,
                    quantity=qty,
                    subtotal=subtotal,
                )
            )

        oid = self._next_order_id
        self._next_order_id += 1
        dto = OrderDTO(
            id=oid,
            order_no=order_no,
            user_id=user_id,
            status=OrderStatus.PENDING,
            total_amount=total_amount,
            items=order_items,
            created_at=now,
            updated_at=now,
        )
        self._by_id[oid] = dto
        return dto

    async def transition_status(
        self,
        *,
        order_id: int,
        target_status: OrderStatus,
        restore_stock: bool = False,
    ) -> OrderDTO:
        order = self._by_id.get(order_id)
        if order is None:
            raise OrderNotFoundError(f"订单 ID={order_id} 不存在")

        assert_can_transition(
            order_no=order.order_no,
            current=order.status,
            target=target_status,
        )
        now = datetime.now(UTC)
        if restore_stock:
            for item in order.items:
                product = await self._products.get_by_id(item.product_id)
                if product is not None:
                    product.stock += item.quantity
                    product.updated_at = now

        order.status = target_status
        order.updated_at = now
        return order
