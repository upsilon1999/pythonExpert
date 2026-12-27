# M04-L05｜内存加速引擎：Redis 核心数据结构与典型应用场景

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 5 / 7 单元｜**`L2 中等` · 高并发内存存储基石课**）  
> **前置依赖**：`M01-L04`（Docker Compose）、`M03-L06`（单线程事件循环与 I/O 多路复用）、`M04-L01`（TCP 与 RTT 网络往返延迟）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L05/docker-compose.yml`（本节独立 Redis 7 实验室，宿主机端口 `16385`，已开启 AOF + RDB 持久化与 `64 MB` `allkeys-lru` 内存淘汰策略）
> - `demos/M04/L05/redis_structures_lab.py`（L2 核心 Demo 1：实战演练 `String / Hash / List / Set / ZSet` 五大结构、`SET NX EX` 过期实测、以及短链 Top-5 实时点击热榜）
> - `demos/M04/L05/pipeline_bench.py`（L2 核心 Demo 2：10,000 条逐条 `SET` vs `Pipeline` 批量打包实测，亲眼见证吞吐从 `2,986 ops/s` 暴涨至 **`190,044 ops/s`（提速 63.7 倍！）**）

---

## 0. 本节学习导航与知识点难度分析

经过 `M04-L02 ~ L04`，你已经掌握了 PostgreSQL 关系型数据库——它是极度可靠的“重装保险库”。  
但在真实互联网高并发场景下（例如双十一商品详情页每秒 50,000 次读取、短视频实时热榜、短信验证码 60 秒倒计时、秒杀库存预扣），哪怕给 PostgreSQL 建了最完美的 B+Tree 索引，磁盘读写与锁竞争也会迅速成为瓶颈！

这时，几乎所有现代后端架构都会在数据库前面架起一台**超音速内存引擎——Redis（REmote DIctionary Server，远程内存数据结构服务器）**！单台普通机器上的 Redis 就能轻松扛住 **10 万+ QPS（每秒查询次数）**、延迟低至 **亚毫秒级（< 0.5 ms）**！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **Redis 为什么快（内存 + 单线程事件循环 + 高效数据结构）** | `L2` | ① 听到“Redis 核心执行命令是单线程”非常困惑：“单线程怎么可能比多线程还快？！”（回忆 `M03-L06`：因为数据全在内存里，瓶颈根本不在 CPU 计算而在网络 I/O；单线程 + `epoll` I/O 多路复用直接省掉了多线程上下文切换与加锁解锁的巨额开销！）；② 忽略了 **RTT（网络往返延迟）** 才是客户端批量操作 Redis 的最大瓶颈！ |
| **String / Hash / List / Set / ZSet 实战选型** | `L2` | 把 Redis 当成“只会 `SET / GET` 字符串的傻瓜键值库”，什么都 `json.dumps()` 塞进一个 `String`——既没法单独原子修改对象里的某个字段（`HINCRBY`），也没法用 `ZSet` 在 $O(\log N)$ 内秒算全站 Top-10 实时排行榜！ |
| **TTL 过期策略与内存淘汰策略（LRU / LFU）** | `L2` | ① 以为给 Key 设了 60 秒过期时间（`TTL`），第 60.000 秒 Redis 就会立刻建个定时器把它删掉（错！100 万个 Key 建 100 万个定时器会把 CPU 炸穿，Redis 靠的是**惰性删除 + 定期抽样删除**！）；② 分不清 **LRU（最近最少使用）** 和 **LFU（最不经常使用）** 的适用场景。 |
| **持久化机制：RDB vs AOF 取舍** | `L2` | 以为“Redis 数据在内存里，重启就一定全丢”（错！配合 RDB 快照与 AOF 操作日志即可可靠落盘），却不清楚为什么生产环境一般把 **AOF 刷盘设为 `everysec`（每秒）** 而不是每次写都 `always` 同步落盘。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象（真实 Redis 7 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：五大结构选型与 ZSet 短链实时热榜** | **按货物选最趁手的收纳盒**：记账计数器用电子计步器（`String INCR`）、用户档案用带标签的活页夹（`Hash`）、最近浏览用定长传送带（`List LPUSH+LTRIM`）、共同好友用维恩图筛子（`Set SINTER`）、点击热榜用自带自动排名的积分榜（`ZSet`）！ | `demos/M04/L05/redis_structures_lab.py` | 一次性在真实 Redis 7 跑通 6 组场景：`SET NX EX 2` 精准拦重并在 2.2s 后自动失效、`HINCRBY` 原子加积分、`LTRIM 0 2` 严格保留最新 3 条、`SINTER/SDIFF` 秒出共同标签与推荐、`ZINCRBY` 让 `short:pg16` 瞬间反超登顶 Top-5 热榜！ | 单线程命令天然原子性；底层哈希表 + 跳表（SkipList）让排序热榜达到 $O(\log N + K)$ 极速；过期与内存淘汰配置实时生效。 |
| **Demo 2（核心 L2）：10,000 条 `SET` 逐条发 vs `Pipeline` 批量提速** | **寄 10,000 封快递的两种方式**：<br>• 逐条发：拿 1 封信跑一趟邮局，等回执回来再拿第 2 封跑第二趟，来回跑 10,000 趟腿都断了；<br>• `Pipeline`：把每 1,000 封信打包成 1 个大箱子，一共只跑 10 趟邮局！ | `demos/M04/L05/pipeline_bench.py` | 10,000 条 `SET` 本机实测：逐条发耗 **`3,349 ms`**（`2,986 ops/s`）vs `Pipeline`（每批 1,000 条）仅耗 **`52.62 ms`**（**`190,044 ops/s`，提速 63.7 倍！**）；跨机房 1 ms RTT 下可差近千倍！ | 内存命令执行仅需微秒级，真正卡脖子的是每次 TCP 往返 RTT；`Pipeline` 合并 RTT 彻底释放 Redis 吞吐潜力。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **看懂 Redis 高性能本质**：能清晰讲出 Redis 为什么快（纯内存 + 单线程事件循环/I/O 多路复用 + 高效数据结构），以及为什么绝对不能在生产跑 `KEYS *`。
2. **精准完成数据结构选型**：面对计数器、排行榜、标签去重、会话/对象缓存、最近浏览历史，能一眼选出最优数据结构并写出核心命令。
3. **掌握 RTT 优化与生产运维底线**：理解网络 RTT 对 Redis 吞吐的致命影响并熟练使用 `Pipeline`、`UNLINK`、合理的 TTL、LRU/LFU 淘汰策略与 RDB+AOF 混合持久化。

---

## 1. 环境准备：启动 Redis 7 容器与可选安装 `redis-py`

### 1.1 （推荐）安装 Python 官方 Redis 客户端 `redis`

在 Windows 11 PowerShell 进入仓库根目录并激活 `pyexpert` 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
pip install "redis>=5.0,<6.0"
```

**预期终端输出（节选）**：

```text
Successfully installed redis-5.x.x
```

> **零阻力开箱说明**：即便你暂时没装 `redis` 包，本节的两个 Demo 脚本也内置了极简纯标准库 **RESP2 原生 TCP 客户端**，可以直接连上本节 Docker 启动的真实 **Redis 7** 完整跑通全部实验！但建议现在就装好 `redis-py`，下节课 `M04-L06` 和项目 2/3 都会直接用到它。

### 1.2 一键启动本节独立 Docker Redis 7 实验室

先查看 `demos/M04/L05/docker-compose.yml`（宿主机端口 `16385`，已按工业生产规范配置 AOF + RDB 持久化与 `64 MB` `allkeys-lru` 淘汰策略）：

```yaml
# ==============================================================================
# M04-L05 配套基础设施：Redis 7（数据结构、TTL/LRU 淘汰与 Pipeline 实测实验室）
# 路径：demos/M04/L05/docker-compose.yml
#
# 端口规划（避免与本机 6379 及 M01-L04 的 16379/16380 冲突）：
#   - Redis 7：宿主机 16385 -> 容器 6379
#
# 使用方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L05\docker-compose.yml up -d
#   2. 跑 5 大结构实验：python .\demos\M04\L05\redis_structures_lab.py
#   3. 跑 Pipeline 提速实测：python .\demos\M04\L05\pipeline_bench.py
#   4. 交互式进入 redis-cli：docker compose -f .\demos\M04\L05\docker-compose.yml exec redis redis-cli
#   5. 停止清理：docker compose -f .\demos\M04\L05\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l05

services:
  redis:
    image: redis:7-alpine
    container_name: m04_l05_redis
    ports:
      - "${REDIS_PORT:-16385}:6379"
    # 显式开启生产推荐配置：AOF 每秒刷盘 + RDB 定期快照 + 64MB 内存上限 + allkeys-lru 淘汰策略
    command:
      - "redis-server"
      - "--appendonly"
      - "yes"
      - "--appendfsync"
      - "everysec"
      - "--save"
      - "900 1"
      - "--save"
      - "300 10"
      - "--maxmemory"
      - "64mb"
      - "--maxmemory-policy"
      - "allkeys-lru"
    volumes:
      - m04_l05_redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 3s
      timeout: 3s
      retries: 10

volumes:
  m04_l05_redis_data:
    name: pyexpert_m04_l05_redis_data
```

启动容器并确认健康状态：

```powershell
docker compose -f .\demos\M04\L05\docker-compose.yml up -d
docker compose -f .\demos\M04\L05\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME            IMAGE            COMMAND                  SERVICE   STATUS                    PORTS
m04_l05_redis   redis:7-alpine   "docker-entrypoint.s…"   redis     Up 4 seconds (healthy)    0.0.0.0:16385->6379/tcp
```

> **顺手体验官方命令行 `redis-cli`**：随时可以敲 `docker compose -f .\demos\M04\L05\docker-compose.yml exec redis redis-cli --raw` 进入交互终端，试敲 `PING`（返回 `PONG`）、`SET hi "你好Redis"`、`GET hi`、`exit` 退出，零门槛建立手感！

---

## 2. Redis 为什么快到飞起？（L2）

很多初学者纳闷：“PostgreSQL 是多进程并发，Redis 执行命令居然是**单线程**，凭什么每秒能扛 **10 万+ QPS**？” 核心在于 **4 个黄金因素**：

1. **纯内存操作（速度差千倍！）**：内存随机访问耗时约 **100 纳秒**，而 SSD 磁盘访问约 **100 微秒**（相差 1,000 倍），机械硬盘更是毫秒级！Redis 把全部数据直接放在内存里操作。
2. **单线程事件循环 + I/O 多路复用（完美联动 `M03-L06`！）**：
   - 就像我们在 `M03-L06` 学过的 `asyncio` 一样，Redis 用 1 个主线程配合操作系统的 **I/O 多路复用（`epoll`）** 同时监听上万条客户端 TCP 连接；
   - **单线程的隐藏超能力**：① 零多线程上下文切换 CPU 损耗；② **零锁竞争与死锁**，每条命令（如 `INCR`、`SET NX`）天然原子执行！
   - *注：Redis 6/7 已支持多线程并发读取/写回网络 Socket 字节流，但**核心命令执行依然坚守单线程**！*
3. **极度精炼的 C 语言底层数据结构**：例如 **SDS（Simple Dynamic String，简单动态字符串，记录长度 $O(1)$ 获取且二进制安全）**、**哈希表（Hash Table）**、**紧凑列表（Listpack）** 以及 **`ZSet` 专属的跳表（SkipList，多层快速跳跃链表，插入/查询/范围排名全都是 $O(\log N)$）**！
4. **轻量级文本协议 RESP（REdis Serialization Protocol，Redis 序列化协议）**：解析极快、开销极低——和 `M04-L01` 的 HTTP/1.1 一样基于 `\r\n` 文本帧（例如命令 `GET foo` 在网线里传输的 RESP2 原文就是 `*2\r\n$3\r\nGET\r\n$3\r\nfoo\r\n`，`*2` 表示 2 个参数、`$3` 表示长度 3 字节）。

> **由单线程引出的生产第一禁令**：  
> 因为核心命令执行只有 **1 条车道**，如果某人在线上敲了一句耗时 5 秒的慢命令（比如对 1000 万个 Key 敲 **`KEYS *`**，或者用 **`DEL`** 同步删除一个塞了 50 万条元素的超大 Hash），**整台 Redis 会被原地冻僵 5 秒，全站所有业务瞬间雪崩超时！**  
> **正确解法**：遍历 Key 永远用分批游标 **`SCAN`**；删除大 Key 永远用后台线程异步释放内存的 **`UNLINK`**！

---

## 3. 五大核心数据结构实战选型与 Demo 1（L2）

### 3.1 后端工程师必背：Redis 5 大数据结构选型矩阵

| 数据结构 | 通俗类比 | 常用核心命令 & 复杂度 | 最经典后端实战场景 |
| :--- | :--- | :--- | :--- |
| **`String`（字符串）** | 贴着标签的万能格子（可存文本、JSON、整数或二进制图片） | `GET` / `SET EX NX` / `INCR` / `INCRBY` — **$O(1)$** | 热点页面缓存、文章/短链阅读原子计数器、短信验证码防重发、分布式锁（`M06-L02` 核心！）。 |
| **`Hash`（哈希表）** | Python 里的 `dict[str, str]` 嵌套字典 | `HSET` / `HGET` / `HINCRBY` / `HGETALL` — **$O(1)$**（`HGETALL` 为 $O(N)$） | 用户会话（Session）、商品详情对象缓存、购物车（可单独修改/累加某一个字段，无需把整个 JSON 捞出来反序列化再整包写回！）。 |
| **`List`（双向链表）** | 两头都能进出的传送带 | `LPUSH` / `RPUSH` / `LPOP` / `RPOP` / `LRANGE` / `LTRIM` — 两端 **$O(1)$** | 用户最近浏览历史（`LPUSH + LTRIM 0 9` 定长留 10 条）、最新动态信息流、轻量异步任务队列（正式可靠 MQ 仍用 `M04-L07` RabbitMQ）。 |
| **`Set`（无序集合）** | Python 里的 `set`（自动去重 + 数学集合运算） | `SADD` / `SISMEMBER` / `SINTER`（交集）/ `SDIFF`（差集）/ `SRANDMEMBER` | 兴趣标签自动去重、点赞防重复、**社交共同关注（`SINTER`）**、抽奖随机抽人（`SPOP`）。 |
| **`ZSet`（有序集合，Sorted Set）** | 每个成员自带分数 `score`、**永远按分数自动排好序**的集合（哈希表 + 跳表） | `ZADD` / `ZINCRBY` / `ZREVRANGE` / `ZREVRANK` — **$O(\log N)$** | **实时排行榜（热搜榜、短链点击 Top-10、游戏积分榜）**、滑动窗口限流（用时间戳作 score，`M06-L03` 核心！）、简易延迟队列。 |

> **命名规范、底层双结构揭秘与视野拓展**：
> - **Key 命名铁律**：用冒号 `:` 分层命名，如 `short:clicks:abc123`、`user:profile:1001`，清晰易排查且方便管理工具按前缀分组统计内存；
> - **为什么 `ZSet` 底层同时用“哈希表 + 跳表”？**：**哈希表**负责在 $O(1)$ 瞬间按成员名查分数（`ZSCORE`），**跳表（SkipList）**负责按分数有序排列实现 $O(\log N + K)$ 秒出 Top-10 榜单（`ZREVRANGE`）——双剑合璧兼得两种极速！
> - **进阶高阶结构（仅作认知扩展）**：Redis 还内置了 **Bitmap**（位图：用 12 MB 内存就能记录 1 亿用户连续签到的打卡状态）、**HyperLogLog**（用固定 **12 KB** 内存就能近似统计全站上亿 UV 独立访客数，误差 < 1%！）、**Stream**（支持消费组的消息流）。

### 3.2 Demo 1 实战：在真实 Redis 7 上跑通五大结构与短链 Top-5 热榜

完整阅读 `demos/M04/L05/redis_structures_lab.py`（无任何省略）：

```python
# 文件路径：demos/M04/L05/redis_structures_lab.py
"""
M04-L05 核心 L2 Demo 1：Redis 五大核心数据结构实战选型、TTL 过期与 ZSet 实时热榜

实验内容（直连真实 Docker Redis 7，覆盖 6 组高频后端场景）：
  1. String：原子阅读计数器（INCR/INCRBY） + 带过期时间的互斥防重（SET NX EX）与 TTL 观测；
  2. Hash  ：用户资料/购物车对象缓存（HSET/HINCRBY/HGETALL），单字段精准读写免整包序列化；
  3. List  ：最近浏览历史定长队列（LPUSH + LTRIM 0 2）与轻量任务消费（RPOP）；
  4. Set   ：标签自动去重（SADD） + 社交共同关注/推荐关注（SINTER 交集 / SDIFF 差集）；
  5. ZSet  ：短链服务 Top-5 实时点击排行榜（ZINCRBY + ZREVRANGE WITHSCORES + ZREVRANK）；
  6. 内存淘汰与持久化实证：实时查询 Redis 7 的 maxmemory-policy 与 appendonly 运行参数。

驱动兼容说明：
  - 若环境已安装官方 `redis` 包（`pip install "redis>=5.0,<6.0"`），优先使用 `redis-py`；
  - 若尚未安装，自动降级为内置极简纯标准库 RESP2 TCP 客户端直连同一台 Docker Redis 7，零阻力开箱运行！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动本节 Redis 7：
      docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d
  运行全部 6 组数据结构实验：
      python .\\demos\\M04\\L05\\redis_structures_lab.py
"""

from __future__ import annotations

import argparse
import socket
import time
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16385


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


# ------------------------------------------------------------------------------
# 极简 RESP2 协议客户端（仅在未安装 redis-py 时兜底启用，顺带呼应 M04-L01 文本协议！）
# ------------------------------------------------------------------------------


class MiniRespClient:
    """用 Python 原生 TCP socket 直接说 Redis RESP2 协议的极简客户端。"""

    def __init__(self, host: str, port: int, timeout: float = 3.0) -> None:
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    def _encode_cmd(self, *args: object) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for arg in args:
            raw = str(arg).encode("utf-8")
            parts.append(f"${len(raw)}\r\n".encode("ascii"))
            parts.append(raw + b"\r\n")
        return b"".join(parts)

    def _read_resp(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接已断开")
        prefix = line[:1]
        payload = line[1:-2]
        if prefix == b"+":
            return payload.decode("utf-8")
        if prefix == b"-":
            raise RuntimeError(f"Redis Error: {payload.decode('utf-8')}")
        if prefix == b":":
            return int(payload)
        if prefix == b"$":
            length = int(payload)
            if length == -1:
                return None
            data = self._reader.read(length)
            self._reader.read(2)  # 跳过末尾 \r\n
            return data.decode("utf-8")
        if prefix == b"*":
            count = int(payload)
            if count == -1:
                return None
            return [self._read_resp() for _ in range(count)]
        raise RuntimeError(f"未知 RESP 前缀: {prefix!r}")

    def execute_command(self, *args: object) -> Any:
        self._sock.sendall(self._encode_cmd(*args))
        return self._read_resp()


def _create_client(host: str, port: int, *, force_raw: bool = False) -> tuple[Any, str]:
    if not force_raw:
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=3.0)
            client.ping()
            return client, "redis-py 官方客户端"
        except ImportError:
            pass
    raw = MiniRespClient(host, port)
    assert raw.execute_command("PING") == "PONG"
    return raw, "内置 RESP2 原生 TCP 客户端（零第三方依赖）"


def cmd(client: Any, *args: object) -> Any:
    """统一执行单条 Redis 命令，屏蔽 redis-py 与兜底客户端的细微接口差异。"""
    return client.execute_command(*args)


def run_labs(client: Any) -> None:
    # 清理本实验命名空间下的历史测试 Key（切勿在生产环境用 FLUSHALL！）
    demo_keys = [
        "demo:pv:short:abc123",
        "demo:sms:code:13800138000",
        "demo:user:1001",
        "demo:recent:1001",
        "demo:tags:alice",
        "demo:tags:bob",
        "demo:rank:short_clicks",
    ]
    cmd(client, "UNLINK", *demo_keys)

    # ==========================================================================
    # 1. String：原子计数器 + 带 TTL 的互斥防重（SET NX EX）
    # ==========================================================================
    section("实验 1（String）：原子阅读计数（INCR）与带 TTL 的防重复发送（SET NX EX）")
    pv1 = cmd(client, "INCR", "demo:pv:short:abc123")
    pv2 = cmd(client, "INCRBY", "demo:pv:short:abc123", 9)
    print(f"  [原子计数] 第 1 次 INCR = {pv1} -> 再 INCRBY 9 = {pv2}（单线程原子执行，高并发绝不错账！）")

    # SET key value EX 2 NX：仅当 key 不存在时才写入，并设置 2 秒自动过期！
    first_set = cmd(client, "SET", "demo:sms:code:13800138000", "849201", "EX", 2, "NX")
    second_set = cmd(client, "SET", "demo:sms:code:13800138000", "999999", "EX", 2, "NX")
    ttl_now = cmd(client, "TTL", "demo:sms:code:13800138000")
    print(f"  [SET NX EX] 首次发验证码结果 = {first_set!r} | 2 秒内重复发送被拒 = {second_set!r} | 剩余 TTL = {ttl_now} s")

    print("  等待 2.2 秒观察自动过期...")
    time.sleep(2.2)
    after_expire = cmd(client, "GET", "demo:sms:code:13800138000")
    print(f"  [过期验证] 2.2 秒后再次 GET = {after_expire!r}（已自动失效清除！）")

    # ==========================================================================
    # 2. Hash：对象缓存（精准读写单个字段）
    # ==========================================================================
    section("实验 2（Hash）：用户会话与资料对象缓存 —— 精准改单个字段，无需整包重写！")
    cmd(
        client,
        "HSET",
        "demo:user:1001",
        "username",
        "alice",
        "tier",
        "VIP-黄金",
        "points",
        "1200",
    )
    new_points = cmd(client, "HINCRBY", "demo:user:1001", "points", 150)
    raw_hash = cmd(client, "HGETALL", "demo:user:1001")
    user_dict = raw_hash if isinstance(raw_hash, dict) else dict(zip(raw_hash[0::2], raw_hash[1::2], strict=True))
    print(f"  [单字段原子加积分] HINCRBY points +150 -> {new_points}")
    print(f"  [读取整个 Hash]    HGETALL demo:user:1001 -> {user_dict}")

    # ==========================================================================
    # 3. List：定长最近浏览历史（LPUSH + LTRIM）与 FIFO 队列
    # ==========================================================================
    section("实验 3（List）：用户最近浏览记录（只留最新 3 条）与轻量 FIFO 消费")
    for item in ["item:键盘", "item:鼠标", "item:显示器", "item:支架", "item:音响"]:
        cmd(client, "LPUSH", "demo:recent:1001", item)
        cmd(client, "LTRIM", "demo:recent:1001", 0, 2)  # 永远只保留最左边最新的 3 条！
    recent_3 = cmd(client, "LRANGE", "demo:recent:1001", 0, -1)
    popped = cmd(client, "RPOP", "demo:recent:1001")
    print(f"  [LPUSH + LTRIM] 连续浏览 5 件商品后，列表严格定长最新 3 件 -> {recent_3}")
    print(f"  [RPOP 队尾弹出] 取出最早进入的那一条 -> {popped!r}")

    # ==========================================================================
    # 4. Set：标签自动去重 + 共同关注（交集 SINTER）/ 推荐关注（差集 SDIFF）
    # ==========================================================================
    section("实验 4（Set）：兴趣标签去重与社交推荐（SINTER 交集 / SDIFF 差集）")
    cmd(client, "SADD", "demo:tags:alice", "Python", "PostgreSQL", "Redis", "Docker", "Python")
    cmd(client, "SADD", "demo:tags:bob", "Python", "Redis", "Go", "Kubernetes")
    alice_tags = sorted(cmd(client, "SMEMBERS", "demo:tags:alice"))
    common = sorted(cmd(client, "SINTER", "demo:tags:alice", "demo:tags:bob"))
    recommend_for_bob = sorted(cmd(client, "SDIFF", "demo:tags:alice", "demo:tags:bob"))
    print(f"  [自动去重] Alice 标签（重复加 Python 自动去重）-> {alice_tags}")
    print(f"  [SINTER 交集] Alice 与 Bob 共同兴趣 -> {common}")
    print(f"  [SDIFF  差集] Alice 有但 Bob 还没有（推荐给 Bob）-> {recommend_for_bob}")

    # ==========================================================================
    # 5. ZSet（核心亮点）：短链服务 Top-5 实时点击排行榜！
    # ==========================================================================
    section("实验 5（ZSet 核心实战）：短链服务 Top-5 实时点击热榜（为项目 2 铺路！）")
    clicks = [
        ("short:py312", 1580),
        ("short:pg16", 2430),
        ("short:redis7", 3120),
        ("short:fastapi", 4890),
        ("short:docker", 1920),
        ("short:k8s", 980),
    ]
    for code, count in clicks:
        cmd(client, "ZINCRBY", "demo:rank:short_clicks", count, code)

    # 模拟突然爆发一波流量：short:pg16 瞬间新增 3000 次点击，实时反超登顶！
    updated_score = cmd(client, "ZINCRBY", "demo:rank:short_clicks", 3000, "short:pg16")
    print(f"  [突发流量] short:pg16 新增 3000 次点击 -> 实时总点击 = {updated_score}")

    raw_top5 = cmd(client, "ZREVRANGE", "demo:rank:short_clicks", 0, 4, "WITHSCORES")
    if raw_top5 and isinstance(raw_top5[0], tuple):
        top5 = [(str(m), float(s)) for m, s in raw_top5]
    else:
        top5 = [(str(raw_top5[i]), float(raw_top5[i + 1])) for i in range(0, len(raw_top5), 2)]

    print("  [实时 Top-5 热榜（按点击量从高到低 O(log N + K) 秒级出榜）]：")
    for rank, (code, score) in enumerate(top5, start=1):
        print(f"    第 {rank} 名：{code:<16} | 点击量 = {int(score):,}")

    rank_pg = cmd(client, "ZREVRANK", "demo:rank:short_clicks", "short:pg16")
    print(f"  [ZREVRANK 查名次] short:pg16 当前实时排名 = 第 {int(rank_pg) + 1} 名（0-indexed 为 {rank_pg}）")

    # ==========================================================================
    # 6. 运行态内存淘汰策略与持久化配置体检
    # ==========================================================================
    section("实验 6（底层配置实证）：查看当前 Redis 7 的内存淘汰策略与 AOF 持久化开关")
    policy_res = cmd(client, "CONFIG", "GET", "maxmemory-policy")
    aof_res = cmd(client, "CONFIG", "GET", "appendonly")
    maxmem_res = cmd(client, "CONFIG", "GET", "maxmemory")

    def _extract_cfg(val: Any, key: str) -> str:
        if isinstance(val, dict):
            return str(val.get(key, val))
        return str(val[1]) if isinstance(val, list) and len(val) >= 2 else str(val)

    print(f"  maxmemory        = {_extract_cfg(maxmem_res, 'maxmemory')} bytes（64 MB 上限）")
    print(f"  maxmemory-policy = {_extract_cfg(policy_res, 'maxmemory-policy')}（内存满时淘汰最近最少使用的 Key）")
    print(f"  appendonly (AOF) = {_extract_cfg(aof_res, 'appendonly')}（已开启 AOF 追加日志持久化）")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L05 Redis 7 五大核心数据结构实战实验")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--raw", action="store_true", help="强制使用内置原生 RESP2 TCP 客户端")
    args = parser.parse_args()

    try:
        client, mode_name = _create_client(args.host, args.port, force_raw=args.raw)
    except OSError as exc:
        raise SystemExit(
            f"[错误] 无法连接 Redis 7（{args.host}:{args.port} -> {exc}）。\n"
            "请先启动本节容器：docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d"
        ) from exc

    print(f"[连接成功] 目标 Redis = {args.host}:{args.port} | 驱动 = {mode_name}")
    try:
        run_labs(client)
    finally:
        client.close()
    print("\n[全部 6 组 Redis 核心数据结构实验完成]")


if __name__ == "__main__":
    main()
```

#### 运行 Demo 1

```powershell
python .\demos\M04\L05\redis_structures_lab.py
```

**预期终端输出（真实 Docker Redis 7 实测）**：

```text
[连接成功] 目标 Redis = 127.0.0.1:16385 | 驱动 = 内置 RESP2 原生 TCP 客户端（零第三方依赖）

==========================================================================
 实验 1（String）：原子阅读计数（INCR）与带 TTL 的防重复发送（SET NX EX）
==========================================================================
  [原子计数] 第 1 次 INCR = 1 -> 再 INCRBY 9 = 10（单线程原子执行，高并发绝不错账！）
  [SET NX EX] 首次发验证码结果 = 'OK' | 2 秒内重复发送被拒 = None | 剩余 TTL = 2 s
  等待 2.2 秒观察自动过期...
  [过期验证] 2.2 秒后再次 GET = None（已自动失效清除！）

==========================================================================
 实验 2（Hash）：用户会话与资料对象缓存 —— 精准改单个字段，无需整包重写！
==========================================================================
  [单字段原子加积分] HINCRBY points +150 -> 1350
  [读取整个 Hash]    HGETALL demo:user:1001 -> {'username': 'alice', 'tier': 'VIP-黄金', 'points': '1350'}

==========================================================================
 实验 3（List）：用户最近浏览记录（只留最新 3 条）与轻量 FIFO 消费
==========================================================================
  [LPUSH + LTRIM] 连续浏览 5 件商品后，列表严格定长最新 3 件 -> ['item:音响', 'item:支架', 'item:显示器']
  [RPOP 队尾弹出] 取出最早进入的那一条 -> 'item:显示器'

==========================================================================
 实验 4（Set）：兴趣标签去重与社交推荐（SINTER 交集 / SDIFF 差集）
==========================================================================
  [自动去重] Alice 标签（重复加 Python 自动去重）-> ['Docker', 'PostgreSQL', 'Python', 'Redis']
  [SINTER 交集] Alice 与 Bob 共同兴趣 -> ['Python', 'Redis']
  [SDIFF  差集] Alice 有但 Bob 还没有（推荐给 Bob）-> ['Docker', 'PostgreSQL']

==========================================================================
 实验 5（ZSet 核心实战）：短链服务 Top-5 实时点击热榜（为项目 2 铺路！）
==========================================================================
  [突发流量] short:pg16 新增 3000 次点击 -> 实时总点击 = 5430
  [实时 Top-5 热榜（按点击量从高到低 O(log N + K) 秒级出榜）]：
    第 1 名：short:pg16       | 点击量 = 5,430
    第 2 名：short:fastapi    | 点击量 = 4,890
    第 3 名：short:redis7     | 点击量 = 3,120
    第 4 名：short:docker     | 点击量 = 1,920
    第 5 名：short:py312      | 点击量 = 1,580
  [ZREVRANK 查名次] short:pg16 当前实时排名 = 第 1 名（0-indexed 为 0）

==========================================================================
 实验 6（底层配置实证）：查看当前 Redis 7 的内存淘汰策略与 AOF 持久化开关
==========================================================================
  maxmemory        = 67108864 bytes（64 MB 上限）
  maxmemory-policy = allkeys-lru（内存满时淘汰最近最少使用的 Key）
  appendonly (AOF) = yes（已开启 AOF 追加日志持久化）

[全部 6 组 Redis 核心数据结构实验完成]
```

---

## 4. 内存治理与持久化：TTL、LRU/LFU 与 RDB vs AOF（L2）

### 4.1 TTL 过期删除策略（惰性 + 定期双剑合璧）

当你给一个 Key 设置 `EX 60`（**TTL，Time To Live，存活时间**），Redis 并不会为每个 Key 建一个精准闹钟（否则百万个闹钟同时响会把单线程 CPU 烧穿），而是采用两套机制配合：
1. **惰性删除（Lazy Expiration）**：平时不管它；等到有客户端来 `GET` 它时，顺手检查一下“过期了吗？过期了就当场删掉并返回 `None`”——**对 CPU 极友好，但冷门过期 Key 没人查就会一直占着内存！**
2. **定期抽样删除（Active Expiration）**：Redis 每秒后台默认执行 10 次“随机抽查”，每次随机抽 20 个设了 TTL 的 Key 检查并删掉过期的；如果这批过期比例超过 25%，就再来一轮（且严格控制单次耗时上限防卡顿）！

### 4.2 内存写满了怎么办？内存淘汰策略（Eviction Policy）与 LRU vs LFU

内存是昂贵且有限的（生产上**必须配 `maxmemory`**！）。当内存撞到 `maxmemory` 天花板时，Redis 按 `maxmemory-policy` 决定赶走谁：

| 策略名 | 行为大白话 | 典型适用场景 |
| :--- | :--- | :--- |
| `noeviction`（默认） | **拒绝所有新写入并直接报错 OOM（Out Of Memory，内存溢出）**，只读不写 | 当 Redis 存的是**绝对不能丢的业务状态/队列**时。 |
| **`allkeys-lru`**（缓存最常用！） | 从所有 Key 中淘汰 **LRU（Least Recently Used，最近最久没被访问过）** 的冷数据 | 通用纯缓存场景（商品详情、会话缓存、短链映射）。 |
| **`allkeys-lfu`** | 从所有 Key 中淘汰 **LFU（Least Frequently Used，历史访问频率最低）** 的数据 | 抗“偶发扫描污染”场景（防止某个冷门 Key 刚被脚本扫了 1 次就把真正高频的热点 Key 挤出内存！）。 |
| `volatile-lru` / `volatile-ttl` | 只从**设置了过期时间 TTL** 的 Key 中淘汰（保护永久 Key 不被误杀） | 同一实例里混存“永久配置”与“临时缓存”时。 |

### 4.3 持久化机制：RDB vs AOF 取舍与混合持久化

Redis 虽然在内存运行，但绝不是“一重启就归零”——它提供两套互补的磁盘持久化引擎：

| 对比维度 | **RDB（Redis Database，二进制内存快照）** | **AOF（Append Only File，文本追加操作日志）** |
| :--- | :--- | :--- |
| **工作原理** | 定期（如 5 分钟内改 10 次）`fork` 出子进程利用操作系统**写时复制（Copy-on-Write：父子进程先共享同一份物理内存，仅当主进程修改某内存页时才复制那一页出来改，既省内存又不阻塞主进程服务！）**，把当前全量内存拍一张紧凑照片存为 `dump.rdb`。 | 每执行一条写命令（`SET/INCR/HSET`），就像记流水账一样顺序追加到 `.aof` 文件末尾；文件太大时自动触发后台 **AOF 重写（BGREWRITEAOF）** 合并冗余历史命令。 |
| **刷盘与数据安全性** | 两次快照间隔内如果断电，会丢失最近几分钟的数据。 | 通过 `appendfsync` 精细可控：`always`（每条写都落盘，最慢但零丢失）、**`everysec`（每秒异步刷盘，生产默认黄金平衡——极快且最多只丢 1 秒数据！）**、`no`（交给 OS 决定）。 |
| **重启恢复速度** | **极快！**（直接把紧凑二进制映像载入内存，GB 级秒启）。 | 较慢（需要把日志里的历史写命令一条条重放一遍）。 |
| **工业界终极答案** | **RDB + AOF 混合持久化（Redis 4.0+/7.0 默认 `aof-use-rdb-preamble yes`）**：AOF 重写时，文件前半段直接写 **RDB 二进制全量快照**，后半段追加最新 **AOF 增量命令**——既秒级极速恢复，又最多只丢 1 秒数据！ |

---

## 5. 彻底释放 Redis 吞吐：RTT 杀手与 `Pipeline` 实测（L2）

很多新手上线后抱怨：“不是说 Redis 每秒 10 万 QPS 吗？我用 `for` 循环写 10,000 个缓存怎么花了整整 3 秒？！”

```mermaid
sequenceDiagram
    participant App as Python 应用
    participant R as Redis 7 服务器
    Note over App,R: ❌ 模式 A：逐条发送（10,000 次 RTT 往返，99% 时间都在路上干等！）
    App->>R: SET k0 v0
    R-->>App: +OK (耗时 1 RTT)
    App->>R: SET k1 v1
    R-->>App: +OK (耗时 1 RTT)
    Note over App,R: ... 苦等 10,000 次往返 ...
    Note over App,R: ✅ 模式 B：Pipeline 打包发送（每 1,000 条打包成 1 次 RTT！）
    App->>R: [SET k0 v0 | SET k1 v1 | ... | SET k999 v999] (一次发出！)
    R-->>App: [+OK, +OK, ..., +OK] (一次收回 1,000 个回执！)
```

### Demo 2 实战：10,000 条 `SET` 逐条发送 vs `Pipeline` 吞吐对决

完整阅读 `demos/M04/L05/pipeline_bench.py`（无任何省略）：

```python
# 文件路径：demos/M04/L05/pipeline_bench.py
"""
M04-L05 核心 L2 Demo 2：RTT 网络往返延迟杀手实测 —— 10,000 条逐条 SET vs Pipeline 批量加速

实验目的：
  Redis 单核每秒能处理 10 万+ 条命令，但为什么新手写 `for i in range(10000): r.set(...)`
  却慢得像蜗牛？
  真相不是 Redis 慢，而是你的循环白白等待了 **10,000 次网络往返延迟（RTT）**！
  使用 **Pipeline（管道批量发送）** 把每 1,000 条命令打包进一次 TCP 写入，仅需 **10 次往返**，
  吞吐瞬间暴涨数十倍！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先确保已启动本节 Redis 7：
      docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d
  运行 10,000 条 SET 基准对比测试：
      python .\\demos\\M04\\L05\\pipeline_bench.py
"""

from __future__ import annotations

import argparse
import socket
import time
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 16385


class MiniRespPipelineClient:
    """内置纯标准库 RESP2 TCP 客户端（支持单发与真实 TCP 批量 Pipeline 发送）。"""

    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    @staticmethod
    def encode_cmd(*args: object) -> bytes:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for arg in args:
            raw = str(arg).encode("utf-8")
            parts.append(f"${len(raw)}\r\n".encode("ascii"))
            parts.append(raw + b"\r\n")
        return b"".join(parts)

    def read_one_reply(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接中断")
        prefix = line[:1]
        payload = line[1:-2]
        if prefix == b"+":
            return payload.decode("utf-8")
        if prefix == b":":
            return int(payload)
        if prefix == b"-":
            raise RuntimeError(payload.decode("utf-8"))
        if prefix == b"$":
            n = int(payload)
            if n == -1:
                return None
            data = self._reader.read(n)
            self._reader.read(2)
            return data.decode("utf-8")
        raise RuntimeError(f"未预期响应前缀: {prefix!r}")

    def send_single(self, *args: object) -> Any:
        self._sock.sendall(self.encode_cmd(*args))
        return self.read_one_reply()

    def send_pipeline_batch(self, commands: list[tuple[object, ...]]) -> list[Any]:
        # 核心秘密：把整批命令拼接成一个大字节块一次性 sendall()，只花 1 次网络往返 RTT！
        payload = b"".join(self.encode_cmd(*c) for c in commands)
        self._sock.sendall(payload)
        return [self.read_one_reply() for _ in range(len(commands))]


def bench_with_redis_py(host: str, port: int, total: int, batch_size: int) -> tuple[float, float]:
    import redis  # type: ignore[import-not-found]

    r = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=5.0)
    try:
        r.ping()

        # 模式 A：逐条同步发送（每次 SET 都苦等 1 次 RTT）
        t0 = time.perf_counter()
        for i in range(total):
            r.set(f"bench:serial:{i}", f"val-{i}", ex=60)
        serial_sec = time.perf_counter() - t0

        # 模式 B：Pipeline 批量打包（每 batch_size 条合并为 1 次网络往返！）
        # transaction=False 表示只做网络打包优化，不额外加 MULTI/EXEC 事务包裹，速度更快！
        t0 = time.perf_counter()
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            with r.pipeline(transaction=False) as pipe:
                for i in range(start, end):
                    pipe.set(f"bench:pipe:{i}", f"val-{i}", ex=60)
                pipe.execute()
        pipe_sec = time.perf_counter() - t0

        # 顺手用非阻塞 UNLINK 分批清理压测 Key，不给 Redis 留垃圾
        for prefix in ("bench:serial:", "bench:pipe:"):
            for start in range(0, total, batch_size):
                keys = [f"{prefix}{i}" for i in range(start, min(start + batch_size, total))]
                r.unlink(*keys)

        return serial_sec, pipe_sec
    finally:
        r.close()


def bench_with_raw_resp(host: str, port: int, total: int, batch_size: int) -> tuple[float, float]:
    client = MiniRespPipelineClient(host, port)
    try:
        assert client.send_single("PING") == "PONG"

        # 模式 A：逐条同步发送
        t0 = time.perf_counter()
        for i in range(total):
            client.send_single("SET", f"bench:serial:{i}", f"val-{i}", "EX", 60)
        serial_sec = time.perf_counter() - t0

        # 模式 B：Pipeline 批量打包发送
        t0 = time.perf_counter()
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            batch = [("SET", f"bench:pipe:{i}", f"val-{i}", "EX", 60) for i in range(start, end)]
            client.send_pipeline_batch(batch)
        pipe_sec = time.perf_counter() - t0

        # 非阻塞 UNLINK 批量清理
        for prefix in ("bench:serial:", "bench:pipe:"):
            for start in range(0, total, batch_size):
                keys = [f"{prefix}{i}" for i in range(start, min(start + batch_size, total))]
                client.send_single("UNLINK", *keys)

        return serial_sec, pipe_sec
    finally:
        client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L05 Redis 逐条 SET vs Pipeline 批量加速压测")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--count", type=int, default=10_000, help="写入命令总数（默认 10,000）")
    parser.add_argument("--batch-size", type=int, default=1_000, help="Pipeline 每批打包命令数（默认 1,000）")
    parser.add_argument("--raw", action="store_true", help="强制使用内置原生 RESP2 客户端")
    args = parser.parse_args()

    use_redis_py = False
    if not args.raw:
        try:
            import redis  # noqa: F401  # type: ignore[import-not-found]

            use_redis_py = True
        except ImportError:
            use_redis_py = False

    driver_name = "redis-py 官方客户端" if use_redis_py else "内置 RESP2 原生 TCP 客户端（零第三方依赖）"
    print("=" * 74)
    print(f" Redis 7 吞吐对决：{args.count:,} 条 SET —— 逐条发送 vs Pipeline（每批 {args.batch_size:,} 条）")
    print(f" 目标服务：{args.host}:{args.port} | 驱动：{driver_name}")
    print("=" * 74)

    try:
        if use_redis_py:
            serial_sec, pipe_sec = bench_with_redis_py(args.host, args.port, args.count, args.batch_size)
        else:
            serial_sec, pipe_sec = bench_with_raw_resp(args.host, args.port, args.count, args.batch_size)
    except OSError as exc:
        raise SystemExit(
            f"[错误] 无法连接 Redis 7（{args.host}:{args.port} -> {exc}）。\n"
            "请先启动本节容器：docker compose -f .\\demos\\M04\\L05\\docker-compose.yml up -d"
        ) from exc

    serial_ops = args.count / serial_sec
    pipe_ops = args.count / pipe_sec
    speedup = serial_sec / pipe_sec if pipe_sec > 0 else 0.0
    pipe_rtts = (args.count + args.batch_size - 1) // args.batch_size

    print(
        f"  [模式 A：逐条同步 SET]  网络往返 = {args.count:>6,} 次 | "
        f"总耗时 = {serial_sec * 1000:>8.2f} ms | 吞吐 = {serial_ops:>10,.0f} ops/s"
    )
    print(
        f"  [模式 B：Pipeline 批量] 网络往返 = {pipe_rtts:>6,} 次 | "
        f"总耗时 = {pipe_sec * 1000:>8.2f} ms | 吞吐 = {pipe_ops:>10,.0f} ops/s"
    )
    print(f"  >>> 本机实测结论：Pipeline 提速 {speedup:.1f}x（已自动 UNLINK 清理全部压测 Key）！")

    # 真实生产机房内网推演（假设 Web 服务器与 Redis 机房内网 RTT = 1 ms）
    lan_rtt_ms = 1.0
    print(
        f"  >>> 生产机房推演（假设内网 RTT = {lan_rtt_ms:.1f} ms）："
        f"{args.count:,} 条逐条发仅网络等待就需 {args.count * lan_rtt_ms / 1000:.1f} 秒，"
        f"而 Pipeline（{pipe_rtts} 批）仅需约 {pipe_rtts * lan_rtt_ms:.0f} 毫秒（差近千倍！）"
    )


if __name__ == "__main__":
    main()
```

#### 运行 Demo 2

```powershell
python .\demos\M04\L05\pipeline_bench.py
```

**预期终端输出（Windows 11 + Docker Redis 7 实测）**：

```text
==========================================================================
 Redis 7 吞吐对决：10,000 条 SET —— 逐条发送 vs Pipeline（每批 1,000 条）
 目标服务：127.0.0.1:16385 | 驱动：内置 RESP2 原生 TCP 客户端（零第三方依赖）
==========================================================================
  [模式 A：逐条同步 SET]  网络往返 = 10,000 次 | 总耗时 =  3349.23 ms | 吞吐 =      2,986 ops/s
  [模式 B：Pipeline 批量] 网络往返 =     10 次 | 总耗时 =    52.62 ms | 吞吐 =    190,044 ops/s
  >>> 本机实测结论：Pipeline 提速 63.7x（已自动 UNLINK 清理全部压测 Key）！
  >>> 生产机房推演（假设内网 RTT = 1.0 ms）：10,000 条逐条发仅网络等待就需 10.0 秒，而 Pipeline（10 批）仅需约 10 毫秒（差近千倍！）
```

> **Pipeline 生产工程铁律与代码细节**：
> 1. **分批打包（每批 `500 ~ 2,000` 条）**：千万不要把 100 万条命令一口气塞进同一个 `Pipeline`，否则既会把客户端/服务端缓冲区内存撑爆，又会让其他业务命令长时间排队！
> 2. **区分 `transaction=False` 与 `MULTI/EXEC`**：只为批量提速时传 `r.pipeline(transaction=False)`，省去不必要的事务包裹；且 Pipeline 里的命令**不支持回滚**（需要严格原子脚本控制时，用 `M06-L02` 的 **Redis Lua 脚本**！）。
> 3. **细节顺手科普**：代码里的 `TCP_NODELAY` 用于关闭 TCP 小包合并等待（Nagle 算法），确保单条小命令立刻发出不额外卡顿；Demo 1 实验 3 注释里的 **`FIFO`** 即 First-In First-Out（先进先出队列）。

---

## 6. Windows 11 与 Redis 生产常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 用 `redis-py` 读出的值全是 `b'alice'`（`bytes` 字节串），和 Python `str` 比较永远 `False`！ | `redis.Redis()` 默认不自动把 UTF-8 字节串解码成 `str`。 | 初始化客户端时**务必加上 `decode_responses=True`**（存纯二进制图片/压缩包时除外）。 |
| **坑 2** | 进 `redis-cli` 查中文，终端显示 `\xe9\xbb\x84\xe9\x87\x91` 一串乱码转义 | `redis-cli` 默认转义非 ASCII 字符。 | 进入容器执行 `redis-cli` 时加上 **`--raw`** 参数：`docker compose -f .\demos\M04\L05\docker-compose.yml exec redis redis-cli --raw`。 |
| **坑 3** | 线上排查缓存时随手敲了一句 `KEYS user:*`，结果全站接口集体超时 10 秒！ | `KEYS` 是 $O(N)$ 全库阻塞扫描，直接把 Redis 单线程卡死！ | **生产严禁 `KEYS`！** 一律改用渐进游标 **`SCAN 0 MATCH user:* COUNT 100`**。 |
| **坑 4** | 写入缓存从来不设过期时间 `EX / TTL`，跑了一个月把 Redis 内存撑爆！ | 缺乏生命周期治理，冷数据越积越多。 | 凡是缓存 Key **100% 强制设置 TTL**（且建议加随机抖动防止同时过期雪崩，下节课 `M04-L06` 详解！），并在服务端配好 `maxmemory` + `allkeys-lru` / `allkeys-lfu` 兜底。 |
| **坑 5** | 删除一个存了 20 万条成员的巨大 `Hash` / `ZSet` 时用 `DEL`，导致 Redis 卡顿！ | `DEL` 在主线程同步回收大对象内存，阻塞所有请求。 | 一律改用异步删除命令 **`UNLINK`**（把内存释放丢给后台线程，主线程瞬间返回！）。 |

#### 学完后清理实验容器

```powershell
docker compose -f .\demos\M04\L05\docker-compose.yml down -v
```

---

## 7. 分层练习、参考答案与自测 DoD

### 7.1 基础巩固题（3 题）

**题 1（Redis 5 大结构精准选型）**：  
请为下面 5 个真实后端需求选出最合适的 Redis 数据结构并写出 1~2 条核心命令：
1. 统计短链 `abc123` 的实时点击次数；
2. 展示全站点赞数最高的 Top-20 热门帖子；
3. 存储当前登录用户的资料缓存（`username`、`vip_level`、`points`），其中 `points` 积分经常需要单独原子 `+10`；
4. 找出用户 A 和用户 B 的“共同关注博主列表”；
5. 记录用户最近访问过的 10 件商品（超过 10 件自动挤掉最早那件）。

**题 2（TTL 与内存淘汰策略辨析）**：  
1. 为什么 Redis 不为每个设置 TTL 的 Key 创建一个精准定时删除器，而采用“惰性删除 + 定期抽样删除”？
2. 假设你的商品缓存里有 1000 个每天被查 10 万次的爆款商品，凌晨 3 点一个离线统计脚本把 50 万个冷门历史商品各扫了 1 遍。此时用 **`allkeys-lru`** 和 **`allkeys-lfu`** 哪个更能保护爆款热点不被误淘汰？为什么？

**题 3（持久化取舍）**：  
为什么生产环境配置 AOF 时，通常选择 `appendfsync everysec` 而不是 `always`？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手写代码）

**题 4（用 `ZSet` 实现带“按时间最新优先”的短链点击榜单更新与分页）**：  
假设有短链排行榜 Key `rank:short_links`，请写出：
1. 给短链 `s_001` 实时点击数加 1 的命令；
2. 取出排行榜**第 2 页**（每页 10 条，即第 11 名到第 20 名）及其点击数的命令；
3. 删除已下架违规短链 `s_bad` 的命令。

**题 5（用 `redis-py` + `Pipeline` 实现批量预热 5,000 条短链缓存）**：  
编写一个 Python 函数 `warmup_short_links(r, mapping: dict[str, str], ttl_sec: int = 3600, batch_size: int = 500) -> int`：
- 将 `mapping`（`{短码: 长链接}`）通过 `Pipeline(transaction=False)` 按 `batch_size` 分批写入 Redis（Key 格式为 `short:url:{code}`，每条设置 `ttl_sec` 秒过期）；
- 返回总共成功写入的条数。

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **`String`**：`INCR short:clicks:abc123`；
2. **`ZSet`**：`ZINCRBY rank:posts:likes 1 post:101` + `ZREVRANGE rank:posts:likes 0 19 WITHSCORES`；
3. **`Hash`**：`HSET user:1001 username alice vip_level 2 points 100` + `HINCRBY user:1001 points 10`；
4. **`Set`**：`SADD follow:u1 ...` + `SINTER follow:u1 follow:u2`；
5. **`List`**：`LPUSH recent:u1 item:88` + `LTRIM recent:u1 0 9`。

#### 题 2 参考答案
1. 如果给 100 万个 Key 建 100 万个精准定时器，定时触发与轮询本身就会吃光单线程 CPU 严重拖慢业务响应；“惰性删除 + 定期抽样”在 CPU 开销与内存及时回收之间取得了极佳工程平衡。
2. **`allkeys-lfu`（最不经常使用）** 完胜！因为 `LRU` 只看“最近一次访问时间”，凌晨扫一遍 50 万冷门商品会让它们显得“刚刚被访问过”，瞬间把白天真正高频的爆款商品全挤出缓存（缓存污染）；而 `LFU` 看**访问频次**，只被扫 1 次的冷门商品频次极低，绝不会挤走每天 10 万次的爆款！

#### 题 3 参考答案
`always` 要求每一条写命令都必须同步调用操作系统 `fsync()`（强制把操作系统内存页缓存立刻刷写进物理磁盘的系统调用）等待落盘完成才能返回客户端，直接把 Redis 的内存级吞吐打回磁盘级（性能暴跌数十倍）；`everysec` 由后台线程每秒异步刷盘一次，兼顾了极高写入吞吐与“断电最多仅丢失 1 秒数据”的工程最优折中。

#### 题 4 参考答案
```text
1. ZINCRBY rank:short_links 1 s_001
2. ZREVRANGE rank:short_links 10 19 WITHSCORES   # 0-indexed：第 1 页是 0..9，第 2 页是 10..19
3. ZREM rank:short_links s_bad
```

#### 题 5 参考答案
```python
from itertools import islice
import redis


def warmup_short_links(
    r: redis.Redis,
    mapping: dict[str, str],
    ttl_sec: int = 3600,
    batch_size: int = 500,
) -> int:
    written = 0
    it = iter(mapping.items())
    while batch := list(islice(it, batch_size)):
        with r.pipeline(transaction=False) as pipe:
            for code, long_url in batch:
                pipe.set(f"short:url:{code}", long_url, ex=ttl_sec)
            results = pipe.execute()
            written += sum(1 for ok in results if ok)
    return written
```

</details>

---

### 7.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可进入下一课 **`M04-L06`（缓存设计模式与初步防坑 + 启动项目 2 短链存储原型）**：

- [ ] **跑通双 Demo**：启动本节 Redis 7，成功运行 `redis_structures_lab.py`（5 大结构 + ZSet 热榜）与 `pipeline_bench.py`（亲眼见证 Pipeline 几十倍提速）。
- [ ] **结构选型零犹豫**：能为计数器、热榜、对象缓存、去重交集与最近历史准确选出对应 Redis 数据结构，并牢记生产严禁 `KEYS *`、大 Key 用 `UNLINK`。
- [ ] **讲清内存治理与持久化**：能说清惰性/定期过期、`LRU` vs `LFU` 的差别，以及 RDB、AOF 与混合持久化的核心取舍。
- [ ] **理解 RTT 瓶颈**：能解释为什么循环发 1 万条 `SET` 很慢，以及为什么使用 `Pipeline` 必须合理分批（`500~2000` 条/批）。
