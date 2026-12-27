"""P3 MS-2 秒杀 Redis Lua 原子预扣库存存储（绝对零超卖 + 一人一单防刷 + 异常回滚）。"""

from __future__ import annotations

from typing import Any

from flash_commerce.repositories.base import FlashDeductResult, FlashDeductStatus

# Redis Lua 原子预扣脚本：单线程内不可分割地完成「查预热 + 一人一单 + 扣库存 + 记买家」
FLASH_DEDUCT_LUA = """
local stock_raw = redis.call("GET", KEYS[1])
if not stock_raw then
    return -1
end
if redis.call("SISMEMBER", KEYS[2], ARGV[1]) == 1 then
    return -2
end
local stock = tonumber(stock_raw)
local qty = tonumber(ARGV[2])
if stock < qty then
    return -3
end
local remaining = redis.call("DECRBY", KEYS[1], qty)
redis.call("SADD", KEYS[2], ARGV[1])
return remaining
"""

# Redis Lua 原子回滚脚本：当下游 DB 落单异常时归还预扣库存并移除中签记录，绝不少卖！
FLASH_ROLLBACK_LUA = """
if redis.call("SREM", KEYS[2], ARGV[1]) == 1 then
    if redis.call("EXISTS", KEYS[1]) == 1 then
        return redis.call("INCRBY", KEYS[1], tonumber(ARGV[2]))
    end
end
return -1
"""


# 仅回补库存 Lua 脚本（超时自动关单专用：归还秒杀池库存但不移除已购记录，防黄牛反复“抢单-不付-再抢”！）
FLASH_RESTORE_STOCK_ONLY_LUA = """
if redis.call("EXISTS", KEYS[1]) == 1 then
    return redis.call("INCRBY", KEYS[1], tonumber(ARGV[1]))
end
return -1
"""


class RedisFlashSaleStore:
    """生产级 Redis 7 秒杀原子预扣存储。"""

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    @staticmethod
    def _stock_key(product_id: int) -> str:
        return f"p3:flash:stock:{product_id}"

    @staticmethod
    def _buyers_key(product_id: int) -> str:
        return f"p3:flash:buyers:{product_id}"

    async def preload_stock(
        self, product_id: int, *, stock: int, ttl_sec: int = 86400
    ) -> None:
        pipe = self._redis.pipeline()
        pipe.set(self._stock_key(product_id), str(stock), ex=max(60, ttl_sec))
        pipe.delete(self._buyers_key(product_id))
        await pipe.execute()

    async def try_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> FlashDeductResult:
        code = int(
            await self._redis.eval(
                FLASH_DEDUCT_LUA,
                2,
                self._stock_key(product_id),
                self._buyers_key(product_id),
                str(user_id),
                str(quantity),
            )
        )
        if code == -1:
            return FlashDeductResult(status=FlashDeductStatus.NOT_ACTIVE)
        if code == -2:
            return FlashDeductResult(status=FlashDeductStatus.DUPLICATE_BUYER)
        if code == -3:
            return FlashDeductResult(status=FlashDeductStatus.INSUFFICIENT_STOCK)
        return FlashDeductResult(status=FlashDeductStatus.OK, remaining_stock=code)

    async def rollback_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> None:
        await self._redis.eval(
            FLASH_ROLLBACK_LUA,
            2,
            self._stock_key(product_id),
            self._buyers_key(product_id),
            str(user_id),
            str(quantity),
        )

    async def get_remaining_stock(self, product_id: int) -> int | None:
        raw = await self._redis.get(self._stock_key(product_id))
        return int(raw) if raw is not None else None

    async def restore_stock_only(self, product_id: int, *, quantity: int) -> None:
        """超时关单回补秒杀池库存（保留 buyers 集合防黄牛刷退重抢）。"""
        await self._redis.eval(
            FLASH_RESTORE_STOCK_ONLY_LUA,
            1,
            self._stock_key(product_id),
            str(quantity),
        )


class InMemoryFlashSaleStore:
    """毫秒级单元测试与高并发零超卖验证专用纯内存秒杀库存池。"""

    def __init__(self) -> None:
        self._stocks: dict[int, int] = {}
        self._buyers: dict[int, set[int]] = {}

    async def preload_stock(
        self, product_id: int, *, stock: int, ttl_sec: int = 86400
    ) -> None:
        _ = ttl_sec
        self._stocks[product_id] = stock
        self._buyers[product_id] = set()

    async def try_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> FlashDeductResult:
        if product_id not in self._stocks:
            return FlashDeductResult(status=FlashDeductStatus.NOT_ACTIVE)
        buyers = self._buyers.setdefault(product_id, set())
        if user_id in buyers:
            return FlashDeductResult(status=FlashDeductStatus.DUPLICATE_BUYER)
        if self._stocks[product_id] < quantity:
            return FlashDeductResult(status=FlashDeductStatus.INSUFFICIENT_STOCK)
        # asyncio 单线程内无 await，以下两行天然原子执行
        self._stocks[product_id] -= quantity
        buyers.add(user_id)
        return FlashDeductResult(
            status=FlashDeductStatus.OK,
            remaining_stock=self._stocks[product_id],
        )

    async def rollback_deduct(
        self, *, product_id: int, user_id: int, quantity: int
    ) -> None:
        buyers = self._buyers.get(product_id)
        if buyers is not None and user_id in buyers:
            buyers.remove(user_id)
            if product_id in self._stocks:
                self._stocks[product_id] += quantity

    async def get_remaining_stock(self, product_id: int) -> int | None:
        return self._stocks.get(product_id)

    async def restore_stock_only(self, product_id: int, *, quantity: int) -> None:
        if product_id in self._stocks:
            self._stocks[product_id] += quantity
