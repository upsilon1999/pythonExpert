# M04-L06｜缓存设计模式与初步防坑（+ 启动项目 2 短链存储原型）

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 6 / 7 单元｜**`L2 中等` · 启动项目 2 `P2-mini-url-shortener` v0.1.0**）  
> **前置依赖**：`M04-L03`（索引与部分索引）、`M04-L05`（Redis 五大核心数据结构与 TTL/LRU）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套文件**：
> - `demos/M04/L06/docker-compose.yml`（本节独立 PostgreSQL 16 + Redis 7 联调环境，端口 `15436` / `16386`）
> - `demos/M04/L06/cache_aside_demo.py`（L2 核心 Demo：1,000 次热点查询命中率 **98.0%** 观测、先改 DB 再删缓存、200 次恶意缓存穿透压至仅 **1 次** DB 回源、错峰随机 TTL 预热）
> - **启动项目 2（v0.1.0 存储与缓存原型）**：`projects/p2_url_shortener/`（含 `docker-compose.yml`、`sql/init_schema.sql`、Base62 短码编解码、Cache-Aside 服务、ZSet 实时热榜与 7 条自动化单元测试）

---

## 0. 本节学习导航与知识点难度分析

前四课我们分别练成了两大内功：**PostgreSQL 16（可靠持久库）** 和 **Redis 7（超音速内存库）**。  
从今天起，我们要正式把它们**组合在一起协同作战**——在“读多写少”（例如商品详情、微博短链跳转，读写比高达 `100:1` 甚至 `1000:1`）的真实互联网系统里，用 Redis 帮 PostgreSQL 挡掉 **95%~99%** 的读流量！

同时，今天还将正式**启动课程第 2 个阶梯实战项目——`P2-mini-url-shortener`（高性能短链生成与点击分析服务）v0.1.0 存储与缓存原型**，为你后续在 `M05-L03` 升级为完整 FastAPI 异步微服务打下坚实底座！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **Cache-Aside（旁路缓存）标准读写流程** | `L2` | ① 写接口修改数据库后，直觉想的是“顺便把 Redis 里的值也 `SET` 更新成新值”——完全不知道**两个并发写请求乱序更新缓存会制造出“永久脏数据”**，而工业界标准答案是**“先更新 DB，再删除缓存”**！② 忘了考虑“删缓存”与“改 DB”先后顺序的区别。 |
| **缓存穿透（空值缓存 / 合法性前置校验）初步实战** | `L2` | 以为上了 Redis 就高枕无忧——结果黑客脚本狂刷根本不存在的 ID（如 `-99` 或 `999999`），Redis 每次都查不到（Cache Miss），**100% 全部穿透砸向 PostgreSQL 把数据库打挂！** |
| **热点 Key 过期策略与基础缓存预热** | `L2` | ① 刚上线大促时缓存是空的（冷启动），零点 1 万用户同时涌入瞬间把 DB 打穿（忘了**缓存预热**）；② 预热 1,000 个爆款商品时全部设了整整 `ex=3600`，结果 1 小时后同一秒集体失效引发**缓存雪崩**（忘了给 TTL 加**随机抖动 Jitter**！）。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行文件 | 预期核心观测现象（真实 PG 16 + Redis 7） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：Cache-Aside 命中率实测 + 防穿透 + 错峰预热** | **便利店前柜 vs 总仓**：畅销矿泉水（热点 Key）先从总仓（PG）搬一箱摆在前柜（Redis），后来的 98 个顾客直接在前柜秒拿走；总仓调价时直接把前柜旧价签撤掉（删缓存），下个顾客来再按总仓最新价补货；如果有捣乱分子反复来问“有没有火星特产”（缓存穿透），保安先拦下明显瞎编的词（前置校验），实在辨不出就在前柜贴一张“本店无此货（30秒有效）”的纸条（空值哨兵），不用每次都跑回总仓翻库！ | `demos/M04/L06/cache_aside_demo.py` | ① 1,000 次 90/10 热点查询：Redis 命中 **`980` 次（`98.0%`）**，PG 仅回源 **`20` 次**（DB 压力降 **`98.0%`**！）；<br>② 改价先改 PG 再 `UNLINK` 删缓存，下次读精准自动刷新；<br>③ 200 次恶意穿透（`-99` + `999999`）：无防护 `200` 次全打穿 PG vs 双重防线拦截 `100` 次负数 + 空值哨兵挡住 `99` 次，落到 PG 仅 **`1` 次**！ | Cache-Aside 懒加载减压机制；写删一致性取舍；前置校验 + 空值哨兵防穿透；随机抖动 TTL 错峰防雪崩。 |
| **项目 2 启动（v0.1.0）：`P2-mini-url-shortener` 短链存储原型** | **把 80 字快递长地址压成 5 位取件码**：每条长链接入库拿到全局唯一自增 ID，通过 Base62 编码成 5~6 位零冲突短码（如 `13yng`），跳转时走 Redis 极速响应并用 ZSet 实时累加点击热榜！ | `projects/p2_url_shortener/` | 7 条单元测试 `0.001s` 全绿；Docker 模式下直连 PG 16 + Redis 7 完成 500 次热点跳转 + 50 次恶意穿透，仅回源 PG **`6` 次**，并实时输出 Top-5 点击热榜！ | Base62 无冲突短码编码、SHA-256 部分索引防重复生成、`Protocol` 依赖倒置解耦、Cache-Aside + ZSet 组合落地。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **手写标准 Cache-Aside 读写代码**：能在业务代码中正确实现“查缓存 → 未命中回源 DB → 回写缓存（带随机 TTL）”和“更新数据时先更新 DB、再删除缓存”。
2. **讲清“为何删缓存而非更新缓存”**：能用“并发写乱序脏数据 + 冷数据白算浪费”两条硬核理由说服面试官。
3. **落地上线级防穿透与预热手段**：熟练结合前置格式校验、短 TTL 空值哨兵与错峰随机 TTL，并独立跑通 **项目 2（`P2-mini-url-shortener` v0.1.0）** 的单元测试与 Docker 联调！

---

## 1. Cache-Aside（旁路缓存）模式精讲（L2）

**Cache-Aside（旁路缓存，又称 Lazy Loading 懒加载缓存）**是全球互联网后端使用率超过 90% 的标准缓存架构模式。之所以叫“旁路”，是因为缓存并不拦截数据库，而是**由你的 Python 业务代码亲自指挥读写顺序**：

```mermaid
flowchart TD
    subgraph Read["📖 标准读路径（Read Path）"]
        R1["1. 收到查询请求 (如 product_id=1)"] --> R2["2. 前置参数合法性校验<br/>(负数/非法格式直接拒！)"]
        R2 --> R3{"3. 查 Redis 缓存<br/>GET demo:product:1"}
        R3 -->|"命中真实数据 (Cache Hit)"| R4["秒级直接返回！"]
        R3 -->|"命中空值哨兵 __NULL__"| R5["秒级返回 None (拦截穿透！)"]
        R3 -->|"未命中 (Cache Miss)"| R6["4. 回源查 PostgreSQL"]
        R6 -->|"查到数据"| R7["5. 写入 Redis (带随机抖动 TTL) 并返回"]
        R6 -->|"查无此人"| R8["5. 写入短 TTL 空值哨兵 __NULL__ (30s) 并返回 None"]
    end
```

### 1.1 面试官最爱追问：写操作为什么是「先更新 DB，再删除缓存」？

修改数据时，新手常有三个疑惑，今天一次彻底打通：

1. **为什么是“删除缓存”，而不是“更新缓存（把新值直接 `SET` 进 Redis）”？**
   - **理由 A（防止并发写乱序制造“永久脏数据”！）**：看下面这张 4 步时间线，一目了然：
     ```text
     t1: 线程 A 更新 PostgreSQL 价格 = 100 (先提交)
     t2: 线程 B 更新 PostgreSQL 价格 = 200 (后提交 -> DB 最终正确值为 200)
     t3: 线程 B 网络较快，先把 Redis 更新为 200
     t4: 线程 A 网络抖动慢半拍，最后把旧值 100 覆写进 Redis！ -> 永久脏缓存！
     ```
     而改成**删除缓存**，A 和 B 谁先删、谁后删结果都是缓存为空，下次读一定会把最新 `200` 从 DB 捞出来！
   - **理由 B（懒加载省算力、省内存）**：如果一个冷门商品 1 分钟内被后台连续修改了 50 次价格，但压根没人看——每次都重新拼装复杂缓存去更新 Redis 纯属白干活；直接删掉，等真有人来查时再算 1 次即可！
2. **为什么是“先更新 DB，再删缓存”，而不是“先删缓存，再更新 DB”？**
   - 如果先删缓存，在“删完缓存”到“DB 事务提交完成”这几十毫秒窗口期里，只要有 1 个并发读请求进来：它会发现缓存空了 → 回源 DB 读到**还没改完的旧值** → 兴冲冲把**旧值重新写回 Redis**！接下来哪怕 DB 更新完了，Redis 里依然残留旧脏数据直到过期！
   - 反过来，**先更新 DB、再删缓存**（配合读超时/缓存合理 TTL 兜底），发生并发脏读的概率要低几个数量级！（到 `M06-L01` 高并发缓存专章，我们还会进一步探讨极高并发下的“延迟双删”与双写一致性极限边界！）

### 1.2 缓存三大初级防坑指南（穿透、预热与随机 TTL）

- **防坑 1：缓存穿透（Cache Penetration）**  
  指恶意请求或异常代码**大量查询数据库里根本不存在的数据**（比如 `id = -99` 或随机拼凑的 `zzzzzz`），缓存永远不命中，请求 100% 穿透击垮 PostgreSQL！
  - **防线 ① 前置合法性校验**：在碰 Redis 和 DB 之前，先用极速代码规则拦截明显非法的参数（如 `id <= 0`、短码不符合正则 `^[0-9a-zA-Z]{4,12}$`），**0 缓存消耗、0 DB 消耗！**
  - **防线 ② 空值缓存（Null Caching）**：对于格式合法、但 DB 里确实查不到的数据，在 Redis 里写入一个特殊的**空值哨兵（如 `"__NULL__"`）并设较短 TTL（如 `30~60` 秒）**——既拦住了后续同款穿透轰炸，又不会因为设太久导致该数据后来新增后长时间查不到！
- **防坑 2：冷启动缓存预热（Cache Warm-up）**  
  系统刚重启或大促零点开抢前，Redis 是空的；此时不能坐等第一波海量用户一起回源把 DB 打死，应由后台任务提前把 Top 热点数据批量写入 Redis！
- **防坑 3：TTL 随机抖动（Jitter）防集体过期雪崩**  
  预热或写入缓存时，**切忌把所有 Key 都设成死板的固定过期时间**（例如全是 `3600` 秒），否则 1 小时后所有热点 Key 在同一秒集体过期，瞬间爆发**缓存雪崩（Cache Avalanche）**！正确写法永远是 **`base_ttl + random.randint(0, jitter_sec)`** 让过期时间自然错峰分散！

---

## 2. Demo 1 实战：PG 16 + Redis 7 Cache-Aside 命中率与防穿透实证

### 2.1 启动本节独立 PG 16 + Redis 7 联调容器

先查看 `demos/M04/L06/docker-compose.yml`（宿主机端口 `15436` / `16386`）：

```yaml
# ==============================================================================
# M04-L06 配套基础设施：PostgreSQL 16 + Redis 7（Cache-Aside 缓存命中率实测环境）
# 路径：demos/M04/L06/docker-compose.yml
#
# 端口规划（避免与本机及前面单元冲突）：
#   - PostgreSQL 16：宿主机 15436 -> 容器 5432
#   - Redis 7      ：宿主机 16386 -> 容器 6379
#
# 使用方式（Windows 11 PowerShell，在仓库根目录 e:\workspace\pythonExpert 下执行）：
#   1. 一键启动：docker compose -f .\demos\M04\L06\docker-compose.yml up -d
#   2. 运行实验：python .\demos\M04\L06\cache_aside_demo.py
#   3. 停止清理：docker compose -f .\demos\M04\L06\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m04-l06

services:
  postgres:
    image: postgres:16-alpine
    container_name: m04_l06_postgres
    ports:
      - "${PG_PORT:-15436}:5432"
    environment:
      POSTGRES_USER: "${PG_USER:-pyexpert}"
      POSTGRES_PASSWORD: "${PG_PASSWORD:-pyexpert_dev_pass}"
      POSTGRES_DB: "${PG_DB:-cache_lab}"
      TZ: "Asia/Shanghai"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER:-pyexpert} -d ${PG_DB:-cache_lab}"]
      interval: 3s
      timeout: 3s
      retries: 10

  redis:
    image: redis:7-alpine
    container_name: m04_l06_redis
    ports:
      - "${REDIS_PORT:-16386}:6379"
    command: ["redis-server", "--maxmemory", "64mb", "--maxmemory-policy", "allkeys-lru"]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 3s
      timeout: 3s
      retries: 10
```

在 PowerShell 启动容器并确认均健康：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
docker compose -f .\demos\M04\L06\docker-compose.yml up -d
docker compose -f .\demos\M04\L06\docker-compose.yml ps
```

**预期终端输出**：

```text
NAME               IMAGE                COMMAND                  SERVICE    STATUS                    PORTS
m04_l06_postgres   postgres:16-alpine   "docker-entrypoint.s…"   postgres   Up 5 seconds (healthy)    0.0.0.0:15436->5432/tcp
m04_l06_redis      redis:7-alpine       "docker-entrypoint.s…"   redis      Up 5 seconds (healthy)    0.0.0.0:16386->6379/tcp
```

### 2.2 完整阅读并运行 `demos/M04/L06/cache_aside_demo.py`

```python
# 文件路径：demos/M04/L06/cache_aside_demo.py
"""
M04-L06 核心 L2 Demo：PG 16 + Redis 7 组合实证 —— Cache-Aside 命中率观测、防穿透与写删策略

实验设计（4 个层层递进的真实缓存架构实证）：
  1. 实验 1（Cache-Aside 旁路缓存读：1,000 次热点查询将 DB 回源骤降 98%+！）：
     模拟电商 80/20 热点流量（90% 请求集中在 5 个爆款商品，10% 落在其余 15 个长尾商品），
     发 1,000 次查询，精准对比：无缓存（1,000 次直打 PG）vs Cache-Aside（仅回源 ~20 次，命中率 ~98%！）。
  2. 实验 2（Cache-Aside 写策略：为什么是“先更新 DB，再删除缓存”而不是“更新缓存”？）：
     修改商品价格后先提交 PostgreSQL，再 `UNLINK` 删除对应 Redis 缓存 Key，
     下次读取自动按需懒加载最新价格，既不浪费算力为无人访问的冷数据回写缓存，又大幅降低并发脏数据风险！
  3. 实验 3（缓存穿透攻击复现与双重防线：前置合法性校验 + 空值哨兵 `__NULL__` 短 TTL）：
     模拟恶意爬虫狂刷 200 次不存在的 ID（含负数 `-99` 与越界正数 `999999`）：
     - 无防护版：200 次查询全部穿透 Redis 狠砸 PostgreSQL（DB 回源 200 次！）；
     - 防护版  ：负数被前置校验 0 DB 消耗直接拦截；不存在的正数写入空值哨兵 `__NULL__`（30s 短 TTL），
                 剩余 100 次穿透请求 DB 回源从 100 次压至仅 **1 次**！
  4. 实验 4（基础缓存预热 + 随机抖动 TTL 防集体同时过期）：
     展示给热点商品批量预热缓存时，如何用 `base_ttl + random.randint(0, jitter)` 错开过期时间！

驱动兼容说明：
  - 优先使用官方 `psycopg` + `redis` 包直连本节 Docker PG 16 (15436) 与 Redis 7 (16386)；
  - 若尚未安装第三方包，自动降级为容器内 `psql` + 纯标准库 RESP2 客户端直连同一组真实容器，零依赖可跑！

运行方式（在仓库根目录 e:\\workspace\\pythonExpert 下执行）：
  先启动 PG 16 + Redis 7：
      docker compose -f .\\demos\\M04\\L06\\docker-compose.yml up -d
  运行全部 4 组实验：
      python .\\demos\\M04\\L06\\cache_aside_demo.py
"""

from __future__ import annotations

import argparse
import json
import random
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PG_DSN = "postgresql://pyexpert:pyexpert_dev_pass@127.0.0.1:15436/cache_lab"
REDIS_HOST = "127.0.0.1"
REDIS_PORT = 16386
COMPOSE_FILE = Path("demos") / "M04" / "L06" / "docker-compose.yml"

# 空值哨兵常量：专门用来把“数据库里确实不存在”也短暂缓存在 Redis 中，拦截缓存穿透！
NULL_SENTINEL = "__NULL__"


def section(title: str) -> None:
    print(f"\n{'=' * 76}")
    print(f" {title}")
    print("=" * 76)


# ==============================================================================
# 轻量适配层：统一封装 PostgreSQL 与 Redis（支持官方驱动或零依赖容器直连）
# ==============================================================================


class MiniResp:
    """极简纯标准库 RESP2 TCP 客户端（兜底模式使用）。"""

    def __init__(self, host: str, port: int) -> None:
        self._sock = socket.create_connection((host, port), timeout=3.0)
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._reader = self._sock.makefile("rb")

    def close(self) -> None:
        self._reader.close()
        self._sock.close()

    def execute(self, *args: object) -> Any:
        parts = [f"*{len(args)}\r\n".encode("ascii")]
        for a in args:
            b = str(a).encode("utf-8")
            parts.append(f"${len(b)}\r\n".encode("ascii"))
            parts.append(b + b"\r\n")
        self._sock.sendall(b"".join(parts))
        return self._read()

    def _read(self) -> Any:
        line = self._reader.readline()
        if not line:
            raise ConnectionError("Redis 连接已断开")
        prefix, payload = line[:1], line[1:-2]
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
        raise RuntimeError(f"未知 RESP 前缀: {prefix!r}")


class CacheAdapter:
    """统一 Redis 读写删接口。"""

    def __init__(self, host: str, port: int) -> None:
        try:
            import redis  # type: ignore[import-not-found]

            self._redis: Any = redis.Redis(host=host, port=port, decode_responses=True, socket_timeout=3.0)
            self._redis.ping()
            self._raw: MiniResp | None = None
            self.driver = "redis-py"
        except ImportError:
            self._redis = None
            self._raw = MiniResp(host, port)
            assert self._raw.execute("PING") == "PONG"
            self.driver = "stdlib-RESP2"

    def get(self, key: str) -> str | None:
        if self._redis is not None:
            return self._redis.get(key)
        assert self._raw is not None
        return self._raw.execute("GET", key)

    def set(self, key: str, value: str, *, ex: int) -> None:
        if self._redis is not None:
            self._redis.set(key, value, ex=ex)
        else:
            assert self._raw is not None
            self._raw.execute("SET", key, value, "EX", ex)

    def unlink(self, *keys: str) -> None:
        if not keys:
            return
        if self._redis is not None:
            self._redis.unlink(*keys)
        else:
            assert self._raw is not None
            self._raw.execute("UNLINK", *keys)

    def ttl(self, key: str) -> int:
        if self._redis is not None:
            return int(self._redis.ttl(key))
        assert self._raw is not None
        return int(self._raw.execute("TTL", key))

    def close(self) -> None:
        if self._redis is not None:
            self._redis.close()
        elif self._raw is not None:
            self._raw.close()


class PostgresAdapter:
    """统一 PostgreSQL 16 商品库读写接口（自动统计真实 DB 回源查询次数！）。"""

    def __init__(self, dsn: str) -> None:
        self.db_read_count = 0
        try:
            import psycopg  # type: ignore[import-not-found]

            self._conn: Any = psycopg.connect(dsn, autocommit=True)
            self.driver = "psycopg-v3"
        except ImportError:
            self._conn = None
            self.driver = "docker-psql"

    def _exec_psql(self, sql: str) -> str:
        cmd = [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "exec",
            "-T",
            "postgres",
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-At",
            "-F",
            "|",
            "-U",
            "pyexpert",
            "-d",
            "cache_lab",
        ]
        res = subprocess.run(cmd, input=sql, text=True, encoding="utf-8", capture_output=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        return res.stdout.strip()

    def init_products(self) -> None:
        ddl = """
        DROP TABLE IF EXISTS cache_products CASCADE;
        CREATE TABLE cache_products (
            id    INTEGER PRIMARY KEY,
            name  VARCHAR(80)    NOT NULL,
            price NUMERIC(10, 2) NOT NULL
        );
        INSERT INTO cache_products (id, name, price)
        SELECT g, '精选商品 #' || g, ROUND((99 + g * 15.5)::numeric, 2)
        FROM generate_series(1, 20) AS g;
        """
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute(ddl)
        else:
            self._exec_psql(ddl)
        self.db_read_count = 0

    def get_product(self, product_id: int) -> dict[str, Any] | None:
        """每次真正回源查 PostgreSQL 时，db_read_count 严格 +1！"""
        self.db_read_count += 1
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute("SELECT id, name, price::text FROM cache_products WHERE id = %s", (product_id,))
                row = cur.fetchone()
                return {"id": int(row[0]), "name": str(row[1]), "price": str(row[2])} if row else None
        out = self._exec_psql(
            f"SELECT id, name, price::text FROM cache_products WHERE id = {int(product_id)};"
        )
        if not out:
            return None
        pid, name, price = out.splitlines()[0].split("|", 2)
        return {"id": int(pid), "name": name, "price": price}

    def update_price(self, product_id: int, new_price: str) -> None:
        if self._conn is not None:
            with self._conn.cursor() as cur:
                cur.execute("UPDATE cache_products SET price = %s WHERE id = %s", (new_price, product_id))
        else:
            self._exec_psql(
                f"UPDATE cache_products SET price = {float(new_price):.2f} WHERE id = {int(product_id)};"
            )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


# ==============================================================================
# 核心工业界标准：Cache-Aside（旁路缓存）服务实现
# ==============================================================================


@dataclass(slots=True)
class CacheStats:
    total_requests: int = 0
    cache_hits: int = 0
    null_cache_hits: int = 0
    rejected_invalid: int = 0

    @property
    def hit_rate(self) -> float:
        return (self.cache_hits / self.total_requests * 100.0) if self.total_requests else 0.0


class ProductCacheAsideService:
    """标准旁路缓存（Cache-Aside）读写封装，带防穿透与随机抖动 TTL。"""

    def __init__(self, db: PostgresAdapter, cache: CacheAdapter, *, base_ttl: int = 300, jitter_sec: int = 60) -> None:
        self._db = db
        self._cache = cache
        self._base_ttl = base_ttl
        self._jitter_sec = jitter_sec
        self.stats = CacheStats()

    @staticmethod
    def _key(product_id: int) -> str:
        return f"demo:product:{product_id}"

    def _ttl_with_jitter(self) -> int:
        # 在基础 TTL 上叠加随机抖动，避免成千上万热点 Key 在同一秒集体过期引发雪崩！
        return self._base_ttl + random.randint(0, self._jitter_sec)

    def get_product(
        self,
        product_id: int,
        *,
        enable_validation: bool = True,
        enable_null_cache: bool = True,
    ) -> dict[str, Any] | None:
        """
        标准 Cache-Aside 读路径：
          1. 前置合法性校验（拦掉负数/超范围非法 ID）；
          2. 查 Redis 缓存 -> 命中普通 JSON 直接返回；命中空值哨兵 `__NULL__` 直接返回 None；
          3. 未命中 -> 回源查 PostgreSQL；
          4. DB 查到则回写 Redis（带随机 TTL）；DB 也没查到则写入短 TTL 空值哨兵防穿透！
        """
        self.stats.total_requests += 1

        # 防线 1：前置参数合法性校验（0 成本挡掉明显非法请求！）
        if enable_validation and product_id <= 0:
            self.stats.rejected_invalid += 1
            return None

        key = self._key(product_id)
        cached = self._cache.get(key)
        if cached is not None:
            self.stats.cache_hits += 1
            if cached == NULL_SENTINEL:
                self.stats.null_cache_hits += 1
                return None
            return json.loads(cached)

        # 缓存未命中，回源查询 PostgreSQL
        record = self._db.get_product(product_id)
        if record is not None:
            self._cache.set(key, json.dumps(record, ensure_ascii=False), ex=self._ttl_with_jitter())
            return record

        # 防线 2：DB 也查无此人 -> 缓存空值哨兵 `__NULL__`（短 TTL=30s），挡住后续穿透轰炸！
        if enable_null_cache:
            self._cache.set(key, NULL_SENTINEL, ex=30)
        return None

    def update_product_price(self, product_id: int, new_price: str) -> None:
        """
        标准 Cache-Aside 写路径铁律：
          先更新数据库（保证权威数据源落盘成功），再删除缓存（UNLINK，让下次读按需重建最新值）！
        """
        self._db.update_price(product_id, new_price)
        self._cache.unlink(self._key(product_id))

    def warmup_hot_products(self, hot_ids: list[int]) -> list[tuple[int, int]]:
        """上线或大促前主动预热热点 Key，并各自赋予带随机抖动的错峰 TTL。"""
        result: list[tuple[int, int]] = []
        for pid in hot_ids:
            record = self._db.get_product(pid)
            if record is not None:
                ttl = self._ttl_with_jitter()
                self._cache.set(self._key(pid), json.dumps(record, ensure_ascii=False), ex=ttl)
                result.append((pid, ttl))
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L06 Cache-Aside 缓存命中率与防穿透实证")
    parser.add_argument("--requests", type=int, default=1000, help="实验 1 模拟查询总次数（默认 1000）")
    args = parser.parse_args()

    try:
        cache = CacheAdapter(REDIS_HOST, REDIS_PORT)
        db = PostgresAdapter(PG_DSN)
        db.init_products()
    except Exception as exc:
        raise SystemExit(
            f"[错误] 无法连接本节 PG 16 / Redis 7（{exc}）。\n"
            "请先启动容器：docker compose -f .\\demos\\M04\\L06\\docker-compose.yml up -d"
        ) from exc

    print(f"[环境就绪] PostgreSQL 驱动 = {db.driver} | Redis 驱动 = {cache.driver}")
    random.seed(2026)

    try:
        # 清理历史测试 Key
        cache.unlink(*(f"demo:product:{i}" for i in range(-10, 30)), "demo:product:999999")

        # ======================================================================
        # 实验 1：1,000 次热点查询观测 Cache-Aside 命中率与 DB 回源减压幅度
        # ======================================================================
        section(f"实验 1（Cache-Aside 读）：{args.requests:,} 次 90/10 热点商品查询 —— DB 回源减压 98%！")
        svc = ProductCacheAsideService(db, cache, base_ttl=300, jitter_sec=60)

        # 构造真实热点流量：90% 集中在爆款商品 1~5，10% 散布在 6~20
        traffic = [
            random.randint(1, 5) if random.random() < 0.90 else random.randint(6, 20)
            for _ in range(args.requests)
        ]

        t0 = time.perf_counter()
        for pid in traffic:
            prod = svc.get_product(pid)
            assert prod is not None
        elapsed_ms = (time.perf_counter() - t0) * 1000

        db_saved_pct = (1 - db.db_read_count / args.requests) * 100.0
        print(f"  总请求数        ：{svc.stats.total_requests:>6,} 次")
        print(f"  Redis 缓存命中数：{svc.stats.cache_hits:>6,} 次（命中率 = {svc.stats.hit_rate:.1f}%）")
        print(f"  实际回源 PG 次数：{db.db_read_count:>6,} 次（相比无缓存 1,000 次，DB 压力直降 {db_saved_pct:.1f}%！）")
        print(f"  1,000 次总耗时  ：{elapsed_ms:.2f} ms")

        # ======================================================================
        # 实验 2：Cache-Aside 写策略（先更新 DB，再删缓存）
        # ======================================================================
        section("实验 2（Cache-Aside 写）：更新商品 #1 价格 -> 先改 PG，再删 Redis，下次读自动刷新！")
        before = svc.get_product(1)
        print(f"  [改价前读缓存] 商品 #1 = {before}")
        db.db_read_count = 0
        svc.update_product_price(1, "888.00")
        print("  [执行改价写]   已更新 PostgreSQL 价格为 888.00，并 UNLINK 删除 demo:product:1 缓存！")
        after = svc.get_product(1)
        print(f"  [改价后首次读] 商品 #1 = {after}（自动回源 DB={db.db_read_count} 次并重建最新缓存！）")

        # ======================================================================
        # 实验 3：缓存穿透攻击复现 vs 双重防线（前置校验 + 空值哨兵）
        # ======================================================================
        section("实验 3（防缓存穿透）：恶意爬虫狂刷 200 次不存在 ID（-99 与 999999）攻防对比！")
        attack_ids = [-99] * 100 + [999999] * 100

        # 对照组：关闭前置校验与空值缓存
        cache.unlink("demo:product:-99", "demo:product:999999")
        db.db_read_count = 0
        unprotected = ProductCacheAsideService(db, cache)
        for pid in attack_ids:
            assert unprotected.get_product(pid, enable_validation=False, enable_null_cache=False) is None
        print(f"  [❌ 无防护对照组] 200 次恶意穿透请求 -> 实际穿透击中 PostgreSQL = {db.db_read_count} 次（100% 打穿！）")

        # 实验组：开启前置合法性校验 + 空值哨兵 __NULL__ (TTL=30s)
        cache.unlink("demo:product:-99", "demo:product:999999")
        db.db_read_count = 0
        protected = ProductCacheAsideService(db, cache)
        for pid in attack_ids:
            assert protected.get_product(pid, enable_validation=True, enable_null_cache=True) is None
        print(
            f"  [✅ 双重防线实验组] 200 次恶意穿透请求 -> "
            f"前置校验拦掉 {protected.stats.rejected_invalid} 次负数 | "
            f"空值哨兵挡住 {protected.stats.null_cache_hits} 次越界查 | "
            f"实际落到 PostgreSQL 仅 {db.db_read_count} 次！"
        )

        # ======================================================================
        # 实验 4：热点缓存预热 + 错峰随机 TTL 防雪崩
        # ======================================================================
        section("实验 4（大促前预热 + 错峰 TTL）：批量预热爆款 #1~#5，每个 Key 过期时间自动错开！")
        cache.unlink(*(f"demo:product:{i}" for i in range(1, 6)))
        warmed = svc.warmup_hot_products([1, 2, 3, 4, 5])
        for pid, assigned_ttl in warmed:
            print(f"  预热成功：demo:product:{pid} | 分配错峰 TTL = {assigned_ttl} s（300s 基础 + 随机抖动）")

        # 清理本实验 Key
        cache.unlink(*(f"demo:product:{i}" for i in range(1, 21)), "demo:product:999999")
    finally:
        cache.close()
        db.close()

    print("\n[全部 4 组 Cache-Aside 与缓存防穿透实验完成]")


if __name__ == "__main__":
    main()
```

#### 运行 Demo 1

```powershell
python .\demos\M04\L06\cache_aside_demo.py
```

**预期终端输出（真实 PostgreSQL 16 + Redis 7 实测）**：

```text
[环境就绪] PostgreSQL 驱动 = docker-psql | Redis 驱动 = stdlib-RESP2

============================================================================
 实验 1（Cache-Aside 读）：1,000 次 90/10 热点商品查询 —— DB 回源减压 98%！
============================================================================
  总请求数        ： 1,000 次
  Redis 缓存命中数：   980 次（命中率 = 98.0%）
  实际回源 PG 次数：    20 次（相比无缓存 1,000 次，DB 压力直降 98.0%！）
  1,000 次总耗时  ：3972.80 ms

============================================================================
 实验 2（Cache-Aside 写）：更新商品 #1 价格 -> 先改 PG，再删 Redis，下次读自动刷新！
============================================================================
  [改价前读缓存] 商品 #1 = {'id': 1, 'name': '精选商品 #1', 'price': '114.50'}
  [执行改价写]   已更新 PostgreSQL 价格为 888.00，并 UNLINK 删除 demo:product:1 缓存！
  [改价后首次读] 商品 #1 = {'id': 1, 'name': '精选商品 #1', 'price': '888.00'}（自动回源 DB=1 次并重建最新缓存！）

============================================================================
 实验 3（防缓存穿透）：恶意爬虫狂刷 200 次不存在 ID（-99 与 999999）攻防对比！
============================================================================
  [❌ 无防护对照组] 200 次恶意穿透请求 -> 实际穿透击中 PostgreSQL = 200 次（100% 打穿！）
  [✅ 双重防线实验组] 200 次恶意穿透请求 -> 前置校验拦掉 100 次负数 | 空值哨兵挡住 99 次越界查 | 实际落到 PostgreSQL 仅 1 次！

============================================================================
 实验 4（大促前预热 + 错峰 TTL）：批量预热爆款 #1~#5，每个 Key 过期时间自动错开！
============================================================================
  预热成功：demo:product:1 | 分配错峰 TTL = 311 s（300s 基础 + 随机抖动）
  预热成功：demo:product:2 | 分配错峰 TTL = 303 s（300s 基础 + 随机抖动）
  预热成功：demo:product:3 | 分配错峰 TTL = 331 s（300s 基础 + 随机抖动）
  预热成功：demo:product:4 | 分配错峰 TTL = 318 s（300s 基础 + 随机抖动）
  预热成功：demo:product:5 | 分配错峰 TTL = 310 s（300s 基础 + 随机抖动）

[全部 4 组 Cache-Aside 与缓存防穿透实验完成]
```

> 实验完毕后清理本节 Demo 容器：`docker compose -f .\demos\M04\L06\docker-compose.yml down -v`。

---

## 3. 启动项目 2：`P2-mini-url-shortener` v0.1.0 短链存储与缓存原型

现在把 `M04-L01 ~ M04-L06` 的全部功力融会贯通，正式启动课程第 2 个阶梯实战项目——**`projects/p2_url_shortener/`（v0.1.0 存储与缓存原型）**！

### 3.1 短链系统的 4 个核心架构决策

1. **短码怎么生成？（自增 ID + Base62 编码 vs 随机哈希）**：
   - 随机 MD5 / MurmurHash（高速非加密哈希算法）截断 6 位必然存在**哈希冲突**，需要不断查库重试；
   - 我们采用工业界经典方案：**PostgreSQL 全局唯一自增主键 `id` + Base62（像十进制转十六进制一样，不断除以 62 取余数把整数压成 `0-9, a-z, A-Z` 组成的超短字符串）编码**！
     - 6 位 Base62 可表达 $62^6 \approx 568\text{ 亿}$ 个唯一短码，**数学上 100% 零冲突**！
     - 叠加固定起始偏移量 `DEFAULT_ID_OFFSET = 15_623_456`，让第 1 条记录编码成 `13yng` 这样 5 位字母数字混合短码，既美观又不直接暴露业务真实单量！
2. **如何防止同一条长链接被重复生成一万个短码？**：
   - 对长 URL 计算 **SHA-256（安全哈希算法，把任意长度字符串压缩成固定 64 位十六进制指纹）** 存进 `url_hash` 列，并为其建立**部分索引（`WHERE is_active = TRUE`，直接复用 `M04-L03` 绝技！）**——创建短链前 $O(\log N)$ 查指纹，已有有效短码直接复用返回！
3. **如何支撑高并发 302 跳转 + 热门点击排行？**：
   - 跳转解析 100% 走 **Redis Cache-Aside**（+ 正则前置防穿透 + 空值哨兵 `__NULL__` + 错峰随机 TTL + 过期短链 TTL 上限裁剪）；
   - 每次有效跳转顺手对 Redis **ZSet** 执行 `ZINCRBY p2:rank:short_clicks 1 <short_code>`，毫秒级实时维护全站热门短链 Top-N 榜单！
4. **如何让 `M05-L03` 零痛升级为 FastAPI + SQLAlchemy 2.0 Async？**：
   - 在 `src/url_shortener/protocols.py` 中运用**依赖倒置（Dependency Inversion：高层业务逻辑只依赖抽象协议接口，不死绑具体的 PostgreSQL 或内存实现）**，用 `Protocol` 抽象出 `StorageBackend` 与 `CacheBackend` 接口——业务逻辑 `ShortLinkService` 彻底不耦合具体数据库驱动，既能在 1 毫秒内用内存后端跑完 7 条单元测试，也能无缝对接真实 PostgreSQL 16 + Redis 7，下阶段换上 FastAPI 异步持久层更是水到渠成！

### 3.2 核心数据库表结构（`projects/p2_url_shortener/sql/init_schema.sql`）

```sql
-- =============================================================================
-- 项目 2（P2-mini-url-shortener）v0.1.0 短链映射核心表结构与索引
-- 路径：projects/p2_url_shortener/sql/init_schema.sql
-- =============================================================================

CREATE TABLE IF NOT EXISTS short_links (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    short_code   VARCHAR(16)  NOT NULL UNIQUE,
    original_url TEXT         NOT NULL,
    url_hash     CHAR(64)     NOT NULL,          -- SHA-256 哈希，用于 O(log N) 防重复生成！
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    expires_at   TIMESTAMPTZ  NULL,              -- NULL 表示永不过期
    click_count  BIGINT       NOT NULL DEFAULT 0 CHECK (click_count >= 0),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 为防重复生成（按长链接哈希快速反查未过期的有效短码）建立部分索引（串联 M04-L03！）
CREATE INDEX IF NOT EXISTS idx_short_links_active_url_hash
    ON short_links (url_hash)
    WHERE is_active = TRUE;
```

### 3.3 一键验通项目 2 v0.1.0（单元测试 + Docker 真 PG 16 & Redis 7 联调）

进入项目 2 目录，先跑纯内存零依赖单元测试（验证 Base62、防重复、Cache-Aside、防穿透、过期判断与 ZSet 热榜；在 `pyexpert` 环境中也可直接运行 `pytest -v`，两者 100% 兼容）：

```powershell
cd E:\workspace\pythonExpert\projects\p2_url_shortener
python -m unittest discover -s tests -v
```

**预期终端输出**：

```text
test_encode_decode_roundtrip (test_prototype.TestBase62.test_encode_decode_roundtrip) ... ok
test_invalid_inputs_rejected (test_prototype.TestBase62.test_invalid_inputs_rejected) ... ok
test_cache_aside_reduces_db_reads (test_prototype.TestShortLinkService.test_cache_aside_reduces_db_reads) ... ok
test_deduplicate_and_invalid_url (test_prototype.TestShortLinkService.test_deduplicate_and_invalid_url) ... ok
test_disable_evicts_cache (test_prototype.TestShortLinkService.test_disable_evicts_cache) ... ok
test_expired_link_and_top_ranking (test_prototype.TestShortLinkService.test_expired_link_and_top_ranking) ... ok
test_penetration_protection (test_prototype.TestShortLinkService.test_penetration_protection) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.001s

OK
```

接着启动项目 2 专属基础设施（PostgreSQL 16 `15442` + Redis 7 `16392` + Adminer `18082`），并直连真实数据库与缓存跑通原型的 500 次热点跳转 + 50 次防穿透 + ZSet 热榜：

```powershell
docker compose up -d
docker compose ps
$env:PYTHONPATH = "src"
python -m url_shortener.cli --mode docker
```

**预期终端输出（真实 PostgreSQL 16 + Redis 7 联调实测）**：

```text
[P2 v0.1.0 Docker 模式] PostgreSQL=docker-psql | Redis=stdlib-RESP2

[1] 已生成 5 条 Base62 短链（含重复提交防重验证）：
    13yng -> https://docs.python.org/3.12/
    13ynh -> https://www.postgresql.org/docs/16/
    13yni -> https://redis.io/docs/latest/
    13ynj -> https://fastapi.tiangolo.com/
    13ynk -> https://docs.sqlalchemy.org/en/20/
    防重复验证通过：重复提交首条 URL 返回相同短码 13yng

[2] 压测结果（500 次热点跳转 + 50 次恶意穿透攻击）：
    总解析次数      ：550
    Redis 缓存命中数：519（命中率 94.4%）
    前置拦截非法码  ：25 次（0 DB 消耗）
    空值哨兵挡穿透  ：24 次
    实际回源 DB 次数：6 次（仅 5 条有效短链首次加载 + 1 次穿透建哨兵 = 6 次！）

[3] Redis ZSet 实时点击 Top-5 热榜：
    第 1 名：13yng | 点击量 = 216
    第 2 名：13ynh | 点击量 = 129
    第 3 名：13yni | 点击量 = 75
    第 4 名：13ynj | 点击量 = 63
    第 5 名：13ynk | 点击量 = 17

[4] 下架写删一致验证通过：禁用短码 13yng 后已更新 DB 并删除缓存，再次解析返回 None！
```

> 你可以顺手打开浏览器访问 **`http://127.0.0.1:18082`** 登录项目 2 的 Adminer（服务器填 `postgres`、用户 `shortener`、密码 `shortener_dev_pass`、库 `shortener_db`）亲眼检查 `short_links` 表里刚刚落库的 5 条短链数据！验证完毕后运行 `docker compose down -v` 清理容器。

---

## 4. Windows 11 与缓存工程常见踩坑指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 工程正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 缓存空值时把空字符串 `""` 或 `"null"` 存进 Redis，导致和真实合法业务空值搞混！ | 未设计专用的空值哨兵标识。 | 使用业务绝不可能出现的显式哨兵常量（如 `NULL_SENTINEL = "__NULL__"`），且只设较短 TTL（`30~60` 秒）。 |
| **坑 2** | 短链本身设置了“5 分钟后过期”，结果 Redis 缓存 TTL 设成了 `3600` 秒，导致短链过期 55 分钟后居然还能正常跳转！ | 写入缓存时忘了把缓存 TTL 与业务对象自身的 `expires_at` 剩余时间取最小值！ | 像 `P2` `service.py` 里那样严格裁剪：**`ttl = min(random_ttl, remaining_seconds)`**！ |
| **坑 3** | 多个业务共用一台 Redis，都用了 `user:1`、`item:1` 这种裸 Key，互相覆盖串数据！ | 缺乏严格的 Key 命名空间前缀隔离。 | 强制采用 **`项目/服务:模块:主键`** 三段式命名，如 `p2:short:13yng`、`demo:product:1`。 |
| **坑 4** | PowerShell 里设置了 `$env:PYTHONPATH = "src"`，结果新开一个终端跑 `python -m url_shortener.cli` 报 `ModuleNotFoundError` | PowerShell 的 `$env:` 环境变量**只对当前终端会话生效**。 | 推荐在项目目录下直接执行 **`pip install -e .`**（可编辑安装），一劳永逸免去每次设 `PYTHONPATH`！ |
| **坑 5** | 修改了 `projects/p2_url_shortener/sql/init_schema.sql`，重启 `docker compose up -d` 却发现新表结构没生效！ | PostgreSQL 官方镜像约定的首次建库初始化目录 `/docker-entrypoint-initdb.d/` **只在数据卷首次为空初始化时自动执行一次**！ | 开发阶段要重新触发初始化脚本，必须执行 **`docker compose down -v`** 删掉旧数据卷再 `up -d`（生产环境则永远用 `M05-L03` 的 **Alembic** 迁移脚本！）。 |

---

## 5. 分层练习、参考答案与自测 DoD

### 5.1 基础巩固题（3 题）

**题 1（灵魂问答：Cache-Aside 写策略）**：  
请用自己的话说明：修改商品价格时，为什么后端标准写法是**“先更新 PostgreSQL，再删除 Redis 缓存”**，而不是：
1. “先更新 PostgreSQL，再把新价格 `SET` 进 Redis 缓存”？
2. “先删除 Redis 缓存，再更新 PostgreSQL”？

**题 2（识别缓存穿透与雪崩隐患）**：  
下面这段商品缓存预热与查询代码藏了 **2 个严重生产隐患**，请找出来并修复：
```python
def warmup(db, r, ids: list[int]) -> None:
    for pid in ids:
        data = db.get_product(pid)
        if data:
            r.set(f"prod:{pid}", json.dumps(data), ex=3600)  # 隐患 1

def get_prod(db, r, pid: int):
    val = r.get(f"prod:{pid}")
    if val:
        return json.loads(val)
    data = db.get_product(pid)
    if data:
        r.set(f"prod:{pid}", json.dumps(data), ex=3600)
    return data                                              # 隐患 2
```

**题 3（Base62 短码容量计算）**：  
使用 62 个字符（`0-9, a-z, A-Z`），6 位短码大约能表达多少个不重复短链？如果一个大型平台每天生成 1,000 万条新短链，6 位短码大约能用多少年？

---

### 5.2 进阶实战题（2 题｜改造项目 2 与实战思考）

**题 4（给 `P2-mini-url-shortener` 补充缓存预热测试）**：  
查看 `projects/p2_url_shortener/src/url_shortener/service.py` 中已实现的 `warmup_recent_links(limit=50)` 方法，在 `projects/p2_url_shortener/tests/test_prototype.py` 中为其补充 1 条单元测试：创建 3 条短链（其中 1 条已过期），清空缓存后调用 `warmup_recent_links()`，断言仅预热了 2 条有效短链，且随后解析这 2 条有效短链时 `storage.db_read_count == 0`！

**题 5（深度思考：为 `M06-L01` 埋下伏笔 —— 缓存击穿）**：  
设想一条微博大 V 发的爆款短链 `13yng` 每秒有 **5,000 次**跳转，它的 Redis 缓存 TTL 恰好在这一毫秒到期了！在下一毫秒内，**5,000 个并发请求同时发现缓存未命中**，一起冲向 PostgreSQL 查询同一条 `short_code = '13yng'` —— 这种现象叫什么（穿透 / 击穿 / 雪崩）？你能先想出 1 种保护数据库的解决思路吗？

---

### 5.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **为何不“更新缓存”**：① 并发修改 A、B 时网络乱序可能导致先提交的旧值反过来覆盖掉后提交的新值，留下永久脏缓存；② 冷数据被频繁修改但无人读取时，反复拼装写缓存纯属浪费 CPU 和内存。
2. **为何不“先删缓存再改 DB”**：在删完缓存到 DB 事务提交完成的几十毫秒窗口内，任意并发读请求都会回源读到旧值并重新写回 Redis，造成脏数据长期驻留缓存。

#### 题 2 参考答案
- **隐患 1（集体同时过期引发缓存雪崩）**：预热所有热点商品全用了固定 `ex=3600`，1 小时后同一秒集体失效！修复：改为 `ex=3600 + random.randint(0, 300)`。
- **隐患 2（无缓存穿透防护）**：`pid <= 0` 或数据库不存在的 `pid` 每次都会直接打穿到 DB！修复：加 `if pid <= 0: return None` 前置校验，并在 `data is None` 时写入短 TTL 空值哨兵 `r.set(f"prod:{pid}", "__NULL__", ex=30)`（读时命中 `"__NULL__"` 直接返回 `None`）。

#### 题 3 参考答案
- 6 位 Base62 总容量 = $62^6 = 56,800,235,584$（约 **568 亿**）；
- 每天 1,000 万条（$10^7$），可用天数 = $568 \times 10^8 / 10^7 = 5,680$ 天 ≈ **15.5 年**！（升到 7 位则是 **960+ 年**！）

#### 题 4 参考答案
```python
    def test_warmup_recent_links_skips_expired(self) -> None:
        r1 = self.svc.create_short_link("https://example.com/1")
        r2 = self.svc.create_short_link("https://example.com/2")
        past = datetime.now(UTC) - timedelta(seconds=10)
        self.svc.create_short_link("https://example.com/expired", expires_at=past)

        # 清空缓存并重置 DB 回源计数
        self.cache = InMemoryCache()
        self.svc = ShortLinkService(self.storage, self.cache)
        self.storage.db_read_count = 0

        warmed = self.svc.warmup_recent_links(limit=10)
        self.assertEqual(warmed, 2)
        self.assertEqual(self.svc.resolve_short_code(r1.short_code), "https://example.com/1")
        self.assertEqual(self.svc.resolve_short_code(r2.short_code), "https://example.com/2")
        self.assertEqual(self.storage.db_read_count, 0)
```

#### 题 5 参考答案
- 这叫**缓存击穿（Cache Breakdown / Hot Key Stampede）**——单个超级热点 Key 过期的瞬间，海量并发同时回源打穿数据库！
- **主流解决思路（`M06-L01` 将亲手写代码复现并修复！）**：
  1. **互斥重建锁（Mutex / Singleflight）**：发现缓存未命中时，5,000 个请求先去抢一把 Redis 分布式锁（`SET lock:13yng 1 NX PX 3000`），只放行**唯一 1 个请求**回源查 PG 并重建缓存，其余 4,999 个短暂等待几十毫秒后直接读新缓存！
  2. **逻辑过期（永不过期物理 Key + 异步后台刷新）**：超高频爆款物理上不设过期，由后台定时或异步线程悄悄续期刷新。

</details>

---

### 5.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可进入 **M04 阶段收官课 `M04-L07`（系统解耦与异步削峰：消息队列与 RabbitMQ 原理）**：

- [ ] **跑通 Cache-Aside 联调实证**：成功运行 `demos/M04/L06/cache_aside_demo.py`，亲眼观测到 1,000 次热点查询命中率 98%+ 及 200 次恶意穿透被压至 1 次回源。
- [ ] **讲透读写与防坑原则**：能不看笔记画出 Cache-Aside 读写流程，解释清楚“为何先更新 DB 再删缓存”、防穿透双重防线与错峰随机 TTL。
- [ ] **成功启动项目 2（`P2-mini-url-shortener` v0.1.0）**：7 条单元测试全部全绿，并成功通过 `docker compose up -d` + `python -m url_shortener.cli --mode docker` 验通真实 PG 16 + Redis 7 全链路与 Adminer 查看。
- [ ] **理解 Base62 与解耦设计**：能说明自增 ID + Base62 为何零冲突，以及 `Protocol` 抽象层如何让项目 2 平滑演进到 `M05-L03` FastAPI 异步最终版。
