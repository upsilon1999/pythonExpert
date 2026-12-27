"""P3-flash-commerce MS-1 商品管理、游标分页、事务下单、订单状态机与 IDOR 防御异步测试套件。"""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from flash_commerce.api.dependencies import (
    get_flash_sale_store,
    get_idempotency_store,
    get_order_repo,
    get_product_cache,
    get_product_repo,
    get_token_blacklist,
    get_user_repo,
)
from flash_commerce.core.security import hash_password
from flash_commerce.main import create_app
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.flash_sale_store import InMemoryFlashSaleStore
from flash_commerce.repositories.idempotency_store import InMemoryIdempotencyStore
from flash_commerce.repositories.order_repo import InMemoryOrderRepository
from flash_commerce.repositories.product_cache import InMemoryProductCache
from flash_commerce.repositories.product_repo import InMemoryProductRepository
from flash_commerce.repositories.token_blacklist import InMemoryTokenBlacklist
from flash_commerce.repositories.user_repo import InMemoryUserRepository


@pytest.fixture
async def commerce_env():
    app = create_app()
    user_repo = InMemoryUserRepository()
    product_repo = InMemoryProductRepository()
    order_repo = InMemoryOrderRepository(product_repo)
    product_cache = InMemoryProductCache()
    flash_store = InMemoryFlashSaleStore()
    idem_store = InMemoryIdempotencyStore()
    blacklist = InMemoryTokenBlacklist()

    app.dependency_overrides[get_user_repo] = lambda: user_repo
    app.dependency_overrides[get_product_repo] = lambda: product_repo
    app.dependency_overrides[get_order_repo] = lambda: order_repo
    app.dependency_overrides[get_product_cache] = lambda: product_cache
    app.dependency_overrides[get_flash_sale_store] = lambda: flash_store
    app.dependency_overrides[get_idempotency_store] = lambda: idem_store
    app.dependency_overrides[get_token_blacklist] = lambda: blacklist

    # 预置买家 A、买家 B、运营与管理员账号
    await user_repo.create_user(
        username="buyer_a", email="a@shop.com", password_hash=hash_password("Pass1234"), role=UserRole.USER.value
    )
    await user_repo.create_user(
        username="buyer_b", email="b@shop.com", password_hash=hash_password("Pass1234"), role=UserRole.USER.value
    )
    await user_repo.create_user(
        username="ops_mgr", email="ops@shop.com", password_hash=hash_password("Pass1234"), role=UserRole.OPERATOR.value
    )
    await user_repo.create_user(
        username="root_admin", email="admin@shop.com", password_hash=hash_password("Pass1234"), role=UserRole.ADMIN.value
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        async def _login(username: str) -> dict[str, str]:
            r = await client.post("/api/v1/auth/login", json={"username": username, "password": "Pass1234"})
            assert r.status_code == 200
            return {"Authorization": f"Bearer {r.json()['access_token']}"}

        tokens = {
            "buyer_a": await _login("buyer_a"),
            "buyer_b": await _login("buyer_b"),
            "operator": await _login("ops_mgr"),
            "admin": await _login("root_admin"),
        }
        yield client, tokens

    app.dependency_overrides.clear()


async def test_product_rbac_and_cursor_pagination(commerce_env) -> None:
    client, tokens = commerce_env

    # 普通买家无权上架商品 -> 403 Forbidden
    r_forbidden = await client.post(
        "/api/v1/products",
        headers=tokens["buyer_a"],
        json={"sku": "HACK-001", "name": "越权商品", "price": "99.00", "stock": 10},
    )
    assert r_forbidden.status_code == 403

    # 运营连续上架 5 件商品
    created_ids: list[int] = []
    for idx in range(1, 6):
        r = await client.post(
            "/api/v1/products",
            headers=tokens["operator"],
            json={
                "sku": f"GPU-RTX-{idx:03d}",
                "name": f"限量显卡 #{idx}",
                "price": f"{1999 + idx * 100}.00",
                "stock": 10,
            },
        )
        assert r.status_code == 201
        created_ids.append(r.json()["id"])

    # 重复 SKU 被拦截 -> 409
    r_dup = await client.post(
        "/api/v1/products",
        headers=tokens["operator"],
        json={"sku": "GPU-RTX-001", "name": "重复 SKU", "price": "99.00", "stock": 1},
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["code"] == "PRODUCT_DUPLICATE_SKU"

    # 游标分页：每页 2 条，走完 3 页恰好拿到降序 5 条且零重复
    collected: list[int] = []
    cursor: str | None = None
    pages = 0
    while True:
        params = {"limit": 2}
        if cursor is not None:
            params["cursor"] = cursor
        resp = await client.get("/api/v1/products", params=params)
        assert resp.status_code == 200
        page = resp.json()
        collected.extend(item["id"] for item in page["items"])
        pages += 1
        if not page["has_more"]:
            assert page["next_cursor"] is None
            break
        cursor = page["next_cursor"]
        assert cursor is not None

    assert pages == 3
    assert collected == sorted(created_ids, reverse=True)

    # 畸形游标返回 400 RFC 7807
    r_bad_cursor = await client.get("/api/v1/products", params={"cursor": "!!!not-valid-b64!!!"})
    assert r_bad_cursor.status_code == 400
    assert r_bad_cursor.json()["code"] == "PAGINATION_INVALID_CURSOR"


async def test_order_creation_stock_deduction_and_atomic_insufficient_rollback(commerce_env) -> None:
    client, tokens = commerce_env

    p1 = (
        await client.post(
            "/api/v1/products",
            headers=tokens["operator"],
            json={"sku": "KEY-001", "name": "机械键盘", "price": "299.50", "stock": 5},
        )
    ).json()
    p2 = (
        await client.post(
            "/api/v1/products",
            headers=tokens["operator"],
            json={"sku": "MOU-001", "name": "无线鼠标", "price": "199.00", "stock": 2},
        )
    ).json()

    # 下单中 p2 缺货（要 3 件但仅剩 2 件）-> 整体失败 409，且 p1 库存一丝未扣！
    r_short = await client.post(
        "/api/v1/orders",
        headers=tokens["buyer_a"],
        json={"items": [{"product_id": p1["id"], "quantity": 2}, {"product_id": p2["id"], "quantity": 3}]},
    )
    assert r_short.status_code == 409
    assert r_short.json()["code"] == "STOCK_INSUFFICIENT"
    assert (await client.get(f"/api/v1/products/{p1['id']}")).json()["stock"] == 5

    # 正常下单（刻意传两次相同 product_id，验证自动合并为一条明细）
    r_ok = await client.post(
        "/api/v1/orders",
        headers=tokens["buyer_a"],
        json={
            "items": [
                {"product_id": p1["id"], "quantity": 1},
                {"product_id": p1["id"], "quantity": 1},
                {"product_id": p2["id"], "quantity": 2},
            ]
        },
    )
    assert r_ok.status_code == 201
    order = r_ok.json()
    assert order["status"] == "pending"
    assert len(order["items"]) == 2
    assert Decimal(order["total_amount"]) == Decimal("997.00")  # 299.50*2 + 199.00*2

    # 库存精准扣减：p1 剩 3，p2 剩 0
    assert (await client.get(f"/api/v1/products/{p1['id']}")).json()["stock"] == 3
    assert (await client.get(f"/api/v1/products/{p2['id']}")).json()["stock"] == 0


async def test_order_fsm_lifecycle_cancel_restore_and_idor_protection(commerce_env) -> None:
    client, tokens = commerce_env

    prod = (
        await client.post(
            "/api/v1/products",
            headers=tokens["operator"],
            json={"sku": "SSD-2TB", "name": "2TB NVMe 固态", "price": "699.00", "stock": 10},
        )
    ).json()

    # 订单 1：测试完整正向状态机 pending -> paid -> shipped -> completed
    o1 = (
        await client.post(
            "/api/v1/orders",
            headers=tokens["buyer_a"],
            json={"items": [{"product_id": prod["id"], "quantity": 2}]},
        )
    ).json()
    assert (await client.get(f"/api/v1/products/{prod['id']}")).json()["stock"] == 8

    # 水平越权（IDOR）攻防：买家 B 企图偷看/支付/取消买家 A 的订单 -> 全部 403！
    assert (await client.get(f"/api/v1/orders/{o1['id']}", headers=tokens["buyer_b"])).status_code == 403
    assert (await client.post(f"/api/v1/orders/{o1['id']}/pay", headers=tokens["buyer_b"])).status_code == 403
    assert (await client.post(f"/api/v1/orders/{o1['id']}/cancel", headers=tokens["buyer_b"])).status_code == 403

    # 管理员可正常查看任意订单排障 -> 200
    assert (await client.get(f"/api/v1/orders/{o1['id']}", headers=tokens["admin"])).status_code == 200

    # 未支付企图直接发货 -> 状态机拦截 409
    r_bad_ship = await client.post(f"/api/v1/orders/{o1['id']}/ship", headers=tokens["operator"])
    assert r_bad_ship.status_code == 409
    assert r_bad_ship.json()["code"] == "ORDER_INVALID_STATE_TRANSITION"

    # 正常履约推进
    assert (await client.post(f"/api/v1/orders/{o1['id']}/pay", headers=tokens["buyer_a"])).json()["status"] == "paid"
    # 买家无权自己发货 -> 403 RBAC 拦截
    assert (await client.post(f"/api/v1/orders/{o1['id']}/ship", headers=tokens["buyer_a"])).status_code == 403
    assert (await client.post(f"/api/v1/orders/{o1['id']}/ship", headers=tokens["operator"])).json()["status"] == "shipped"
    assert (await client.post(f"/api/v1/orders/{o1['id']}/complete", headers=tokens["buyer_a"])).json()["status"] == "completed"

    # 订单 2：测试取消订单自动回补库存 + 禁止“已取消订单再被支付复活”
    o2 = (
        await client.post(
            "/api/v1/orders",
            headers=tokens["buyer_a"],
            json={"items": [{"product_id": prod["id"], "quantity": 3}]},
        )
    ).json()
    assert (await client.get(f"/api/v1/products/{prod['id']}")).json()["stock"] == 5

    r_cancel = await client.post(f"/api/v1/orders/{o2['id']}/cancel", headers=tokens["buyer_a"])
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "cancelled"
    # 库存已自动回补回 8！
    assert (await client.get(f"/api/v1/products/{prod['id']}")).json()["stock"] == 8

    # 迟到支付回调企图复活已取消订单 -> 状态机铁拳拦截 409！
    r_revive = await client.post(f"/api/v1/orders/{o2['id']}/pay", headers=tokens["buyer_a"])
    assert r_revive.status_code == 409
    assert r_revive.json()["code"] == "ORDER_INVALID_STATE_TRANSITION"
