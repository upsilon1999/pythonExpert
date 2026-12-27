# M06-L05｜生产级容器化部署：多阶段 Dockerfile、Nginx 网关与 CI/CD（+ 开启 P3 MS-4！）

> **所属阶段**：M06 资深后端进阶——高并发、分布式、容器化与可观测性（第 5 / 7 单元｜**`L2 中等` · 正式开启 P3 Milestone 4 生产交付篇！**）  
> **前置依赖**：`M01-L04`（Docker 镜像/容器/Compose 基础）、`M06-L04`（P3 MS-3 v3.0.0）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ Docker Desktop + VS Code  
> **配套产出**：
> - `demos/M06/L05/`（L2 容器化与高可用实验室：对比 `Dockerfile.naive` vs `Dockerfile.multistage` 实测镜像体积从 **`1.71 GB` 瘦身至 `255 MB`（直降 85.1%）**、非 `root` 用户安全校验、Nginx 双副本 **50%/50%** 轮询负载、Gzip 压缩节省 **97.3%** 带宽，以及停机 1 节点 **0 报错无感故障转移**！）
> - `projects/p3_flash_commerce/`（**推进 P3 Milestone 4 容器化与网关版 v3.1.0**：新增生产级多阶段 `Dockerfile`、`.dockerignore`、`requirements.txt`、`deploy/nginx.conf`、`/healthz` 存活探针 & `/readyz` 就绪探针、`docker-compose.yml` 新增 `--profile prod` 一键编排 `migrate + app-1 + app-2 + nginx`，全套 **29 条测试 `9.42 s` 全绿**！）
> - `.github/workflows/ci.yml`（仓库根目录工业级 GitHub Actions 三道门禁流水线：Lint/Mypy → 真实 PG 16 & Redis 7 迁移与单测 → 多阶段镜像构建与非 root / 探活冒烟！）

---

## 0. 本节学习导航与知识点难度分析

到上一课 `M06-L04` 为止，我们的旗舰项目 **P3-flash-commerce** 已经在业务架构上具备了资深后端的水准（缓存防三灾、Redis Lua 零超卖、令牌桶限流、Outbox 断网自愈、DLX 超时关单）。

但如果你现在想把它**上线到真实的云服务器上**，立刻会撞上 4 个极其现实的生产工程拷问：
1. **“在我电脑上跑得好好的，怎么打成镜像发到服务器上动辄 1.7 GB，拉取半天不说，还用 `root` 跑、连 `.env` 密钥都被打包进镜像了？”** → 用**多阶段构建（Multi-stage Build）+ `.dockerignore` + 非 root 用户**彻底解决！
2. **“我买了一台 8 核服务器，跑 `uvicorn --reload` 怎么 CPU 永远只能用到 12.5%（1 核），而且进程崩了就彻底挂死？”** → 用 **Gunicorn Master 进程守护 + 多 Uvicorn ASGI Worker** 吃满多核并支持优雅滚动重启！
3. **“我要发布新版本或者某台机器突然宕机了，难道全站用户都要看到白屏 502 报错吗？”** → 在后端多副本前面架一层 **Nginx 反向代理与负载均衡网关**，配合 `/healthz` 与 `/readyz` 探针实现无感切流与 Gzip 带宽加速！
4. **“团队协作时怎么防止同事把没跑测试、带语法错误的代码直接合并进 `main` 分支？”** → 用 **GitHub Actions CI 流水线**给每一次提交装上自动化的代码质检门禁！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **多阶段构建（Multi-stage Build）、镜像瘦身、非 `root` 用户与 `.dockerignore`** | `L2` | ① 不理解为什么同一个 `Dockerfile` 里可以写两个 `FROM`；<br>② 习惯先写 `COPY . .` 再 `RUN pip install`，完全不知道这会让每次改 1 行代码都触发**Docker 层缓存雪崩**重新下载 2 分钟依赖；<br>③ 以为 `.gitignore` 会自动对 Docker 生效——大错特错！没有 `.dockerignore`，你本地的 `.env` 密码文件会被原封不动打包进镜像！ |
| **Uvicorn + Gunicorn 多 Worker 进程模型配置** | `L2` | ① 搞混 `Uvicorn`（异步 ASGI 服务器）和 `Gunicorn`（多进程管理器）的关系，以为选了其中一个就不能用另一个；<br>② **Windows 11 高频踩坑**：在 Windows 本地直接运行 `gunicorn` 会报 `ModuleNotFoundError: No module named 'fcntl'`，因为 `gunicorn` 强依赖 Linux/Unix 系统调用，它只在 **Linux Docker 容器**里运行！ |
| **Nginx 反向代理、负载均衡、Gzip 与 `/healthz` vs `/readyz` 探针** | `L2` | ① 把 **存活探针（`/healthz`）** 和 **就绪探针（`/readyz`）** 混为一谈，甚至在存活探针里查数据库——数据库闪断 3 秒，编排器就把全部健康的应用容器全杀掉重启引发雪崩！<br>② **隐蔽生产坑**：在多核宿主机容器里给 Nginx 写 `worker_processes auto`，结果 10 次测试请求全打到了同一台后端机器（开源 Nginx 各 Worker 独立维护轮询状态）！ |
| **GitHub Actions CI 流水线（Lint + Typecheck + Test + Docker Build）** | `L2` | 看着 YAML 里的 `on:`、`jobs:`、`services:`、`needs:`、`actions/checkout@v4` 发怵，不知道 CI 运行在 GitHub 提供的全新临时云端虚拟机（Runner）里，所以必须在 YAML 里声明装 Python、拉起 PG/Redis 服务容器与构建缓存！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点实验 | 生活类比引入 | 最小可运行实验室 | 预期核心观测现象（Windows 11 + Docker Desktop 实测） | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **实验 1（L2）：单阶段肥胖镜像 vs 多阶段瘦身安全镜像** | **盖房子 vs 拎包入住**：<br>盖房子（`builder` 阶段）需要脚手架、搅拌机、电焊枪（编译工具链与构建缓存）；但交付给业主拎包入住（`runtime` 阶段）时，你绝不会把脚手架和水泥袋留在客厅里，而是只把精装好的房间（`/opt/venv` + 业务代码）交出去，且绝不给租客发整栋大楼的万能总钥匙（非 `root` 用户）！ | `demos/M06/L05/Dockerfile.naive` vs `Dockerfile.multistage` | ① 体积对比：`naive` **`1.71 GB`** → `multistage` **`255 MB`**（直降 **85.1%**！）；<br>② 安全用户对比：`naive` 为 `uid=0(root)` → `multistage` 为 **`uid=10001(appuser)`**！ | Docker 镜像由只读分层文件系统构成；多阶段构建丢弃构建期中间层，配合 `.dockerignore` 与 `USER` 实现最小体积、极速构建缓存与最小权限安全基线。 |
| **实验 2（L2）：Nginx 双副本负载均衡、Gzip 压缩与单点宕机无感切换** | **银行大堂叫号机（Nginx）+ 双柜台（`api-1` / `api-2`）**：<br>客户永远只找门口唯一的叫号机（唯一暴露端口 `18085`），叫号机按 1 号/2 号柜台轮流派单（轮询负载均衡），把大厚文件装进真空压缩袋再递给客户（Gzip）；突然 1 号柜员临时离席（`docker compose stop api-1`），叫号机毫秒级感知并立刻把客户转给 2 号柜台，客户全程零报错！ | `demos/M06/L05/docker-compose.yml` + `nginx.conf` + `verify_lb_and_failover.py` | ① 10 次 `/whoami` 严格 50/50 分布：`{'api-1': 5, 'api-2': 5}`；<br>② `/large-json` 启用 Gzip：`25542 B → 699 B`（节省 **97.3%** 带宽），且 `Server: nginx` 隐藏版本号；<br>③ 停掉 `api-1` 后连续 8 次请求：**成功 8/8、失败 0**，前 2 次触发 `max_fails=2` 自动转移至 `api-2`，后续直连 `api-2`！ | Nginx 通过反向代理屏蔽内网拓扑，利用被动健康熔断（`max_fails`/`fail_timeout`）与 `proxy_next_upstream` 实现高可用故障转移，并借助 Gzip 显著削减公网带宽成本。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **手写生产级安全 Python 多阶段 `Dockerfile`**：正确划分 `builder`/`runtime` 阶段、排布高命中率层缓存、编写 `.dockerignore`、使用非 `root` 用户与零外置工具的 `HEALTHCHECK`。
2. **讲透 Gunicorn + UvicornWorker 进程模型与 `/healthz` vs `/readyz` 分离原则**：能准确排查容器内 Nginx 负载均衡与非幂等 `POST` 重试风险。
3. **一键跑通 P3 MS-4 容器化双副本 + Nginx 网关与 CI 流水线**：在本地通过 `docker compose --profile prod up -d --build --wait` 验通双副本轮询、停机切换、`/readyz` 探活及全套 **29 条全绿测试**！

---

## 1. 生产级 Docker 镜像工程：多阶段构建、层缓存与非 `root` 安全（L2）

在 `M01-L04` 中我们已经会用 `docker compose` 启动官方现成的 Postgres/Redis 镜像了。今天我们要从**镜像消费者**升级为**镜像生产者**——亲手把自己的 Python 后端打包成符合工业级生产安全标准的 Docker 镜像！

先扫清 4 个必懂核心术语：
- **构建上下文（Build Context）**：执行 `docker build .` 时，最后那个点 `.` 代表的目录。Docker 客户端会在真正开始构建前，把这个目录下的所有文件打包发给 Docker 引擎——如果不配 `.dockerignore`，它会把上百 MB 的缓存、测试数据甚至你本地的 `.env` 密钥一并传上去！
- **镜像层缓存（Layer Cache）**：`Dockerfile` 里的每一条 `FROM / COPY / RUN` 指令都会生成一个只读文件层。如果某一行指令及其拷贝的文件内容**完全没变**，Docker 会直接 0 秒复用上次的缓存；但**只要某一行变了，它后面的所有层缓存都会瞬间全部失效重新执行！**
- **多阶段构建（Multi-stage Build）**：在同一个 `Dockerfile` 中使用多个 `FROM ... AS <阶段名>`。前面阶段（如 `builder`）可以放心地装编译器、拉依赖、打包 wheel；最后一个阶段（如 `runtime`）从极简基础镜像重新开始，只用 `COPY --from=builder` 把最终运行所需的纯净产物挑出来带走，前面阶段的垃圾和工具链全部自动丢弃！
- **最小权限原则（Principle of Least Privilege）**：安全工程铁律——任何进程只应拥有完成其本职工作所需的最小操作系统权限。Linux 容器内默认以 **`root`（UID = 0，超级管理员）** 运行；生产镜像必须创建普通系统账号（如 `appuser`，固定 **UID/GID = 10001**，即用户编号/用户组编号）并通过 `USER appuser` 切换，哪怕未来应用代码出现远程命令执行（RCE）漏洞，攻击者也无法在容器内安装软件或篡改系统文件！

### 1.1 反面教材 vs 工业级正例：逐行解剖两份 Dockerfile

我们把对比实验放在独立的 `demos/M06/L05/` 目录中。先看一个极简但五脏俱全的探针应用：

**文件路径**：`demos/M06/L05/app.py`（完整代码，零省略）

```python
"""M06-L05 L2 实验应用：演示多阶段镜像瘦身、非 root 运行、多 Worker 与 Nginx 负载均衡。

路径：demos/M06/L05/app.py
"""

from __future__ import annotations

import getpass
import os
import socket
from typing import Any

from fastapi import FastAPI, Response, status

app = FastAPI(title="M06-L05 Container & Nginx Lab", version="1.0.0")


@app.get("/whoami")
async def whoami() -> dict[str, Any]:
    """返回当前处理请求的容器节点、进程 PID 与操作系统运行用户。"""
    return {
        "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
        "os_user": getpass.getuser(),
        "uid": os.getuid() if hasattr(os, "getuid") else -1,
    }


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """存活探针（Liveness）：零外部 I/O，只证明应用进程与事件循环活着。"""
    return {"status": "alive", "instance": os.getenv("INSTANCE_NAME", socket.gethostname())}


@app.get("/readyz")
async def readyz(response: Response) -> dict[str, str]:
    """就绪探针（Readiness）：检查服务是否准备好接收真实业务流量。"""
    is_ready = os.getenv("APP_READY", "true").lower() == "true"
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "reason": "APP_READY is false"}
    return {"status": "ready", "instance": os.getenv("INSTANCE_NAME", socket.gethostname())}


@app.get("/large-json")
async def large_json() -> dict[str, Any]:
    """返回约 20 KB 的重复结构 JSON，用于实测 Nginx Gzip 压缩带宽收益。"""
    items = [
        {
            "sku": f"GPU-RTX-5090-{i:04d}",
            "title": "限量秒杀旗舰显卡（生产级容器化高可用测试商品）",
            "price": "12999.00",
            "category": "graphics-card",
            "in_stock": True,
        }
        for i in range(150)
    ]
    return {
        "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
        "count": len(items),
        "items": items,
    }
```

配套的极简依赖清单与构建忽略清单：

**文件路径**：`demos/M06/L05/requirements.txt`

```text
fastapi>=0.115,<1.0
uvicorn[standard]>=0.32,<1.0
gunicorn>=23.0,<24.0
```

**文件路径**：`demos/M06/L05/.dockerignore`

```gitignore
# M06-L05 实验目录构建上下文忽略清单（防止无关文件与密钥打进镜像）
__pycache__/
*.py[cod]
.env
.env.*
*.log
docker-compose.yml
nginx.conf
verify_lb_and_failover.py
Dockerfile.*
```

现在来看**反面教材（90% 初学者写出的肥胖危险写法）**：

**文件路径**：`demos/M06/L05/Dockerfile.naive`

```dockerfile
# ==============================================================================
# 【反面教材】单阶段肥胖、不安全且破坏层缓存的 Naive Dockerfile
# 路径：demos/M06/L05/Dockerfile.naive
# 问题清单：
#   1. 基于完整 Debian python:3.12（含 gcc/git/大量系统库），镜像动辄 > 1.0 GB！
#   2. 先 COPY . . 再 pip install：改 1 行 app.py 就会让依赖安装层缓存彻底失效！
#   3. pip 未加 --no-cache-dir：把下载缓存白白封进镜像层！
#   4. 默认 root 用户运行：一旦应用遭 RCE 攻击，攻击者直接拿下容器 root 权限！
#   5. 单进程 Uvicorn 启动：白白浪费多核 CPU 且缺乏 Worker 崩溃守护！
# ==============================================================================
FROM python:3.12

WORKDIR /app

# 反模式：源码与依赖一起拷贝，任意修改业务代码都会重新下载安装全部依赖
COPY . .

RUN pip install -r requirements.txt

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
```

再来看**工业级多阶段构建正例**——注意看注释里的每一处工程考量：

**文件路径**：`demos/M06/L05/Dockerfile.multistage`

```dockerfile
# ==============================================================================
# 【工业级正例】多阶段构建（Multi-stage Build）瘦身 + 非 root + Gunicorn 多 Worker
# 路径：demos/M06/L05/Dockerfile.multistage
# ==============================================================================

# -------------------- Stage 1: builder（依赖编译与安装阶段）--------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# 隔离安装到独立虚拟环境 /opt/venv，便于 Stage 2 一键完整拷贝
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 先只拷贝依赖清单：只要 requirements.txt 不变，Docker 层缓存 100% 命中！
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# -------------------- Stage 2: runtime（极简生产运行阶段）----------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# 1. 创建非 root 最小权限系统用户（UID/GID 固定为 10001，符合容器安全基线）
RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --no-create-home appuser

WORKDIR /app

# 2. 仅从 builder 阶段拷贝现成的虚拟环境，不带入任何构建期缓存或编译工具
COPY --from=builder --chown=appuser:appgroup /opt/venv /opt/venv

# 3. 拷贝业务源码（高频变动层放最后，最大化复用缓存）
COPY --chown=appuser:appgroup app.py ./app.py

# 4. 切换到非 root 用户运行
USER appuser

EXPOSE 8000

# 5. 内置存活探针（直接用标准库 urllib，无需额外安装 curl 增大镜像体积与攻击面）
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)" || exit 1

# 6. Gunicorn 主进程守护 + Uvicorn ASGI Worker 多进程并发
CMD ["gunicorn", "app:app", "-k", "uvicorn.workers.UvicornWorker", "--workers", "2", "--bind", "0.0.0.0:8000", "--graceful-timeout", "30", "--access-logfile", "-"]
```

> **💡 三个资深工程细节拆解（面试高频！）**：
> 1. **为什么选 `python:3.12-slim` 而不是更小的 `python:3.12-alpine`？**
>    Alpine Linux 使用 `musl libc` 而非标准 Linux 的 `glibc`（`glibc` 与 `musl libc` 是不同 Linux 发行版用来给程序调用操作系统功能的“底层基础 C 函数库”）；Python 生态中绝大多数带 C/Rust 扩展的高性能库（如 `pydantic-core`、`asyncpg`、`argon2-cffi`、`numpy`、`cryptography`）发布的预编译 **`manylinux Wheel`（官方提前编译好、下载即装免编译的通用 Linux Python 安装包）** 都基于 `glibc`。在 Alpine 上安装往往被迫退化为现场源码编译，不仅耗时 10 倍，装完 `gcc/musl-dev` 反而比 `slim` 还大且易出隐蔽内存分配器性能问题！**Python 后端生产黄金标准就是 `python:3.12-slim`！**
> 2. **那两行 `ENV` 环境变量干嘛用的？**
>    - `PYTHONDONTWRITEBYTECODE=1`：禁止 Python 在容器只读/临时层里生成无用的 `__pycache__/*.pyc` 文件；
>    - `PYTHONUNBUFFERED=1`：强制标准输出（`stdout`/`stderr`）**不经缓冲立刻刷新**！不加这一行的话，当容器崩溃时，最后几条关键报错日志可能还卡在内存缓冲区里没打印出来，`docker logs` 一片空白！
> 3. **为什么 `HEALTHCHECK` 用 `python -c "import urllib.request..."` 而不是常见的 `curl -f`？**
>    `python:3.12-slim` 默认没有安装 `curl`！如果为了健康检查去 `apt-get install curl`，不仅平白增加十几 MB 体积，还往生产容器里塞了一个黑客拿壳后最喜欢的下载工具（增加攻击面）。直接调用 Python 自带标准库 `urllib.request`，**零新增依赖、零攻击面！**

### 1.2 实测对比：眼见为实的镜像瘦身与安全校验

在 Windows 11 PowerShell 中切换到实验目录，分别构建两个镜像并对比体积与运行用户：

```powershell
cd E:\workspace\pythonExpert\demos\M06\L05

# 1. 构建反面教材（naive）与工业级多阶段镜像（multistage）
docker build -f Dockerfile.naive -t pyexpert-m06-l05-app:naive .
docker build -f Dockerfile.multistage -t pyexpert-m06-l05-app:multistage .

# 2. 对比镜像体积
docker images pyexpert-m06-l05-app --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}"

# 3. 验证容器实际运行身份（安全基线检查）
docker run --rm --entrypoint id pyexpert-m06-l05-app:naive
docker run --rm --entrypoint id pyexpert-m06-l05-app:multistage
```

**预期终端输出（Windows 11 Docker Desktop 实测数据）**：

```text
REPOSITORY:TAG                    SIZE
pyexpert-m06-l05-app:multistage   255MB
pyexpert-m06-l05-app:naive        1.71GB

uid=0(root) gid=0(root) groups=0(root)
uid=10001(appuser) gid=10001(appgroup) groups=10001(appgroup)
```

> **📌 版本显示小科普**：Docker Desktop 新版本（启用 containerd 镜像存储）显示的 `SIZE` 是包含索引/解压层开销的磁盘占用（所以 `python:3.12` 完整版显示 `1.71GB`，`slim` 多阶段版显示 `255MB`；旧版 Docker 引擎下两者大约显示 `1.1GB` vs `170MB`），无论哪种统计口径，**多阶段构建都直接瘦身约 85%！** 且安全身份从高危 `uid=0(root)` 切换为了最小权限 `uid=10001(appuser)`！

---

## 2. 生产并发进程模型：Gunicorn + UvicornWorker 黄金搭档（L2）

在 `M03-L04` 我们学过 CPython 的 **GIL（全局解释器锁）**——单个 Python 进程同一时刻只能跑满 **1 个 CPU 核心**。而在 `M05-L01` 开发调试时，我们一直运行的是单进程 `uvicorn flash_commerce.main:app --reload`。

到了线上生产环境，**单进程 Uvicorn 有三大硬伤**：
1. 只能利用 1 核 CPU，多核服务器严重浪费；
2. 没有主进程监控，万一某个底层 C 扩展触发**段错误（Segfault，程序误访问非法内存地址导致进程瞬间闪退的致命错误）**或 OOM 崩溃，服务直接停止；
3. 缺少成熟的 Worker 定期轮换重启机制（防范长期运行时的内存碎片缓慢上涨）。

### 2.1 一张图看懂 Gunicorn + UvicornWorker 架构

```mermaid
flowchart TB
    Nginx["Nginx 反向代理网关\n(:80 -> 对外暴露)"] --> Master["Gunicorn Master 主进程 (PID 1)\n职责：信号处理 / 监控心跳 / 崩溃自动拉起 / 优雅重启\n（不直接处理 HTTP 请求！）"]
    Master --> W1["Worker 1 (UvicornWorker · PID 7)\n独立 Python 进程 + asyncio 事件循环\n（并发处理数千 I/O 协程）"]
    Master --> W2["Worker 2 (UvicornWorker · PID 8)\n独立 Python 进程 + asyncio 事件循环\n（突破 GIL 吃满第 2 核 CPU）"]
```

**核心分工一句话记牢**：
- **Gunicorn Master（大管家）**：负责多进程管理——启动多个子进程、某个 Worker 意外崩了立刻秒级拉起新 Worker、收到 **`SIGTERM`（操作系统发出的“礼貌关机通知信号”，允许程序先处理完手头请求再退出，区别于 `M06-L04` 提过的强制强杀 `SIGKILL`）** 信号时先等正在处理的下单请求完成再退出（**优雅停机 Graceful Shutdown**）；
- **UvicornWorker（干活的异步引擎）**：每个 Worker 内部跑着高性能 `uvloop`（基于 C 语言 `libuv` 的极速事件循环）+ `httptools`（C 语言高速 HTTP 解析器）异步引擎，一个 Worker 就能同时扛起成百上千个并发 I/O 协程！

### 2.2 生产必配参数速查表（已全部写入 P3 `Dockerfile`）

| 参数 | 推荐取值 | 为什么必须配？ |
| :--- | :---: | :--- |
| `-k uvicorn.workers.UvicornWorker` | 固定值 | 把 Gunicorn 默认的同步阻塞 Worker 切换为 FastAPI 所需的异步 ASGI Worker！ |
| `--workers N` | 容器内 `1 ~ 2 * CPU核数`（小容器通常 `2`） | **切忌盲目按宿主机 16 核套公式开 33 个 Worker！** 每个 Python 进程都要占 60~120MB 内存和独立数据库连接池——如果一个容器开 16 个 Worker、每个连 10 个 PG 连接，2 个副本就会瞬间打爆 PG 的 320 个连接！ |
| `--graceful-timeout 30` | `30` 秒 | 滚动发版停容器时，给正在处理中的订单/支付请求留足 30 秒收尾时间，绝不一刀切强杀！ |
| `--max-requests 2000` + `--max-requests-jitter 200` | `2000` ± `200` | 每个 Worker 处理约 2000 次请求后自动优雅重启释放内存碎片；加 **`jitter`（随机抖动）** 是为了防止所有 Worker 在同一毫秒一起重启造成瞬间服务断流！ |
| `--access-logfile -` / `--error-logfile -` | `-`（标准输出） | 云原生 **十二要素应用（12-Factor App）** 铁律：容器内绝不把日志写进本地磁盘文件（会撑爆容器磁盘且难以收集），全部打到 `stdout/stderr` 交给 Docker/K8s 日志收集器统一采集！ |

> **⚠️ 重要区分**：本地 Windows 11 开发仍然用 `uvicorn ... --reload`（因为 Gunicorn 依赖 Linux/Unix 专有的 **`fcntl`（底层文件描述符控制与锁系统调用模块）** 与 `fork`，**无法直接在 Windows 原生运行**）；一旦打进 Linux Docker 镜像，就无缝切换为 `gunicorn + UvicornWorker`！

---

## 3. Nginx 反向代理、负载均衡、Gzip 与健康探针（L2）

先解释 5 个核心网关术语：
- **反向代理（Reverse Proxy）**：站在所有后端服务器最前面的“总前台”。浏览器和 App 永远只连接 Nginx 的唯一入口（例如 `:80` 或 `:18080`），根本不知道后面有几台 FastAPI、它们的内网 IP 是什么——既隐藏了内网安全拓扑，又统一收口了 HTTPS、限流、压缩和访问日志。
- **上游服务器池（Upstream）**：Nginx 配置里用 `upstream <池名> { ... }` 定义的一组真正干活的后端实例列表（如 `api-1:8000` 和 `api-2:8000`）。
- **负载均衡（Load Balancing）**：Nginx 按策略把流量均匀分摊给上游池里的多台机器，最常用的是默认 **轮询（Round-Robin，按顺序你一个我一个）**，此外还有 **最少连接（`least_conn`）** 和 **按客户端 IP 哈希（`ip_hash`）**。
- **被动健康检查（Passive Health Check）**：开源版 Nginx 的熔断自愈机制——给每个上游配 `max_fails=2 fail_timeout=5s`，意思是在 5 秒内连续失败 2 次，Nginx 就立刻把这台故障机从上游池里临时“拉黑摘除” 5 秒，期间所有流量直发健康机器；5 秒后再放 1 个探测请求看它恢复没。
- **Gzip 压缩（HTTP Compression）**：Nginx 在把超过 1KB 的 JSON/文本响应发回浏览器前，动态用 Gzip 算法压小体积，并在响应头标上 `Content-Encoding: gzip`，浏览器自动秒级解压——**JSON 接口体积通常能直降 80%~97%！**

### 3.1 致命生产认知区分：`/healthz`（存活）vs `/readyz`（就绪）

很多初学者只写一个 `/health` 接口，在里面顺手查一下 PostgreSQL 和 Redis，然后把它配进 Docker `HEALTHCHECK` 或 Kubernetes `livenessProbe`——**这在线上是一颗定时炸弹！**

| 探针类型 | 路由约定 | 核心语义（回答什么问题？） | 查不查外部 DB / Redis？ | 失败后编排器/网关做什么？ |
| :--- | :---: | :--- | :---: | :--- |
| **存活探针（Liveness Probe）** | **`GET /healthz`** | “你的应用进程本身是不是死锁/僵死了？” | **❌ 严禁查外部依赖！** 必须零外部 I/O 毫秒返回 | 判定进程死掉 → **直接杀掉并重启该容器！** |
| **就绪探针（Readiness Probe）** | **`GET /readyz`** | “你现在连得上 PG/Redis，准备好接用户流量了吗？” | **✅ 必须真实探测 PG (`SELECT 1`) 与 Redis (`PING`)！** | 返回 `503` → **仅把该节点从负载均衡摘除，绝不杀进程！** 等 DB 恢复后自动重新接流量！ |

> **🔥 为什么绝不能把查 DB 放进 `/healthz`？**  
> 想象 PostgreSQL 主库因为主从切换抖动了 5 秒钟：如果你的 10 个 FastAPI 容器把 `SELECT 1` 写在了 Liveness 存活探针里，编排器会误以为 10 个应用全都僵死了，于是**同时强杀并重启全部 10 个容器**！5 秒后数据库刚恢复，10 个正在冷启动的容器一起涌上来重连数据库，直接把全站彻底打垮！记住铁律：**存活探针只看自己活没活，就绪探针才看依赖通不通！**

### 3.2 实验室完整配置与验证代码

下面我们来看 `demos/M06/L05/` 中的 Nginx 网关配置、双副本编排文件与自动化验证器：

**文件路径**：`demos/M06/L05/nginx.conf`（完整代码，零省略）

```nginx
# ==============================================================================
# M06-L05 实验室 Nginx 反向代理与双副本负载均衡配置
# 路径：demos/M06/L05/nginx.conf
# ==============================================================================

# 容器单网关进程即可靠 epoll 支撑上万并发；避免宿主机多核下 auto 派生 16+ 进程导致
# 各 Worker 独立维护轮询指针与 max_fails 计数器（开源版 Nginx 进程间不共享上游状态）
worker_processes 1;

events {
    worker_connections 1024;
}

http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # 安全加固：隐藏响应头中的 Nginx 具体版本号（Server: nginx）
    server_tokens off;

    sendfile on;
    tcp_nopush on;
    keepalive_timeout 65;

    # 开启 Gzip 压缩（仅对超过 1KB 的 JSON/文本等可压缩类型生效）
    gzip on;
    gzip_min_length 1024;
    gzip_comp_level 5;
    gzip_vary on;
    gzip_types
        application/json
        text/plain
        text/css
        application/javascript
        application/problem+json;

    # 定义上游后端池：2 个独立 FastAPI 容器副本（默认加权轮询 Round-Robin）
    upstream demo_backend {
        server api-1:8000 max_fails=2 fail_timeout=5s;
        server api-2:8000 max_fails=2 fail_timeout=5s;
        # 与后端保持长连接复用，减少内网 TCP 三次握手开销
        keepalive 16;
    }

    server {
        listen 80;
        server_name _;

        # 网关自身存活探针
        location = /nginx-health {
            access_log off;
            default_type application/json;
            return 200 '{"gateway":"nginx","status":"ok"}\n';
        }

        location / {
            proxy_pass http://demo_backend;
            proxy_http_version 1.1;
            proxy_set_header Connection "";

            # 透传真实客户端 IP、协议与链路追踪头
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # 教学观测头：在响应中暴露命中的真实上游节点地址（生产按需关闭）
            add_header X-Upstream-Addr $upstream_addr always;

            # 超时保护与自动故障转移（注意：Nginx 默认绝不对非幂等 POST 重试，防止重复下单！）
            proxy_connect_timeout 2s;
            proxy_send_timeout 10s;
            proxy_read_timeout 10s;
            proxy_next_upstream error timeout http_502 http_503 http_504;
            proxy_next_upstream_tries 2;
        }
    }
}
```

> **🔥 资深后端实战避坑（两大黄金底层原理）**：
> 1. **为什么容器里 `worker_processes auto` 会让你的小流量轮询看起来“全打到第一台”？**  
>    在未限制 CPU 配额的 Docker 容器中，`auto` 会读到宿主机（例如 16 核 Windows 电脑）的核心数并派生出 16 个 Nginx Worker 进程！而**开源版 Nginx 每个 Worker 都在各自私有内存里独立维护轮询指针与 `max_fails` 计数**——你本地顺序发 10 个短连接测试请求，可能依次落到 10 个不同的全新 Worker 上，每个 Worker 都从第 1 台 `api-1` 开始轮询，于是 10 次全打了 `api-1`！在单网关容器里显式设为 `worker_processes 1`（单个 Nginx 靠 Linux 内核 **`epoll`（高效 I/O 事件多路复用机制，允许单个进程同时盯住上万个网络连接的读写就绪状态）** 就能轻松扛起 1 万+并发），既省内存又让轮询与被动熔断精准生效！
> 2. **为什么 `proxy_next_upstream` 绝对不要轻易加上 `non_idempotent`？**  
>    Nginx 官方默认非常聪明：**只对幂等请求（`GET`/`HEAD`/`OPTIONS`）在出错或超时后自动转发重试到下一台后端，绝不自动重试 `POST`**！试想如果某笔 `POST /api/v1/orders` 在 `api-1` 上其实已经扣款落单、只是回包超时了，若你手贱加了 `non_idempotent`，Nginx 就会擅自把同一笔 `POST` 再发给 `api-2`，如果没有幂等键护航就会立刻酿成**重复下单/双倍扣款事故**！

**文件路径**：`demos/M06/L05/docker-compose.yml`（完整代码，零省略）

```yaml
# ==============================================================================
# M06-L05 L2 实验室：Nginx 反向代理 + 双副本多阶段瘦身容器
# 路径：demos/M06/L05/docker-compose.yml
# 宿主机唯一入口：http://127.0.0.1:18085（内部后端 api-1 / api-2 不对外暴露端口！）
# ==============================================================================

name: pyexpert-m06-l05-demo

services:
  api-1:
    build:
      context: .
      dockerfile: Dockerfile.multistage
    image: pyexpert-m06-l05-app:multistage
    container_name: m06_l05_api_1
    environment:
      INSTANCE_NAME: "api-1"
      APP_READY: "true"

  api-2:
    build:
      context: .
      dockerfile: Dockerfile.multistage
    image: pyexpert-m06-l05-app:multistage
    container_name: m06_l05_api_2
    depends_on:
      api-1:
        condition: service_started
    environment:
      INSTANCE_NAME: "api-2"
      APP_READY: "true"

  nginx:
    image: nginx:1.27-alpine
    container_name: m06_l05_nginx
    ports:
      - "18085:80"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      api-1:
        condition: service_healthy
      api-2:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://127.0.0.1/nginx-health || exit 1"]
      interval: 5s
      timeout: 3s
      retries: 10
```

**文件路径**：`demos/M06/L05/verify_lb_and_failover.py`（纯标准库零依赖，完整代码）

```python
r"""M06-L05 实验室自动验证脚本：Nginx 轮询负载均衡 + Gzip 压缩实测 + 节点宕机无感故障转移。

路径：demos/M06/L05/verify_lb_and_failover.py
运行前请先启动实验室容器：
    cd E:\workspace\pythonExpert\demos\M06\L05
    docker compose up -d --build --wait
    python .\verify_lb_and_failover.py --mode lb
    docker compose stop api-1
    python .\verify_lb_and_failover.py --mode failover
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import urllib.request
from collections import Counter

BASE_URL = "http://127.0.0.1:18085"


def fetch_json(path: str, accept_gzip: bool = False) -> tuple[int, dict[str, str], bytes, dict]:
    headers = {"Accept-Encoding": "gzip"} if accept_gzip else {"Accept-Encoding": "identity"}
    req = urllib.request.Request(f"{BASE_URL}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw_bytes = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        decoded = (
            gzip.decompress(raw_bytes)
            if resp_headers.get("content-encoding") == "gzip"
            else raw_bytes
        )
        return resp.status, resp_headers, raw_bytes, json.loads(decoded.decode("utf-8"))


def run_lb_and_gzip_check(requests_count: int) -> None:
    print("=" * 72)
    print(f"[实验 1] 验证 Nginx 双副本轮询负载均衡与非 root 安全用户（共 {requests_count} 次请求）")
    print("=" * 72)

    counter: Counter[str] = Counter()
    pids: set[tuple[str, int]] = set()
    os_users: set[str] = set()

    for idx in range(1, requests_count + 1):
        code, headers, _, data = fetch_json("/whoami")
        assert code == 200, f"期望 200，实际 {code}"
        instance = data["instance"]
        counter[instance] += 1
        pids.add((instance, data["pid"]))
        os_users.add(f"{data['os_user']}(uid={data['uid']})")
        print(
            f"  请求 #{idx:02d} -> HTTP {code} | instance={instance:<5} "
            f"| pid={data['pid']:<3} | user={data['os_user']} "
            f"| X-Upstream-Addr={headers.get('x-upstream-addr', '-')}"
        )

    print(f"\n  -> 流量分布统计：{dict(counter)}")
    print(f"  -> 观测到的运行用户：{sorted(os_users)}（安全基线：必须为非 root 的 appuser！）")
    print(f"  -> 观测到的多 Worker (instance, pid) 组合数：{len(pids)}")
    assert len(counter) >= 2, f"负载均衡未覆盖 2 个副本：{dict(counter)}"
    assert all("appuser" in u for u in os_users), f"检测到非预期的运行用户：{os_users}"

    print("\n" + "=" * 72)
    print("[实验 2] 验证 Nginx Gzip 压缩带宽收益（对比 identity vs gzip）")
    print("=" * 72)
    _, h_raw, raw_body, payload_raw = fetch_json("/large-json", accept_gzip=False)
    _, h_gz, gz_body, payload_gz = fetch_json("/large-json", accept_gzip=True)
    assert payload_raw["count"] == payload_gz["count"] == 150
    saving_pct = (1.0 - len(gz_body) / len(raw_body)) * 100.0
    print(f"  未压缩传输体积（identity）：{len(raw_body):>6} bytes | Content-Encoding={h_raw.get('content-encoding', 'none')}")
    print(f"  Gzip 压缩后体积（gzip）  ：{len(gz_body):>6} bytes | Content-Encoding={h_gz.get('content-encoding', 'none')}")
    print(f"  -> 带宽节省比例：{saving_pct:.1f}%！（Server 头：{h_gz.get('server', 'hidden')}，已隐藏版本号）")
    assert h_gz.get("content-encoding") == "gzip", "Gzip 未生效！"
    assert saving_pct > 70.0, f"压缩率过低：{saving_pct:.1f}%"
    print("\n✅ [通过] 双副本负载均衡 + 非 root 用户 + Gzip 压缩全项验证成功！")


def run_failover_check(requests_count: int) -> None:
    print("=" * 72)
    print(f"[实验 3] 验证单副本宕机后 Nginx 无感故障转移（共 {requests_count} 次请求）")
    print("=" * 72)

    counter: Counter[str] = Counter()
    errors = 0
    for idx in range(1, requests_count + 1):
        try:
            code, headers, _, data = fetch_json("/whoami")
            counter[data["instance"]] += 1
            print(
                f"  请求 #{idx:02d} -> HTTP {code} | instance={data['instance']:<5} "
                f"| X-Upstream-Addr={headers.get('x-upstream-addr', '-')}"
            )
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"  请求 #{idx:02d} -> ERROR: {exc}")

    print(f"\n  -> 故障期间结果：成功 {sum(counter.values())}/{requests_count}，失败 {errors}，节点分布 {dict(counter)}")
    assert errors == 0, f"故障转移期间出现 {errors} 次报错！"
    assert len(counter) == 1, f"期望全部流量切至存活单节点，实际：{dict(counter)}"
    print("✅ [通过] 单副本宕机期间客户端 0 报错，Nginx 自动摘除故障节点并无缝切流！")


def main() -> int:
    parser = argparse.ArgumentParser(description="M06-L05 Nginx 负载均衡与故障转移验证器")
    parser.add_argument("--mode", choices=["lb", "failover"], default="lb")
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()

    if args.mode == "lb":
        run_lb_and_gzip_check(args.count)
    else:
        run_failover_check(args.count)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

### 3.3 实操运行与现象观察（盯住 `X-Upstream-Addr` 的变化！）

```powershell
cd E:\workspace\pythonExpert\demos\M06\L05

# 1. 启动双副本 + Nginx 网关（--wait 会自动等到 3 个容器全部 healthy 才返回）
docker compose up -d --build --wait

# 2. 运行实验 1 & 2（轮询负载 + 非 root + Gzip 压缩）
python .\verify_lb_and_failover.py --mode lb --count 10

# 3. 人为关停 api-1 模拟服务器突然宕机，再运行实验 3（无感故障转移！）
docker compose stop api-1
python .\verify_lb_and_failover.py --mode failover --count 8

# 4. 实验结束后清理容器与网络
docker compose down -v
```

**预期终端输出（真实本地实测记录）**：

```text
========================================================================
[实验 1] 验证 Nginx 双副本轮询负载均衡与非 root 安全用户（共 10 次请求）
========================================================================
  请求 #01 -> HTTP 200 | instance=api-1 | pid=7   | user=appuser | X-Upstream-Addr=172.21.0.2:8000
  请求 #02 -> HTTP 200 | instance=api-2 | pid=8   | user=appuser | X-Upstream-Addr=172.21.0.3:8000
  请求 #03 -> HTTP 200 | instance=api-1 | pid=7   | user=appuser | X-Upstream-Addr=172.21.0.2:8000
  请求 #04 -> HTTP 200 | instance=api-2 | pid=8   | user=appuser | X-Upstream-Addr=172.21.0.3:8000
  ...
  请求 #10 -> HTTP 200 | instance=api-2 | pid=8   | user=appuser | X-Upstream-Addr=172.21.0.3:8000

  -> 流量分布统计：{'api-1': 5, 'api-2': 5}
  -> 观测到的运行用户：['appuser(uid=10001)']（安全基线：必须为非 root 的 appuser！）
  -> 观测到的多 Worker (instance, pid) 组合数：2

========================================================================
[实验 2] 验证 Nginx Gzip 压缩带宽收益（对比 identity vs gzip）
========================================================================
  未压缩传输体积（identity）： 25542 bytes | Content-Encoding=none
  Gzip 压缩后体积（gzip）  ：   699 bytes | Content-Encoding=gzip
  -> 带宽节省比例：97.3%！（Server 头：nginx，已隐藏版本号）

✅ [通过] 双副本负载均衡 + 非 root 用户 + Gzip 压缩全项验证成功！
========================================================================
[实验 3] 验证单副本宕机后 Nginx 无感故障转移（共 8 次请求）
========================================================================
  请求 #01 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.2:8000, 172.21.0.3:8000
  请求 #02 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000
  请求 #03 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.2:8000, 172.21.0.3:8000
  请求 #04 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000
  请求 #05 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000
  请求 #06 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000
  请求 #07 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000
  请求 #08 -> HTTP 200 | instance=api-2 | X-Upstream-Addr=172.21.0.3:8000

  -> 故障期间结果：成功 8/8，失败 0，节点分布 {'api-2': 8}
✅ [通过] 单副本宕机期间客户端 0 报错，Nginx 自动摘除故障节点并无缝切流！
```

> **🔍 请像资深工程师一样细品上面实验 3 的 `X-Upstream-Addr`！**  
> - 请求 `#01` 和 `#03` 的头是 `172.21.0.2:8000, 172.21.0.3:8000`——Nginx 尝试连接 `api-1` 失败后，在毫秒内透明切换到 `api-2` 成功返回 `HTTP 200`，客户端毫无察觉！  
> - 当 `api-1` 累计失败满 **`max_fails=2`** 次后，从请求 `#04` 到 `#08`，`X-Upstream-Addr` 变成了纯粹的 `172.21.0.3:8000`——Nginx 已经把 `api-1` 临时摘除熔断整整 `fail_timeout=5s`，连尝试连接故障节点的时间都直接省掉了！

---

## 4. 开启 P3 Milestone 4（v3.1.0）：全套生产容器化与 Nginx 双副本上线！

现在我们把这套生产级能力正式装进旗舰项目 **`projects/p3_flash_commerce/`**！

```mermaid
flowchart LR
    User["外部用户 / Locust 压测机\nhttp://127.0.0.1:18080"] --> Nginx["Nginx 反向代理网关\n(p3_commerce_nginx · :18080->80)\nGzip / 超时控制 / 被动熔断"]
    Nginx -- "轮询转发" --> App1["P3 副本 1 (p3-app-1)\nGunicorn + 2 UvicornWorkers\n非 root appuser (10001)"]
    Nginx -- "轮询转发" --> App2["P3 副本 2 (p3-app-2)\nGunicorn + 2 UvicornWorkers\n非 root appuser (10001)"]
    Migrate["一次性迁移容器 (migrate)\nalembic upgrade head\n执行完即退出 (exit 0)"] -. "先于 app 启动完成" .-> PG[("PostgreSQL 16\n(postgres:5432)")]
    App1 --> PG
    App2 --> PG
    App1 --> Redis[("Redis 7\n(redis:6379)")]
    App2 --> Redis
```

### 4.1 升级 P3 应用探针与生产容器化文件清单

我们在 `projects/p3_flash_commerce/` 中完成了 6 项工业级生产升级：
1. **`src/flash_commerce/main.py`**：保留原有 `/health` 向后兼容，新增零外部 I/O 的 **`GET /healthz`**（返回 `status`/`instance`/`pid`）与主动校验 PostgreSQL (`SELECT 1`) + Redis (`PING`) 的 **`GET /readyz`**（任一依赖故障秒返 `503 Service Unavailable`），并补齐 3 条探针单元测试 `tests/test_health_probes.py`。
2. **`requirements.txt`**：只保留生产运行期依赖（剔除 `pytest`/`ruff`/`mypy`/`locust`），减小镜像体积与攻击面。
3. **`.dockerignore`**：严格排除 `.env`、`.git`、`tests/`、`loadtest/`、`deploy/` 与各类缓存，杜绝密钥泄密。
4. **`Dockerfile`**：双阶段构建（`builder` → `runtime`）+ `/opt/venv` 隔离 + 固定非 root 账号 `appuser(10001)`（遵循 **CIS Docker Benchmark，国际公认的容器安全加固基线标准**）+ 零 `curl` 存活探针 + Gunicorn 多 Worker（带 `--max-requests 2000 --max-requests-jitter 200`）。
5. **`deploy/nginx.conf`**：生产网关配置（隐藏版本号、限制请求体 `1m`、结构化上游耗时日志、Gzip 压缩、双副本 `keepalive 32` 长连接池与安全故障转移）。
6. **`docker-compose.yml`**：新增 `--profile prod`（编排 `migrate` 一次性数据库迁移容器 + `app-1` + `app-2` + `nginx:18080`），同时 **100% 向下兼容默认 Profile（PG+Redis）与 `--profile mq`（RabbitMQ）**！

先看 P3 应用入口里新增的生产级 `/healthz` 与 `/readyz` 完整实现——特别留意我们给 PG 与 Redis 探测都套上了 **`async with asyncio.timeout(2.0):`**，防止数据库半死不活卡住连接时连就绪探针本身都被拖成 30 秒超时：

**文件路径**：`projects/p3_flash_commerce/src/flash_commerce/main.py`

```python
"""P3-flash-commerce 旗舰项目 FastAPI 应用装配入口（MS-4 生产容器化与网关版 v3.1.0）。

本地开发启动命令（Windows 11 PowerShell，在 projects/p3_flash_commerce 下执行）：
    1. docker compose up -d --wait
    2. alembic upgrade head
    3. uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

生产容器化双副本 + Nginx 网关一键启动：
    docker compose --profile prod up -d --build --wait
"""

from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as aioredis
from fastapi import FastAPI, Request, Response, status
from sqlalchemy import text

from flash_commerce.api.routers import auth as auth_router
from flash_commerce.api.routers import orders as orders_router
from flash_commerce.api.routers import products as products_router
from flash_commerce.core.config import get_settings
from flash_commerce.core.db import create_async_db_engine, create_session_factory
from flash_commerce.core.error_handlers import register_exception_handlers
from flash_commerce.core.logging import configure_logging
from flash_commerce.core.middleware import RequestContextMiddleware


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = create_async_db_engine(settings)
    application.state.engine = engine
    application.state.session_factory = create_session_factory(engine)
    application.state.redis_client = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=3.0,
    )
    try:
        yield
    finally:
        await application.state.redis_client.aclose()
        await engine.dispose()


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        description=(
            "P3 旗舰电商系统 MS-4 生产容器化与网关演进版 v3.1.0："
            "MS-1~MS-3 全能力 + 多阶段安全 Dockerfile + Gunicorn 多 Worker + /healthz & /readyz 生产探针 + Nginx 双副本负载均衡。"
        ),
        version="3.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(RequestContextMiddleware)
    register_exception_handlers(application)

    @application.get("/health", tags=["系统探针"], summary="基础健康检查（向后兼容）")
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "p3-flash-commerce", "milestone": "MS-4-v3.1.0"}

    @application.get("/healthz", tags=["系统探针"], summary="存活探针（Liveness Probe）")
    async def healthz() -> dict[str, Any]:
        """零外部 I/O 存活探针：仅确认应用进程与事件循环正常，避免依赖抖动触发误杀重启。"""
        return {
            "status": "alive",
            "service": "p3-flash-commerce",
            "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
            "pid": os.getpid(),
        }

    @application.get("/readyz", tags=["系统探针"], summary="就绪探针（Readiness Probe）")
    async def readyz(request: Request, response: Response) -> dict[str, Any]:
        """依赖就绪探针：主动探测 PostgreSQL 与 Redis，任一不可用返回 503 阻止网关导流。"""
        checks: dict[str, str] = {}
        all_ok = True

        engine = getattr(request.app.state, "engine", None)
        if engine is None:
            checks["postgres"] = "uninitialized"
            all_ok = False
        else:
            try:
                async with asyncio.timeout(2.0):
                    async with engine.connect() as conn:
                        await conn.execute(text("SELECT 1"))
                checks["postgres"] = "ok"
            except Exception as exc:  # noqa: BLE001
                checks["postgres"] = f"error: {type(exc).__name__}"
                all_ok = False

        redis_client = getattr(request.app.state, "redis_client", None)
        if redis_client is None:
            checks["redis"] = "uninitialized"
            all_ok = False
        else:
            try:
                async with asyncio.timeout(2.0):
                    pong = await redis_client.ping()
                checks["redis"] = "ok" if pong else "error: ping_false"
                if not pong:
                    all_ok = False
            except Exception as exc:  # noqa: BLE001
                checks["redis"] = f"error: {type(exc).__name__}"
                all_ok = False

        if not all_ok:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return {
            "status": "ready" if all_ok else "not_ready",
            "service": "p3-flash-commerce",
            "instance": os.getenv("INSTANCE_NAME", socket.gethostname()),
            "checks": checks,
        }

    application.include_router(auth_router.router)
    application.include_router(products_router.router)
    application.include_router(orders_router.router)
    return application


app = create_app()
```

下面继续展示 P3 核心容器化与网关配置源码（全部与仓库磁盘文件逐字节一致）：

**文件路径**：`projects/p3_flash_commerce/Dockerfile`

```dockerfile
# ==============================================================================
# P3-flash-commerce 生产级多阶段构建 Dockerfile（MS-4 v3.1.0）
# 路径：projects/p3_flash_commerce/Dockerfile
# 核心实践：
#   1. 多阶段构建（builder -> runtime）：构建与运行分离，镜像瘦身且剥离编译工具链
#   2. 精准层缓存：先装 requirements.txt 再拷贝业务代码，改代码重构建只需数秒
#   3. 最小权限安全：创建固定 UID/GID(10001) 非 root 用户 appuser 运行应用
#   4. 零外部工具健康检查：内置基于 Python stdlib urllib 的 /healthz 存活探针
#   5. 生产并发模型：Gunicorn Master 进程守护 + 多 UvicornWorker ASGI 异步并发
# ==============================================================================

# -------------------- Stage 1: builder（依赖装配与打包阶段）--------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# 创建独立虚拟环境，Stage 2 直接整包搬运即可，干净彻底
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 第 1 步（高复用缓存层）：仅安装生产第三方依赖
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 第 2 步（高频变动层）：仅安装本项目包（--no-deps 避免重复联网解析）
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps .


# -------------------- Stage 2: runtime（极简生产运行阶段）----------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# 1. 创建固定 UID/GID 的非特权系统账号（符合 CIS Docker Benchmark 安全基线）
RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --no-create-home appuser

WORKDIR /app

# 2. 从 builder 拷贝虚拟环境（包含已安装的 flash_commerce 包与全部生产依赖）
COPY --from=builder --chown=appuser:appgroup /opt/venv /opt/venv

# 3. 拷贝 Alembic 数据库迁移脚本与源码（支撑 migrate 一次性容器与清晰异常定位）
COPY --chown=appuser:appgroup alembic.ini ./
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup src ./src

# 4. 切换为非 root 用户运行
USER appuser

EXPOSE 8000

# 5. 存活探针（Liveness）：调用零外部 I/O 的 /healthz
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)" || exit 1

# 6. Gunicorn 主进程守护 + 2 个 Uvicorn ASGI Worker（容器场景按分配核数调参）
#    --max-requests + jitter：定期优雅滚动重启 Worker，防范长跑期潜在内存碎片堆积
CMD [ \
    "gunicorn", "flash_commerce.main:app", \
    "-k", "uvicorn.workers.UvicornWorker", \
    "--workers", "2", \
    "--bind", "0.0.0.0:8000", \
    "--graceful-timeout", "30", \
    "--timeout", "60", \
    "--max-requests", "2000", \
    "--max-requests-jitter", "200", \
    "--access-logfile", "-", \
    "--error-logfile", "-" \
]
```

**文件路径**：`projects/p3_flash_commerce/.dockerignore`

```gitignore
# ==============================================================================
# P3-flash-commerce Docker 构建上下文忽略清单
# 路径：projects/p3_flash_commerce/.dockerignore
# 作用：1. 严防本地 .env / 密钥误打包进生产镜像；2. 剔除测试/缓存，显著提速 docker build
# ==============================================================================
.git/
.gitignore
.env
.env.*
!.env.example
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.mypy_cache/
.ruff_cache/
.coverage
.coverage.*
htmlcov/
.venv/
venv/
tests/
loadtest/
deploy/
docker-compose*.yml
environment.yml
*.log
*.db
*.sqlite*
celerybeat-schedule*
celerybeat.pid
```

**文件路径**：`projects/p3_flash_commerce/deploy/nginx.conf`

```nginx
# ==============================================================================
# P3-flash-commerce 生产级 Nginx 反向代理与双副本负载均衡网关（MS-4 v3.1.0）
# 路径：projects/p3_flash_commerce/deploy/nginx.conf
# ==============================================================================

# 容器网关设为 1 个 epoll 工作进程即可轻松承载上万连接；
# 避免无 CPU 限额容器内 auto 读到宿主机 16+ 核，导致各 Nginx Worker 独立维护轮询与熔断计数
worker_processes 1;

events {
    worker_connections 2048;
}

http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # 安全加固：隐藏 Nginx 版本号，限制单次请求体最大 1MB 防恶意大包攻击
    server_tokens off;
    client_max_body_size 1m;

    sendfile on;
    tcp_nopush on;
    keepalive_timeout 65;

    # 结构化访问日志（记录上游节点、上游耗时与网关总耗时，便于排查慢请求）
    log_format main_ext '$remote_addr - [$time_local] "$request" '
                        'status=$status bytes=$body_bytes_sent '
                        'req_id=$http_x_request_id '
                        'upstream=$upstream_addr upstream_time=$upstream_response_time '
                        'req_time=$request_time';
    access_log /var/log/nginx/access.log main_ext;
    error_log  /var/log/nginx/error.log warn;

    # 开启 Gzip 压缩：显著降低 JSON 商品列表与 OpenAPI 文档带宽消耗
    gzip on;
    gzip_min_length 1024;
    gzip_comp_level 5;
    gzip_vary on;
    gzip_types
        application/json
        application/problem+json
        text/plain
        text/css
        application/javascript
        application/xml;

    # 上游后端集群：双副本 P3 容器 + 被动健康熔断 + Keep-Alive 长连接池
    upstream flash_commerce_api {
        server app-1:8000 max_fails=2 fail_timeout=10s;
        server app-2:8000 max_fails=2 fail_timeout=10s;
        keepalive 32;
    }

    server {
        listen 80;
        server_name _;

        # 网关自身存活检查端点（供宿主机 / 编排层探活）
        location = /nginx-health {
            access_log off;
            default_type application/json;
            return 200 '{"gateway":"nginx","service":"p3-flash-commerce","status":"ok"}\n';
        }

        location / {
            proxy_pass http://flash_commerce_api;
            proxy_http_version 1.1;
            proxy_set_header Connection "";

            # 透传真实客户端信息与链路追踪 Request-ID
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # 教学/运维排障响应头：展示命中的真实上游容器 IP:Port
            add_header X-Upstream-Addr $upstream_addr always;

            # 严格超时控制（遵循 M06-L03 Timeout 铁律）
            proxy_connect_timeout 3s;
            proxy_send_timeout 15s;
            proxy_read_timeout 15s;

            # 自动故障转移：仅在连接失败/超时/502/503/504 时切到另一副本
            # 注意：未添加 non_idempotent，因此 Nginx 绝不会自动重试 POST 下单请求，防止重复下单！
            proxy_next_upstream error timeout http_502 http_503 http_504;
            proxy_next_upstream_tries 2;
        }
    }
}
```

### 4.2 一键启动 P3 生产集群并验通全套测试（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce

# 1. 一键构建并拉起 PG 16 + Redis 7 + RabbitMQ 3 + 自动迁移 migrate + app-1/app-2 双副本 + Nginx 网关 (18080)
docker compose --profile prod --profile mq up -d --build --wait

# 2. 验证镜像体积与非 root 运行用户
docker images pyexpert-p3-flash-commerce --format "table {{.Repository}}:{{.Tag}}\t{{.Size}}"
docker run --rm --entrypoint id pyexpert-p3-flash-commerce:3.1.0

# 3. 连续探测 Nginx 唯一入口 http://127.0.0.1:18080（观察双副本 50/50 轮询与 /readyz 依赖全绿）
1..6 | ForEach-Object {
    $r = Invoke-WebRequest http://127.0.0.1:18080/healthz -UseBasicParsing
    $j = $r.Content | ConvertFrom-Json
    "Req #$_ -> HTTP $($r.StatusCode) | instance=$($j.instance) | pid=$($j.pid) | upstream=$($r.Headers['X-Upstream-Addr'])"
}
(Invoke-RestMethod http://127.0.0.1:18080/readyz) | ConvertTo-Json -Compress

# 4. 停掉 app-1 验证 P3 无感故障转移至 app-2
docker compose --profile prod stop app-1
1..4 | ForEach-Object {
    $r = Invoke-WebRequest http://127.0.0.1:18080/healthz -UseBasicParsing
    $j = $r.Content | ConvertFrom-Json
    "Failover #$_ -> HTTP $($r.StatusCode) | instance=$($j.instance) | upstream=$($r.Headers['X-Upstream-Addr'])"
}

# 5. 校验 Alembic 零漂移并跑完 P3 全套 29 条自动化测试！
alembic check
pytest -v

# 6. 学完后务必带齐双 profile 彻底清理容器与数据卷
docker compose --profile prod --profile mq down -v
```

**预期终端输出（真实本地全链路实测记录）**：

```text
REPOSITORY:TAG                     SIZE
pyexpert-p3-flash-commerce:3.1.0   356MB
uid=10001(appuser) gid=10001(appgroup) groups=10001(appgroup)

Req #1 -> HTTP 200 | instance=p3-app-1 | pid=8 | upstream=172.21.0.5:8000
Req #2 -> HTTP 200 | instance=p3-app-2 | pid=7 | upstream=172.21.0.6:8000
Req #3 -> HTTP 200 | instance=p3-app-1 | pid=8 | upstream=172.21.0.5:8000
Req #4 -> HTTP 200 | instance=p3-app-2 | pid=7 | upstream=172.21.0.6:8000
Req #5 -> HTTP 200 | instance=p3-app-1 | pid=8 | upstream=172.21.0.5:8000
Req #6 -> HTTP 200 | instance=p3-app-2 | pid=7 | upstream=172.21.0.6:8000
{"status":"ready","service":"p3-flash-commerce","instance":"p3-app-1","checks":{"postgres":"ok","redis":"ok"}}

Failover #1 -> HTTP 200 | instance=p3-app-2 | upstream=172.21.0.6:8000
Failover #2 -> HTTP 200 | instance=p3-app-2 | upstream=172.21.0.5:8000, 172.21.0.6:8000
Failover #3 -> HTTP 200 | instance=p3-app-2 | upstream=172.21.0.6:8000
Failover #4 -> HTTP 200 | instance=p3-app-2 | upstream=172.21.0.5:8000, 172.21.0.6:8000

No new upgrade operations detected.
...
tests/test_health_probes.py::test_healthz_is_zero_io_liveness_probe PASSED [ 24%]
tests/test_health_probes.py::test_readyz_returns_200_when_dependencies_are_healthy PASSED [ 27%]
tests/test_health_probes.py::test_readyz_returns_503_when_postgres_or_redis_is_down PASSED [ 31%]
...
============================= 29 passed in 9.42s ==============================
```

> **💡 留意一个极其优雅的容器编排细节：`migrate` 一次性迁移容器！**  
> 在 `docker-compose.yml` 里，为什么我们专门拆出了一个 `migrate` 服务去跑 `alembic upgrade head`，并让 `app-1` 和 `app-2` 等待 `migrate: condition: service_completed_successfully`？  
> 因为如果你把 `alembic upgrade head` 写进 `app` 的启动脚本里，当你同时启动 2 个（或 K8s 里的 20 个）副本时，**20 个容器会在同一毫秒并发抢着改 PostgreSQL 表结构，直接触发 DDL 锁冲突报错！** 拆成独立的一次性 `migrate` 任务先跑完退出，再并行启动无状态业务副本，才是云原生标准范式！

---

## 5. 自动化质量门禁：GitHub Actions CI 流水线（L2）

先扫清 4 个 CI/CD 核心术语：
- **持续集成（CI, Continuous Integration）**：每当你推送代码（`push`）或发起合并请求（`pull_request`），云端机器人自动在干净的环境里跑一遍代码风格检查、类型检查、数据库迁移检验、全套单元测试和镜像构建——**绝不靠“口头保证我在本地跑过了”！**
- **持续交付 / 部署（CD, Continuous Delivery / Deployment）**：在 CI 门禁全绿之后，自动把打好版本标签的 Docker 镜像推送到镜像仓库（如 GitHub 官方容器镜像仓库 **GHCR** 或阿里云容器镜像服务 **ACR**），并按需自动滚动发布到测试/生产集群。
- **工作流（Workflow）与门禁任务（Job）**：存放在仓库根目录 `.github/workflows/*.yml` 中的自动化剧本称为 Workflow；里面的多个并行或串行阶段（如 `lint-and-typecheck`、`test-p3`、`docker-build-smoke`）称为 Job，通过 `needs:` 声明先后依赖。
- **运行器（Runner）**：GitHub 临时为你分配的全新 Linux 虚拟机（如 `ubuntu-latest`），每次运行完即销毁，100% 消除“在我电脑上能跑”的环境差异！

### 5.1 本仓库三道 CI 质量门禁设计图

```mermaid
flowchart LR
    Trigger["git push / PR 到 main\n(concurrency 自动取消旧排队)"] --> J1["门禁 1：lint-and-typecheck\nRuff 代码规范 + Mypy 严格类型"]
    Trigger --> J2["门禁 2：test-p3\n拉起真实 PG 16 + Redis 7\nalembic upgrade & check\npytest --cov 全套测试"]
    J1 --> J3["门禁 3：docker-build-smoke\nBuildx 多阶段构建 + GHA 缓存\n校验非 root appuser\n启动容器 /healthz 冒烟探活"]
    J2 --> J3
```

> **📖 读懂下方 YAML 中 4 个高价值工业语法**：
> - **`workflow_dispatch:`**：除了代码推送自动触发外，还允许你在 GitHub 网页 Actions 页面点击 `Run workflow` 手动随时触发流水线；
> - **`services:`**：在测试 Job 启动前自动拉起临时伴随容器（PostgreSQL 16 + Redis 7），并等到健康检查通过后才跑 `pytest`，跑完自动销毁；
> - **`Docker Buildx` + `GHA 缓存（cache-from: type=gha）`**：Docker 官方新一代并发构建引擎，把镜像层缓存在 GitHub Actions 云端缓存区，让下一次 CI 构建镜像从 90 秒缩短到 15 秒；
> - **`trap "docker logs ...; docker rm -f ..." EXIT`**：Linux Shell 的“退出必执行钩子”（类似 Python 的 `try ... finally`），确保冒烟测试无论成功还是失败都会自动打印容器日志并清理测试容器！

### 5.2 工业级 CI 配置文件完整源码

**文件路径**：`.github/workflows/ci.yml`（位于仓库根目录，完整代码零省略）

```yaml
# ==============================================================================
# GitHub Actions 工业级 CI 流水线（M06-L05 交付物）
# 路径：.github/workflows/ci.yml
# 流水线三道门禁：
#   1. lint-and-typecheck：Ruff 静态代码规范 + Mypy 严格类型检查
#   2. test-p3           ：真实 PG 16 + Redis 7 服务容器 -> Alembic 零漂移校验 -> pytest 全套测试
#   3. docker-build-smoke：多阶段生产镜像构建 + 非 root 用户验真 + /healthz 容器冒烟探活
# ==============================================================================

name: P3 Flash Commerce CI

on:
  push:
    branches: ["main"]
    paths:
      - "projects/p3_flash_commerce/**"
      - "demos/M06/L05/**"
      - ".github/workflows/ci.yml"
  pull_request:
    branches: ["main"]
    paths:
      - "projects/p3_flash_commerce/**"
      - "demos/M06/L05/**"
      - ".github/workflows/ci.yml"
  workflow_dispatch:

# 同一分支快速连续推送时，自动取消尚未跑完的旧流水线，节省 CI 算力
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  # -------------------- 门禁 1：代码规范与静态类型检查 --------------------
  lint-and-typecheck:
    name: Lint (Ruff) & Typecheck (Mypy)
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: projects/p3_flash_commerce
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"
          cache-dependency-path: projects/p3_flash_commerce/requirements.txt

      - name: Install runtime & static-analysis tools
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install ruff>=0.8 mypy>=1.13 httpx>=0.28 pytest>=8.3 pytest-asyncio>=0.24

      - name: Run Ruff linter
        run: ruff check src tests alembic

      - name: Run Mypy strict typecheck
        run: mypy

  # -------------------- 门禁 2：真实容器迁移检验 + 异步集成测试 --------------------
  test-p3:
    name: Alembic & Pytest (PG 16 + Redis 7)
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: projects/p3_flash_commerce

    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: commerce
          POSTGRES_PASSWORD: commerce_ci_pass
          POSTGRES_DB: commerce_db
        ports:
          - 5432:5432
        options: >-
          --health-cmd "pg_isready -U commerce -d commerce_db"
          --health-interval 5s
          --health-timeout 3s
          --health-retries 10

      redis:
        image: redis:7-alpine
        ports:
          - 6379:6379
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 5s
          --health-timeout 3s
          --health-retries 10

    env:
      APP_ENV: testing
      DATABASE_URL: postgresql+asyncpg://commerce:commerce_ci_pass@127.0.0.1:5432/commerce_db
      REDIS_URL: redis://127.0.0.1:6379/0
      JWT_SECRET_KEY: ci-only-ephemeral-secret-key-at-least-32-bytes-2026

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python 3.12
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: "pip"
          cache-dependency-path: projects/p3_flash_commerce/requirements.txt

      - name: Install dependencies & test tools
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install httpx>=0.28 pytest>=8.3 pytest-asyncio>=0.24 pytest-cov>=5.0

      - name: Verify Alembic migrations & zero schema drift
        run: |
          alembic upgrade head
          alembic check

      - name: Run full pytest suite with coverage
        run: pytest -v --cov=src/flash_commerce --cov-report=term-missing

  # -------------------- 门禁 3：生产多阶段镜像构建 + 安全/探活冒烟 --------------------
  docker-build-smoke:
    name: Docker Multi-stage Build & Smoke Test
    runs-on: ubuntu-latest
    needs: [lint-and-typecheck, test-p3]
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Build production image (with GHA layer cache)
        uses: docker/build-push-action@v6
        with:
          context: projects/p3_flash_commerce
          file: projects/p3_flash_commerce/Dockerfile
          push: false
          load: true
          tags: pyexpert-p3-flash-commerce:ci
          cache-from: type=gha
          cache-to: type=gha,mode=max

      - name: Security baseline check (non-root user & image size)
        run: |
          docker images pyexpert-p3-flash-commerce:ci --format "Image Size: {{.Size}}"
          CONTAINER_USER=$(docker run --rm --entrypoint id pyexpert-p3-flash-commerce:ci -un)
          echo "Runtime container user: ${CONTAINER_USER}"
          test "${CONTAINER_USER}" = "appuser"

      - name: Smoke test /healthz probe inside running container
        run: |
          docker run -d --name p3-ci-smoke -p 18089:8000 \
            -e APP_ENV=production \
            -e INSTANCE_NAME=ci-smoke-node \
            pyexpert-p3-flash-commerce:ci
          trap "docker logs p3-ci-smoke; docker rm -f p3-ci-smoke" EXIT
          for i in $(seq 1 15); do
            if curl -fsS http://127.0.0.1:18089/healthz; then
              echo ""
              echo "Smoke test passed!"
              exit 0
            fi
            sleep 1
          done
          echo "Smoke test failed: /healthz did not become healthy in time"
          exit 1
```

你可以在本地先用 Python 一行校验 YAML 语法是否正确（需在已激活 `p3-flash-commerce` Conda 环境中执行，因 `uvicorn[standard]` 已自带 `PyYAML`；推送到 GitHub 后流水线即刻自动生效）：

```powershell
python -c "import yaml, pathlib; data = yaml.safe_load(pathlib.Path(r'E:\workspace\pythonExpert\.github\workflows\ci.yml').read_text(encoding='utf-8')); print('CI YAML OK! Jobs:', list(data['jobs'].keys()))"
```

**预期终端输出**：

```text
CI YAML OK! Jobs: ['lint-and-typecheck', 'test-p3', 'docker-build-smoke']
```

---

## 6. Windows 11 专属踩坑与排错指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 & 生产正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在 Windows 11 Conda 终端直接敲 `gunicorn flash_commerce.main:app` 报错 `ModuleNotFoundError: No module named 'fcntl'`！ | Gunicorn 是 Unix/Linux 原生进程管理器，强依赖 POSIX `fcntl` 和 `fork` 系统调用，**不支持 Windows 原生运行**！ | Windows 本地开发统一用 `uvicorn flash_commerce.main:app --app-dir src --reload`；`gunicorn` 放在 Linux `Dockerfile` 中通过 Docker Desktop 运行！ |
| **坑 2** | 在 Windows PowerShell 敲 `curl -I http://127.0.0.1:18080/healthz` 报错 `A parameter cannot be found that matches parameter name 'I'`！ | Windows PowerShell 5.1 把 `curl` 悄悄设成了 `Invoke-WebRequest` 的别名，参数与真正的 Linux `curl` 完全不同！ | ① 改用原生 PowerShell 的 `Invoke-WebRequest` / `Invoke-RestMethod`；② 或者显式敲带后缀的 **`curl.exe -i http://127.0.0.1:18080/healthz`**！ |
| **坑 3** | 容器里的自定义入口脚本（如 `entrypoint.sh`）一启动就报 `exec ./entrypoint.sh: no such file or directory` 或 `$'\r': command not found`！ | Windows Git/编辑器默认把换行符保存为 **CRLF（`\r\n`）**，Linux 内核把行尾 `\r` 当成命令名的一部分！ | ① 在 VS Code 右下角将脚本文件切换为 **LF** 换行；② 尽量用 JSON 数组形式写 `CMD ["gunicorn", ...]` 绕开 shell 脚本！ |
| **坑 4** | 运行 `docker compose down -v` 后发现 `p3_commerce_nginx` 和 `p3_commerce_app_1` 依然占着 `18080` 端口没关掉！ | 带 `profiles: ["prod"]` 的服务在停机时如果漏写 `--profile prod`，Docker Compose 只会停默认 Profile（PG + Redis）！ | 牢记成对启停命令：**`docker compose --profile prod --profile mq down -v`**！ |
| **坑 5** | 忘了写 `.dockerignore`，不小心把本地 `.env` 密钥、100MB 的 `.pytest_cache` 和虚拟环境全打进了生产镜像！ | `.gitignore` **只管 Git，完全不管 Docker！** 只要目录下存在文件且没被 `.dockerignore` 屏蔽，`COPY . .` 就会照单全收！ | 每个含 `Dockerfile` 的项目**必须标配 `.dockerignore`**，上线前可用 `docker run --rm --entrypoint ls <镜像> -la` 核查镜像内绝无 `.env`！ |
| **坑 6** | 容器里配了 Nginx `worker_processes auto;`，本地发 10 次请求发现全打到了第一台 `api-1`，以为负载均衡坏了！ | 无 CPU 限额容器里 `auto` 读到宿主机 16+ 核并派生十几个 Worker，而开源 Nginx 各 Worker 独立维护轮询指针与 `max_fails` 计数！ | 容器网关设 `worker_processes 1;`（或显式限制容器 CPU 配额 `cpus: 2` 后设对应数值），实测严格 50%/50% 轮询与精准熔断！ |

---

## 7. 分层练习、参考答案与 DoD 验收清单

### 7.1 基础巩固题（3 题）

**题 1（Docker 层缓存排错）**：  
有位同事把 `Dockerfile` 写成了下面这样，结果每次只改了 `src/flash_commerce/main.py` 里的 1 个标点符号，执行 `docker build` 都要重新联网下载安装所有依赖足足 90 秒。请指出**哪两行顺序写反了**，并说明怎么改能让二次构建缩短到 2 秒内？
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements.txt
```

**题 2（`/healthz` vs `/readyz` 线上事故诊断）**：  
某电商系统把“执行 PostgreSQL `SELECT 1` 与 Redis `PING`”写进了 Docker/K8s 的 **存活探针（Liveness Probe `/healthz`）** 中。某天凌晨 Redis 进行主从切换闪断了 8 秒钟，监控大盘突然报全站 20 个 FastAPI 容器同时崩溃重启（`CrashLoopBackOff`），业务中断了整整 5 分钟。请解释事故根因与正确设计。

**题 3（为什么绝不能给 Nginx `proxy_next_upstream` 盲目加 `non_idempotent`？）**：  
假设用户在 P3 点击“提交秒杀订单”（`POST /api/v1/orders`），请求打到 `p3-app-1` 后超过 15 秒触发 `proxy_read_timeout`。如果 Nginx 配置了 `proxy_next_upstream ... non_idempotent`，可能会引发什么严重后果？

---

### 7.2 进阶实战题（2 题｜真刀真枪动手 + 架构思考）

**题 4（动手验证 P3 `/readyz` 故障降级！）**：  
在 `projects/p3_flash_commerce` 下启动生产栈 `docker compose --profile prod up -d --wait`，然后执行以下步骤并观察输出：
1. 调用 `http://127.0.0.1:18080/healthz` 与 `http://127.0.0.1:18080/readyz`，确认两者均返回 `200 OK`；
2. 故意暂停 Redis：`docker compose stop redis`；
3. 再次分别请求 `/healthz` 和 `/readyz`——观察到什么核心差异？（验证：应用进程**没死**，`/healthz` 依然 **`200 alive`**，但 `/readyz` 立刻敏锐返回 **`503 Service Unavailable`** 且 `checks.redis` 精准报出错误类型！）
4. 恢复 Redis（`docker compose start redis`）验证 `/readyz` 自动秒回 `200 ready`，最后 `docker compose --profile prod down -v` 清理！

**题 5（架构思考：为什么生产环境容器内 `--workers` 不能盲目按宿主机 CPU 核数乱开？）**：  
假如你在一台 **16 核 / 32GB 内存**的云服务器上部署了 **4 个 P3 容器副本**，且 PostgreSQL 最大连接数 `max_connections = 200`，每个 P3 进程的 SQLAlchemy 连接池配置为 `db_pool_size=10, db_max_overflow=20`（单进程峰值最多占 30 条数据库连接）。如果有人在 `Dockerfile` 里给每个容器盲目配了 `--workers 8`，请算一笔账：高并发秒杀峰值时 PostgreSQL 会发生什么灾难？应该如何统筹配比 `副本数 × Worker 数 × 单进程连接池大小`？

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **根因**：`COPY . .` 排在了 `RUN pip install -r requirements.txt` 之前！Docker 镜像层缓存具有**级联失效**特性——只要前面某一行拷贝的任何一个业务源码文件变了，这一层以及它后面的 `RUN pip install` 缓存都会全部失效！
- **正确改法**：把低频变动的依赖文件与高频变动的业务源码拆开拷贝：
  ```dockerfile
  COPY requirements.txt ./
  RUN pip install --no-cache-dir -r requirements.txt
  COPY src ./src
  ```
  此后只要 `requirements.txt` 没改，前两层 100% 命中缓存，改代码重构建仅需 1~2 秒！

#### 题 2 参考答案
- **事故根因**：Liveness 存活探针的职责是判断**应用进程本身是否死锁/僵死**，失败的动作是**强杀并重启容器**！把外部依赖（Redis/PG）塞进存活探针后，Redis 闪断 8 秒让编排器误判 20 个健康的 FastAPI 容器全部僵死并同时杀掉重启，瞬间形成全站级联雪崩与重连风暴！
- **正确设计**：
  - `/healthz`（存活探针）：零外部 I/O，只确认进程与事件循环活着；
  - `/readyz`（就绪探针）：探活 PG 与 Redis，依赖断开时返回 `503` 通知网关暂时摘除流量，**不杀进程**，等 Redis 8 秒后恢复立刻自动重接流量！

#### 题 3 参考答案
- `proxy_read_timeout` 只意味着 **15 秒内没收到响应**，并不代表 `p3-app-1` 没执行成功——极可能 `p3-app-1` 已经扣完库存并 `COMMIT` 创建了订单，只是最后网络回包慢了！
- 若开启 `non_idempotent`，Nginx 会自动把同一笔 `POST /api/v1/orders` 再重发给 `p3-app-2`，一旦客户端未携带 `Idempotency-Key` 幂等键，就会立刻造成**同一买家重复下单/重复扣款**！因此 Nginx 默认绝不对非幂等 `POST` 重试，写接口的可靠重试必须交由应用层配合幂等键（`M06-L02`）控制。

#### 题 4 参考答案
```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
docker compose --profile prod up -d --wait

# 1. 停掉 Redis 模拟下游缓存故障
docker compose stop redis

# 2. 验证 /healthz 依然 200 alive（绝不触发容器误杀重启！）
Invoke-RestMethod http://127.0.0.1:18080/healthz

# 3. 验证 /readyz 立刻返回 503，精准报告 postgres=ok, redis=error
try {
    Invoke-WebRequest http://127.0.0.1:18080/readyz -UseBasicParsing
} catch {
    $_.Exception.Response.StatusCode.value__          # 输出 503
    $sr = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
    $sr.ReadToEnd()                                    # 输出 {"status":"not_ready",...,"checks":{"postgres":"ok","redis":"error: ..."}}
}

# 4. 恢复 Redis 并清理
docker compose start redis
docker compose --profile prod down -v
```

#### 题 5 参考答案
- **算账（惊悚的连接数爆炸）**：  
  `4 个容器副本 × 8 个 Gunicorn Worker × 单进程峰值 30 条连接 = 960 条数据库连接！`  
  远超 PostgreSQL 的 `max_connections = 200`！秒杀流量一来，超过 80% 的 Worker 会立刻爆出 `FATAL: sorry, too many clients already` 导致全站 500 瘫痪！
- **资深后端统筹配比公式**：  
  必须满足 `总副本数 × 每副本 Worker 数 × (pool_size + max_overflow) < PG max_connections × 0.8`（预留 20% 给后台 Worker、Alembic 迁移与运维排障）！  
  例如：4 副本 × 2 Worker = 8 个进程，单进程配 `pool_size=10, max_overflow=10`（峰值 `8 × 20 = 160 < 200`）；若副本扩展到几十台，则在应用与 PostgreSQL 之间引入 **PgBouncer 连接池中间件** 统一复用连接！

</details>

---

### 7.4 本节验收清单（DoD）

对照 `MASTER_PLAN.md` 的 `M06-L05` 验收标准，全部打勾即宣告本单元通关：

- [ ] 在 `demos/M06/L05/` 对比构建 `Dockerfile.naive` 与 `Dockerfile.multistage`，亲眼观测镜像体积直降 **85%** 且容器运行身份从 `root(0)` 变为 `appuser(10001)`。
- [ ] 跑通 `python .\demos\M06\L05\verify_lb_and_failover.py` 的 `--mode lb` 与 `--mode failover`（验证双副本 50/50 轮询、Gzip 97% 压缩率与停机 1 节点 0 报错无缝切流）。
- [ ] 在 `projects/p3_flash_commerce/` 通过 `docker compose --profile prod --profile mq up -d --build --wait` 一键跑通 P3 生产容器化双副本 + Nginx 网关（`18080`），验通 `/healthz`、`/readyz`、停机切换、Alembic 零漂移与 **29 条全绿测试**。
- [ ] 读懂仓库根目录 `.github/workflows/ci.yml` 的三道门禁逻辑并能说清为何需要 `concurrency` 与 `needs` 依赖编排。

> **下一单元预告（`M06-L06` · 生产级可观测性三大支柱：Metrics、Logs 与 Tracing）**：  
> 服务已经稳稳跑在生产容器和 Nginx 双副本网关后面了，但如果凌晨三点突然有用户反馈“点下单转圈 5 秒才成功”，没有监控的你两眼一抹黑怎么排查？下一课我们将给 P3 接上云原生可观测性全家桶——**Prometheus + Grafana 实时指标大盘**与 **OpenTelemetry + Jaeger 全链路火焰瀑布图**，带你一秒揪出藏在 FastAPI → Redis → PostgreSQL 里的慢请求真凶！
