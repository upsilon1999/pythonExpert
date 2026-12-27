# M05-L07｜项目 3 里程碑 1 整合：电商核心单体（MS-1）设计与代码评审

> **所属阶段**：M05 现代 Python Web 工程化实战（第 7 / 7 单元｜**M05 收官毕业课 · P3 MS-1 v1.0.0 完整交付**）  
> **前置依赖**：`M05-L01 ~ M05-L06`（FastAPI / 分层与 DI / SQLAlchemy 2.0 Async + Alembic / JWT + RBAC / RFC 7807 与结构化日志 / PG Savepoint 异步集成测试）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M05/L07/order_state_machine_lab.py`（L2 实验室 1：订单有限状态机 FSM 攻防演练——拦截“已取消订单被迟到回调复活”资损事故，零依赖秒跑）
> - `demos/M05/L07/pagination_benchmark/`（L2 实验室 2：独立 PG 16 端口 `15457` + 50 万行真实商品深分页对决——`OFFSET 400000` vs 游标分页 Keyset Pagination + `EXPLAIN (ANALYZE, BUFFERS)` + 数据漂移复现）
> - `projects/p3_flash_commerce/`（**正式交付 P3 Milestone 1 规范单体完整版 v1.0.0**：补齐商品管理、库存行锁调整、Keyset 不透明游标分页、按主键升序加锁原子下单、订单有限状态机、IDOR 水平越权防线、Alembic `0002` 零漂移迁移与全套 15 条异步测试！）

---

## 0. 本节学习导航与知识点难度分析

从 `M05-L04` 到 `M05-L06`，我们已经给旗舰项目 **`P3-flash-commerce`** 搭好了认证鉴权（JWT + RBAC）、全局异常与 `Request-ID` 日志、以及真库 Savepoint 零脏数据测试地基。

今天，我们将为它注入真正的电商核心业务灵魂——**商品、库存、高性能游标分页与订单履约状态机**，正式交付 **P3 Milestone 1（v1.0.0 规范单体）**，并用资深后端工程师的视角完成两件关键收官大事：
1. **用 20 条工业级 Code Review（代码评审）清单对整个项目做一次严苛体检**；
2. **亲手拆穿我们刚写完的“完美规范单体”在双 11 秒杀洪峰下的 3 个致命瓶颈**，为下一阶段 **`M06 资深后端高并发与分布式架构`** 铺平演进之路！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **业务领域建模（商品 / 库存 / 订单快照 / 有限状态机 FSM）** | `L2` | ① 觉得订单表里只存 `product_id` 就行，没想到半年后运营改价或改名会把所有历史账单金额全部篡改（漏了**快照字段**）；② 习惯到处写 `order.status = "paid"`，完全没意识到并发或迟到回调会让“已取消、已退库存”的订单起死回生酿成资损！ |
| **接口版本管理（`/api/v1/...`）与分页规范（Offset vs Cursor 分页）** | `L2` | 几乎所有新手都默认分页就是 `LIMIT 20 OFFSET (page-1)*20`！在小表（几百行）测试时飞快，根本想象不到在 50 万行表翻到后面时 PostgreSQL 必须**白白扫描并扔掉前面 40 万行**，还会因为新数据插入导致用户翻到第 2 页时**重复刷出第 1 页看过的商品（数据漂移）**！ |
| **后端 Code Review 自查清单（安全 / 事务 / 性能 / 可读性）** | `L2` | 新手看代码只看“能不能跑通”，不知道资深工程师审查 PR（Pull Request，代码合并请求）时有一套肌肉记忆级的“排雷雷达”：越权（IDOR）、死锁加锁顺序、金额精度、N+1 查询、错误码泄露等。 |
| **单体架构高并发瓶颈诊断（承上启下引出 M06）** | `L2` | 容易误以为“代码分层清晰 + 加了数据库行锁 = 能扛住高并发秒杀”，不清楚数据库连接池上限与单行锁串行排队如何在秒杀瞬间把整个网站拖垮。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（Windows 11 + PG 16 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：订单有限状态机（FSM）防资损实验室** | **高铁检票闸机与单向通道**：<br>乘客必须按「购票（pending）→ 进站检票（paid）→ 乘车（shipped）→ 出站（completed）」单向通行；一旦在进站前办理了「退票（cancelled）」，这张作废车票再刷闸机必定红灯蜂鸣拦截，绝不可能凭空“复活”上车！ | `demos/M05/L07/order_state_machine_lab.py`（纯 Python，零依赖） | ① 反面教材中，买家取消订单并退回库存后，迟到回调强行覆写 `status="paid"` 酿成“库存在、订单也已支付”事故；<br>② FSM 版本中，正向路径全放行，而 `cancelled -> paid`、`pending -> shipped`、`completed -> cancelled` 100% 抛出 `InvalidOrderStateError` 精准拦截！ | **有限状态机（FSM）声明式有向图转移表**：将分散在十几个接口里的隐式状态假设收口为一处权威规则，把**业务不变量（Invariant，无论系统怎么运行都必须绝对成立的业务铁律，如“库存绝不能小于 0”）**变成不可绕过的代码护栏。 |
| **Demo 2（L2）：50 万行真实 PG 16 深分页对决（Offset vs Cursor）** | **在 50 万页的大辞典里找词**：<br>• `OFFSET 400000` 就像每次都从第 1 页开始一页一页手翻数到第 400,000 页再抄后面 20 条，越往后手越断；<br>• **游标分页**就像你在上次看完的那一页夹了一张**书签（`id < 100001`）**，下次翻开书签直接顺着目录拿紧挨着的 20 条，不管在第 1 页还是第 2 万页永远只翻 1 次！ | `demos/M05/L07/pagination_benchmark/`（独立 PG 16 端口 `15457` + 50 万行实测脚本） | ① `OFFSET 400000 LIMIT 20` 端到端中位数 **`24.792 ms`**，PG 引擎扫描 `400,020` 行、读取 **`6,735`** 个内存缓冲页、`Execution Time: 37.096 ms`；<br>② 游标分页端到端 **`0.562 ms`（44.1 倍提速）**，PG 引擎仅读 `20` 行、仅命中 **`4`** 个缓冲页、**`Execution Time: 0.033 ms`（引擎层快 1,100+ 倍！）**；<br>③ 翻页间隙插入 1 条新商品：`OFFSET` 第 2 页重复出现 `[499996]`，游标分页 **0 重复**！ | B-Tree 索引的 `OFFSET` 物理丢弃成本是 $O(N)$，而基于索引锚点条件 `WHERE id < :cursor` 的 Keyset 查找恒定为 $O(\log N + \text{limit})$，且锚点天然免疫头部插入导致的位移漂移。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **掌握领域建模与状态机思维**：能独立为电商核心交易设计带数据库级约束与快照字段的 ER 模型，并用 FSM 杜绝非法订单状态流转。
2. **用实测数据说清分页选型**：亲手在 50 万行 PostgreSQL 16 上复现深分页性能衰减与数据漂移，掌握不透明游标（Opaque Cursor）+ `limit + 1` 无 `COUNT(*)` 工程写法。
3. **一键交付并评审 P3 MS-1 完整单体**：在本地通过 `docker compose up -d --wait` + `alembic upgrade head` + `alembic check` + `pytest -v`（15 条全绿）验通 **P3 MS-1 v1.0.0**，并能用架构视角准确说出它面向秒杀场景的 **3 个致命瓶颈**。

---

## 1. 业务领域建模与订单有限状态机（FSM）（L2）

写业务代码之前，资深工程师做的第一件事绝不是急着写 FastAPI 路由，而是先做好**领域建模（Domain Modeling，把现实世界的商业概念、规则和约束抽象为严谨的数据表与状态流转模型）**。

### 1.1 P3 电商核心 4 表 ER 关系图与三大防坑设计

```mermaid
erDiagram
    users ||--o{ orders : "下单 (1对多, RESTRICT)"
    orders ||--|{ order_items : "包含明细 (1对多, CASCADE)"
    products ||--o{ order_items : "被购买 (1对多, RESTRICT)"

    users {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password_hash
        varchar role "user | operator | admin"
        boolean is_active
        timestamptz created_at
    }

    products {
        bigint id PK
        varchar sku UK "商品唯一库存编码"
        varchar name
        varchar description
        numeric price "CHECK price > 0"
        int stock "CHECK stock >= 0"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    orders {
        bigint id PK
        varchar order_no UK "业务订单号"
        bigint user_id FK
        varchar status "pending|paid|shipped|completed|cancelled"
        numeric total_amount "CHECK total_amount > 0"
        timestamptz created_at
        timestamptz updated_at
    }

    order_items {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        varchar product_name_snapshot "下单瞬间商品名快照"
        numeric unit_price "下单瞬间单价快照"
        int quantity "CHECK quantity > 0"
        numeric subtotal "CHECK subtotal > 0"
    }
```

请重点品读这张 ER 图背后的 **4 条工业级铁律（Why 而非仅 How）**：

1. **什么是 SKU？**：**SKU（Stock Keeping Unit，库存量单位）**是电商区分最小可售商品规格的全局唯一编码（如 `GPU-RTX-001`）。用 `sku` 做业务唯一键（`UNIQUE`），既便于仓库扫码盘点，也能防止运营手抖重复上架同一件商品。
2. **为什么 `order_items` 必须冗余保存 `product_name_snapshot` 与 `unit_price`？**
   - 这叫**快照字段（Snapshot Field，在交易发生的瞬间把对方表里未来可能变动的信息原样抄录下来永久封存）**。
   - **天真写法事故**：如果订单明细只存 `product_id`，等双 11 活动结束运营把商品价格从 `¥299` 调回 `¥599`，所有买家打开“历史订单”会惊恐地发现自己去年的账单莫名其妙涨了 300 块，财务对账彻底崩盘！
3. **为什么外键策略区分 `ON DELETE RESTRICT` 与 `ON DELETE CASCADE`？**
   - `orders.user_id -> users.id` 与 `order_items.product_id -> products.id` 使用 **`RESTRICT`（禁止物理删除有关联订单的用户或商品）**，防止误删商品导致历史订单变成孤儿死链（业务上删除商品应把 `is_active` 设为 `false` 软下架）；
   - `order_items.order_id -> orders.id` 使用 **`CASCADE`（级联删除）**，因为订单明细脱离父订单后没有任何独立存在意义。
4. **为什么必须在数据库层加 `CHECK (stock >= 0)` 与 `CHECK (price > 0)`？**
   - 永远把数据库约束当成**最后一道物理防线**！哪怕将来某个脚本、后台运维工具或并发 Bug 绕过了 Python 校验试图把库存扣成 `-1`，PostgreSQL 会直接硬拒绝并回滚事务，绝不让负库存脏数据落地！

### 1.2 订单有限状态机（FSM）：用声明式有向图取代散落的 `if/else`

**有限状态机（FSM, Finite State Machine）**听起来很学术，大白话就是：**把一个对象一生中所有可能处于的状态，以及“从状态 A 能不能走到状态 B”的合法路径，全部画成一张死规矩的地图；所有修改状态的操作都必须先查这张地图，不在地图上的跳转一律拒之门外。**

P3 MS-1 订单的完整合法生命周期如下：

```mermaid
stateDiagram-v2
    [*] --> pending : 创建订单（原子锁库存扣减）
    pending --> paid : 买家支付 (/pay)
    pending --> cancelled : 买家取消 (/cancel，同事务回补库存)
    paid --> shipped : 运营/管理员发货 (/ship)
    shipped --> completed : 买家确认收货 (/complete)
    completed --> [*] : 终态（禁止任何变更）
    cancelled --> [*] : 终态（严禁被迟到回调复活！）
```

### 1.3 L2 实验室 1：订单有限状态机攻防实证（完整零省略）

> **文件路径**：`demos/M05/L07/order_state_machine_lab.py`

```python
"""M05-L07 L2 最小化实验：订单有限状态机（FSM）——为什么绝不能靠散落的 if/else 直接改状态？

运行命令（Windows 11 PowerShell，零外部依赖秒跑）：
    python .\demos\M05\L07\order_state_machine_lab.py

实验内容：
    1. 反面教材（无状态机保护）：买家刚取消待支付订单（库存已回补），迟到的支付回调直接
       `order.status = "paid"`，强行把已取消订单“复活”成已支付，酿成资损事故！
    2. 工业标准（声明式状态转移表 FSM）：通过 `ALLOWED_TRANSITIONS` 有向图严格限定每一条
       合法边，任何非法跳变（CANCELLED -> PAID、PENDING -> SHIPPED 等）在领域层被瞬间拦截！
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class OrderStatus(StrEnum):
    """电商核心订单生命周期 5 大状态。"""

    PENDING = "pending"      # 待支付（下单刚锁库存）
    PAID = "paid"            # 已支付（等待仓库发货）
    SHIPPED = "shipped"      # 已发货（物流运输中）
    COMPLETED = "completed"  # 已完成（买家确认收货，终态）
    CANCELLED = "cancelled"  # 已取消（库存已回补，终态）


# 声明式有向图：Key = 当前状态，Value = 允许流转到的目标状态集合
ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.PAID, OrderStatus.CANCELLED}),
    OrderStatus.PAID: frozenset({OrderStatus.SHIPPED}),
    OrderStatus.SHIPPED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.COMPLETED: frozenset(),  # 终态：不允许再流转到任何状态
    OrderStatus.CANCELLED: frozenset(),  # 终态：绝对禁止被迟到回调“起死回生”！
}


class InvalidOrderStateError(Exception):
    """订单非法状态转移异常。"""


@dataclass
class NaiveOrder:
    """反面教材：没有任何状态机守卫，谁都可以随意覆写 status 字符串。"""

    order_no: str
    status: str = "pending"
    stock_restored: bool = False


@dataclass
class SafeOrder:
    """工业标准：所有状态修改必须经过统一的 transition_to() 状态机守卫。"""

    order_no: str
    status: OrderStatus = OrderStatus.PENDING

    def transition_to(self, target: OrderStatus) -> None:
        allowed = ALLOWED_TRANSITIONS[self.status]
        if target not in allowed:
            allowed_names = sorted(s.value for s in allowed)
            raise InvalidOrderStateError(
                f"订单 {self.order_no} 非法状态转移：{self.status.value} -> {target.value} "
                f"（当前状态仅允许流转至：{allowed_names or '无，已达终态'}）"
            )
        old = self.status
        self.status = target
        print(f"  [FSM 放行] 订单 {self.order_no}: {old.value} -> {target.value}")


def demo_naive_disaster() -> None:
    print("=" * 72)
    print("实验一（反面教材）：无状态机守卫导致的“已取消订单被支付复活”资损事故")
    print("=" * 72)
    order = NaiveOrder(order_no="ORD-BAD-001")
    # 1. 买家在 14:59 点击取消订单，系统把库存退回商品池
    order.status = "cancelled"
    order.stock_restored = True
    print(f"  [14:59] 买家取消订单 -> status={order.status}, stock_restored={order.stock_restored}")

    # 2. 15:00 第三方支付网关迟到 2 秒发来支付成功回调，天真代码直接赋值
    order.status = "paid"
    print(
        f"  [15:00] 迟到支付回调覆盖状态 -> status={order.status}, "
        f"stock_restored={order.stock_restored}  <-- 严重事故：库存已退回，订单却变成已支付！"
    )
    print()


def demo_fsm_protection() -> None:
    print("=" * 72)
    print("实验二（工业标准）：有限状态机（FSM）精准放行合法路径 & 拦截一切非法跳变")
    print("=" * 72)

    # 场景 A：正常履约主链路
    print("[场景 A] 正常电商履约全链路：")
    o1 = SafeOrder(order_no="ORD-OK-001")
    o1.transition_to(OrderStatus.PAID)
    o1.transition_to(OrderStatus.SHIPPED)
    o1.transition_to(OrderStatus.COMPLETED)

    # 场景 B：拦截三大高频非法跳变
    print("\n[场景 B] 高危非法跳变拦截演练：")
    o2 = SafeOrder(order_no="ORD-CANCEL-002")
    o2.transition_to(OrderStatus.CANCELLED)

    illegal_cases: list[tuple[SafeOrder, OrderStatus, str]] = [
        (o2, OrderStatus.PAID, "已取消订单收到迟到支付回调"),
        (SafeOrder(order_no="ORD-SKIP-003"), OrderStatus.SHIPPED, "未支付订单跳过支付直接发货"),
        (o1, OrderStatus.CANCELLED, "已完成订单试图直接取消"),
    ]
    for target_order, next_status, desc in illegal_cases:
        try:
            target_order.transition_to(next_status)
        except InvalidOrderStateError as exc:
            print(f"  [FSM 拦截成功] ({desc}) -> {exc}")


if __name__ == "__main__":
    demo_naive_disaster()
    demo_fsm_protection()
```

#### 运行命令与预期输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce
python .\demos\M05\L07\order_state_machine_lab.py
```

**预期终端输出（真实实测）**：

```text
========================================================================
实验一（反面教材）：无状态机守卫导致的“已取消订单被支付复活”资损事故
========================================================================
  [14:59] 买家取消订单 -> status=cancelled, stock_restored=True
  [15:00] 迟到支付回调覆盖状态 -> status=paid, stock_restored=True  <-- 严重事故：库存已退回，订单却变成已支付！

========================================================================
实验二（工业标准）：有限状态机（FSM）精准放行合法路径 & 拦截一切非法跳变
========================================================================
[场景 A] 正常电商履约全链路：
  [FSM 放行] 订单 ORD-OK-001: pending -> paid
  [FSM 放行] 订单 ORD-OK-001: paid -> shipped
  [FSM 放行] 订单 ORD-OK-001: shipped -> completed

[场景 B] 高危非法跳变拦截演练：
  [FSM 放行] 订单 ORD-CANCEL-002: pending -> cancelled
  [FSM 拦截成功] (已取消订单收到迟到支付回调) -> 订单 ORD-CANCEL-002 非法状态转移：cancelled -> paid （当前状态仅允许流转至：无，已达终态）
  [FSM 拦截成功] (未支付订单跳过支付直接发货) -> 订单 ORD-SKIP-003 非法状态转移：pending -> shipped （当前状态仅允许流转至：['cancelled', 'paid']）
  [FSM 拦截成功] (已完成订单试图直接取消) -> 订单 ORD-OK-001 非法状态转移：completed -> cancelled （当前状态仅允许流转至：无，已达终态）
```

---

## 2. API 版本管理与 50 万行深分页性能对决（Offset vs Cursor 分页）（L2）

### 2.1 接口版本管理（API Versioning）：为什么所有路由都要带 `/api/v1/`？

**API 版本管理（API Versioning，在 URL 或请求头里明确标识接口协议版本号的工程规范）**解决的是线上最痛苦的“老客户端兼容难题”——当你已经上线了 iOS/Android App，你不可能逼迫全球所有用户 1 秒内同时更新 App。

判断一次修改能不能直接留在 `/api/v1/`，还是必须新开 `/api/v2/`，记住一条黄金准则——**是否构成破坏性变更（Breaking Change，导致老客户端解析失败或逻辑错乱的改动）**：

| 改动类型 | 是否允许留在 `/api/v1/`？ | 典型例子 |
| :--- | :---: | :--- |
| **向后兼容（Non-Breaking）** | ✅ 允许直接升级 | 在响应 JSON 中**新增**可选字段（如给 `ProductPublic` 增加 `tags: list[str]`）；新增一个新接口；给请求参数增加带默认值的可选字段。 |
| **破坏性变更（Breaking Change）** | ❌ 必须新开 `/api/v2/` 并存过渡 | **删除或重命名**已有字段（如把 `price` 改成 `unit_price`）；修改字段数据类型（如把 `price` 从字符串改成分整数）；给已有请求新增必填字段；改变分页响应结构。 |

### 2.2 分页规范对决：偏移量分页（Offset）vs 游标分页（Keyset / Cursor）

| 对比维度 | 偏移量分页（Offset Pagination）<br>`LIMIT 20 OFFSET 400000` | 游标分页（Keyset / Cursor Pagination）<br>`WHERE id < :cursor ORDER BY id DESC LIMIT 20` |
| :--- | :--- | :--- |
| **深分页查询复杂度** | **$O(\text{offset} + \text{limit})$**：数据库必须扫描并扔掉前面全部 `400,000` 行，越往后越慢！ | **$O(\log N + \text{limit})$**：借 B-Tree 索引直接定位到锚点位置取 20 行，翻到第 10 万页依然亚毫秒！ |
| **翻页数据漂移（Data Drift）** | ❌ **极易出现重复项或漏项**（翻页间隙头部插入 1 条新数据，第 1 页末尾被顶到第 2 页开头！） | ✅ **零重复、零漏项**（严格锚定在上一页最后一条记录之后继续向后扫！） |
| **总页数与跳页支持** | ✅ 可配合 `COUNT(*)` 跳到“第 18 页”（但大表 `COUNT(*)` 本身也很慢） | ❌ 仅支持“上一页 / 下一页 / 下滑加载更多”，不支持直接跳到第 18 页 |
| **工业界最佳适用场景** | 内部管理后台（运营翻看几十页数据，需要跳页码） | **C 端高频列表、电商商品流、朋友圈、订单流、所有对外公开大表 API** |

> **工程两大神技（P3 MS-1 已内置）**：
> 1. **`limit + 1` 无 `COUNT(*)` 判定 `has_more`**：客户端要 `20` 条，我们 SQL 查 `LIMIT 21`！如果真查回 `21` 条，说明肯定还有下一页（`has_more = True`），只把前 `20` 条返回给前端；若不足或刚好 `20` 条，说明见底了（`has_more = False`）。省掉整张大表的 `SELECT COUNT(*)`！
> 2. **不透明游标（Opaque Cursor，对外隐藏数据库内部主键细节的编码令牌）**：不要直接让前端传 `?last_id=499980`（既暴露内部自增 ID 规模，未来想改成按 `(created_at, id)` 联合排序时前端也得跟着改协议），而是把 `{"id": 499980}` 做成 **URL-safe Base64（把标准 Base64 里容易在网址中出错的 `+` 和 `/` 替换为 `-` 和 `_` 的安全文本编码）**令牌 `next_cursor`（如 `eyJpZCI6NDk5OTgwfQ`），客户端只需原样回传即可！

### 2.3 L2 实验室 2：50 万行真实 PostgreSQL 16 深分页对决（完整零省略）

> **文件路径**：`demos/M05/L07/pagination_benchmark/docker-compose.yml`

```yaml
# ==============================================================================
# M05-L07 L2 实验室基础设施：50 万行商品深分页性能对决专用 PostgreSQL 16
# 路径：demos/M05/L07/pagination_benchmark/docker-compose.yml
#
# 端口规划（避免与 P2 的 15442、P3 的 15443、L03 的 15453、L06 的 15456 冲突）：
#   - PostgreSQL 16：宿主机 15457 -> 容器 5432
#
# 使用方式（Windows 11 PowerShell）：
#   1. 启动数据库：docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml up -d --wait
#   2. 运行对决  ：python .\demos\M05\L07\pagination_benchmark\pagination_benchmark_lab.py
#   3. 停止清理  ：docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m05-l07-pagination-lab

services:
  postgres:
    image: postgres:16-alpine
    container_name: m05_l07_pagination_postgres
    ports:
      - "${PAGINATION_LAB_PG_PORT:-15457}:5432"
    environment:
      POSTGRES_USER: "${PAGINATION_LAB_PG_USER:-bench_user}"
      POSTGRES_PASSWORD: "${PAGINATION_LAB_PG_PASS:-bench_pass}"
      POSTGRES_DB: "${PAGINATION_LAB_PG_DB:-bench_shop_db}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PAGINATION_LAB_PG_USER:-bench_user} -d ${PAGINATION_LAB_PG_DB:-bench_shop_db}"]
      interval: 3s
      timeout: 3s
      retries: 15
```

> **文件路径**：`demos/M05/L07/pagination_benchmark/pagination_benchmark_lab.py`

```python
"""M05-L07 L2 核心实验：50 万行真实 PostgreSQL 16 深分页对决（OFFSET vs 游标分页 Keyset Pagination）。

运行步骤（Windows 11 PowerShell，在工作区根目录执行）：
    1. docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml up -d --wait
    2. python .\demos\M05\L07\pagination_benchmark\pagination_benchmark_lab.py
    3. docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml down -v

你将亲眼看到两大震撼事实：
    1. 性能鸿沟：跳过 40 万行（OFFSET 400000 LIMIT 20）耗时数十毫秒且狂扫数十万索引项；
       游标分页（WHERE is_active = true AND id < $cursor ORDER BY id DESC LIMIT 20）恒定 ~0.1ms（百倍级加速）！
    2. 正确性优势：翻页过程中插入 1 条新商品，OFFSET 分页第 2 页会“重复出现第 1 页最后一条商品”（数据漂移）；
       游标分页稳如泰山，零重复、零漏项！
"""

from __future__ import annotations

import asyncio
import os
import statistics
import time
from decimal import Decimal

import asyncpg

PG_DSN = os.getenv(
    "M05_L07_BENCH_DSN",
    "postgresql://bench_user:bench_pass@127.0.0.1:15457/bench_shop_db",
)
TOTAL_ROWS = 500_000
DEEP_OFFSET = 400_000
PAGE_SIZE = 20
BENCH_ROUNDS = 7

DDL_SQL = """
CREATE TABLE IF NOT EXISTS bench_products (
    id BIGSERIAL PRIMARY KEY,
    sku VARCHAR(32) NOT NULL UNIQUE,
    name VARCHAR(120) NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    stock INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE INDEX IF NOT EXISTS ix_bench_products_active_id
    ON bench_products (is_active, id);
"""


async def ensure_seeded(conn: asyncpg.Connection) -> None:
    """若表内行数不足 50 万，使用 asyncpg 原生 COPY 协议在数秒内灌入 50 万条仿真商品数据。"""
    await conn.execute(DDL_SQL)
    existing = await conn.fetchval("SELECT COUNT(*) FROM bench_products")
    if existing >= TOTAL_ROWS:
        print(f"[准备完成] 检测到已有 {existing:,} 条商品数据，跳过灌数。")
        return

    print(f"[灌数中] 正在用 PostgreSQL 原生 COPY 协议写入 {TOTAL_ROWS:,} 条商品数据，请稍候...")
    await conn.execute("TRUNCATE TABLE bench_products RESTART IDENTITY")

    t0 = time.perf_counter()
    batch_size = 50_000
    for start in range(1, TOTAL_ROWS + 1, batch_size):
        end = min(start + batch_size, TOTAL_ROWS + 1)
        records = [
            (
                f"SKU-{i:06d}",
                f"限量秒杀硬件 #{i:06d}",
                Decimal(f"{(i % 500) + 19}.90"),
                (i % 200) + 1,
                True,
            )
            for i in range(start, end)
        ]
        await conn.copy_records_to_table(
            "bench_products",
            records=records,
            columns=("sku", "name", "price", "stock", "is_active"),
        )
    await conn.execute("ANALYZE bench_products")
    elapsed = time.perf_counter() - t0
    print(f"[准备完成] 成功写入 {TOTAL_ROWS:,} 条商品并执行 ANALYZE，总耗时 {elapsed:.2f} s\n")


async def measure_median_ms(
    conn: asyncpg.Connection,
    sql: str,
    *args: object,
) -> tuple[float, list[asyncpg.Record]]:
    """预热 1 次后连续执行 BENCH_ROUNDS 轮，返回中位数耗时（毫秒）与最后一次查询结果。"""
    await conn.fetch(sql, *args)  # 预热 PostgreSQL 缓冲池
    timings_ms: list[float] = []
    rows: list[asyncpg.Record] = []
    for _ in range(BENCH_ROUNDS):
        t0 = time.perf_counter()
        rows = await conn.fetch(sql, *args)
        timings_ms.append((time.perf_counter() - t0) * 1000)
    return statistics.median(timings_ms), rows


async def explain_summary(conn: asyncpg.Connection, sql: str, *args: object) -> str:
    """提取 EXPLAIN (ANALYZE, BUFFERS) 的前 4 行与 Planning/Execution Time 摘要。"""
    plan_rows = await conn.fetch(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", *args)
    lines = [r[0] for r in plan_rows]
    important = [
        line
        for idx, line in enumerate(lines)
        if idx < 4 or "Buffers:" in line or "Execution Time:" in line
    ]
    return "\n".join(f"    {line}" for line in important)


async def demo_data_drift(conn: asyncpg.Connection) -> None:
    """演示翻页期间有新商品上架时：OFFSET 分页如何产生重复数据，而游标分页零重复！"""
    print("=" * 78)
    print("实验二：翻页过程中的“数据漂移（重复项）”现象实测对比")
    print("=" * 78)
    tx = conn.transaction()
    await tx.start()
    try:
        page1_sql = (
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE "
            "ORDER BY id DESC LIMIT 5"
        )
        page1 = await conn.fetch(page1_sql)
        page1_ids = [r["id"] for r in page1]
        cursor_id = page1_ids[-1]
        print(f"第 1 页拿到 5 条商品 ID：{page1_ids}（最后一条游标 cursor_id = {cursor_id}）")

        # 模拟翻页间隙：运营刚刚上架 1 件爆款新品！
        new_id = await conn.fetchval(
            "INSERT INTO bench_products (sku, name, price, stock, is_active) "
            "VALUES ('SKU-NEW-HOT', '刚上架新品', 299.00, 50, TRUE) RETURNING id"
        )
        print(f"--> 翻页瞬间，运营新上架 1 件商品，新 ID = {new_id}")

        # 反面教材：OFFSET 5 LIMIT 5
        offset_page2 = await conn.fetch(
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE "
            "ORDER BY id DESC LIMIT 5 OFFSET 5"
        )
        offset_p2_ids = [r["id"] for r in offset_page2]
        duplicates = set(page1_ids) & set(offset_p2_ids)
        print(f"[OFFSET 第 2 页] 返回 ID：{offset_p2_ids}  <-- 事故！重复出现了第 1 页的 {sorted(duplicates)}")

        # 工业标准：游标分页 WHERE id < cursor_id
        cursor_page2 = await conn.fetch(
            "SELECT id, sku FROM bench_products WHERE is_active = TRUE AND id < $1 "
            "ORDER BY id DESC LIMIT 5",
            cursor_id,
        )
        cursor_p2_ids = [r["id"] for r in cursor_page2]
        cursor_dups = set(page1_ids) & set(cursor_p2_ids)
        print(f"[Cursor 第 2 页] 返回 ID：{cursor_p2_ids}  <-- 完美！与第 1 页重复数 = {len(cursor_dups)}")
    finally:
        # 自动回滚刚才插入的演示新品，保持 50 万行基准表干净！
        await tx.rollback()


async def main() -> None:
    conn = await asyncpg.connect(PG_DSN)
    try:
        await ensure_seeded(conn)

        offset_sql = """
            SELECT id, sku, name, price, stock
            FROM bench_products
            WHERE is_active = TRUE
            ORDER BY id DESC
            LIMIT $1 OFFSET $2
        """
        cursor_sql = """
            SELECT id, sku, name, price, stock
            FROM bench_products
            WHERE is_active = TRUE AND id < $1
            ORDER BY id DESC
            LIMIT $2
        """

        # 1. 浅分页对比（第 1 页）
        shallow_offset_ms, shallow_rows = await measure_median_ms(conn, offset_sql, PAGE_SIZE, 0)
        shallow_cursor_id = TOTAL_ROWS + 1
        shallow_cursor_ms, _ = await measure_median_ms(conn, cursor_sql, shallow_cursor_id, PAGE_SIZE)

        # 2. 深分页对比（跳过 400,000 行 -> 第 20,001 页）
        deep_offset_ms, deep_offset_rows = await measure_median_ms(
            conn, offset_sql, PAGE_SIZE, DEEP_OFFSET
        )
        # 游标紧接在 deep_offset_rows 第一条的前一位（即 id = deep_offset_rows[0]["id"] + 1）
        deep_cursor_anchor = deep_offset_rows[0]["id"] + 1
        deep_cursor_ms, deep_cursor_rows = await measure_median_ms(
            conn, cursor_sql, deep_cursor_anchor, PAGE_SIZE
        )

        # 断言两种写法在深分页下返回了完全一致的 20 条商品，确保对比 100% 公平！
        assert [r["id"] for r in deep_offset_rows] == [r["id"] for r in deep_cursor_rows]
        speedup = deep_offset_ms / max(deep_cursor_ms, 0.001)

        print("=" * 78)
        print(f"实验一：500,000 行商品分页性能对决（每页 {PAGE_SIZE} 条，{BENCH_ROUNDS} 轮中位数）")
        print("=" * 78)
        print(f"  [浅分页 OFFSET=0      ] OFFSET 耗时: {shallow_offset_ms:7.3f} ms | Cursor 耗时: {shallow_cursor_ms:7.3f} ms")
        print(f"  [深分页 OFFSET=400,000] OFFSET 耗时: {deep_offset_ms:7.3f} ms | Cursor 耗时: {deep_cursor_ms:7.3f} ms")
        print(f"  >>> 深分页游标提速倍数：{speedup:.1f}x（返回结果完全一致：ID {deep_cursor_rows[0]['id']}..{deep_cursor_rows[-1]['id']}）\n")

        print("--- EXPLAIN (ANALYZE, BUFFERS)：OFFSET 400000 LIMIT 20（白白扫描并丢弃 40 万行！）---")
        print(await explain_summary(conn, offset_sql, PAGE_SIZE, DEEP_OFFSET))
        print()
        print("--- EXPLAIN (ANALYZE, BUFFERS)：游标分页 WHERE id < $1 ORDER BY id DESC LIMIT 20 ---")
        print(await explain_summary(conn, cursor_sql, deep_cursor_anchor, PAGE_SIZE))
        print()

        await demo_data_drift(conn)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
```

#### 运行命令与真实实测输出（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert
conda activate p3-flash-commerce

# 1. 一键启动独立 PostgreSQL 16 实验容器（端口 15457）
docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml up -d --wait

# 2. 运行 50 万行深分页对决 + 数据漂移实证（采用 PostgreSQL 原生高速批量导入 COPY 协议，比逐条 INSERT 快几十倍，仅 ~2 秒即完成 50 万行灌数！）
python .\demos\M05\L07\pagination_benchmark\pagination_benchmark_lab.py

# 3. 实验完毕后彻底清理容器与数据卷
docker compose -f .\demos\M05\L07\pagination_benchmark\docker-compose.yml down -v
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
[灌数中] 正在用 PostgreSQL 原生 COPY 协议写入 500,000 条商品数据，请稍候...
[准备完成] 成功写入 500,000 条商品并执行 ANALYZE，总耗时 1.91 s

==============================================================================
实验一：500,000 行商品分页性能对决（每页 20 条，7 轮中位数）
==============================================================================
  [浅分页 OFFSET=0      ] OFFSET 耗时:   0.550 ms | Cursor 耗时:   0.566 ms
  [深分页 OFFSET=400,000] OFFSET 耗时:  24.792 ms | Cursor 耗时:   0.562 ms
  >>> 深分页游标提速倍数：44.1x（返回结果完全一致：ID 100000..99981）

--- EXPLAIN (ANALYZE, BUFFERS)：OFFSET 400000 LIMIT 20（白白扫描并丢弃 40 万行！）---
    Limit  (cost=14975.62..14976.37 rows=20 width=57) (actual time=37.081..37.084 rows=20 loops=1)
      Buffers: shared hit=6735
      ->  Index Scan Backward using bench_products_pkey on bench_products  (cost=0.42..18719.42 rows=500000 width=57) (actual time=0.011..29.284 rows=400020 loops=1)
            Filter: is_active
            Buffers: shared hit=6735
    Execution Time: 37.096 ms

--- EXPLAIN (ANALYZE, BUFFERS)：游标分页 WHERE id < $1 ORDER BY id DESC LIMIT 20 ---
    Limit  (cost=0.42..1.22 rows=20 width=57) (actual time=0.013..0.016 rows=20 loops=1)
      Buffers: shared hit=4
      ->  Index Scan Backward using bench_products_pkey on bench_products  (cost=0.42..3982.97 rows=99631 width=57) (actual time=0.012..0.014 rows=20 loops=1)
            Index Cond: (id < '100001'::bigint)
            Buffers: shared hit=4
    Execution Time: 0.033 ms

==============================================================================
实验二：翻页过程中的“数据漂移（重复项）”现象实测对比
==============================================================================
第 1 页拿到 5 条商品 ID：[500000, 499999, 499998, 499997, 499996]（最后一条游标 cursor_id = 499996）
--> 翻页瞬间，运营新上架 1 件商品，新 ID = 500001
[OFFSET 第 2 页] 返回 ID：[499996, 499995, 499994, 499993, 499992]  <-- 事故！重复出现了第 1 页的 [499996]
[Cursor 第 2 页] 返回 ID：[499995, 499994, 499993, 499992, 499991]  <-- 完美！与第 1 页重复数 = 0
```

> **盯紧 `EXPLAIN (ANALYZE, BUFFERS)` 里最触目惊心的两行数字**（注：`Index Scan Backward` 表示 PostgreSQL 沿 B-Tree 索引从大到小倒序扫描）：
> - `OFFSET 400000`：**`rows=400020`**、**`Buffers: shared hit=6735`**（PostgreSQL 内存缓冲池里白白读取了 6,735 个 8KB 数据页 ≈ **52.6 MB**，只为了挑出最后 20 行！）、引擎耗时 **`37.096 ms`**；
> - 游标分页：**`rows=20`**、**`Buffers: shared hit=4`**（仅读 4 个 8KB 索引/数据页 ≈ **32 KB**，磁盘/内存 I/O 狂降 **1,683 倍**！）、引擎耗时 **`0.033 ms`**（引擎内部提速超过 **1,100 倍**）！

---

## 3. 正式交付旗舰项目 P3 Milestone 1（v1.0.0 规范单体）

经过 `M05-L04 ~ M05-L07` 四课增量演进，`projects/p3_flash_commerce/` 现已升级为功能完备、分层严密、测试齐全的 **MS-1 v1.0.0 电商核心单体**。

### 3.1 P3 MS-1 v1.0.0 完整目录结构与 19 个 RESTful 接口全景

```text
projects/p3_flash_commerce/
├── alembic/
│   ├── env.py                                     # 加载 models 全部 4 张表元数据
│   └── versions/
│       ├── 0001_create_users_table.py             # M05-L04：users 表与 RBAC 约束
│       └── 0002_create_products_and_orders_tables.py  # 本节新增：products / orders / order_items 与索引
├── src/flash_commerce/
│   ├── main.py                                    # FastAPI 装配入口（v1.0.0，挂载 3 大路由 + 中间件 + 异常处理）
│   ├── core/
│   │   ├── config.py / db.py / security.py        # 配置、异步引擎、Argon2id/PBKDF2 与 JWT
│   │   ├── exceptions.py                          # 13 个零框架耦合领域异常（自动映射 RFC 7807）
│   │   ├── error_handlers.py / logging.py / middleware.py
│   ├── models/
│   │   ├── __init__.py                            # 集中导出 Base 与全部模型
│   │   ├── user.py / product.py / order.py        # 4 张 ORM 模型（含 CHECK/INDEX 与 eager_defaults）
│   ├── schemas/
│   │   ├── auth.py / pagination.py / product.py / order.py
│   ├── repositories/
│   │   ├── base.py                                # 全部 DTO（跨层纯数据对象）与依赖倒置 Protocol 契约
│   │   ├── user_repo.py / token_blacklist.py
│   │   ├── product_repo.py / order_repo.py        # SQLAlchemy 2.0 真实实现 + InMemory 毫秒单测双实现
│   ├── services/
│   │   ├── auth_service.py / product_service.py
│   │   ├── order_state_machine.py                 # 订单有限状态机声明式转移表
│   │   └── order_service.py                       # 合并商品排序防死锁 + IDOR 水平越权守卫
│   └── api/
│       ├── dependencies.py                        # AsyncSession / Service / JWT / RBAC 装配中心
│       └── routers/
│           ├── auth.py                            # /api/v1/auth（7 个接口）
│           ├── products.py                        # /api/v1/products（4 个接口）
│           └── orders.py                          # /api/v1/orders（7 个接口）
└── tests/
    ├── conftest.py                                # 真实 PG 16 外层事务 + Savepoint 自动回滚夹具
    ├── test_auth_rbac.py                          # 4 条认证/JWT/RBAC 测试
    ├── test_observability_and_errors.py           # 3 条 RFC 7807 / Request-ID / 500 防泄密测试
    ├── test_products_and_orders.py                # 本节新增：3 条商品分页/原子下单/状态机/IDOR 完整链路测试
    └── test_pg_integration.py                     # 5 条真实 PostgreSQL 16 零脏数据端到端集成测试
```

| 路由分组 | 方法与路径 | 权限要求 | 核心工程能力 |
| :--- | :--- | :---: | :--- |
| **系统探针** | `GET /health` | 公开 | 返回服务健康状态与 `milestone: MS-1-v1.0.0` |
| **用户认证** | `POST /api/v1/auth/{register,login,refresh,logout}`<br>`GET /api/v1/auth/{me,operator/ping,admin/ping}` | 公开 / 登录 / RBAC | 慢哈希存库、双 Token 轮换防重放、`extra="forbid"` 防越权注册 |
| **商品库存** | `GET /api/v1/products` | 公开 | Keyset 不透明游标分页（`limit + 1` 无 `COUNT(*)`） |
| **商品库存** | `GET /api/v1/products/{product_id}` | 公开 | 商品详情与实时库存查询 |
| **商品库存** | `POST /api/v1/products` | `operator` / `admin` | 创建商品（SKU 唯一性检查 + `Decimal` 金额校验） |
| **商品库存** | `PATCH /api/v1/products/{product_id}/stock` | `operator` / `admin` | 行锁（`FOR UPDATE`）增量补货/核销，防负库存 |
| **交易订单** | `POST /api/v1/orders` | 已登录用户 | 合并重复商品 + 按 `product_id` 升序加行锁防死锁 + 单事务扣库存落单 |
| **交易订单** | `GET /api/v1/orders` | 已登录用户 | 游标分页查询“我的订单”（`selectinload` 零 N+1） |
| **交易订单** | `GET /api/v1/orders/{order_id}` | 本人或 `admin` | 严格 **IDOR 水平越权防线** |
| **交易订单** | `POST /api/v1/orders/{order_id}/pay` | 本人或 `admin` | FSM：`pending -> paid` |
| **交易订单** | `POST /api/v1/orders/{order_id}/cancel` | 本人或 `admin` | FSM：`pending -> cancelled` + **同事务原子回补库存** |
| **交易订单** | `POST /api/v1/orders/{order_id}/ship` | `operator` / `admin` | FSM：`paid -> shipped` |
| **交易订单** | `POST /api/v1/orders/{order_id}/complete` | 本人或 `admin` | FSM：`shipped -> completed` |

### 3.2 核心新增工程代码精读（与项目源码 100% 一致）

#### ① 不透明游标分页契约与编解码器

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/schemas/pagination.py`

```python
"""通用游标分页（Keyset / Cursor Pagination）契约与不透明游标编解码器。"""

from __future__ import annotations

import base64
import json
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from flash_commerce.core.exceptions import InvalidCursorError

T = TypeVar("T")


def encode_id_cursor(last_id: int) -> str:
    """将最后一条记录的主键 ID 编码为 URL-safe Base64 不透明游标（隐藏内部主键结构）。"""
    raw = json.dumps({"id": last_id}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_id_cursor(cursor: str) -> int:
    """解码客户端传回的不透明游标；任何篡改或畸形字符串均抛出 400 InvalidCursorError。"""
    if not cursor or len(cursor) > 128:
        raise InvalidCursorError("游标参数格式非法或过长")
    padding = "=" * (-len(cursor) % 4)
    try:
        decoded = base64.urlsafe_b64decode(cursor + padding)
        payload = json.loads(decoded.decode("utf-8"))
    except Exception as exc:
        raise InvalidCursorError("游标解码失败，请使用接口返回的 next_cursor 原样传参") from exc

    if not isinstance(payload, dict) or "id" not in payload:
        raise InvalidCursorError("游标缺少必须的 id 锚点字段")
    cursor_id = payload["id"]
    if not isinstance(cursor_id, int) or isinstance(cursor_id, bool) or cursor_id <= 0:
        raise InvalidCursorError("游标锚点 id 必须为正整数")
    return cursor_id


class CursorPage(BaseModel, Generic[T]):
    """工业级游标分页统一响应外壳（无需昂贵的 SELECT COUNT(*) 全表计数）。"""

    items: list[T]
    next_cursor: str | None = Field(
        default=None, description="下一页不透明游标；为 null 表示已到最后一页"
    )
    has_more: bool = Field(..., description="是否还有更多数据")
    limit: int = Field(..., ge=1, le=100, description="本次请求每页条数上限")
```

> **细节亮点（资深工程师直觉）**：
> 1. **什么是 `Generic[T]` 与 `TypeVar("T")`（泛型）？**：大白话就是“**万能快递纸箱模板**”——商品列表要分页，订单列表也要分页，外层结构（`items / next_cursor / has_more / limit`）一模一样，只是里面装的货物类型不同。用 `CursorPage(BaseModel, Generic[T])` 写一次外壳，路由层直接声明 `CursorPage[ProductPublic]` 或 `CursorPage[OrderPublic]` 即可，既免去重复造轮子，又让 FastAPI 自动生成精确的 Swagger 响应结构！
> 2. **为什么要防 `bool` 伪装 `int`？**：注意第 35 行的 `isinstance(cursor_id, bool)`——因为**在 Python 中 `bool` 是 `int` 的子类（`isinstance(True, int) == True`）**！如果攻击者伪造游标 `{"id": true}`，不加这句拦截就会把它当成 `id = 1` 放行！

#### ② 订单 ORM 模型与 SQLAlchemy 2.0 异步 `eager_defaults` 避坑

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/models/order.py`

```python
"""订单与订单明细 ORM 模型（含状态枚举、下单价格快照与外键约束）。"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from flash_commerce.models.user import Base


class OrderStatus(StrEnum):
    """P3 订单有限状态机 5 大生命周期状态。"""

    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Order(Base):
    __tablename__ = "orders"
    __mapper_args__ = {"eager_defaults": True}
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'paid', 'shipped', 'completed', 'cancelled')",
            name="ck_orders_valid_status",
        ),
        CheckConstraint("total_amount > 0", name="ck_orders_positive_total"),
        # 联合索引支撑“我的订单”游标分页：WHERE user_id = :uid AND id < :cursor ORDER BY id DESC
        Index("ix_orders_user_id_id", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    order_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC),
    )

    items: Mapped[list[OrderItem]] = relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.id",
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("unit_price > 0", name="ck_order_items_positive_price"),
        CheckConstraint("quantity > 0", name="ck_order_items_positive_qty"),
        CheckConstraint("subtotal > 0", name="ck_order_items_positive_subtotal"),
        Index("ix_order_items_order_id", "order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    # 快照字段：冻结下单瞬间的商品名与单价，后续运营改名/调价绝不篡改历史账单！
    product_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped[Order] = relationship("Order", back_populates="items")
```

#### ③ 事务原子下单、按主键升序加行锁防死锁与取消自动回补库存

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/repositories/order_repo.py`

```python
"""订单异步仓储：同一事务内按主键升序锁库存落单、selectinload 预加载防 N+1、取消自动回补库存。"""

from __future__ import annotations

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
                await self._session.rollback()
                raise InsufficientStockError(
                    f"商品 '{product.name}'（SKU={product.sku}）库存不足："
                    f"需要 {qty} 件，仅剩 {product.stock} 件"
                )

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
```

#### ④ 水平越权（IDOR）防线与同单商品合并服务

> **文件路径**：`projects/p3_flash_commerce/src/flash_commerce/services/order_service.py`

```python
"""订单下单、状态机流转、游标分页与水平越权（IDOR）防御服务（零 FastAPI 耦合）。"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from flash_commerce.core.exceptions import OrderAccessDeniedError, OrderNotFoundError
from flash_commerce.models.order import OrderStatus
from flash_commerce.models.user import UserRole
from flash_commerce.repositories.base import AsyncOrderRepositoryProtocol, OrderDTO
from flash_commerce.schemas.order import OrderCreateRequest, OrderPublic
from flash_commerce.schemas.pagination import CursorPage, decode_id_cursor, encode_id_cursor


class OrderService:
    def __init__(self, order_repo: AsyncOrderRepositoryProtocol) -> None:
        self._orders = order_repo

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

        return await self._orders.create_order_with_stock_deduction(
            user_id=user_id,
            order_no=self._generate_order_no(),
            items_by_product_id=sorted_items,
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
        return await self._orders.transition_status(
            order_id=order_id,
            target_status=OrderStatus.CANCELLED,
            restore_stock=True,
        )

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
```

### 3.3 一键启动、Alembic 零漂移校验与 15 条全绿测试实测

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 复制 .env 并一键启动 PG 16 (15443) + Redis 7 (16393)
Copy-Item .\.env.example .\.env
docker compose up -d --wait

# 2. 执行 Alembic 建表（0001 -> 0002）并验证 ORM 与数据库零漂移 + 可安全回滚
alembic upgrade head
alembic check
alembic downgrade -1
alembic upgrade head

# 3. 运行全套 15 条异步测试（10 条高速内存测试 + 5 条真实 PG 16 Savepoint 零脏数据集成测试）
pytest -v

# 4. 可选：启动开发服务器，打开浏览器访问 http://127.0.0.1:8000/docs 体验完整 19 个接口！
uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

# 4.1 贴心提示：公开注册接口 /api/v1/auth/register 出于安全铁律固定创建普通买家（role='user'）；
#     若想在 Swagger /docs 中亲手测试“上架商品 POST /api/v1/products”和“发货”，
#     先在 Swagger 注册一个账号（如 alice），再新开一个 PowerShell 窗口执行下方单行提权命令（随后重新登录领新 Token 即可！）：
docker compose exec postgres psql -U commerce -d commerce_db -c "UPDATE users SET role = 'admin' WHERE username = 'alice';"

# 5. 学完后停止并清理中间件（停掉 Docker 后再跑 pytest -v 会优雅输出 10 passed, 5 skipped）
docker compose down -v
```

**预期终端输出（真实 PostgreSQL 16 实测）**：

```text
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_create_users_table, create users table with role for RBAC
INFO  [alembic.runtime.migration] Running upgrade 0001_create_users_table -> 0002_products_and_orders, create products, orders, and order_items tables for P3 MS-1
No new upgrade operations detected.
...
============================= test session starts =============================
collected 15 items

tests/test_auth_rbac.py::test_register_login_profile_and_password_sanitization PASSED [  6%]
tests/test_auth_rbac.py::test_jwt_tampering_rejected PASSED              [ 13%]
tests/test_auth_rbac.py::test_dual_token_rotation_and_logout_revocation PASSED [ 20%]
tests/test_auth_rbac.py::test_rbac_role_guards_401_vs_403_vs_200 PASSED  [ 26%]
tests/test_observability_and_errors.py::test_request_id_generation_and_passthrough PASSED [ 33%]
tests/test_observability_and_errors.py::test_rfc7807_domain_and_validation_errors PASSED [ 40%]
tests/test_observability_and_errors.py::test_unhandled_500_hides_traceback_and_keeps_request_id PASSED [ 46%]
tests/test_pg_integration.py::test_pg_register_duplicate_and_rollback PASSED [ 53%]
tests/test_pg_integration.py::test_pg_repeat_same_username_zero_dirty_data PASSED [ 60%]
tests/test_pg_integration.py::test_pg_full_auth_and_refresh_lifecycle PASSED [ 66%]
tests/test_pg_integration.py::test_pg_ms1_end_to_end_products_orders_and_cancel_restore PASSED [ 73%]
tests/test_pg_integration.py::test_pg_tables_clean_after_rollbacks PASSED [ 80%]
tests/test_products_and_orders.py::test_product_rbac_and_cursor_pagination PASSED [ 86%]
tests/test_products_and_orders.py::test_order_creation_stock_deduction_and_atomic_insufficient_rollback PASSED [ 93%]
tests/test_products_and_orders.py::test_order_fsm_lifecycle_cancel_restore_and_idor_protection PASSED [100%]

============================= 15 passed in 2.15s ==============================
```

---

## 4. 资深后端 Code Review 四维自查清单（L2）

在真实企业团队中，任何代码合并进 `main` 分支前都要接受 **Code Review（代码评审，由资深工程师逐行审查潜在安全、并发、性能与可维护性隐患）**。下面这份 **20 条生产级自查清单**，请直接收藏作为你以后写每一个后端 PR 的必查雷达，同时我们逐条核验 P3 MS-1 v1.0.0：

### 维度一：安全防线（Security）
1. **[✅ 已达标] 防水平越权（IDOR, Insecure Direct Object Reference，即坏人把 URL 里的 `/orders/101` 改成 `/orders/102` 偷看别人订单）**：所有涉及个人资源的查/改/删接口，是否在 Service 层核验 `resource.user_id == current_user.id`？→ `OrderService._assert_owner_or_admin` 严格拦截返回 `403`。
2. **[✅ 已达标] 防垂直越权（RBAC）与批量赋值（Mass Assignment，攻击者在请求 JSON 中偷塞本不该由用户提交的内部字段如 `"role": "admin"` 企图提权）**：普通用户能否调用运营接口？注册 JSON 夹带 `"role": "admin"` 会不会提权？→ 路由使用 `require_roles(...)`，请求模型强制 `extra="forbid"`。
3. **[✅ 已达标] 敏感字段白名单脱敏**：响应体是否使用 `response_model` 白名单剔除 `password_hash`？未知 `500` 异常是否绝不泄露 Python 原始 Traceback 与连接串？→ `UserPublic` + `handle_unhandled_exception` 全面兜底。
4. **[✅ 已达标] 凭证与密码学底线**：密码是否采用加盐慢哈希（Argon2id/PBKDF2）？JWT 密钥是否长度 ≥ 32 字节、从环境变量读取且绝不入库？→ 全部达标。
5. **[✅ 已达标] SQL 注入与畸形输入免疫**：是否 100% 使用参数化查询 / SQLAlchemy ORM？游标解码是否防范 `bool` 伪装 `int` 与超长恶意输入？→ 全部达标。

### 维度二：事务与数据一致性（Transactions & Integrity）
6. **[✅ 已达标] 多步写操作原子性**：扣减库存与写入订单是否在**同一个数据库事务**内完成，任一商品缺货时是否 100% 回滚不留半截数据？→ `create_order_with_stock_deduction` 全量先校验后扣减提交。
7. **[✅ 已达标] 多行加锁顺序一致防死锁**：当买家 A 买 `[商品 1, 商品 2]`、买家 B 同时买 `[商品 2, 商品 1]` 时，数据库行锁是否按固定顺序获取？→ `OrderService` 合并重复项并按 `product_id` 升序排列 + SQL `.order_by(Product.id.asc()).with_for_update()`。
8. **[✅ 已达标] 金额零浮点误差**：所有商品价格、订单小计与总额是否 100% 使用 `Decimal` + PostgreSQL `NUMERIC(10,2)`？→ 杜绝 `float`。
9. **[✅ 已达标] 历史账单快照隔离**：订单明细是否冻结下单瞬间的商品名与单价？→ `product_name_snapshot` 与 `unit_price`。
10. **[✅ 已达标] 状态机与数据库硬约束双保险**：状态流转是否收口到 FSM 转移表？库存非负与合法状态是否同时有 PostgreSQL `CHECK` 约束兜底？→ 全部达标。

### 维度三：性能与可扩展性（Performance）
11. **[✅ 已达标] 杜绝异步 ORM N+1 查询与 `MissingGreenlet`**：关联查询是否显式使用 `selectinload` 预加载？`UPDATE` 自动更新时间戳列是否配置 `eager_defaults=True` 防过期懒刷新？→ 全部达标。
12. **[✅ 已达标] 杜绝大表深分页 `OFFSET`**：列表接口是否采用 Keyset 游标分页 + `limit + 1` 无 `COUNT(*)` 技巧，并配齐联合索引（`ix_products_active_id`、`ix_orders_user_id_id`）？→ 全部达标。
13. **[✅ 已达标] 异步路由零同步阻塞毒药**：`async def` 路由中是否绝不调用同步 `requests`、`time.sleep` 或同步数据库驱动？→ 全程 `asyncpg` + `redis.asyncio`。
14. **[✅ 已达标] 连接池与超时配置**：`AsyncEngine` 是否显式配置 `pool_size`、`max_overflow`、`pool_pre_ping=True`、`pool_recycle=1800`？Redis 是否配置 `socket_timeout`？→ 全部达标。
15. **[✅ 已达标] 单页 `limit` 上限封顶**：客户端传 `?limit=999999` 会不会一次性把整张表查爆 OOM（内存溢出）？→ `Query(ge=1, le=100)` 强制封顶。

### 维度四：工程可读性与可运维性（Maintainability）
16. **[✅ 已达标] 清晰分层边界**：Router 是否只做 HTTP 适配、Service 零 FastAPI 耦合、Repository 通过 `Protocol` 依赖倒置解耦？→ 全部达标。
17. **[✅ 已达标] 统一错误契约与全链路追踪**：所有错误（领域/校验/HTTP/500）是否统一返回 RFC 7807 `application/problem+json` 并携带 `X-Request-ID`？→ 全部达标。
18. **[✅ 已达标] 迁移脚本可逆且零漂移**：是否严禁手改线上表，且 `alembic upgrade head`、`alembic check`、`alembic downgrade -1` 全部实测通过？→ 全部达标。
19. **[✅ 已达标] 自动化测试金字塔完整**：是否同时具备毫秒级内存单测 + 真实 PG 16 Savepoint 零脏数据集成测试？→ 15 条测试 `2.15 s` 全绿。
20. **[✅ 已达标] 文档契约即代码**：所有接口是否具备清晰中文 `summary`、状态码声明与 `response_model`，打开 `/docs` 即可供前端直接联调？→ 全部达标。

---

## 5. 架构演进复盘：当前 MS-1 规范单体在秒杀高并发下的 3 个致命瓶颈（引出 M06！）

恭喜你！到这一步，**P3 MS-1 v1.0.0** 已经是一份足以应付中小型业务日常流量的高质量工业级后端单体。

但请戴上**资深架构师**的眼镜残酷追问自己：**如果明天晚上 8 点，有 5 万名用户同时涌入抢购 100 台限量显卡，我们今天刚写完的 MS-1 单体会怎么死？**

```mermaid
flowchart TD
    Users["50,000 并发秒杀用户"] --> ReadPath["1. 疯狂刷新商品详情\nGET /api/v1/products/1"]
    Users --> WritePath["2. 8点整狂点下单\nPOST /api/v1/orders"]

    ReadPath --> B1["❌ 瓶颈一：无缓存抗读\n万级 QPS 直击 PostgreSQL CPU 100%"]
    WritePath --> B2["❌ 瓶颈二：DB 行锁串行排队 + 无幂等/限流\nSELECT ... FOR UPDATE 抢同一行锁\n连接池 (10+20) 瞬间耗尽雪崩 + 重复下单"]
    WritePath --> B3["❌ 瓶颈三：同步直写无削峰 + 僵尸订单占库存\n下单不支付导致库存永久锁死，无超时自动关单"]

    B1 -. "M06-L01 破局" .-> S1["✅ Redis 缓存防穿透/击穿/雪崩 + 双写一致性"]
    B2 -. "M06-L02 & L03 破局" .-> S2["✅ Redis Lua 原子预扣库存 + 幂等键 + 令牌桶限流 + Locust 压测"]
    B3 -. "M06-L04 破局" .-> S3["✅ RabbitMQ + Celery 异步削峰 + Outbox + DLX 15 分钟超时关单"]
```

这 **3 个致命瓶颈**，正是我们整个 **M06 资深后端进阶阶段** 即将逐个亲手攻克的核心主线：

1. **致命瓶颈 1：热点商品读请求直穿 PostgreSQL（无缓存抗读）**
   - 秒杀开始前 1 分钟，99% 的流量都在疯狂刷新 `GET /api/v1/products/{id}`。此时每次请求都要走一次 PostgreSQL 网络往返与磁盘/缓冲池读取，单机 PG 几千 QPS 就会把 CPU 打满，拖死整站！
   - 👉 **下一课 `M06-L01` 破局**：引入 Redis 旁路缓存，并实战攻克高并发缓存三大灾难（**穿透 / 击穿 / 雪崩**）与数据库-缓存双写一致性！
2. **致命瓶颈 2：数据库行锁（`SELECT ... FOR UPDATE`）成为热点写锁黑洞 + 缺少幂等与限流**
   - MS-1 中我们用 `SELECT ... FOR UPDATE` 保证了绝对不超卖，但它会让 **50,000 个抢同一台显卡的请求在 PostgreSQL 的同一行记录上排队等锁**！而我们的连接池最大只有 `10 + 20 = 30` 个连接——瞬间全部被等锁的请求占满，连首页登录、查看其他商品都彻底卡死超时！此外，用户网络抖动狂点 3 次“提交订单”，如果没有**幂等键（Idempotency-Key）**就会下出 3 张重复订单；没有**限流（Rate Limiting）**，恶意脚本会直接把服务打挂！
   - 👉 **`M06-L02` & `M06-L03` 破局**：用 **Redis + Lua 脚本**在内存单线程里亚毫秒完成原子预扣库存（零超卖、不碰 PG 行锁），叠加**幂等键防重 + 分布式令牌桶限流**，并用 **Locust 压测**用真实 QPS 与 P99 数据打脸优化前后的巨大反差！
3. **致命瓶颈 3：同步写库无削峰缓冲 + 恶意下单不支付导致库存“永久僵死”**
   - 就算 Redis 预扣了库存，如果成千上万个中签请求同步狂插 PostgreSQL 订单表依然容易打抖数据库；更致命的是，如果 100 个黄牛抢到下单资格后故意不点 `/pay`，MS-1 里没有自动关单机制，这 100 件库存就会被 `pending` 僵尸订单永久锁死！
   - 👉 **`M06-L04` 破局**：用 **RabbitMQ + Celery** 异步削峰落单，用 **Transactional Outbox（事务发件箱模式）**防消息丢失，用 **死信队列（DLX）**实现 **15 分钟超时未支付自动关单并回滚库存**！

---

## 6. Windows 11 与 M05 综合踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 异步 `UPDATE`（如取消订单、调整库存）提交后，一读取 `updated_at` 就炸出 `sqlalchemy.exc.MissingGreenlet`！ | **超隐蔽真实生产坑（本节实测亲自抓获！）**：给列写了 `onupdate=func.now()` 后，PostgreSQL 在服务端计算 `now()`；即使配置了 `expire_on_commit=False`，SQLAlchemy 因为不知道服务端新值，仍会把 `updated_at` 标为**已过期**，同步读取时触发懒刷新瞬间炸毁！ | ① 给含 `server_default` 的模型加 **`__mapper_args__ = {"eager_defaults": True}`**（让 PG 用 `RETURNING` 一步带回默认值）；② 更新时间戳改用 **`onupdate=lambda: datetime.now(UTC)`**，彻底零过期、零额外 SQL！ |
| **坑 2** | 新写了 `Product` 和 `Order` 模型，跑 `alembic check` 或 `alembic revision --autogenerate` 却提示 `No new upgrade operations detected` 根本没扫到新表！ | `alembic/env.py` 只导入了 `models/user.py` 里的 `Base`，Python 根本没执行过 `product.py` 和 `order.py`，这两张表从未注册到 `Base.metadata` 中！ | 在 `models/__init__.py` 统一导入并导出全部 ORM 模型，再在 `alembic/env.py` 改为 `from flash_commerce.models import Base`！ |
| **坑 3** | 在 Windows PowerShell 用 `curl.exe` 测试分页 URL `http://127.0.0.1:8000/api/v1/products?limit=2&cursor=xxx` 时直接报错，或者 `&` 后面的 `cursor` 参数直接丢失！ | PowerShell 把未加引号的 **`&`** 当成调用运算符（Call Operator）截断了整条 URL！ | 在 PowerShell 中，凡是带 `?`、`&` 的 URL **必须整体用单引号或双引号包起来**：`curl.exe "http://127.0.0.1:8000/api/v1/products?limit=2&cursor=xxx"`！ |
| **坑 4** | 下单计算 `total_amount += product.price * 0.9` 时抛出 `TypeError: unsupported operand type(s) for *: 'decimal.Decimal' and 'float'`！ | Python 刻意禁止 `Decimal` 与二进制 `float` 直接混算，防止悄悄引入精度误差！ | 折扣、税率等所有参与金额运算的系数必须用字符串构造 `Decimal`：`product.price * Decimal("0.90")`，并用 `.quantize(Decimal("0.01"))` 规整两位小数！ |
| **坑 5** | 同时运行 `demos/M05/L07/pagination_benchmark` 和 `projects/p3_flash_commerce` 怕容器端口撞车！ | 不同实验若都映射默认 `5432` 必然冲突。 | 本课程已严格隔离端口：`P2=15442`、`P3=15443`、`L03=15453`、`L06=15456`、`L07=15457`，且每次实验完毕执行 `docker compose down -v` 及时释放内存与端口！ |
| **坑 6** | 买家在同一个下单请求里传了两条相同的商品 `[{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}]`，导致生成两条重复明细或加锁异常！ | 未在 Service 层对输入明细按 `product_id` 归并。 | 像 `OrderService.create_order` 一样，先用字典按 `product_id` 合并数量，再按 `product_id` 升序排列——**一举两得：既去重明细，又统一加锁顺序防交叉死锁！** |

---

## 7. 分层练习、参考答案与 M05 阶段收官验收清单（DoD）

### 7.1 基础巩固题（3 题）

**题 1（领域建模思辨：为什么订单明细要存快照？）**：  
假设某同学为了“省磁盘空间”，把 `order_items` 表里的 `product_name_snapshot` 和 `unit_price` 删掉了，查询历史订单时直接 `JOIN products` 读取当前商品名和价格。请举出 **2 个** 会导致严重线上客诉或财务事故的真实场景。

**题 2（游标分页排雷：复合排序的游标怎么写？）**：  
本节中商品表是按**唯一主键 `id DESC`** 排序，所以游标条件只需 `WHERE id < :cursor_id`。现在产品经理提了新需求：**按商品价格从低到高排序（`ORDER BY price ASC`）并支持游标分页**！  
思考：如果只写 `WHERE price > :cursor_price`，当有 30 件商品价格完全相同都是 `¥99.00` 且每页只显示 20 条时，第 2 页会发生什么严重 Bug？应该如何改造 `ORDER BY` 和 `WHERE` 条件彻底解决？

**题 3（死锁与并发加锁顺序）**：  
在 `OrderService.create_order` 中，我们为什么要把买家传入的商品列表按 `product_id` **升序排列**后再去 PostgreSQL 执行 `SELECT ... FOR UPDATE`？如果不排序，两个并发买家分别下单 `[商品 10, 商品 20]` 与 `[商品 20, 商品 10]` 会发生什么？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手扩展 P3 MS-1：新增“已支付订单申请退款并回补库存”状态机分支！）**：  
目前 P3 MS-1 的 `ORDER_ALLOWED_TRANSITIONS` 中，`PAID` 状态仅允许流转至 `SHIPPED`。请尝试自己动手扩展：
1. 在 `OrderStatus` 中新增状态 `REFUNDED = "refunded"`，并同步更新 `orders` 表的 `CheckConstraint` 与新增 Alembic 迁移 `0003`；
2. 在 `ORDER_ALLOWED_TRANSITIONS` 中放行 `OrderStatus.PAID -> OrderStatus.REFUNDED`（`REFUNDED` 为终态）；
3. 新增路由 `POST /api/v1/orders/{order_id}/refund`（仅限本人或 `admin`），退款时同事务回补库存，并补写一条异步单元测试验证：已支付订单可退款回补库存、已发货订单试图直接退款会被状态机拦截返回 `409`！

**题 5（资深后端 Code Review 找茬挑战）**：  
下面是一位初级开发提交的“取消订单”PR 代码片段，请用本节第 4 节的 **Code Review 四维自查清单**，找出其中隐藏的 **至少 4 个严重生产级 Bug**：

```python
@router.post("/orders/{order_id}/cancel")
async def cancel_order_bad(order_id: int, session: AsyncSession = Depends(get_db_session)):
    order = await session.scalar(select(Order).where(Order.id == order_id))
    if order.status == "cancelled":
        return {"ok": True}
    order.status = "cancelled"
    for item in order.items:
        prod = await session.scalar(select(Product).where(Product.id == item.product_id))
        prod.stock += item.quantity
    await session.commit()
    return {"ok": True}
```

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **运营调价/大促结束改回原价**：买家双 11 花 `¥299` 买的耳机，第二天价格恢复 `¥599`，买家打开历史订单发现金额变成了 `¥599`，引发大规模“平台乱扣款”客诉与财务对账总额不平；
2. **商品更名或下架编辑**：运营把“限量红轴键盘”改成“新款青轴键盘”并复用了该商品记录，导致老买家的售后凭证与收到的实物完全对不上号。

#### 题 2 参考答案
- **严重 Bug（数据永久丢失）**：30 件 `¥99.00` 的商品在第 1 页只展示了前 20 件，第 1 页末尾的 `cursor_price = 99.00`；第 2 页一查 `WHERE price > 99.00`，剩下那 10 件同为 `¥99.00` 的商品会被**永久跳过、永远搜不到**！
- **工业界标准解法（用唯一主键 `id` 做决胜列 Tie-Breaker——当第一排序字段值相同时用来分出唯一先后顺序的兜底列 + 元组比较）**：
  - 建联合索引：`CREATE INDEX ix_products_price_id ON products (price ASC, id ASC);`
  - 排序与游标查询改写为 PostgreSQL 原生支持的**行值元组比较（Row Value Comparison）**：
    ```sql
    SELECT id, name, price
    FROM products
    WHERE (price, id) > ($cursor_price, $cursor_id)
    ORDER BY price ASC, id ASC
    LIMIT 21;
    ```
  - 同时把游标 JSON 升级为 `{"price": "99.00", "id": 1020}` 编进不透明游标——因为客户端一直原样透传不透明游标，前端代码一行都不用改！

#### 题 3 参考答案
- 如果不排序：
  - 事务 T1 先锁住 `product_id = 10`，紧接着去申请 `product_id = 20` 的行锁；
  - 同一微秒，事务 T2 先锁住 `product_id = 20`，紧接着去申请 `product_id = 10` 的行锁；
  - 双方互相死等对方手里的锁，触发 PostgreSQL 真实 **`DeadlockDetectedError` 死锁**！
- 按 `product_id` 统一升序加锁后，T1 和 T2 都会先竞争 `id = 10` 的锁，谁抢到谁继续拿 `id = 20`，**从数学上彻底破坏“循环等待”死锁必要条件**！

#### 题 4 参考答案思路
1. `models/order.py`：`OrderStatus.REFUNDED = "refunded"`，修改 `CheckConstraint` 放行 `'refunded'`；
2. `services/order_state_machine.py`：把 `OrderStatus.PAID` 的允许目标改为 `frozenset({OrderStatus.SHIPPED, OrderStatus.REFUNDED})`，新增 `OrderStatus.REFUNDED: frozenset()`；
3. `services/order_service.py`：新增 `refund_order(...)` 先调用 `get_order(...)` 做 IDOR 权属校验，再调用 `self._orders.transition_status(order_id=order_id, target_status=OrderStatus.REFUNDED, restore_stock=True)`；
4. 新增 Alembic 迁移 `0003` 更新 PG 检查约束，补齐 `test_products_and_orders.py` 中已支付退款回补库存 & 已发货退款返回 `409` 的断言。

#### 题 5 参考答案（短短 10 行代码里竟然藏了 **7 个致命生产 Bug**！）
1. **致命安全漏洞（未登录 + IDOR 水平越权）**：路由完全没挂 `Depends(get_current_claims)`，也没有核验 `order.user_id == claims.user_id`——全网任何人只要猜个整数 ID 就能把别人订单全取消！
2. **未判空崩溃（500 `AttributeError`）**：`order` 不存在时为 `None`，直接访问 `order.status` 抛出 `AttributeError` 500 崩溃，而不是返回 `404`！
3. **无状态机守卫导致“已发货/已完成订单被恶意取消退库存”**：只判断了 `!= "cancelled"`，买家收到货（`completed`）后再调一次取消接口，不仅状态变成 `cancelled`，还凭空把库存加了回去！
4. **未加行锁（`with_for_update()`）导致并发双重回补库存**：黑客同时并发发 5 个取消请求，全都读到 `status == "pending"`，把同一笔订单的库存重复回补 5 次（凭空造库存）！
5. **异步懒加载崩溃（`MissingGreenlet`）**：查询 `Order` 时没加 `.options(selectinload(Order.items))`，进入 `for item in order.items:` 瞬间在异步会话中炸出 `MissingGreenlet`！
6. **循环内 N+1 查询 + 无序锁商品死锁隐患**：在 `for` 循环里逐条查 `Product` 不仅触发 N+1 SQL，也没有按 `product_id` 升序一次性锁商品防死锁！
7. **架构分层破坏**：把所有 SQL、事务和业务逻辑直接塞在 Router 路由函数里，完全无法做单元测试和复用！

</details>

---

### 7.4 本节与 M05 阶段收官验收清单（DoD & Milestone Gate）

#### 本节（`M05-L07`）自测清单
- [ ] 本地跑通 `python .\demos\M05\L07\order_state_machine_lab.py`，清楚说出为何终态（`completed` / `cancelled`）绝对禁止被外部回调覆写。
- [ ] 启动 `15457` 实验 PG 16 容器并跑通 `pagination_benchmark_lab.py`，亲眼观测到 50 万行深分页下 `OFFSET` 与游标分页的数十倍端到端差距、千倍引擎耗时差距，以及 `OFFSET` 数据漂移重复项现象。
- [ ] 在 `projects/p3_flash_commerce` 下完整执行 `docker compose up -d --wait` → `alembic upgrade head` → `alembic check`（零漂移）→ `pytest -v`（**15 条全绿且真库 0 残留**），并能通过 Swagger `/docs` 手动体验注册 → 登录 → 上架商品 → 游标翻页 → 下单 → 取消回补全链路。
- [ ] 能不看文档清晰复述 **P3 MS-1 当前单体的 3 个高并发秒杀致命瓶颈**。

#### 🎓 M05 阶段毕业验收标准（Milestone Gate）
对照 `MASTER_PLAN.md` 第 1 节 M05 阶段验收标准，确认你已全面掌握现代 Python Web 后端工程化核心能力：
- [ ] 已独立交付 **项目 2（`P2-mini-url-shortener` v1.0.0 完整异步短链服务）**；
- [ ] 已独立交付 **项目 3 Milestone 1（`P3-flash-commerce` v1.0.0 电商核心规范单体）**；
- [ ] 所有接口具备完整鉴权与 RBAC、RFC 7807 全局异常与结构化 JSON 日志、Alembic 版本化迁移与零脏数据异步集成测试套件。

> **下一阶段重磅预告（`M06-L01` · 踏入资深后端高并发架构殿堂！）**：  
> 至此，**M05 现代 Python Web 工程化实战（7 / 7 单元）圆满收官！**  
> 下一课起，我们将正式迈入课程终极阶段 **M06（高并发、分布式、容器化与可观测性）**，第一枪 **`M06-L01`** 直击高并发缓存三大灾难（**穿透 / 击穿 / 雪崩**）与双写一致性，亲手对 **P3** 实施 **Milestone 2** 的首轮高并发缓存防击穿改造！
