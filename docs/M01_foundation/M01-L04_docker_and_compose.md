# M01-L04｜一键拥有基础设施：Docker 核心概念与 Compose 入门

> **所属阶段**：M01 计算机通识与现代开发环境基石（第 4 / 4 单元，阶段收官）  
> **前置依赖**：`M01-L01`（PowerShell 终端、路径与环境变量）、`M01-L03`（`.gitignore` 与 `.env` 安全纪律）  
> **适用环境**：Windows 11 + PowerShell + Docker Desktop（WSL 2 后端）+ Conda（Python 3.12）  
> **配套文件**：
> - `demos/M01/L04/docker-compose.yml`（L2 核心对比实验：无卷容器“删库” vs 命名数据卷持久化）
> - `demos/M01/L04/.env.example`（实验环境变量模板）
> - `demos/M01/L04/verify_container.py`（零第三方依赖的跨容器写入与重建对比验证脚本）
> - `env/docker-compose.base.yml` 与 `env/.env.example`（M01~M04 通用 PostgreSQL 16 + Redis 7 基础编排模板）

---

## 0. 本节学习导航与知识点难度分析

学完前 3 节，你已经拥有了干净的 PowerShell 终端、隔离的 Conda Python 环境和 Git 时光机。但后端开发**绝不只是写纯 Python 脚本**——很快你就会用到数据库（PostgreSQL）、内存缓存（Redis）、消息队列（RabbitMQ）等**中间件（Middleware，指为业务代码提供数据存储、缓存加速、消息传递等通用支撑能力的基础设施软件）**。

如果按传统方式把它们一个个装到 Windows 11 上，你会立刻陷入三大噩梦：
1. **安装折磨**：Redis 官方甚至不原生支持 Windows；PostgreSQL 装完会在系统后台注册一堆服务，卸载不干净还会污染注册表。
2. **版本冲突**：项目 A 需要 PostgreSQL 14，项目 B 需要 PostgreSQL 16，本地根本装不下两套互不干扰的数据库。
3. **“在我电脑上能跑”魔咒**：你本地 Windows 跑得好好的，部署到线上 Linux 服务器却因为系统库版本不同直接崩溃。

**Docker** 正是现代后端工程彻底终结这一痛点的标准武器。学完本节，你将能在 Windows 11 下用**一条命令**在 5 秒内拉起任何工业级中间件，用完一键销毁、零残留！

### 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| Docker 安装与运行机制（宿主机、WSL 2、容器 vs 虚拟机） | `L1` | 误以为 Docker 就是“装了一个很重的虚拟机”；不清楚为什么 Windows 跑 Linux 容器必须先打开 Docker Desktop。 |
| **L2 难点 1：镜像（Image）vs 容器（Container）** | `L2` | 经常把“镜像”和“容器”混为一谈；不知道为什么同一个镜像可以同时跑出多个互不干扰的容器，也不理解“容器删了为什么里面写的文件就消失了”。 |
| **L2 难点 2：端口映射、数据卷挂载与环境变量注入** | `L2` | ① 写端口映射 `16379:6379` 时总是搞反“哪个是 Windows 端口、哪个是容器端口”；② 以为容器里开了数据库持久化就万事大吉，忘了挂载数据卷导致容器一重启/重建数据全丢；③ 不明白为什么配置密码要通过环境变量注入而不是写死在镜像里。 |
| Docker Compose 日常核心命令（`up / down / ps / logs / exec`） | `L1` | 分不清 `docker compose stop`、`down`、`down -v` 三者对容器和数据卷的破坏力差异，一不小心敲了 `down -v` 把本地开发库清空。 |

### 本节学完后你能做到什么（DoD 验收目标）
1. **说清核心概念**：能用生活类比准确解释**镜像与容器的区别**、**容器为什么比虚拟机轻量**，以及“容器无状态、数据靠卷存”的工程原则。
2. **看懂并修改 `docker-compose.yml`**：能准确区分**宿主机端口**与**容器内部端口**，能看懂 `ports`、`environment`、`volumes`、`healthcheck` 四大核心配置块。
3. **独立驾驭 Compose 闭环**：能在 Windows 11 PowerShell 中独立完成 `docker compose up -d`、`ps`、`logs`、`exec`、`down` 全流程，并亲手复现“无卷删库 vs 挂卷持久化”实验。

---

## 1. 什么是 Docker？先破除“虚拟机”误区

### 1.1 三个必懂的基础术语

- **宿主机（Host）**：运行 Docker 的那台真实物理电脑——在本课程中就是你面前的这台 **Windows 11 电脑**。
- **容器化（Containerization）与 Docker**：把一个软件以及它运行所需的全部系统依赖（特定版本的系统库、配置文件、运行环境）打包进一个标准化的“集装箱”里，无论搬到 Windows、macOS 还是 Linux 服务器，开箱即跑、行为完全一致。**Docker** 是目前最流行的容器引擎工具。
- **虚拟机（Virtual Machine, VM）vs 容器（Container）**：
  - **虚拟机**像是在你的大房子里“盖了一间带独立地基、独立水电暖气的小房子”——它虚拟出一整套硬件并运行一个完整的**客户操作系统（Guest OS）**，动辄占用几个 GB 内存，开机要等 1 分钟。
  - **容器**则是“在同一个**操作系统内核（OS Kernel，指操作系统最底层直接管硬件、进程与内存的核心程序）**上，用隔离墙隔出来的多个独立单间”——容器只打包应用程序和精简依赖，**共享宿主机（Linux）内核**，启动只需 1~2 秒，内存开销只有几十 MB。

```mermaid
flowchart TB
    subgraph VM["传统虚拟机（重）"]
        direction TB
        V1["App A + 完整 Guest OS (GB级)"]
        V2["App B + 完整 Guest OS (GB级)"]
        HYP["虚拟化层 (Hypervisor)"]
        V1 --> HYP
        V2 --> HYP
    end

    subgraph DK["Docker 容器（轻）"]
        direction TB
        C1["容器 A：Redis + 精简库 (MB级)"]
        C2["容器 B：PostgreSQL + 精简库 (MB级)"]
        ENG["Docker 引擎（共享同一个 Linux 内核）"]
        C1 --> ENG
        C2 --> ENG
    end
```

> **Windows 11 专属原理小贴士：为什么需要 WSL 2？**  
> Docker 容器底层依赖的是 Linux 内核的两项隔离技术：**Namespace（命名空间，负责让每个容器只能看见自己的进程、文件和网络，互不偷窥）** 与 **Cgroups（控制组，负责限制每个容器最多能用多少 CPU 和内存，防止一个容器把整台机器吃死）**。Windows 11 本身是 Windows 内核，因此 **Docker Desktop for Windows** 在后台会自动借助微软官方的 **WSL 2（Windows Subsystem for Linux 2，Windows 内置的轻量级 Linux 子系统）** 提供一个极轻量的 Linux 内核，所有 Linux 容器就运行在这个透明的后台引擎上。所以**每次敲 `docker` 命令前，请确保右下角托盘里的 Docker Desktop 图标已启动就绪**。

### 1.2 Windows 11 安装提示与验证 Docker Desktop 就绪

Docker 采用“客户端 + 后台服务”架构：你在 PowerShell 里敲的 `docker` 命令是 **Docker 客户端（CLI）**，真正负责下载镜像、启停容器的是运行在后台的 **Docker 引擎（Daemon / Engine）**。

> **尚未安装 Docker Desktop？** 请前往官网 `https://www.docker.com/products/docker-desktop/` 下载 **Docker Desktop for Windows (AMD64)**，安装时务必保持勾选 **“Use WSL 2 instead of Hyper-V”**，装完按提示重启电脑并打开 Docker Desktop。

打开 PowerShell，依次运行以下两条命令，确认 Docker 客户端与后台引擎均已正常工作：

```powershell
# 1. 查看 Docker 客户端与 Compose 插件版本
docker --version
docker compose version

# 2. 探测后台 Docker 引擎是否正在运行（输出版本号即表示已就绪）
docker info --format "{{.ServerVersion}}"
```

**预期终端输出**（版本号略有差异属正常）：

```text
Docker version 29.6.2, build dfc4efb
Docker Compose version v2.34.0-desktop.1
29.6.2
```

> **注意命令写法**：现代 Docker 已将 Compose 集成为内置子命令 **`docker compose`（中间是空格）**。如果你在网上看到老教程写 `docker-compose`（带短横线），那是已淘汰的 v1 旧写法，本课程统一使用 **`docker compose`**。

---

## 2. L2 难点 1：镜像（Image）vs 容器（Container）

初学者最常问：“我执行了 `docker compose up`，它下载的 `redis:7-alpine` 到底是镜像还是容器？我改了里面的数据，下次再起一个新容器会受影响吗？”

### 2.1 “四段式”核心概念拆解

- **生活类比引入（蛋糕模具 vs 烤出来的蛋糕）**：
  - **镜像（Image）** = **不锈钢蛋糕模具 + 菜谱蓝图（只读、不可修改）**。它静态躺在磁盘上，里面打包了软件的程序文件与默认配置。
  - **容器（Container）** = **用这个模具烤出来的一个个真实蛋糕（运行中的动态实例）**。你可以用**同一个** `redis:7-alpine` 镜像，同时烤出 2 个、甚至 10 个完全独立的 Redis 容器：给蛋糕 A 涂草莓酱（写入数据），完全不会污染模具（镜像），也不会影响蛋糕 B！
  - **镜像仓库（Registry）与标签（Tag）**：`redis:7-alpine` 中，冒号前面的 `redis` 是镜像名（默认从全球最大的公开镜像仓库 **Docker Hub** 下载），冒号后面的 `7-alpine` 是**标签（Tag，相当于版本号与基础系统说明）**——这里指 Redis 7 版本，基于体积极小（仅几 MB）的 Alpine Linux 构建，非常省硬盘和内存。

```mermaid
flowchart LR
    IMG["只读镜像 Image\nredis:7-alpine\n（静态蓝图，永不被修改）"]
    C1["容器 A：m01_l04_redis_ephemeral\n[只读镜像层] + [独立可写层 A]\n写入数据仅存于可写层 A"]
    C2["容器 B：m01_l04_redis_persistent\n[只读镜像层] + [独立可写层 B]\n/data 挂载到外部命名数据卷"]
    VOL[("命名数据卷 Named Volume\npyexpert_m01_l04_redis_data\n独立于容器生命周期")]

    IMG -- "实例化运行" --> C1
    IMG -- "实例化运行" --> C2
    C2 <--> VOL
```

- **揭示的底层原理（只读镜像层 + 容器可写层）**：
  - Docker 镜像由一层层**只读文件层（Read-Only Layers）**叠加而成。
  - 当你启动一个容器时，Docker 只是在只读镜像的最顶层**盖了一张极薄的“透明便利贴”——容器可写层（Container Writable Layer）**。容器运行期间产生的新文件、修改的配置，默认全写在这张便利贴上。
  - **致命推论**：一旦容器被销毁（`docker compose down`），这张“便利贴”会连同容器一起被撕掉扔进垃圾桶！这就是**“容器天生是无状态（Stateless，即不自己长期保存业务数据，坏了就删、随时重建）的”**背后的物理真相。

---

## 3. L2 难点 2：端口映射、数据卷挂载与环境变量注入

既然容器是一个与外界隔离的“独立单间”，我们就会立刻遇到三个现实问题：
1. **外面怎么连进去？** → 靠 **端口映射（Port Mapping）**
2. **容器删了数据怎么不丢？** → 靠 **数据卷挂载（Volume Mounting）**
3. **不改镜像怎么给容器传密码和配置？** → 靠 **环境变量注入（Environment Variable Injection）**

### 3.1 三个核心机制的生活类比

1. **端口映射（`宿主机端口:容器内部端口`）**
   - **端口（Port）**：可以理解为电脑上不同网络服务的“房间号”（范围 `0 ~ 65535`）。比如 Redis 默认住在 `6379` 房间，PostgreSQL 默认住在 `5432` 房间。
   - **映射规则（永远是 `左边宿主机 : 右边容器`）**：每个容器都有自己独立的门牌号系统。容器 A 里的 Redis 住 `6379`，容器 B 里的 Redis **也**住 `6379`，彼此完全不冲突。但要让你的 Windows 宿主机能同时访问它俩，就必须在宿主机马路边挂两个不同的门铃转接箱：
     - `16379:6379` → 访问 Windows 本机 `127.0.0.1:16379`，Docker 自动转发到容器 A 的 `6379`。
     - `16380:6379` → 访问 Windows 本机 `127.0.0.1:16380`，Docker 自动转发到容器 B 的 `6379`。

```mermaid
flowchart LR
    PY["你的 Python 脚本\n（运行在 Windows 11 宿主机）"]
    P1["宿主机端口\n127.0.0.1:16379"]
    P2["宿主机端口\n127.0.0.1:16380"]
    C1["容器 A：redis_ephemeral\n容器内部端口 :6379"]
    C2["容器 B：redis_persistent\n容器内部端口 :6379"]

    PY --> P1
    PY --> P2
    P1 -- "端口映射 16379:6379" --> C1
    P2 -- "端口映射 16380:6379" --> C2
```

   - > 术语补充：**`127.0.0.1`**（也叫 **`localhost`**）是每台电脑用来指代“我自己”的**回环地址（Loopback Address）**；而你在 `docker compose ps` 里看到的 **`0.0.0.0:16379`** 表示“监听宿主机上所有网卡的 `16379` 端口”（包含 `127.0.0.1`）。

2. **数据卷（Volume）**
   - **命名数据卷（Named Volume）**：像“酒店前台为你单独开的长期保险箱”，由 Docker 引擎专门管理。我们在配置里写 `m01_l04_redis_data:/data`，意思是把容器内部的 `/data` 目录（Redis 保存数据文件的目录）直接对接到外部保险箱 `m01_l04_redis_data`。哪怕退房换新房（销毁并重建容器），只要新容器继续挂接这个保险箱，数据毫发无损！
   - **绑定挂载（Bind Mount）**：把你 Windows 硬盘上的某个具体文件夹（如 `./config:/etc/app`）直接映射到容器里，常用于开发环境实时挂载配置文件或代码；而**数据库、缓存等持久化存储，在 Windows + WSL 2 下强烈推荐用命名数据卷（Named Volume）**，因为跨 Windows/Linux 文件系统的 Bind Mount 性能极差，而 Named Volume 直接存于 WSL 2 的原生 Linux 文件系统中，速度极快。

3. **环境变量注入（`environment` + `.env`）**
   - 工业界有一条铁律：**配置与代码分离，密码绝不写死在镜像里**。同一份 `redis:7-alpine` 镜像，通过 `docker-compose.yml` 的 `environment` 字段注入 `REDIS_PASSWORD`，既能在本地开发环境设简单密码，也能在线上生产环境换成 32 位强密码。
   - 配合 M01-L03 学过的安全纪律：真实 `.env` 文件已被根目录 `.gitignore` 忽略，仓库里只提交脱敏模板 `.env.example`。

---

## 4. L2 综合实证 Demo：容器“删库” vs 数据卷持久化对比实验

光听概念不够深刻，现在我们亲手用 **Docker Compose（通过一份“声明式”配置文件——即只需写明“我想要哪些服务、端口和卷”，无需手写一步步创建脚本——来一键管理多个容器、网络与数据卷的工具）** 做一场真刀真枪的对照实验！配置文件采用 **YAML（一种靠空格缩进表达层级关系的纯文本格式，扩展名通常为 `.yml`；注意 YAML 严禁使用 Tab 键缩进，必须用空格）** 编写。

### 4.1 “四段式”Demo 设计卡

- **生活类比引入**：同时入住同一家酒店的两间同款客房（同一镜像 `redis:7-alpine`）——**房间 A（对照组）**把贵重物品直接放床头柜（容器内部可写层）；**房间 B（实验组）**把贵重物品存进前台长期保险箱（命名数据卷）。随后同时退房再重新办理入住（`down` 再 `up -d`），看看哪一间的东西还在。
- **最小可运行代码**：
  1. `demos/M01/L04/docker-compose.yml`：一键编排两个开启了 **AOF（Append-Only File，Redis 将每次写操作追加记录到磁盘日志以防重启丢数据的机制）** 的 Redis 容器，一个不挂卷（端口 `16379`），一个挂命名卷（端口 `16380`），并同时注入自定义环境变量与访问密码。
  2. `demos/M01/L04/.env.example`：环境变量配置模板。
  3. `demos/M01/L04/verify_container.py`：仅用 Python 标准库 `socket`（零第三方依赖）直接向两个容器发送最简 Redis 文本协议命令（`AUTH` / `PING` / `SET` / `GET`），自动对比销毁前后的读取结果。
- **预期观测现象**：
  - 销毁前运行 `write`：两个容器都返回 `PONG`、`OK`，并成功读回 `"Hello from Docker Volume! (持久化验证数据)"`。
  - 执行 `docker compose down` 再 `up -d` 重建后运行 `read`：**对照组 A（`16379`）读回 `None`（数据彻底丢失）**；**实验组 B（`16380`）依然完好读回原始字符串**！
- **揭示的底层原理**：
  - 即使数据库/缓存软件自身开启了磁盘持久化（`--appendonly yes`），**只要没有把落盘目录挂载到外部数据卷，容器一旦销毁重建，数据依然会灰飞烟灭**。数据持久化必须由“软件落盘 + 容器挂载 Volume”双保险共同保证。

### 4.2 完整配套代码逐行精读

#### 文件 1：`demos/M01/L04/docker-compose.yml`

```yaml
# ==============================================================================
# M01-L04 最小化对比实验：容器无状态“删库” vs 数据卷（Volume）持久化
# 路径：demos/M01/L04/docker-compose.yml
#
# 使用方式（Windows 11 PowerShell，先 cd 到 demos\M01\L04 或用 -f 指定路径）：
#   启动服务：docker compose -f .\demos\M01\L04\docker-compose.yml up -d
#   查看状态：docker compose -f .\demos\M01\L04\docker-compose.yml ps
#   查看日志：docker compose -f .\demos\M01\L04\docker-compose.yml logs
#   销毁容器（保留数据卷）：docker compose -f .\demos\M01\L04\docker-compose.yml down
#   彻底清理（连同数据卷一起删除）：docker compose -f .\demos\M01\L04\docker-compose.yml down -v
# ==============================================================================

name: pyexpert-m01-l04

services:
  # ----------------------------------------------------------------------------
  # 对照组 A：无数据卷容器（临时工）
  # 说明：即使开启了 Redis AOF 落盘（--appendonly yes），因为 /data 未挂载数据卷，
  #       文件只写在容器内部的可写层，一旦容器被 down 销毁，数据立刻彻底消失。
  # ----------------------------------------------------------------------------
  redis_ephemeral:
    image: redis:7-alpine
    container_name: m01_l04_redis_ephemeral
    ports:
      # 宿主机端口:容器内部端口（避免与本机可能已有的 6379 冲突）
      - "${EPHEMERAL_PORT:-16379}:6379"
    environment:
      # 注入自定义环境变量，供 docker compose exec 查看验证
      DEMO_ROLE: "ephemeral-no-volume"
      REDIS_PASSWORD: "${REDIS_PASSWORD:-pyexpert_demo_123}"
    command:
      - "sh"
      - "-c"
      - 'exec redis-server --appendonly yes --requirepass "$$REDIS_PASSWORD"'
    healthcheck:
      test: ["CMD-SHELL", 'redis-cli -a "$$REDIS_PASSWORD" ping | grep -q PONG']
      interval: 5s
      timeout: 3s
      retries: 5

  # ----------------------------------------------------------------------------
  # 实验组 B：挂载命名数据卷（Named Volume）的容器（正式工）
  # 说明：将容器内的 /data 目录绑定到名为 m01_l04_redis_data 的 Docker 命名卷。
  #       即使执行 docker compose down 销毁容器并重建，数据依然完好无损。
  # ----------------------------------------------------------------------------
  redis_persistent:
    image: redis:7-alpine
    container_name: m01_l04_redis_persistent
    ports:
      # 同一份镜像启动第二个容器：容器内部依然监听 6379，宿主机映射到 16380 互不冲突
      - "${PERSISTENT_PORT:-16380}:6379"
    environment:
      DEMO_ROLE: "persistent-with-volume"
      REDIS_PASSWORD: "${REDIS_PASSWORD:-pyexpert_demo_123}"
    command:
      - "sh"
      - "-c"
      - 'exec redis-server --appendonly yes --requirepass "$$REDIS_PASSWORD"'
    volumes:
      # 命名卷名称:容器内挂载路径
      - m01_l04_redis_data:/data
    healthcheck:
      test: ["CMD-SHELL", 'redis-cli -a "$$REDIS_PASSWORD" ping | grep -q PONG']
      interval: 5s
      timeout: 3s
      retries: 5

# 顶层声明命名数据卷（由 Docker 引擎统一托管生命周期）
volumes:
  m01_l04_redis_data:
    name: pyexpert_m01_l04_redis_data
```

> **YAML 配置里的 4 个工程小细节（新手常看晕，这里直接点破）**：
> 1. **`${VAR:-默认值}`**：Docker Compose 的变量插值语法。意思是“如果同目录 `.env` 文件或系统环境变量里有 `VAR`，就用它的值；否则自动使用 `:-` 后面的默认值”。这样即使你还没创建 `.env` 文件，配置也能开箱即跑。
> 2. **`$$REDIS_PASSWORD`（双美元符号）**：单 `$` 会被宿主机上的 Docker Compose 提前解析替换；写两个 `$$` 是告诉 Compose“先转义成一个 `$`，留到容器内部运行 `sh` 时再去读取容器里的环境变量 `REDIS_PASSWORD`”。
> 3. **`exec redis-server ...` 里的 `exec`**：如果不加 `exec`，容器的 1 号主进程（PID 1）是外壳 `sh`，执行 `docker compose down` 时停机信号可能传不到 `redis-server`，导致每次关闭都要白等 10 秒强制超时；加上 `exec` 会让 `redis-server` 直接接管 1 号进程，收到停止信号瞬间优雅保存数据并退出。
> 4. **`healthcheck`（健康检查）**：容器进程启动了不代表服务已经准备好接受连接。配置健康检查后，Docker 会每 5 秒在容器里执行一次 `redis-cli ping`，返回 `PONG` 才把状态标为 `(healthy)`，配合 `up -d --wait` 可以确保服务彻底就绪再执行下一条命令。

#### 文件 2：`demos/M01/L04/.env.example`

```dotenv
# ==============================================================================
# M01-L04 Docker Compose 环境变量模板（可安全提交到 Git）
# 使用方式：复制为同目录 .env 文件后修改参数，切勿提交真实 .env！
#   Copy-Item .\demos\M01\L04\.env.example .\demos\M01\L04\.env
# ==============================================================================

# 两个实验 Redis 容器共用的访问密码（用于演示环境变量注入）
REDIS_PASSWORD=pyexpert_demo_123

# 宿主机映射端口（容器内部始终为 6379）
EPHEMERAL_PORT=16379
PERSISTENT_PORT=16380
```

#### 文件 3：`demos/M01/L04/verify_container.py`

> **为什么这个脚本不 `import redis`？**  
> 因为在 M01 阶段你的 `pyexpert` 环境里还没有安装第三方 `redis` 客户端库。我们只用 Python 内置的标准库 **`socket`（操作系统提供的底层网络通信接口，后续 `M04-L01` 会手写网络程序深入讲解）**，直接发送 Redis 的明文指令协议（**RESP，Redis Serialization Protocol，即 Redis 客户端与服务端之间约定的简单文本对话格式**），既做到**零依赖开箱即跑**，又能让你直观体会“Python 程序通过 `127.0.0.1:端口` 与 Docker 容器通信”的真实过程。

```python
r"""M01-L04 容器端口映射与数据卷持久化对比验证脚本。

设计特点：
1. 仅使用 Python 标准库（socket / argparse / pathlib），无需额外安装第三方依赖。
2. 直接通过 TCP Socket 发送最简 Redis 文本协议（RESP），向两个容器写入/读取同一份数据：
   - 对照组 A（默认 127.0.0.1:16379）：未挂载数据卷的 redis_ephemeral 容器
   - 实验组 B（默认 127.0.0.1:16380）：挂载了命名卷的 redis_persistent 容器

运行方式（Windows 11 PowerShell，工作区根目录）：
    # 第 1 步：向两个容器写入相同数据并验证
    python .\demos\M01\L04\verify_container.py write

    # 第 2 步：销毁并重建容器（依次执行 down 与 up -d --wait）后，再次读取对比
    python .\demos\M01\L04\verify_container.py read
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
from dataclasses import dataclass
from pathlib import Path

DEMO_KEY = "pyexpert:m01_l04:message"
DEMO_VALUE = "Hello from Docker Volume! (持久化验证数据)"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_EPHEMERAL_PORT = 16379
DEFAULT_PERSISTENT_PORT = 16380
DEFAULT_PASSWORD = "pyexpert_demo_123"


@dataclass(frozen=True)
class RedisTarget:
    """表示一个待连接的 Redis 容器目标。"""

    label: str
    host: str
    port: int
    password: str


def load_dotenv_file(env_path: Path) -> dict[str, str]:
    """轻量读取同目录 .env 文件（不依赖第三方 python-dotenv 库）。"""
    result: dict[str, str] = {}
    if not env_path.is_file():
        return result

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def encode_resp_command(*args: str) -> bytes:
    """将命令参数编码为 Redis RESP 协议字节流。

    例如 ("PING",) -> b"*1\r\n$4\r\nPING\r\n"
    """
    parts = [f"*{len(args)}\r\n".encode("utf-8")]
    for arg in args:
        encoded = arg.encode("utf-8")
        parts.append(f"${len(encoded)}\r\n".encode("utf-8"))
        parts.append(encoded + b"\r\n")
    return b"".join(parts)


def read_resp_reply(sock: socket.socket) -> str | None:
    """解析最基础的 Redis RESP 单行/批量字符串响应。"""
    reader = sock.makefile("rb")
    try:
        header = reader.readline()
        if not header:
            raise ConnectionError("连接被对端提前关闭，未收到任何响应。")

        prefix = header[:1]
        body = header[1:].rstrip(b"\r\n")

        if prefix == b"+":
            return body.decode("utf-8")
        if prefix == b"-":
            raise RuntimeError(f"Redis 返回错误：{body.decode('utf-8')}")
        if prefix == b":":
            return body.decode("utf-8")
        if prefix == b"$":
            length = int(body)
            if length == -1:
                return None
            payload = reader.read(length)
            reader.read(2)  # 丢弃末尾的 \r\n
            return payload.decode("utf-8")

        raise RuntimeError(f"无法识别的 Redis 响应头：{header!r}")
    finally:
        reader.close()


def send_redis_commands(target: RedisTarget, commands: list[tuple[str, ...]]) -> list[str | None]:
    """建立一次 TCP 连接，依次执行认证与多条命令并返回结果列表。"""
    replies: list[str | None] = []
    with socket.create_connection((target.host, target.port), timeout=3.0) as sock:
        if target.password:
            sock.sendall(encode_resp_command("AUTH", target.password))
            auth_reply = read_resp_reply(sock)
            if auth_reply != "OK":
                raise RuntimeError(f"AUTH 认证失败：{auth_reply}")

        for cmd in commands:
            sock.sendall(encode_resp_command(*cmd))
            replies.append(read_resp_reply(sock))
    return replies


def build_targets() -> list[RedisTarget]:
    """合并 .env 与系统环境变量，生成两个待检测容器的目标配置。"""
    env_file = Path(__file__).resolve().parent / ".env"
    file_env = load_dotenv_file(env_file)

    def get_setting(name: str, default: str) -> str:
        return os.environ.get(name) or file_env.get(name) or default

    password = get_setting("REDIS_PASSWORD", DEFAULT_PASSWORD)
    ephemeral_port = int(get_setting("EPHEMERAL_PORT", str(DEFAULT_EPHEMERAL_PORT)))
    persistent_port = int(get_setting("PERSISTENT_PORT", str(DEFAULT_PERSISTENT_PORT)))

    return [
        RedisTarget(
            label="对照组 A（无数据卷 redis_ephemeral）",
            host=DEFAULT_HOST,
            port=ephemeral_port,
            password=password,
        ),
        RedisTarget(
            label="实验组 B（挂命名卷 redis_persistent）",
            host=DEFAULT_HOST,
            port=persistent_port,
            password=password,
        ),
    ]


def handle_write(targets: list[RedisTarget]) -> int:
    """向两个容器写入相同的测试数据，并立刻读回确认。"""
    print("=== [阶段 1] 向两个 Redis 容器写入测试数据 ===\n")
    all_ok = True

    for target in targets:
        print(f"-> 正在连接 {target.label} [{target.host}:{target.port}] ...")
        try:
            ping_reply, set_reply, get_reply = send_redis_commands(
                target,
                [
                    ("PING",),
                    ("SET", DEMO_KEY, DEMO_VALUE),
                    ("GET", DEMO_KEY),
                ],
            )
            print(f"   PING 响应 : {ping_reply}")
            print(f"   SET  响应 : {set_reply}")
            print(f"   GET  回读 : {get_reply}")
            print("   状态      : [OK] 写入并验证成功！\n")
        except (OSError, RuntimeError) as exc:
            all_ok = False
            print(f"   状态      : [FAIL] 连接或写入失败 -> {exc}")
            print("   排错提示  : 请确认 Docker Desktop 已启动，且已运行：")
            print("               docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d\n")

    if all_ok:
        print("下一步实验操作（模拟“销毁并重建容器”）：")
        print("  1. docker compose -f .\\demos\\M01\\L04\\docker-compose.yml down")
        print("  2. docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d --wait")
        print("  3. python .\\demos\\M01\\L04\\verify_container.py read")
        return 0
    return 1


def handle_read(targets: list[RedisTarget]) -> int:
    """在容器销毁重建后，从两个容器读取数据并对比持久化结果。"""
    print("=== [阶段 2] 容器重建后，读取数据对比持久化效果 ===\n")
    results: dict[str, str | None] = {}

    for target in targets:
        print(f"-> 正在检查 {target.label} [{target.host}:{target.port}] ...")
        try:
            ping_reply, value = send_redis_commands(
                target,
                [
                    ("PING",),
                    ("GET", DEMO_KEY),
                ],
            )
            results[target.label] = value
            print(f"   PING 响应 : {ping_reply}")
            if value is None:
                print("   GET  结果 : None（数据已彻底丢失！）\n")
            else:
                print(f"   GET  结果 : {value}（数据完好无损！）\n")
        except (OSError, RuntimeError) as exc:
            print(f"   状态      : [FAIL] 连接失败 -> {exc}\n")
            return 1

    print("=== 实验结论汇总 ===")
    ephemeral_val = results[targets[0].label]
    persistent_val = results[targets[1].label]

    if ephemeral_val is None and persistent_val == DEMO_VALUE:
        print("[验证通过] 完美复现预期现象：")
        print("  - 无卷容器（16379）：容器销毁重建后数据归零（容器默认是无状态的）。")
        print("  - 挂卷容器（16380）：数据安全保存在命名卷中，重建容器后完整保留！")
    elif ephemeral_val == DEMO_VALUE and persistent_val == DEMO_VALUE:
        print("[提示] 两个容器里的数据都还在，说明你还没有执行 down 销毁重建容器。")
        print("       请先运行 docker compose -f .\\demos\\M01\\L04\\docker-compose.yml down")
        print("       再运行   docker compose -f .\\demos\\M01\\L04\\docker-compose.yml up -d --wait")
    else:
        print(f"[异常状态] 对照组={ephemeral_val!r}，实验组={persistent_val!r}")
        print("           如果是首次运行，请先执行 write 子命令写入测试数据。")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(
        description="M01-L04 Docker 端口映射与数据卷持久化对比验证工具"
    )
    parser.add_argument(
        "action",
        choices=["write", "read"],
        help="write: 向两个容器写入测试数据；read: 重建容器后读取并对比数据",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    # 兼容 Windows PowerShell 控制台 UTF-8 输出
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args(argv if argv is not None else sys.argv[1:])
    targets = build_targets()

    if args.action == "write":
        return handle_write(targets)
    return handle_read(targets)


if __name__ == "__main__":
    raise SystemExit(main())
```

### 4.3 手把手实操：5 步亲眼见证“容器删库”与“卷救命”

请确保当前 PowerShell 位于工作区根目录 `e:\workspace\pythonExpert`（若已配置 Conda，先执行 `conda activate pyexpert`）。

#### 第 1 步：一键拉起双容器并等待健康检查通过

```powershell
docker compose -f .\demos\M01\L04\docker-compose.yml up -d --wait
docker compose -f .\demos\M01\L04\docker-compose.yml ps
```

> 参数解读：`-f` 指定编排文件路径；`-d`（`detach`）表示在后台运行，不霸占当前终端窗口；`--wait` 会等待所有配置了 `healthcheck` 的容器变为 `healthy` 后再返回。

**预期终端输出**（首次运行会先自动下载 `redis:7-alpine` 镜像，耗时几秒到十几秒）：

```text
 Network pyexpert-m01-l04_default Creating
 Network pyexpert-m01-l04_default Created
 Volume pyexpert_m01_l04_redis_data Creating
 Volume pyexpert_m01_l04_redis_data Created
 Container m01_l04_redis_persistent Creating
 Container m01_l04_redis_ephemeral Creating
 Container m01_l04_redis_persistent Created
 Container m01_l04_redis_ephemeral Created
 Container m01_l04_redis_ephemeral Starting
 Container m01_l04_redis_persistent Starting
 Container m01_l04_redis_persistent Started
 Container m01_l04_redis_ephemeral Started
 Container m01_l04_redis_persistent Waiting
 Container m01_l04_redis_ephemeral Waiting
 Container m01_l04_redis_persistent Healthy
 Container m01_l04_redis_ephemeral Healthy
NAME                       IMAGE            COMMAND                  SERVICE            CREATED         STATUS                   PORTS
m01_l04_redis_ephemeral    redis:7-alpine   "docker-entrypoint.s…"   redis_ephemeral    7 seconds ago   Up 5 seconds (healthy)   0.0.0.0:16379->6379/tcp, [::]:16379->6379/tcp
m01_l04_redis_persistent   redis:7-alpine   "docker-entrypoint.s…"   redis_persistent   7 seconds ago   Up 5 seconds (healthy)   0.0.0.0:16380->6379/tcp, [::]:16380->6379/tcp
```

盯住最后一列 `PORTS`：`0.0.0.0:16379->6379/tcp` 和 `0.0.0.0:16380->6379/tcp`——同一个镜像跑出了两个容器，内部都是 `6379`，外部通过宿主机不同端口井水不犯河水！

#### 第 2 步：向两个容器写入相同测试数据，并验证环境变量注入

```powershell
# 1. 运行 Python 验证脚本，同时向 16379 和 16380 写入测试数据
python .\demos\M01\L04\verify_container.py write

# 2. 用 docker compose exec 进入容器内部，读取我们注入的环境变量 DEMO_ROLE
docker compose -f .\demos\M01\L04\docker-compose.yml exec redis_ephemeral printenv DEMO_ROLE
docker compose -f .\demos\M01\L04\docker-compose.yml exec redis_persistent printenv DEMO_ROLE
```

**预期终端输出**：

```text
=== [阶段 1] 向两个 Redis 容器写入测试数据 ===

-> 正在连接 对照组 A（无数据卷 redis_ephemeral） [127.0.0.1:16379] ...
   PING 响应 : PONG
   SET  响应 : OK
   GET  回读 : Hello from Docker Volume! (持久化验证数据)
   状态      : [OK] 写入并验证成功！

-> 正在连接 实验组 B（挂命名卷 redis_persistent） [127.0.0.1:16380] ...
   PING 响应 : PONG
   SET  响应 : OK
   GET  回读 : Hello from Docker Volume! (持久化验证数据)
   状态      : [OK] 写入并验证成功！

下一步实验操作（模拟“销毁并重建容器”）：
  1. docker compose -f .\demos\M01\L04\docker-compose.yml down
  2. docker compose -f .\demos\M01\L04\docker-compose.yml up -d --wait
  3. python .\demos\M01\L04\verify_container.py read
ephemeral-no-volume
persistent-with-volume
```

#### 第 3 步：模拟容器销毁并重建（注意：不要加 `-v`！）

```powershell
docker compose -f .\demos\M01\L04\docker-compose.yml down
docker compose -f .\demos\M01\L04\docker-compose.yml up -d --wait
```

**预期终端输出**：

```text
 Container m01_l04_redis_ephemeral Stopping
 Container m01_l04_redis_persistent Stopping
 Container m01_l04_redis_ephemeral Stopped
 Container m01_l04_redis_ephemeral Removing
 Container m01_l04_redis_ephemeral Removed
 Container m01_l04_redis_persistent Stopped
 Container m01_l04_redis_persistent Removing
 Container m01_l04_redis_persistent Removed
 Network pyexpert-m01-l04_default Removing
 Network pyexpert-m01-l04_default Removed
 Network pyexpert-m01-l04_default Creating
 Network pyexpert-m01-l04_default Created
 Container m01_l04_redis_persistent Creating
 Container m01_l04_redis_ephemeral Creating
 ...
 Container m01_l04_redis_persistent Healthy
 Container m01_l04_redis_ephemeral Healthy
```

仔细观察输出：容器和网络都被 `Removed` 销毁重建了，但 **Volume（`pyexpert_m01_l04_redis_data`）没有被删除**！

#### 第 4 步：见证奇迹——再次读取两个容器的数据

```powershell
python .\demos\M01\L04\verify_container.py read
```

**预期终端输出**：

```text
=== [阶段 2] 容器重建后，读取数据对比持久化效果 ===

-> 正在检查 对照组 A（无数据卷 redis_ephemeral） [127.0.0.1:16379] ...
   PING 响应 : PONG
   GET  结果 : None（数据已彻底丢失！）

-> 正在检查 实验组 B（挂命名卷 redis_persistent） [127.0.0.1:16380] ...
   PING 响应 : PONG
   GET  结果 : Hello from Docker Volume! (持久化验证数据)（数据完好无损！）

=== 实验结论汇总 ===
[验证通过] 完美复现预期现象：
  - 无卷容器（16379）：容器销毁重建后数据归零（容器默认是无状态的）。
  - 挂卷容器（16380）：数据安全保存在命名卷中，重建容器后完整保留！
```

#### 第 5 步：实验结束，彻底清理现场（含数据卷）

```powershell
# 加上 -v 参数，连同本次实验创建的命名数据卷一起清理干净，不留垃圾
docker compose -f .\demos\M01\L04\docker-compose.yml down -v
```

**预期终端输出**：

```text
 Container m01_l04_redis_persistent Stopping
 Container m01_l04_redis_ephemeral Stopping
 ...
 Volume pyexpert_m01_l04_redis_data Removing
 Volume pyexpert_m01_l04_redis_data Removed
 Network pyexpert-m01-l04_default Removed
```

---

## 5. Docker Compose 日常高频命令速查表

在日常后端开发中，你 95% 的时间只会用到下面这 6 条命令（进入包含 `docker-compose.yml` 的目录后，可以省略 `-f ...`）：

| 命令 | 作用 | 关键注意事项 |
| :--- | :--- | :--- |
| `docker compose up -d` | 后台创建并启动所有服务 | 加 `--wait` 可等所有健康检查变绿再返回 |
| `docker compose ps` | 查看当前编排的容器状态与端口映射 | 重点盯住 `STATUS`（是否 `healthy`）和 `PORTS` |
| `docker compose logs -f <服务名>` | 实时滚动追踪某个服务的日志 | `-f` 表示持续追踪，按 **`Ctrl + C`** 退出查看（不会停掉容器！） |
| `docker compose exec <服务名> <命令>` | 在**运行中**的容器里执行一条命令 | 例如进入交互终端：`docker compose exec redis_persistent sh`（敲 `exit` 退出） |
| `docker compose down` | 停止并**删除容器与网络**，但**保留命名数据卷** | 日常下班关环境、升级镜像版本时最常用 |
| `docker compose down -v` | 停止并删除容器、网络 **+ 永久删除命名数据卷** | **高危“删库”命令！** 仅用于彻底重置脏数据或清理临时实验 |
| `docker images` / `docker volume ls` | 查看本机已下载的所有镜像 / 已创建的所有命名数据卷 | 直观区分“静态镜像”与“持久化数据卷”，方便定期排查磁盘占用 |

> **Why：为什么不要混淆 `stop`、`down` 与 `down -v`？**
> - `docker compose stop`：只是“暂停关机”，容器还留在硬盘里，下次 `start` 秒开，数据全在。
> - `docker compose down`：拆除房子（删容器），但**保险箱（命名数据卷）留着**。
> - `docker compose down -v`：**连房子带保险箱一起炸平**！在真实项目开发库上敲 `-v` 前，务必停顿 2 秒确认自己真的要清空所有表和数据。

---

## 6. 提前备好全阶段弹药库：`env/docker-compose.base.yml`

为了让你在后续 `M04`（数据库与缓存）之前就能随时一键拉起工业级基础设施，我们已按总纲规范在 `env/` 目录为你准备好了通用的 **PostgreSQL 16 + Redis 7** 编排模板：

#### `env/docker-compose.base.yml`

```yaml
# ==============================================================================
# M01 ~ M04 通用基础中间件编排模板（PostgreSQL 16 + Redis 7）
# 路径：env/docker-compose.base.yml
# 说明：供后续阶段快速一键拉起本地数据库与缓存服务；所有敏感配置均支持通过
#       同目录 .env 文件（由 env/.env.example 复制）覆盖。
#
# 使用方式（Windows 11 PowerShell）：
#   一键启动：docker compose -f .\env\docker-compose.base.yml up -d
#   查看状态：docker compose -f .\env\docker-compose.base.yml ps
#   停止销毁：docker compose -f .\env\docker-compose.base.yml down
# ==============================================================================

name: pyexpert-base

services:
  postgres:
    image: postgres:16-alpine
    container_name: pyexpert_base_postgres
    ports:
      - "${PG_PORT:-5432}:5432"
    environment:
      POSTGRES_USER: "${PG_USER:-pyexpert}"
      POSTGRES_PASSWORD: "${PG_PASSWORD:-pyexpert_dev_pass}"
      POSTGRES_DB: "${PG_DB:-pyexpert_db}"
      TZ: "Asia/Shanghai"
    volumes:
      - pyexpert_base_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${PG_USER:-pyexpert} -d ${PG_DB:-pyexpert_db}"]
      interval: 5s
      timeout: 3s
      retries: 10

  redis:
    image: redis:7-alpine
    container_name: pyexpert_base_redis
    ports:
      - "${REDIS_PORT:-6379}:6379"
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - pyexpert_base_redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

volumes:
  pyexpert_base_pgdata:
    name: pyexpert_base_pgdata
  pyexpert_base_redis_data:
    name: pyexpert_base_redis_data
```

> **现在不需要一直开着它**（省内存）；你可以记住它的位置，等学到 M04 或想自己提前玩数据库时，随时一条 `up -d` 即可拉起！

---

## 7. Windows 11 专属踩坑与排错指南（踩坑清单）

| 序号 | 常见报错或异常现象 | 根因诊断 | 一步到位解决方案 |
| :---: | :--- | :--- | :--- |
| **1** | `error during connect: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified` | Docker Desktop 应用程序没有启动，或正在开机初始化中。 | 在 Windows 开始菜单打开 **Docker Desktop**，等左下角状态条变成绿色 `Engine running` 后再重试命令。 |
| **2** | 拉取 `redis:7-alpine` 时卡住很久或报 `TLS handshake timeout` / `context deadline exceeded` | 国内直连 Docker Hub 网络波动或超时。 | 打开 Docker Desktop → 右上角齿轮 **Settings** → **Docker Engine**（配置国内镜像加速源）或 **Resources → Proxies**（如果你本地有合法网络代理，填入 HTTP/HTTPS 代理地址）→ 点击 **Apply & restart**。 |
| **3** | `Bind for 0.0.0.0:16379 failed: port is already allocated` 或 `Ports are not available` | 宿主机端口已被其他程序占用，或者落入了 Windows Hyper-V 的动态保留端口区间。 | 1. 用 `netstat -ano \| findstr 16379` 查谁占了端口；<br>2. 最省事的解法：复制 `.env.example` 为 `.env`，把 `EPHEMERAL_PORT` 改成未占用端口（如 `26379`），再重新 `up -d`。 |
| **4** | `docker compose exec` 报错 `the input device is not a TTY` | 在非交互式脚本或某些终端包装器里执行了需要**伪终端（TTY，即模拟人类键盘交互的命令行会话界面）**的命令。 | 给 `exec` 加上 **`-T`** 参数关闭伪终端分配，例如：`docker compose exec -T redis_ephemeral printenv DEMO_ROLE`。 |
| **5** | 开着 Docker 写一天代码，任务管理器里 `VmmemWSL` 进程吃掉十几 GB 内存 | WSL 2 默认最多可能占用宿主机 50% 内存且不会立刻归还 Windows。 | 在 `C:\Users\<你的用户名>\.wslconfig` 文件中写入：<br>`[wsl2]`<br>`memory=4GB`<br>`autoMemoryReclaim=gradual`<br>保存后在 PowerShell 执行 `wsl --shutdown` 再重启 Docker Desktop 即可立省内存。 |
| **6** | 敲 `docker compose` 提示 `unknown command` 或报错找不到文件 | ① 安装了过老的 Docker 版本；② 当前目录没有 `docker-compose.yml` 且没传 `-f`。 | 升级 Docker Desktop 到最新版，并在工作区根目录始终明确带上 `-f .\demos\M01\L04\docker-compose.yml`。 |

---

## 8. 分层练习与验收闭环

### 基础巩固题（必做）

1. **【端口映射辨析】**：假设你的 Windows 电脑上同时运行了两个容器：
   - 容器 1 配置 `ports: ["5433:5432"]`
   - 容器 2 配置 `ports: ["5434:5432"]`
   请问：你的 Python 代码运行在 Windows 宿主机上，要连接**容器 2** 里的 PostgreSQL，应该连接哪个 IP 和端口？容器 2 **内部**的 PostgreSQL 进程自己监听的又是哪个端口？
2. **【环境变量实战】**：复制 `demos/M01/L04/.env.example` 为 `demos/M01/L04/.env`，把里面的 `REDIS_PASSWORD` 改成 `my_secret_999`，把 `EPHEMERAL_PORT` 改成 `26379`，然后重新启动容器并运行 `verify_container.py write`，观察是否生效。最后用 `git status` 确认 `.env` 文件**没有**出现在待提交列表里（并记得实验完清理容器与 `.env`）。
3. **【日志与容器探查】**：启动 `demos/M01/L04/docker-compose.yml` 后，分别用命令完成：
   - 查看 `redis_persistent` 最近 10 行启动日志；
   - 不进入交互式 Shell，直接用一条 `docker compose exec` 命令查看 `redis_persistent` 容器内 `/data` 目录下生成了哪些文件。

### 进阶思考 / 实战题（选做，强烈建议思考）

4. **【工程事故推演】**：某初创公司后端同学用 Docker Compose 部署了一台 PostgreSQL 生产数据库，他记得写上了 `volumes: - pgdata:/var/lib/postgresql/data`。半年后因为容器卡顿，他想重启释放内存，顺手在网上搜了一条 Linux 教程里的“彻底重启命令” `docker compose down -v && docker compose up -d`（注：Windows PowerShell 5.1 不支持 `&&`，需分行执行或用 `;`）执行了下去。请问会发生什么灾难？如果只是想重启或升级数据库镜像版本，正确的命令组合应该是什么？
5. **【容器间网络预告思考】**：如果未来我们把 Python Web 服务本身也放进同一个 `docker-compose.yml` 里运行（即 Python 和 Redis 都在各自容器里），此时 Python 代码去连 Redis 时，主机地址还能写 `127.0.0.1` 吗？为什么？（提示：想一想“每个容器都是独立单间”，`127.0.0.1` 在容器眼里指的是谁？）

<details>
<summary>点击展开：参考答案与深度解析</summary>

1. **题 1 解析**：
   - 宿主机上的 Python 代码应该连接 **`127.0.0.1:5434`**（端口映射永远是 `宿主机:容器`）。
   - 容器 2 内部的 PostgreSQL 监听的依然是 **`5432`**。

2. **题 2 操作步骤**：
   ```powershell
   Copy-Item .\demos\M01\L04\.env.example .\demos\M01\L04\.env
   # 用 VS Code 或记事本修改 demos\M01\L04\.env 中的密码与端口后：
   docker compose -f .\demos\M01\L04\docker-compose.yml up -d --wait
   python .\demos\M01\L04\verify_container.py write
   # 验证输出中对照组 A 已变为 [127.0.0.1:26379] 且密码认证（AUTH）通过
   git status  # 确认 demos/M01/L04/.env 被根目录 .gitignore 精准拦截
   # 清理
   docker compose -f .\demos\M01\L04\docker-compose.yml down -v
   Remove-Item .\demos\M01\L04\.env
   ```

3. **题 3 操作命令**：
   ```powershell
   # 查看最近 10 行日志
   docker compose -f .\demos\M01\L04\docker-compose.yml logs --tail 10 redis_persistent

   # 查看容器内 /data 目录文件（可见 appendonlydir 持久化目录）
   docker compose -f .\demos\M01\L04\docker-compose.yml exec redis_persistent ls -la /data
   ```

4. **题 4 解析**：
   - **灾难后果**：`down -v` 中的 **`-v`** 会直接删除 `docker-compose.yml` 中声明的命名数据卷 `pgdata`，**半年业务数据瞬间永久丢失（真实删库事故）**！
   - **正确做法**：
     - 单纯重启：`docker compose restart postgres`
     - 升级镜像或重载配置：`docker compose down`（**绝不加 `-v`**）→ `docker compose up -d`（更优雅的方式是直接 `docker compose up -d --force-recreate`）。

5. **题 5 解析**：
   - **不能写 `127.0.0.1`！** 在容器内部，`127.0.0.1` 永远指向**这个容器自己**（Python 容器自己的环回网卡），而不是旁边的 Redis 容器。
   - Docker Compose 会自动为同一份编排文件里的所有服务创建一个内部虚拟局域网，并自带内部域名解析——所以 Python 容器里应该直接用 **`docker-compose.yml` 里的服务名（如 `redis_persistent`）和容器内部端口（`6379`）** 连接，即 `redis_persistent:6379`！这一机制我们会在 `M06-L05` 生产容器化部署中完整实战。

</details>

---

## 9. 自测验收清单（DoD）与 M01 阶段通关检查

### 本节自测（M01-L04 DoD）
- [ ] 我能用“模具 vs 蛋糕”清晰讲清 **镜像（Image）** 与 **容器（Container）** 的本质区别。
- [ ] 我亲手跑通了 `demos/M01/L04` 实验，亲眼看到 `16379` 无卷容器重建后数据归零、`16380` 挂卷容器数据完好。
- [ ] 我能准确分辨 `宿主机端口:容器端口`，并牢记 `docker compose down` 与 `down -v` 的生死区别。
- [ ] 我已熟练使用 `up -d`、`ps`、`logs`、`exec`、`down` 五大高频命令，并知道 `Ctrl + C` 退出 `logs -f` 不会停掉容器。

### M01 阶段总通关里程碑（Milestone Gate）

恭喜你！完成本节后，**阶段一（M01：计算机通识与现代开发环境基石，4/4 单元）已全部通关**！在迈入 **M02（Python 核心语法与工程化编程思维）** 之前，请最后核对一次你的“工程师工具箱”：
- [x] **M01-L01**：会用 Windows PowerShell 操控文件，彻底理解 `PATH` 环境变量与 UTF-8 编码。
- [x] **M01-L02**：会用 Conda 管理隔离的 `pyexpert`（Python 3.12）环境，会用 VS Code 断点单步调试代码。
- [x] **M01-L03**：理解 Git 三区模型，会建分支、解冲突，并守住 `.gitignore` 与 `.env` 安全红线。
- [x] **M01-L04**：会用 Docker + Compose 一键启停与验证隔离的中间件容器，理解端口映射与数据卷持久化。

下一站：**`M02-L01｜Python 的世界观：变量引用、基本类型与内存直觉`**，正式进入真正的 Python 后端编程世界！
