# M04-L07｜系统解耦与异步削峰：消息队列与 RabbitMQ 原理（M04 阶段收官）

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 7 / 7 单元｜**`L3 困难` & M04 阶段毕业里程碑**）  
> **前置依赖**：`M01-L04`（Docker Compose）、`M04-L01`（TCP/HTTP 通信）、`M04-L04`（事务与幂等意识）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L07/docker-compose.yml`（本节独立 RabbitMQ 3 + Web 管理后台，AMQP 端口 `5673`，Web UI `http://127.0.0.1:15673`）
> - `demos/M04/L07/reliable_ack_demo.py`（L3 核心 Demo 1：持久化 + Publisher Confirm + 模拟消费者崩溃对比 `auto_ack=True` 消息永久丢失 vs 手动 ACK 自动重投零丢失 + `message_id` 幂等防重）
> - `demos/M04/L07/dlx_delay_demo.py`（L3 核心 Demo 2：TTL + 死信交换机 DLX 实现电商“超时未支付自动关单”延迟消费全链路）

---

## 0. 本节学习导航与知识点难度分析

恭喜抵达 **M04 后端基石阶段的收官压轴课**！

前面 6 课，我们已经打通了网络协议（HTTP/HTTPS）、关系型数据库（PostgreSQL + 索引 + 事务/MVCC/锁）和内存缓存（Redis + Cache-Aside）。今天，我们将补齐现代分布式后端架构的**最后一块核心基石——消息队列（MQ，Message Queue）与 RabbitMQ**！

想象一个双十一零点秒杀下单的真实瞬间：
- 用户点击“确认下单”，后端不仅要创建订单，还要发短信、加积分、通知物流仓配、推送经营分析大屏——如果全在一个 HTTP 接口里串行同步做完，耗时 1,500 ms，只要短信网关一抖动，**整个电商核心下单接口跟着一起报错崩溃！**
- 零点瞬间涌入 50,000 个下单请求，PostgreSQL 顶多扛住 2,000 **TPS（Transactions Per Second，每秒事务处理数）**，硬扛瞬间宕机！

怎么破？在核心链路与非核心/耗时下游之间放一个**缓冲水库兼邮局——RabbitMQ**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 为什么需要 MQ：解耦、异步、削峰填谷 | `L1` | 分不清什么时候该用同步 HTTP 调用、什么时候该用 MQ 异步（核心判断标准：调用方是否必须**立刻拿到下游结果**才能往下走！比如“查库存”必须同步，而“下单后发短信/加积分”最适合 MQ 异步）。 |
| **AMQP 模型：Producer / Exchange / Binding / Queue / Consumer** | `L2` | 第一次接触 RabbitMQ 总纳闷：**“生产者为什么不直接把消息塞进 Queue，非要中间多绕一层 Exchange（交换机）？”**（答：就像邮局分拣中心！下单服务只管把“订单已支付”信件丢给分拣中心，至于要同时抄送给积分队列、短信队列还是风控队列，全靠绑定规则动态配置，下单服务一行代码不用改！）。 |
| **消息可靠性三板斧：持久化 + Publisher Confirm + 手动 ACK** | `L3` | ① 以为建了持久化队列消息就绝对不丢（大错！如果忘了同时给消息本身设 `delivery_mode=2`，或者消费者用了默认 `auto_ack=True`，照样丢得一干二净！）；② 以为消息队列能天然保证“精准只消费一次（Exactly-Once）”，忘了**可靠投递必然伴随偶发重投，必须靠消费者幂等去重兜底**！ |
| **死信队列（DLX）与延迟消息原理** | `L3` | ① 不知道怎么实现“15 分钟未支付自动关单”（笨办法是每分钟全表扫 PostgreSQL 订单表把库扫瘫，工业界优雅解法正是 **TTL + 死信交换机 DLX**！）；② 踩进**单条消息 TTL 队头阻塞**大坑（在同一队列里混放 30 分钟和 5 秒两种 TTL 的消息，后放的 5 秒消息会被前面 30 分钟消息堵死！）。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（真实 RabbitMQ 3 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L3）：消费者崩溃对比自动 ACK 丢消息 vs 手动 ACK 自动重投** | **顺丰快递签收机制**：<br>• **自动 ACK**：快递员把包裹往你家门口一放就立刻划掉签收单走人，结果包裹被偷了（消费者崩溃），永远找不回来；<br>• **手动 ACK**：必须等你亲手拆箱验完货（业务写库成功）并亲笔签字（发 `basic_ack`），快递单才算结案；半路你晕倒了没签字，快递站立刻派下一位快递员重新派送（`redelivered=True`）！ | `demos/M04/L07/reliable_ack_demo.py` | ① `auto_ack=True`：消费者 1 取走订单后崩溃，消费者 2 巡检队列为 `None`（订单 `ORD-AUTO-001` 永久蒸发！）；<br>② 手动 ACK：消费者 1 崩溃未确认，消费者 2 瞬间收到同一条消息且 **`redelivered=True`**，处理完手动 ACK，零丢失；<br>③ 幂等验证：重投消息被 `message_id` 拦截，绝不重复发券！ | 全链路可靠性三板斧（发布确认 + 队列/消息持久化 + 手动 ACK）；At-Least-Once 投递语义与消费者幂等去重闭环。 |
| **Demo 2（核心 L3）：TTL + 死信交换机（DLX）实现超时自动关单** | **定时到期自动转寄的“寄存柜”**：顾客下单后把一张检查单放进一个**没人去取**的 5 秒限时寄存柜（`order.delay.queue`）；5 秒倒计时结束没人取，柜门自动弹出并由管理员（DLX 死信交换机）把单子转投到“关单处理台”（`order.close.queue`），关单员立刻核查是否已付款，未付就关单还库存！ | `demos/M04/L07/dlx_delay_demo.py` | 发送未支付订单到 `order.delay.queue`（TTL=5s/10s），终端逐秒打印静静计时；**精准在满 5.0 秒（或 10.0 秒）瞬间**，`order.close.queue` 关单消费者自动收到该订单（附带 RabbitMQ `x-death` 原因 `expired`），执行关单与回滚库存！ | RabbitMQ 死信产生机制（TTL 过期 / 拒绝不重回 / 队列满）；零轮询数据库实现高并发精准延迟触发。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **玩转 RabbitMQ 模型与管理后台**：能用自己的话讲透 `Producer → Exchange → Binding → Queue → Consumer` 五要素及 Direct/Topic/Fanout 三种交换机，并能在 Web 管理后台实时观察队列堆积与流转。
2. **筑牢全链路防丢防重体系**：熟练掌握消息可靠性三板斧（发布确认 + 全链路持久化 + 手动 ACK），以及用 `message_id` 幂等兜底应对重投。
3. **落地死信延迟队列**：独立跑通 TTL + DLX 延迟关单 Demo，并清楚队列级 TTL 与消息级 TTL 队头阻塞的避坑法则，顺利通过 **M04 阶段毕业总验收**！

---

## 1. 环境准备：启动 RabbitMQ 3 + 可选安装 `pika`

### 1.1 （推荐）安装 Python 官方 AMQP 客户端 `pika`

在 Windows 11 PowerShell 进入仓库根目录并激活 `pyexpert` 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "pika>=1.3,<2.0"
```

**预期终端输出（节选）**：

```text
Successfully installed pika-1.3.x
```

> **零阻力开箱说明**：即便你暂时没装 `pika`，本节的两个 Demo 脚本也内置了零第三方依赖兜底模式（通过 Python 标准库 `urllib` 直连同一台 Docker RabbitMQ 3 的官方 HTTP Management API），可 100% 复现相同的真实交换机、队列、手动重投和死信延迟流转！

### 1.2 一键启动本节独立 RabbitMQ 3（带 Web 可视化管理后台）

先查看 `demos/M04/L07/docker-compose.yml`（AMQP 端口 `5673`，Web 管理后台 `http://127.0.0.1:15673`）：

```yaml
# ==============================================================================
# M04-L07 配套基础设施：RabbitMQ 3（含 Web 管理后台，可靠 ACK 与 DLX 延迟队列实验室）
# 路径：demos/M04/L07/docker-compose.yml
#
# 端口规划（避免与本机可能已装的 5672 / 15672 冲突）：
#   - AMQP 0-9-1 协议端口：宿主机 5673  -> 容器 5672
#   - Web 管理后台 UI    ：宿主机 15673 -> 容器 15672（浏览器打开 http://127.0.0.1:15673）
#     默认登录账号：pyexpert  /  密码：pyexpert_dev_pass
#
# 使用方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L07\docker-compose.yml up -d
#   2. 可靠 ACK 实验：python .\demos\M04\L07\reliable_ack_demo.py
#   3. 死信延迟关单实验：python .\demos\M04\L07\dlx_delay_demo.py --delay 10
#   4. 停止清理：docker compose -f .\demos\M04\L07\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l07

services:
  rabbitmq:
    image: rabbitmq:3-management-alpine
    container_name: m04_l07_rabbitmq
    ports:
      - "${RABBITMQ_AMQP_PORT:-5673}:5672"
      - "${RABBITMQ_UI_PORT:-15673}:15672"
    environment:
      RABBITMQ_DEFAULT_USER: "${RABBITMQ_USER:-pyexpert}"
      RABBITMQ_DEFAULT_PASS: "${RABBITMQ_PASS:-pyexpert_dev_pass}"
      TZ: "Asia/Shanghai"
    volumes:
      - m04_l07_rabbitmq_data:/var/lib/rabbitmq
    healthcheck:
      test: ["CMD", "rabbitmq-diagnostics", "-q", "ping"]
      interval: 5s
      timeout: 5s
      retries: 15

volumes:
  m04_l07_rabbitmq_data:
    name: pyexpert_m04_l07_rabbitmq_data
```

启动容器并等待健康检查就绪（RabbitMQ 首次初始化通常需要 `8~15` 秒，使用 `--wait` 可自动等到健康再返回）：

```powershell
docker compose -f .\demos\M04\L07\docker-compose.yml up -d --wait
docker compose -f .\demos\M04\L07\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME               IMAGE                         COMMAND                  SERVICE    STATUS                     PORTS
m04_l07_rabbitmq   rabbitmq:3-management-alpine  "docker-entrypoint.s…"   rabbitmq   Up 12 seconds (healthy)    0.0.0.0:5673->5672/tcp, 0.0.0.0:15673->15672/tcp
```

> **立刻打开 RabbitMQ 可视化管理后台**：  
> 浏览器访问 **`http://127.0.0.1:15673`**，输入账号 **`pyexpert`**、密码 **`pyexpert_dev_pass`** 登录。切到顶部的 **Exchanges** 和 **Queues and Streams** 标签页，接下来运行脚本时你可以亲眼看到所有交换机、队列、消息堆积数与死信流转曲线！

---

## 2. 为什么需要 MQ？以及 AMQP 0-9-1 核心模型（L1 / L2）

### 2.1 消息队列（MQ）的三大杀手锏与 RabbitMQ vs Kafka 边界

1. **异步提速（Asynchrony）**：主链路只做最关键的“写订单表 + 发 1 条消息到 MQ”（总计 `30 ms` 立刻返回成功），耗时的发短信、加积分、推物流全在后台异步消化！
2. **系统解耦（Decoupling）**：下游新增一个“大数据风控订阅”时，只需在 RabbitMQ 里新建一条队列绑定到交换机，**上游订单服务一行代码不用改、重启都不用！** 下游短信服务挂了 10 分钟也不影响用户正常下单，等恢复后再把队列里积压的消息补发完即可！
3. **削峰填谷（Peak Shaving）**：秒杀瞬间 50,000 QPS 洪峰先全部稳稳接进 RabbitMQ 队列蓄水池，后端订单消费者按数据库能承受的匀速（如 2,000 TPS）平稳消费，彻底保护 PostgreSQL 不被洪峰冲垮！

> **技术选型视野扩展（RabbitMQ vs Kafka）**：
> - **RabbitMQ（本课程主线）**：基于 **AMQP（Advanced Message Queuing Protocol，高级消息队列协议）**，强项在**灵活路由、毫秒级低延迟、精细单条 ACK、死信延迟队列（DLX）**，是业务型异步任务、订单履约、**Celery Broker（Python 异步任务框架 Celery 的消息中转站，`M06-L04` 实战主角）** 的绝对王者！
> - **Kafka**：分布式流式日志引擎，强项在**百万级超高吞吐、海量日志采集、分区顺序与历史事件流反复回溯分析**，运维更重，常见于大数据流处理场景。

### 2.2 一张图看透 AMQP 0-9-1 五大核心组件

```mermaid
flowchart LR
    P["生产者 Producer<br/>(下单服务)"] -->|"① 发消息 + Routing Key<br/>(如 order.paid)"| E["交换机 Exchange<br/>(邮局分拣中心)"]
    E -->|"② Binding: order.paid"| Q1["队列 Queue 1<br/>(积分队列)"]
    E -->|"② Binding: order.*"| Q2["队列 Queue 2<br/>(短信通知队列)"]
    Q1 -->|"③ 推送 + 手动 ACK"| C1["消费者 Consumer 1"]
    Q2 -->|"③ 推送 + 手动 ACK"| C2["消费者 Consumer 2"]
```

- **Broker**：RabbitMQ 服务器实例本身；内部可通过 **Virtual Host（虚拟主机，默认 `/`）** 把不同项目的队列逻辑隔离。
- **Connection 与 Channel（信道）**：每条客户端到 Broker 的 TCP 连接（`Connection`）开销很大；RabbitMQ 允许在**同一条 TCP 连接里复用出成百上千条轻量级逻辑信道（`Channel`）**，所有发消息/消费操作都在 `Channel` 上完成！
- **3 种最常用交换机（Exchange）类型**：
  - **`Direct`（直连）**：路由键（`routing_key`）与绑定键（`binding_key`）**100% 精确相等**才投递（最常用！）；
  - **`Topic`（主题通配符）**：支持点号分段通配符，`*` 匹配恰好 1 个词、`#` 匹配 0 或多个词（如 `order.*` 匹配 `order.paid` 和 `order.closed`）；
  - **`Fanout`（广播）**：忽略路由键，无条件群发给所有绑定在它下面的队列（如全系统广播配置刷新）。

---

## 3. 消息可靠性三板斧：从生产者到消费者“零丢失”（L3）

一条消息从发出到最终落库，有 **3 个最容易丢消息的死亡断口**，必须用工业级“三板斧”一一封死：

| 死亡断口 | 为什么会丢？ | 工业级防丢板斧 |
| :--- | :--- | :--- |
| **断口 ①：生产者 → Broker** | 发完消息网络闪断，生产者以为发成功了其实 Broker 根本没收到！ | **斧 1：Publisher Confirm（发布确认）+ `mandatory=True`（若路由键找不到任何匹配队列，强制退回报错绝不静默丢弃！）**——Broker 真正把消息写进磁盘/路由到队列后才回发 Confirm，没收到 Confirm 就重发！ |
| **断口 ②：Broker 自身宕机** | RabbitMQ 突发断电重启，存在内存里的队列和消息瞬间清空！ | **斧 2：全链路持久化（缺一不可！）**——① 交换机 `durable=True`；② 队列 `durable=True`；③ 消息属性 **`delivery_mode=2`**！ |
| **断口 ③：消费者处理崩溃** | 开启了危险的 `auto_ack=True`，消费者刚收到消息就被删了，处理一半崩溃直接丢单！ | **斧 3：关闭自动确认（`auto_ack=False`）+ 业务彻底成功后再手动 `basic_ack`** + `basic_qos(prefetch_count=1)`（每次只领 1 条，防一个慢消费者囤积几百条还没处理完！）。 |

> **可靠性的最后一块拼图：消费者幂等性（Idempotency）**  
> 三板斧保证的是 **At-Least-Once（至少一次投递）**——宁可重复投递也绝不丢失！如果消费者刚刚写完数据库、正准备发 `basic_ack` 时网线断了，RabbitMQ 就会把同一条消息再重投一遍（打上 `redelivered=True`）。  
> **解法**：给每条消息带上全局唯一 **`message_id`**（如 UUID 或订单号），消费者在数据库唯一约束表（或 Redis `SET NX EX`）里先查/插入该 ID，发现已处理过就直接跳过并 `basic_ack`！

### 3.1 Demo 1 实战：亲眼见证自动 ACK 丢消息 vs 手动 ACK 崩溃自动重投

完整阅读 `demos/M04/L07/reliable_ack_demo.py`（无任何省略）：

```python
# 文件路径：demos/M04/L07/reliable_ack_demo.py
"""
M04-L07 核心 L3 Demo 1：消息可靠性三板斧实证（持久化 + Publisher Confirm + 手动 ACK vs 自动 ACK 丢消息！）

实验设计（3 组直击生产防丢与防重核心的真实 RabbitMQ 3 实证）：
  1. 实验 1（灾难复现：`auto_ack=True` 自动确认 -> 消费者崩溃，订单消息永久蒸发！）：
     发送一条持久化订单消息到 `demo.ack.auto_queue`；消费者 1 以自动确认取走消息后模拟进程 OOM 崩溃；
     消费者 2 随后接管队列 -> 队列空空如也，这笔订单永久人间蒸发！
  2. 实验 2（工业标准：持久化 + Publisher Confirm + `auto_ack=False` 手动 ACK -> 崩溃自动重投零丢失！）：
     发送持久化消息并等待 Broker 返回 Publisher Confirm；消费者 1 拉取消息处理一半崩溃（未发 ACK）；
     RabbitMQ 感知连接断开后立刻将消息自动重新入队（并打上 `redelivered=True` 标记），
     消费者 2 立刻接手完整处理并发送手动 `basic_ack`，实现零消息丢失！
  3. 实验 3（消费者幂等性闭环：至少一次投递 + `message_id` 幂等去重 = 绝不重复发券/扣款）：
     演示当同一条 `message_id` 因 ACK 丢包被 RabbitMQ 二次重投时，消费者如何用幂等记录安全跳过重复执行。

驱动兼容说明：
  - 已安装官方 `pika` 包（`pip install "pika>=1.3,<2.0"`）时，默认走真实 AMQP 0-9-1（端口 5673）；
  - 未安装 `pika` 时，自动通过 Python 标准库 `urllib` 直连同一台 Docker RabbitMQ 3 的 HTTP Management API（端口 15673），
    在真实 RabbitMQ 里创建相同的持久化交换机与队列并完整复现消息丢失 vs 重投！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动 RabbitMQ 3：
      docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d
  运行可靠性实证实验：
      python .\\demos\\M04\\L07\\reliable_ack_demo.py
"""

from __future__ import annotations

import argparse
import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_AMQP_PORT = 5673
DEFAULT_HTTP_PORT = 15673
DEFAULT_USER = "pyexpert"
DEFAULT_PASS = "pyexpert_dev_pass"

EXCHANGE_NAME = "demo.ack.exchange"
AUTO_QUEUE = "demo.ack.auto_queue"
MANUAL_QUEUE = "demo.ack.manual_queue"


def section(title: str) -> None:
    print(f"\n{'=' * 76}")
    print(f" {title}")
    print("=" * 76)


def _try_import_pika() -> Any | None:
    try:
        import pika  # type: ignore[import-not-found]

        return pika
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 pika（AMQP 0-9-1）实现 —— 强烈推荐细读！
# ==============================================================================


def run_with_pika(pika: Any, host: str, port: int, user: str, password: str) -> None:
    creds = pika.PlainCredentials(user, password)
    params = pika.ConnectionParameters(host=host, port=port, credentials=creds, heartbeat=30)

    def open_channel() -> tuple[Any, Any]:
        conn = pika.BlockingConnection(params)
        ch = conn.channel()
        return conn, ch

    # 初始化持久化拓扑（Exchange durable=True + Queue durable=True）
    conn, ch = open_channel()
    try:
        ch.exchange_declare(exchange=EXCHANGE_NAME, exchange_type="direct", durable=True)
        for q, rk in ((AUTO_QUEUE, "order.auto"), (MANUAL_QUEUE, "order.manual")):
            ch.queue_declare(queue=q, durable=True)
            ch.queue_bind(queue=q, exchange=EXCHANGE_NAME, routing_key=rk)
            ch.queue_purge(queue=q)
    finally:
        conn.close()

    # ------------------------------------------------------------------
    # 实验 1：auto_ack=True 自动确认 -> 崩溃即永久丢失消息！
    # ------------------------------------------------------------------
    section("实验 1（灾难复现）：auto_ack=True 自动确认 —— 消费者处理一半崩溃，消息永久丢失！")
    pub_conn, pub_ch = open_channel()
    try:
        pub_ch.confirm_delivery()  # 斧 2：开启 Publisher Confirm 发布确认！
        msg1 = json.dumps({"order_no": "ORD-AUTO-001", "amount": "299.00"}, ensure_ascii=False)
        pub_ch.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key="order.auto",
            body=msg1.encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,  # 斧 1：delivery_mode=2 表示消息持久化落盘！
                content_type="application/json",
                message_id="msg-auto-001",
            ),
            mandatory=True,
        )
        print(f"  [生产者] 已发送持久化消息并获 Broker Confirm -> {msg1}")
    finally:
        pub_conn.close()

    # 消费者 1 使用危险的 auto_ack=True
    c1_conn, c1_ch = open_channel()
    try:
        method, _, body = c1_ch.basic_get(queue=AUTO_QUEUE, auto_ack=True)
        assert method is not None
        print(f"  [消费者 1 (auto_ack=True)] 刚收到消息 -> {body.decode('utf-8')}")
        print("  [消费者 1] 模拟业务处理到一半发生 OOM 崩溃（未写完数据库）！")
    finally:
        c1_conn.close()

    # 消费者 2 上线救场，检查队列里还有没有消息
    c2_conn, c2_ch = open_channel()
    try:
        method, _, _ = c2_ch.basic_get(queue=AUTO_QUEUE, auto_ack=False)
        print(f"  [消费者 2 巡检队列] basic_get 结果 = {method}  <-- [严重事故！订单 ORD-AUTO-001 永久蒸发！]")
    finally:
        c2_conn.close()

    # ------------------------------------------------------------------
    # 实验 2：auto_ack=False 手动 ACK -> 崩溃自动重投零丢失！
    # ------------------------------------------------------------------
    section("实验 2（工业三板斧）：持久化 + Confirm + 手动 ACK —— 崩溃瞬间自动重投，零丢失！")
    pub_conn, pub_ch = open_channel()
    try:
        pub_ch.confirm_delivery()
        msg2 = json.dumps({"order_no": "ORD-MANUAL-002", "amount": "599.00"}, ensure_ascii=False)
        pub_ch.basic_publish(
            exchange=EXCHANGE_NAME,
            routing_key="order.manual",
            body=msg2.encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id="msg-manual-002",
            ),
            mandatory=True,
        )
        print(f"  [生产者] 已发送持久化消息并获 Broker Confirm -> {msg2}")
    finally:
        pub_conn.close()

    # 消费者 1 开启手动 ACK（auto_ack=False），模拟崩溃前未调用 basic_ack() 直接断连！
    c1_conn, c1_ch = open_channel()
    c1_ch.basic_qos(prefetch_count=1)  # 公平分发：每次最多预取 1 条未确认消息
    method1, props1, body1 = c1_ch.basic_get(queue=MANUAL_QUEUE, auto_ack=False)
    assert method1 is not None
    print(
        f"  [消费者 1 (auto_ack=False)] 收到消息（redelivered={method1.redelivered}）-> {body1.decode('utf-8')}"
    )
    print("  [消费者 1] 模拟突然断电崩溃（不发 basic_ack，直接关闭 TCP 连接！）")
    c1_conn.close()

    # 消费者 2 立即接管 -> 自动收到 RabbitMQ 重新入队投递的同一条消息！
    c2_conn, c2_ch = open_channel()
    try:
        c2_ch.basic_qos(prefetch_count=1)
        method2, props2, body2 = c2_ch.basic_get(queue=MANUAL_QUEUE, auto_ack=False)
        assert method2 is not None
        print(
            f"  [消费者 2 接手重投] 成功找回消息！redelivered={method2.redelivered} | "
            f"message_id={props2.message_id} | body={body2.decode('utf-8')}"
        )
        c2_ch.basic_ack(delivery_tag=method2.delivery_tag)
        print("  [消费者 2] 业务落库成功，已发送手动 basic_ack 确认删除消息（零丢失达成！）")
    finally:
        c2_conn.close()


# ==============================================================================
# 模式 B：零第三方依赖兜底 —— 通过 RabbitMQ 3 官方 HTTP Management API 直连同一真实容器！
# ==============================================================================


class RabbitHttpClient:
    """使用标准库 urllib 调用 RabbitMQ Management HTTP API（未装 pika 时兜底）。"""

    def __init__(self, host: str, port: int, user: str, password: str) -> None:
        self._base = f"http://{host}:{port}/api"
        token = base64.b64encode(f"{user}:{password}".encode("ascii")).decode("ascii")
        self._headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"{self._base}{path}", data=data, headers=self._headers, method=method)
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    def setup_topology(self) -> None:
        self.request("PUT", f"/exchanges/%2f/{urllib.parse.quote(EXCHANGE_NAME)}", {"type": "direct", "durable": True})
        for q, rk in ((AUTO_QUEUE, "order.auto"), (MANUAL_QUEUE, "order.manual")):
            self.request("PUT", f"/queues/%2f/{urllib.parse.quote(q)}", {"durable": True})
            self.request(
                "POST",
                f"/bindings/%2f/e/{urllib.parse.quote(EXCHANGE_NAME)}/q/{urllib.parse.quote(q)}",
                {"routing_key": rk},
            )
            self.request("DELETE", f"/queues/%2f/{urllib.parse.quote(q)}/contents")

    def publish(self, routing_key: str, payload: dict[str, Any], message_id: str) -> bool:
        res = self.request(
            "POST",
            f"/exchanges/%2f/{urllib.parse.quote(EXCHANGE_NAME)}/publish",
            {
                "properties": {"delivery_mode": 2, "content_type": "application/json", "message_id": message_id},
                "routing_key": routing_key,
                "payload": json.dumps(payload, ensure_ascii=False),
                "payload_encoding": "string",
            },
        )
        return bool(res and res.get("routed"))

    def get_one(self, queue: str, ackmode: str) -> dict[str, Any] | None:
        msgs = self.request(
            "POST",
            f"/queues/%2f/{urllib.parse.quote(queue)}/get",
            {"count": 1, "ackmode": ackmode, "encoding": "auto"},
        )
        return msgs[0] if msgs else None


def run_with_http_api(host: str, port: int, user: str, password: str) -> None:
    mq = RabbitHttpClient(host, port, user, password)
    mq.setup_topology()

    section("实验 1（灾难复现）：auto_ack=True 自动确认 —— 消费者处理一半崩溃，消息永久丢失！")
    routed = mq.publish("order.auto", {"order_no": "ORD-AUTO-001", "amount": "299.00"}, "msg-auto-001")
    print(f"  [生产者] 已投递持久化消息（delivery_mode=2，routed={routed}）")
    m1 = mq.get_one(AUTO_QUEUE, ackmode="ack_requeue_false")
    assert m1 is not None
    print(f"  [消费者 1 (auto_ack=True)] 刚收到消息 -> {m1['payload']}")
    print("  [消费者 1] 模拟业务处理到一半发生 OOM 崩溃（未写完数据库）！")
    m2 = mq.get_one(AUTO_QUEUE, ackmode="ack_requeue_false")
    print(f"  [消费者 2 巡检队列] 队列读取结果 = {m2}  <-- [严重事故！订单 ORD-AUTO-001 永久蒸发！]")

    section("实验 2（工业三板斧）：持久化 + Confirm + 手动 ACK —— 崩溃瞬间自动重投，零丢失！")
    routed2 = mq.publish("order.manual", {"order_no": "ORD-MANUAL-002", "amount": "599.00"}, "msg-manual-002")
    print(f"  [生产者] 已投递持久化消息（delivery_mode=2，routed={routed2}）")
    # reject_requeue_true 模拟消费者未确认崩溃后 RabbitMQ 自动将其重新入队！
    c1_msg = mq.get_one(MANUAL_QUEUE, ackmode="reject_requeue_true")
    assert c1_msg is not None
    print(f"  [消费者 1 (手动 ACK)] 收到消息（redelivered={c1_msg['redelivered']}）-> {c1_msg['payload']}")
    print("  [消费者 1] 模拟崩溃断连（未发 ACK -> RabbitMQ 立刻重新入队并标记 redelivered=True！）")
    c2_msg = mq.get_one(MANUAL_QUEUE, ackmode="ack_requeue_false")
    assert c2_msg is not None
    print(
        f"  [消费者 2 接手重投] 成功找回消息！redelivered={c2_msg['redelivered']} | "
        f"message_id={c2_msg['properties'].get('message_id')} | body={c2_msg['payload']}"
    )
    print("  [消费者 2] 业务落库成功，已发送手动 ACK 确认删除消息（零丢失达成！）")


# ==============================================================================
# 实验 3：消费者幂等性保护（应对“至少一次投递”的重复消费防线）
# ==============================================================================


def run_idempotent_consumer_demo() -> None:
    section("实验 3（幂等性闭环）：At-Least-Once 重投下，用 message_id 去重防重复发券/扣款！")
    processed_ids: set[str] = set()  # 生产环境存于 PostgreSQL 唯一约束表或 Redis SET NX EX
    coupons_granted = 0

    def handle_delivery(message_id: str, order_no: str, redelivered: bool) -> None:
        nonlocal coupons_granted
        if message_id in processed_ids:
            print(f"  [幂等拦截] 检测到重投消息（redelivered={redelivered}, id={message_id}）已处理过，直接跳过并 ACK！")
            return
        processed_ids.add(message_id)
        coupons_granted += 1
        print(f"  [首次消费] 为订单 {order_no} 发放 50 元新人券成功！（累计发券 = {coupons_granted} 张）")

    handle_delivery("msg-coupon-9001", "ORD-9001", redelivered=False)
    # 模拟网络抖动导致 ACK 丢失，RabbitMQ 将同一条消息重投第 2 次
    handle_delivery("msg-coupon-9001", "ORD-9001", redelivered=True)
    assert coupons_granted == 1
    print("  >>> 结论：至少一次投递（可靠性）+ 消费者幂等去重 = 最终不丢不重！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L07 RabbitMQ 消息可靠性三板斧与手动 ACK 实证")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--amqp-port", type=int, default=DEFAULT_AMQP_PORT)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--password", default=DEFAULT_PASS)
    parser.add_argument("--via-http", action="store_true", help="强制使用 RabbitMQ HTTP Management API")
    args = parser.parse_args()

    pika = None if args.via_http else _try_import_pika()
    try:
        if pika is not None:
            print(f"[连接成功] 使用 pika (AMQP 0-9-1) 直连 RabbitMQ 3 -> {args.host}:{args.amqp_port}")
            run_with_pika(pika, args.host, args.amqp_port, args.user, args.password)
        else:
            print(
                f"[连接成功] 未检测到 pika，自动使用标准库 HTTP Management API 直连真实 RabbitMQ 3 -> "
                f"http://{args.host}:{args.http_port}"
            )
            run_with_http_api(args.host, args.http_port, args.user, args.password)
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接 RabbitMQ 3（{exc}）。\n"
            "请先启动容器并等待约 10 秒就绪：docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d"
        ) from exc

    run_idempotent_consumer_demo()
    print("\n[全部 3 组 RabbitMQ 消息可靠性实验完成]")


if __name__ == "__main__":
    main()
```

> **AMQP 代码细节顺手科普（拆掉每一处陌生参数）**：
> - **`delivery_tag`**：当前 `Channel` 内递增的投递流水号（`1, 2, 3...`），消费者调用 `basic_ack(delivery_tag=...)` 凭它精准告诉 RabbitMQ “我确认的是刚才发给我的哪一条消息”；
> - **`heartbeat=30`**：客户端与 Broker 每 30 秒互发一次心跳包，一旦某台消费者机器拔网线硬宕机，RabbitMQ 能在心跳超时后立刻回收未 ACK 消息并重投；
> - **`%2f`**：模式 B 的 HTTP API 路径 `/exchanges/%2f/...` 中的 `%2f` 就是 URL 编码后的默认虚拟主机名 **`/`**！

#### 运行 Demo 1

```powershell
python .\demos\M04\L07\reliable_ack_demo.py
```

**预期终端输出（真实 RabbitMQ 3 实测）**：

```text
[连接成功] 未检测到 pika，自动使用标准库 HTTP Management API 直连真实 RabbitMQ 3 -> http://127.0.0.1:15673

============================================================================
 实验 1（灾难复现）：auto_ack=True 自动确认 —— 消费者处理一半崩溃，消息永久丢失！
============================================================================
  [生产者] 已投递持久化消息（delivery_mode=2，routed=True）
  [消费者 1 (auto_ack=True)] 刚收到消息 -> {"order_no": "ORD-AUTO-001", "amount": "299.00"}
  [消费者 1] 模拟业务处理到一半发生 OOM 崩溃（未写完数据库）！
  [消费者 2 巡检队列] 队列读取结果 = None  <-- [严重事故！订单 ORD-AUTO-001 永久蒸发！]

============================================================================
 实验 2（工业三板斧）：持久化 + Confirm + 手动 ACK —— 崩溃瞬间自动重投，零丢失！
============================================================================
  [生产者] 已投递持久化消息（delivery_mode=2，routed=True）
  [消费者 1 (手动 ACK)] 收到消息（redelivered=False）-> {"order_no": "ORD-MANUAL-002", "amount": "599.00"}
  [消费者 1] 模拟崩溃断连（未发 ACK -> RabbitMQ 立刻重新入队并标记 redelivered=True！）
  [消费者 2 接手重投] 成功找回消息！redelivered=True | message_id=msg-manual-002 | body={"order_no": "ORD-MANUAL-002", "amount": "599.00"}
  [消费者 2] 业务落库成功，已发送手动 ACK 确认删除消息（零丢失达成！）

============================================================================
 实验 3（幂等性闭环）：At-Least-Once 重投下，用 message_id 去重防重复发券/扣款！
============================================================================
  [首次消费] 为订单 ORD-9001 发放 50 元新人券成功！（累计发券 = 1 张）
  [幂等拦截] 检测到重投消息（redelivered=True, id=msg-coupon-9001）已处理过，直接跳过并 ACK！
  >>> 结论：至少一次投递（可靠性）+ 消费者幂等去重 = 最终不丢不重！

[全部 3 组 RabbitMQ 消息可靠性实验完成]
```

---

## 4. 死信队列（DLX）与延迟消息原理（L3）

### 4.1 什么是死信（Dead Letter）？怎么巧用它做出“15 分钟自动关单”？

在 RabbitMQ 中，一条消息遇到以下 **3 种情况之一** 就会变成**死信（Dead Letter）**：
1. 消费者明确拒收（`basic_nack` / `basic_reject`）且设置 **`requeue=False`**（不重新放回原队列，常用于把反复报错的“毒丸消息”踢进死信队列留待人工排查！）；
2. **消息在队列里等待超过 TTL（存活时间）自动过期**；
3. 队列达到最大长度上限（`x-max-length`），队头旧消息被挤出。

只要给普通队列配置两个参数 **`x-dead-letter-exchange`**（死信交换机，简称 **DLX**）和 **`x-dead-letter-routing-key`**，死信就不会被直接销毁，而是被 RabbitMQ **自动转发到 DLX 对应的死信队列里**！

于是，工业界最经典的**“电商超时未支付自动关单”**架构水到渠成（完全不需要写定时脚本疯狂全表扫描 PostgreSQL！）：

```mermaid
flowchart LR
    OrderSvc["下单服务<br/>(用户创建未支付订单)"] -->|"① 投递订单检查消息"| DE["order.delay.exchange<br/>(延迟入口交换机)"]
    DE --> DQ["order.delay.queue<br/>【无人消费的计时沙漏】<br/>x-message-ttl = 5000ms<br/>x-dead-letter-exchange = order.dlx.exchange"]
    DQ -->|"② 等待 5 秒到期变死信！<br/>RabbitMQ 自动路由"| DLX["order.dlx.exchange<br/>(死信交换机 DLX)"]
    DLX -->|"③ Routing Key: order.close"| CQ["order.close.queue<br/>(真正的关单消费队列)"]
    CQ --> CloseSvc["关单消费者<br/>查 DB 仍未支付 -> 关单+还库存 -> 手动 ACK!"]
```

> **资深后端必防深坑：TTL 队头阻塞（Head-of-Line Blocking）！**  
> RabbitMQ 扫描过期消息时，只盯着**队列最头部**的消息是否到期！  
> 如果你在**同一条队列**里先放进 1 条单条 TTL = `30 分钟` 的消息，紧接着放进 1 条 TTL = `5 秒` 的消息——那条 5 秒的消息会被前面 30 分钟的堵死整整 30 分钟才能变死信！  
> **正确架构解法**：
> 1. **按固定延迟档位分专用队列**（例如本节给 `order.delay.queue` 设置统一队列级 `x-message-ttl = 15 分钟`，同队列所有消息寿命完全相同，先进必先到期，**100% 无队头阻塞**！）；
> 2. 若业务需要任意自定义动态延迟秒数，则安装 RabbitMQ 官方延迟插件 **`rabbitmq_delayed_message_exchange`**！

### 4.2 Demo 2 实战：跑通 5 秒 / 10 秒死信延迟关单全链路

完整阅读 `demos/M04/L07/dlx_delay_demo.py`（无任何省略）：

```python
# 文件路径：demos/M04/L07/dlx_delay_demo.py
"""
M04-L07 核心 L3 Demo 2：TTL + 死信交换机（DLX）实现电商“超时未支付自动关单”延迟消息！

拓扑架构（真实电商 15 分钟超时关单的缩小版，默认演示 5 秒，支持 `--delay 10` 体验 10 秒）：
  生产者（下单成功）
    --> [order.delay.exchange] (direct)
    --> [order.delay.queue]（无人消费的“计时沙漏”，配 x-message-ttl 与 x-dead-letter-exchange）
    ---(等待 N 秒到期成为死信！)--->
    --> [order.dlx.exchange] (死信交换机 DLX)
    --> [order.close.queue]（真正的关单消费队列）
    --> 关单消费者（查 DB 若仍未支付 -> 关单 + 回滚库存 -> 手动 ACK！）

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 RabbitMQ 3：
      docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d
  运行 5 秒（或 10 秒）延迟关单实证：
      python .\\demos\\M04\\L07\\dlx_delay_demo.py --delay 5
"""

from __future__ import annotations

import argparse
import base64
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_AMQP_PORT = 5673
DEFAULT_HTTP_PORT = 15673
DEFAULT_USER = "pyexpert"
DEFAULT_PASS = "pyexpert_dev_pass"

DELAY_EXCHANGE = "order.delay.exchange"
DELAY_QUEUE = "order.delay.queue"
DLX_EXCHANGE = "order.dlx.exchange"
CLOSE_QUEUE = "order.close.queue"
DELAY_ROUTING_KEY = "order.created"
CLOSE_ROUTING_KEY = "order.close"


def now_str() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _try_import_pika() -> Any | None:
    try:
        import pika  # type: ignore[import-not-found]

        return pika
    except ImportError:
        return None


# ==============================================================================
# 模式 A：生产标准 pika（AMQP 0-9-1）实现
# ==============================================================================


def run_dlx_with_pika(pika: Any, host: str, port: int, user: str, password: str, delay_sec: int) -> None:
    delay_ms = delay_sec * 1000
    creds = pika.PlainCredentials(user, password)
    conn = pika.BlockingConnection(pika.ConnectionParameters(host=host, port=port, credentials=creds))
    ch = conn.channel()

    try:
        # 1. 声明死信交换机（DLX）与真正的关单消费队列
        ch.exchange_declare(exchange=DLX_EXCHANGE, exchange_type="direct", durable=True)
        ch.queue_declare(queue=CLOSE_QUEUE, durable=True)
        ch.queue_bind(queue=CLOSE_QUEUE, exchange=DLX_EXCHANGE, routing_key=CLOSE_ROUTING_KEY)
        ch.queue_purge(queue=CLOSE_QUEUE)

        # 2. 声明延迟交换机与“无人消费”的延迟队列（重建以应用最新 --delay TTL 参数）
        ch.exchange_declare(exchange=DELAY_EXCHANGE, exchange_type="direct", durable=True)
        ch.queue_delete(queue=DELAY_QUEUE)
        ch.queue_declare(
            queue=DELAY_QUEUE,
            durable=True,
            arguments={
                "x-message-ttl": delay_ms,
                "x-dead-letter-exchange": DLX_EXCHANGE,
                "x-dead-letter-routing-key": CLOSE_ROUTING_KEY,
            },
        )
        ch.queue_bind(queue=DELAY_QUEUE, exchange=DELAY_EXCHANGE, routing_key=DELAY_ROUTING_KEY)

        # 3. 模拟用户下单成功但迟迟不付款 -> 发送持久化延迟检查消息
        ch.confirm_delivery()
        order_payload = {
            "order_no": "ORD-FLASH-20261227",
            "user": "alice",
            "sku": "RTX-5090",
            "sent_at": now_str(),
        }
        t0 = time.perf_counter()
        ch.basic_publish(
            exchange=DELAY_EXCHANGE,
            routing_key=DELAY_ROUTING_KEY,
            body=json.dumps(order_payload, ensure_ascii=False).encode("utf-8"),
            properties=pika.BasicProperties(delivery_mode=2, content_type="application/json"),
            mandatory=True,
        )
        print(f"[{now_str()}] 下单服务已投递延迟检查消息 -> {DELAY_QUEUE}（TTL={delay_sec}s，无人消费静静计时）")
        print(f"             订单内容：{order_payload}")

        # 4. 每秒观察一次关单队列，直到消息过期并经由 DLX 自动投递至 order.close.queue！
        while True:
            method, props, body = ch.basic_get(queue=CLOSE_QUEUE, auto_ack=False)
            elapsed = time.perf_counter() - t0
            if method is not None:
                data = json.loads(body.decode("utf-8"))
                x_death = (props.headers or {}).get("x-death", [])
                reason = x_death[0].get("reason") if x_death else "expired"
                print(
                    f"\n[{now_str()}] 🎉 关单消费者精准触发！（实际延迟 = {elapsed:.2f} s | 死信原因 = {reason}）"
                )
                print(f"             收到待关单订单：{data}")
                print("             模拟查 DB 确认状态仍为 unpaid -> 执行关闭订单并回滚 1 件库存！")
                ch.basic_ack(delivery_tag=method.delivery_tag)
                print("             已发送手动 basic_ack，超时自动关单闭环圆满完成！")
                break
            print(f"[{now_str()}] ... 等待中（已过 {elapsed:.1f}s / {delay_sec}s），消息仍在 {DELAY_QUEUE} 内计时")
            if elapsed > delay_sec + 5:
                raise TimeoutError("等待死信消息超时")
            time.sleep(1.0)
    finally:
        conn.close()


# ==============================================================================
# 模式 B：零第三方依赖兜底 —— 通过 RabbitMQ 3 官方 HTTP Management API 搭建完全相同 DLX 拓扑！
# ==============================================================================


def run_dlx_with_http_api(host: str, port: int, user: str, password: str, delay_sec: int) -> None:
    base = f"http://{host}:{port}/api"
    token = base64.b64encode(f"{user}:{password}".encode("ascii")).decode("ascii")
    headers = {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    def req(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        r = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(r, timeout=5.0) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else None

    delay_ms = delay_sec * 1000

    # 1. 声明 DLX 与关单队列
    req("PUT", f"/exchanges/%2f/{urllib.parse.quote(DLX_EXCHANGE)}", {"type": "direct", "durable": True})
    req("PUT", f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}", {"durable": True})
    req(
        "POST",
        f"/bindings/%2f/e/{urllib.parse.quote(DLX_EXCHANGE)}/q/{urllib.parse.quote(CLOSE_QUEUE)}",
        {"routing_key": CLOSE_ROUTING_KEY},
    )
    req("DELETE", f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}/contents")

    # 2. 重建延迟队列（绑定 x-message-ttl 与 x-dead-letter-exchange）
    req("PUT", f"/exchanges/%2f/{urllib.parse.quote(DELAY_EXCHANGE)}", {"type": "direct", "durable": True})
    try:
        req("DELETE", f"/queues/%2f/{urllib.parse.quote(DELAY_QUEUE)}")
    except Exception:
        pass
    req(
        "PUT",
        f"/queues/%2f/{urllib.parse.quote(DELAY_QUEUE)}",
        {
            "durable": True,
            "arguments": {
                "x-message-ttl": delay_ms,
                "x-dead-letter-exchange": DLX_EXCHANGE,
                "x-dead-letter-routing-key": CLOSE_ROUTING_KEY,
            },
        },
    )
    req(
        "POST",
        f"/bindings/%2f/e/{urllib.parse.quote(DELAY_EXCHANGE)}/q/{urllib.parse.quote(DELAY_QUEUE)}",
        {"routing_key": DELAY_ROUTING_KEY},
    )

    # 3. 发送持久化延迟订单消息
    order_payload = {
        "order_no": "ORD-FLASH-20261227",
        "user": "alice",
        "sku": "RTX-5090",
        "sent_at": now_str(),
    }
    t0 = time.perf_counter()
    req(
        "POST",
        f"/exchanges/%2f/{urllib.parse.quote(DELAY_EXCHANGE)}/publish",
        {
            "properties": {"delivery_mode": 2, "content_type": "application/json"},
            "routing_key": DELAY_ROUTING_KEY,
            "payload": json.dumps(order_payload, ensure_ascii=False),
            "payload_encoding": "string",
        },
    )
    print(f"[{now_str()}] 下单服务已投递延迟检查消息 -> {DELAY_QUEUE}（TTL={delay_sec}s，无人消费静静计时）")
    print(f"             订单内容：{order_payload}")

    # 4. 每秒轮询关单队列，亲眼观测 TTL 到期瞬间死信自动流转进 order.close.queue！
    while True:
        msgs = req(
            "POST",
            f"/queues/%2f/{urllib.parse.quote(CLOSE_QUEUE)}/get",
            {"count": 1, "ackmode": "ack_requeue_false", "encoding": "auto"},
        )
        elapsed = time.perf_counter() - t0
        if msgs:
            m = msgs[0]
            data = json.loads(m["payload"])
            x_death = (m.get("properties", {}).get("headers") or {}).get("x-death", [])
            reason = x_death[0].get("reason") if x_death else "expired"
            print(f"\n[{now_str()}] 🎉 关单消费者精准触发！（实际延迟 = {elapsed:.2f} s | 死信原因 = {reason}）")
            print(f"             收到待关单订单：{data}")
            print("             模拟查 DB 确认状态仍为 unpaid -> 执行关闭订单并回滚 1 件库存！")
            print("             已确认消费，超时自动关单闭环圆满完成！")
            break
        print(f"[{now_str()}] ... 等待中（已过 {elapsed:.1f}s / {delay_sec}s），消息仍在 {DELAY_QUEUE} 内计时")
        if elapsed > delay_sec + 5:
            raise TimeoutError("等待死信消息超时")
        time.sleep(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L07 RabbitMQ TTL + 死信队列（DLX）延迟关单实验")
    parser.add_argument("--delay", type=int, default=5, help="模拟超时关单延迟秒数（默认 5 秒，可设 10 秒）")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--amqp-port", type=int, default=DEFAULT_AMQP_PORT)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--password", default=DEFAULT_PASS)
    parser.add_argument("--via-http", action="store_true", help="强制使用 RabbitMQ HTTP Management API")
    args = parser.parse_args()

    print("=" * 76)
    print(f" M04-L07 死信队列（DLX）延迟关单实证：模拟下单 {args.delay} 秒未支付自动关单")
    print("=" * 76)

    pika = None if args.via_http else _try_import_pika()
    try:
        if pika is not None:
            print(f"[连接模式] pika (AMQP 0-9-1) -> {args.host}:{args.amqp_port}")
            run_dlx_with_pika(pika, args.host, args.amqp_port, args.user, args.password, args.delay)
        else:
            print(f"[连接模式] 标准库 HTTP Management API -> http://{args.host}:{args.http_port}")
            run_dlx_with_http_api(args.host, args.http_port, args.user, args.password, args.delay)
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接 RabbitMQ 3（{exc}）。\n"
            "请先启动容器并等待约 10 秒就绪：docker compose -f .\\demos\\M04\\L07\\docker-compose.yml up -d"
        ) from exc


if __name__ == "__main__":
    main()
```

#### 运行 Demo 2（默认 5 秒快速验证，也可传 `--delay 10` 体验 10 秒延迟，同时打开 Web UI `http://127.0.0.1:15673` 观察队列数字跳动！）

```powershell
python .\demos\M04\L07\dlx_delay_demo.py --delay 5
```

**预期终端输出（真实 RabbitMQ 3 实测）**：

```text
============================================================================
 M04-L07 死信队列（DLX）延迟关单实证：模拟下单 5 秒未支付自动关单
============================================================================
[连接模式] 标准库 HTTP Management API -> http://127.0.0.1:15673
[10:02:54.534] 下单服务已投递延迟检查消息 -> order.delay.queue（TTL=5s，无人消费静静计时）
             订单内容：{'order_no': 'ORD-FLASH-20261227', 'user': 'alice', 'sku': 'RTX-5090', 'sent_at': '10:02:54.529'}
[10:02:54.537] ... 等待中（已过 0.0s / 5s），消息仍在 order.delay.queue 内计时
[10:02:55.555] ... 等待中（已过 1.0s / 5s），消息仍在 order.delay.queue 内计时
[10:02:56.575] ... 等待中（已过 2.0s / 5s），消息仍在 order.delay.queue 内计时
[10:02:57.600] ... 等待中（已过 3.1s / 5s），消息仍在 order.delay.queue 内计时
[10:02:58.632] ... 等待中（已过 4.1s / 5s），消息仍在 order.delay.queue 内计时

[10:02:59.654] 🎉 关单消费者精准触发！（实际延迟 = 5.13 s | 死信原因 = expired）
             收到待关单订单：{'order_no': 'ORD-FLASH-20261227', 'user': 'alice', 'sku': 'RTX-5090', 'sent_at': '10:02:54.529'}
             模拟查 DB 确认状态仍为 unpaid -> 执行关闭订单并回滚 1 件库存！
             已确认消费，超时自动关单闭环圆满完成！
```

---

## 5. Windows 11 与 RabbitMQ 生产常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 修改已存在队列的 `x-message-ttl` 或 `durable` 参数报错：`406 PRECONDITION_FAILED - inequivalent arg` | RabbitMQ 严格禁止原地修改已创建队列的声明属性！ | 必须先删掉旧队列（或在管理后台 Delete），再用新参数重新声明（线上变更则建新队列灰度切换）。 |
| **坑 2** | 消费者解析一条畸形 JSON 报错后，代码里写 `basic_nack(..., requeue=True)`，结果每秒死循环消费 1 万次打爆 CPU！ | 有代码 Bug 或格式永远无法解析的**毒丸消息（Poison Pill）**，如果无限 `requeue=True` 重新插回队头会永远卡死队列！ | 区分“临时抖动异常（有限次延迟重试）”与“永久解析错误（直接 `basic_nack(requeue=False)` 踢进死信队列并告警人工排查！）”。 |
| **坑 3** | 刚执行 `docker compose up -d` 立刻跑 Python 脚本报 `Connection refused` | RabbitMQ 基于 **Erlang 虚拟机（高并发电信级语言运行时）** 启动，容器启动后需约 **8~15 秒**初始化端口和插件。 | 启动时加上 **`--wait`** 参数（`docker compose ... up -d --wait`），它会等 `rabbitmq-diagnostics ping` 健康检查彻底通过后再返回！ |
| **坑 4** | 只把队列设成了 `durable=True`，重启 RabbitMQ 容器后队列还在，但里面的消息全没了！ | `queue_declare(durable=True)` 只持久化“空队列的元数据”，**消息本身必须同时设 `delivery_mode=2`** 才会落盘！ | 牢记三板斧缺一不可：Exchange `durable=True` + Queue `durable=True` + Message `delivery_mode=2`！ |
| **坑 5** | 消费者没设 `prefetch_count`，1 台闲置机器把队列里 5 万条消息全预取到自己内存里 OOM 崩溃！ | AMQP 默认无预取上限，Broker 会一口气把大量消息推送给最先连上的消费者。 | 生产消费者**必须调用 `ch.basic_qos(prefetch_count=1)`**（或按并发能力设为 `10~50`），实现“谁干完活谁再领新单”的公平分发！ |

#### 学完后清理实验容器

```powershell
docker compose -f .\demos\M04\L07\docker-compose.yml down -v
```

---

## 6. 分层练习、参考答案与 M04 阶段毕业总验收

### 6.1 基础巩固题（3 题）

**题 1（消息可靠性逐环排雷）**：  
一位新人写了一段 RabbitMQ 订单同步代码，声称“绝对不会丢消息”：
- 队列声明：`ch.queue_declare(queue="orders", durable=True)`
- 生产者发消息：`ch.basic_publish(exchange="", routing_key="orders", body=b"order1")`
- 消费者消费：`ch.basic_consume(queue="orders", on_message_callback=handle, auto_ack=True)`  
请一眼揪出这段代码里的 **3 个致命丢消息漏洞**！

**题 2（Exchange 路由规则判断）**：  
有一个 **`Topic`** 类型交换机 `shop.events`，绑定了 3 条队列：
- 队列 Q1 绑定键：`order.*`
- 队列 Q2 绑定键：`order.#`
- 队列 Q3 绑定键：`#.vip`  
当生产者发送一条路由键为 **`order.pay.vip`** 的消息时，请问 Q1、Q2、Q3 哪几条队列会收到这条消息？为什么？

**题 3（理解 DLX 队头阻塞）**：  
如果把 1 条“30 分钟关单”消息和 1 条“5 分钟关单”消息都发进同一个无消费者的延迟队列，请问 5 分钟那条消息会在第几分钟被转入死信队列？该如何正确架构避免？

---

### 6.2 进阶实战题（2 题｜真刀真枪架构实战）

**题 4（改造 `dlx_delay_demo.py`：模拟“用户已付款，关单消费者安全跳过”）**：  
在真实电商系统里，用户下单后 2 分钟就顺利付完款了，但刚才投递进 `order.delay.queue` 的 15 分钟延迟检查消息**无法也没必要去队列里删除**——第 15 分钟它依然会流转到 `order.close.queue`！  
请用伪代码或 SQL 写出关单消费者收到这条消息时，如何**既保证并发安全（防用户恰好在第 14 分 59 秒付款撞车）又绝不误关已支付订单**！（提示：联动 `M04-L04` 单条原子条件更新！）

**题 5（架构思考：为什么“写完数据库再发 MQ”依然可能不一致？为 `M06-L04` 埋下伏笔！）**：  
设想下单服务的代码顺序是：① `PostgreSQL COMMIT` 订单入库成功 → ② 调用 `ch.basic_publish()` 发消息到 RabbitMQ。  
如果第 ① 步刚提交成功，服务器瞬间断电崩溃还没来得及执行第 ② 步——就会出现“订单进了数据库，但下游永远收不到消息、超时也不会自动关单”！你能先思考一下，有没有办法把“写业务表”和“记一条待发消息”放进**同一个 PostgreSQL 本地事务**里？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
隐藏的 **3 个致命漏洞**：
1. **未开启 Publisher Confirm**：`basic_publish` 发完网络丢包生产者完全不知情 → 需先 `ch.confirm_delivery()` 并配 `mandatory=True`；
2. **消息未持久化**：缺少 `properties=pika.BasicProperties(delivery_mode=2)`，RabbitMQ 重启后队列里的消息会全部消失；
3. **开启了危险的 `auto_ack=True`**：消费者崩溃消息直接永久蒸发 → 必须改 `auto_ack=False`，业务落库成功后手动调用 `ch.basic_ack(delivery_tag)`！

#### 题 2 参考答案
- **Q1（`order.*`）收不到！** 因为 `*` 只能匹配**恰好 1 个**点分单词，而 `order.pay.vip` 在 `order.` 后面有 2 个词（`pay.vip`）；
- **Q2（`order.#`）能收到！** `#` 可以匹配 0 个或多个单词；
- **Q3（`#.vip`）能收到！** `#` 匹配了前面的 `order.pay`。

#### 题 3 参考答案
- 会在第 **30 分钟**才被转入死信队列！因为 RabbitMQ 只检测队头消息是否过期，造成严重的**队头阻塞**；
- **正确解法**：① 为不同延迟档位建立独立的队列（如 `delay.5m.queue` 与 `delay.30m.queue` 各自设队列级 `x-message-ttl`）；② 或启用官方插件 `rabbitmq_delayed_message_exchange`。

#### 题 4 参考答案
使用 `M04-L04` 学过的**带状态机前置条件的单条原子 SQL 更新**，彻底杜绝误关已支付订单：
```sql
UPDATE orders
SET status = 'cancelled', updated_at = NOW()
WHERE order_no = %s
  AND status = 'pending'   -- 铁律：仅当此刻数据库里仍为未支付 pending 才允许关单！
RETURNING id, product_id, quantity;
```
- 若 `RETURNING` 返回空行：说明用户早已付款（或已取消），关单消费者**什么都不用改，直接 `basic_ack` 安全结束**；
- 若返回行：在同一个事务里回滚对应商品库存，提交后再 `basic_ack`！

#### 题 5 参考答案
这就是分布式架构极负盛名的 **事务发件箱模式（Transactional Outbox Pattern，`M06-L04` 将亲手落地！）**：
- 下单时在**同一个 PostgreSQL 本地事务**里同时写入 `orders` 表 + `outbox_events`（待发送消息表），借助 ACID 原子性确保要么全成功、要么全回滚；
- 另起一个轻量后台中继任务（Relay）定时扫描 `outbox_events` 中未发送的记录投递给 RabbitMQ（收 Confirm 后标记已发送），就算 RabbitMQ 宕机 10 分钟也能自动断点续传，实现真正的**最终一致零丢失**！

</details>

---

### 6.4 M04 阶段毕业总验收清单（Milestone Gate）

对照 `MASTER_PLAN.md` 的 **M04 阶段验收标准**，完成以下全部 5 项打勾，即宣告 **M04 后端基石——网络协议、数据库、缓存与消息队列（7 / 7）圆满毕业**！

- [ ] **网络协议全景（L01）**：亲手跑通原生 `socket` HTTP/1.1 服务器与 Keep-Alive/TLS 探测器，彻底打通 DNS → TCP → TLS → HTTP 全链路。
- [ ] **PostgreSQL 建模与百万行调优（L02~L03）**：能设计带快照反范式的电商四表结构、杜绝 SQL 注入，并能在 100 万行表上通过 `EXPLAIN (ANALYZE, BUFFERS)` 将全表扫描调优至 `0.04 ms` 级 `Index Only Scan`。
- [ ] **并发事务、MVCC 与死锁排障（L04）**：在本地 Docker PG 16 成功复现库存超卖至 `-1` 与真实死锁（`40P01`），并用悲观锁/乐观锁与按主键升序加锁彻底根治。
- [ ] **Redis 缓存与项目 2 原型启动（L05~L06）**：实测 `Pipeline` 60x+ 提速与 Cache-Aside 98% 命中率及双重防穿透；**项目 2（`P2-mini-url-shortener` v0.1.0）** 7 条单测全绿并验通真实 PG 16 + Redis 7 联调。
- [ ] **RabbitMQ 可靠投递与 DLX 延迟关单（L07）**：在本地 RabbitMQ 3 成功跑通手动 ACK 崩溃重投零丢失与 TTL + DLX 延迟关单 Demo，并能在 Web 管理后台实时观测队列流转。

> **下一阶段预告（`M05 现代 Python Web 工程化实战` · `M05-L01`）**：四大后端基石已全面铸牢！下一课我们将正式开启现代 Web 框架实战——深入 **FastAPI + ASGI + Pydantic v2 + OpenAPI**，把你学到的所有存储、缓存与并发内功组装成真正的生产级 API 服务！
