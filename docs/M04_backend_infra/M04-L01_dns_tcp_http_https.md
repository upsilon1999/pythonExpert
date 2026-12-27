# M04-L01｜从回车到响应：DNS、TCP 与 HTTP/HTTPS 协议全景

> **所属阶段**：M04 后端基石：网络协议、数据库、缓存与消息队列（第 1 / 7 单元｜**`L2 中等` · 后端网络地基课**）  
> **前置依赖**：`M01-L04`（Docker 容器与端口映射）、`M03-L06`（`asyncio` 事件循环与非阻塞 I/O）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M04/L01/raw_socket_http.py`（L2 核心 Demo 1：零框架、纯 Python 原生 `socket` 手写支持 Keep-Alive 与多路由的极简 HTTP/1.1 服务器）
> - `demos/M04/L01/http_client_probe.py`（L2 核心 Demo 2：DNS 解析透视 + 手拼 4 类原始 HTTP 报文 + 短连接 vs Keep-Alive 200 次请求实测对比 + HTTPS/TLS 加密与证书探测）

---

## 0. 本节学习导航与知识点难度分析

欢迎正式踏入 **M04 后端基石** 阶段！

过去三个阶段，我们的代码都运行在“你自己的电脑硬盘与内存里”。从今天开始，我们要真正打开**网络的大门**——因为后端工程师每天的工作，本质上就是**通过网络接收来自世界各地客户端（浏览器、手机 App、小程序、其他微服务）的请求，操作数据库/缓存/消息队列，再通过网络把结果可靠、安全、高速地送回去**。

在进入 FastAPI、PostgreSQL、Redis、RabbitMQ 之前，我们先解决一道贯穿整个后端职业生涯、甚至大厂面试高频必考的终极全景问题：

> **当你在浏览器地址栏敲下 `https://api.example.com/orders?page=1` 并按下回车，到屏幕渲染出页面，这短短几百毫秒里，数据在网络世界到底经历了哪几步？**

今天，我们不背死板的教材概念，而是直接**剥掉所有 Web 框架的外壳**，亲手用 Python 原生 `socket` 写一个真实的 HTTP/1.1 服务器，用你自己的眼睛看到网络管道里飞来飞去的原始文本字节流！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| IP、端口、DNS 解析与本机 `hosts` | `L1` | ① 分不清 `127.0.0.1`、`localhost` 和 `0.0.0.0` 的区别（导致在 Docker 里绑定 `127.0.0.1` 后宿主机死活连不上）；② 以为浏览器认识域名，不知道网络底层只认数字 IP 地址，必须先查本机 `hosts` 再问 DNS 服务器。 |
| **TCP 三次握手/四次挥手与连接复用（Keep-Alive）** | `L2` | ① 死记硬背“三次握手、四次挥手”，却想不通**为什么不能两次握手、为什么挥手要多一次**；② 以为 TCP 发一次 `send()` 对方就刚好 `recv()` 收到完整一条消息（大错！TCP 是**无边界字节流**，会发生粘包与拆包！）；③ 不明白为什么后端调外部 API 时每次新建连接（短连接）会让接口慢上几十倍。 |
| HTTP 报文结构（Method / Header / Body / Status Code） | `L1` | ① 以为 HTTP 是某种神秘的二进制黑盒（其实 HTTP/1.1 头部就是用 `\r\n` 拼出来的纯文本！）；② 算 `Content-Length` 时直接填 `len("你好")` 字符数而不是 UTF-8 字节数，导致中文正文被截断；③ 混淆 `401 Unauthorized`（未登录/身份无效）与 `403 Forbidden`（已登录但无权限），以及 `502` / `504` 网关错误。 |
| **HTTPS / TLS 加密握手的通俗本质** | `L2` | ① 以为 HTTPS 全程都在用非对称加密（错！非对称加密太慢了，HTTPS 真正用的是**“非对称握手换会话密钥 + 对称加密传正文”**的混合架构）；② 不知道为什么有了加密还需要 **CA 数字证书**（没有证书就防不住“中间人冒充银行网站”的骗局）。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：原生 `socket` 手写 HTTP/1.1 服务器** | **撕开精装外卖盒看本质**：平时用 FastAPI 就像点精装外卖，你只看到美味的菜（路由函数）；今天我们直接走进后厨看毛坯食材——浏览器发给你的其实只是一张按固定格式写的点菜单（第一行写“动作 + 路径”，下面几行写“备注头”，空一行再写“正文”）。 | `demos/M04/L01/raw_socket_http.py` | 启动后用浏览器或 `curl.exe` 访问，终端原汁原味打印出浏览器偷偷发来的原始 HTTP 请求头（`Host`、`User-Agent`、`Connection: keep-alive` 等），并看到**同一条 TCP 连接 `#1`** 连续处理第 1 次、第 2 次请求！ | HTTP/1.1 本质上是跑在 TCP 字节流上的文本协议；必须靠 `\r\n\r\n` 切分请求头、靠 `Content-Length`（字节数）精确切分请求体。 |
| **Demo 2（核心 L2）：DNS + 原始 HTTP 报文 + Keep-Alive 提速实测 + TLS 透视** | **给老客户办 VIP 专线 vs 每次打电话重新拨号**：短连接就像每次问一句话就挂电话，下一句又要重新拨号、喂你好、听得见吗（三次握手），200 句话要重新拨 200 次；Keep-Alive 就是**打通一次电话不断线**，一口气说完 200 句话再挂！ | `demos/M04/L01/http_client_probe.py` | 连续发 200 次请求：短连接新建 `200` 次 TCP 连接耗时 **`~2500 ms`**，Keep-Alive 只建 **`1` 次** TCP 连接耗时仅 **`~10~30 ms`**（哪怕本机零延迟也快了 **90~200 倍**！）；同时可查看系统根 CA 证书库与公网真实 TLS 证书及加密套件。 | TCP 建连/拆连有显著内核与网络 RTT 开销；生产环境必须开启 Keep-Alive / 连接池；HTTPS 通过 CA 证书 + 混合加密保障机密性与防篡改。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **能完整串联“从回车到响应”的全链路**：清晰说出 `hosts/DNS 解析 → TCP 三次握手 →（可选 TLS 握手）→ HTTP 请求/响应 → Keep-Alive 复用或四次挥手` 每一步在解决什么问题。
2. **能肉眼读懂原始 HTTP 报文并精准选对状态码**：分清请求行、请求头、空行、请求体与 UTF-8 `Content-Length` 字节数规则，熟练区分后端高频 11 个状态码（`200 / 201 / 302 / 400 / 401 / 403 / 404 / 429 / 500 / 502 / 504`）。
3. **能讲透 Keep-Alive 与 HTTPS 混合加密的底层原因**：结合本地实测数据说明为何短连接慢，并用生活化逻辑解释非对称加密、对称加密与 CA 证书在 HTTPS 中各自的分工。

---

## 1. 环境准备：进入工作区并激活环境

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境（本节两个 Demo 均 100% 仅使用 Python 标准库，零第三方依赖，任何 Python 3.12+ 环境均可开箱即跑）：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
```

**预期终端输出**：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
```

---

## 2. 全景地图：从按下回车到收到响应

先建立一张全局心智地图。你在浏览器输入 `https://shop.example.com/api/ping` 按下回车，背后像一场精密的跨国快递接力，共经历 **5 大关卡**：

```mermaid
flowchart LR
    U["1. 浏览器输入 URL\nhttps://shop.example.com/api/ping"] --> DNS["2. 查通讯录 (hosts / DNS)\n域名 -> IP: 93.184.216.34"]
    DNS --> TCP["3. 修通可靠管道 (TCP)\n三次握手连接 IP:443"]
    TCP --> TLS["4. 验明正身并加密 (TLS)\n验证 CA 证书 + 协商会话密钥"]
    TLS --> HTTP["5. 收发业务报文 (HTTP)\nGET /api/ping -> 200 OK JSON"]
```

如果访问的是不加密的本地开发地址 `http://127.0.0.1:8080/api/ping`，就跳过第 4 步（TLS 加密）直接走 `1 → 2 → 3 → 5`。接下来我们按顺序逐一拆解每一关！

---

## 3. 第一关：IP、端口、DNS 解析与本机 `hosts`（L1）

### 3.1 IP 地址与端口号：大楼门牌号 + 房间号

网络世界由几十亿台设备（电脑、手机、云服务器）组成，它们互相发消息必须有精确的通信坐标：

1. **IP 地址（Internet Protocol Address，网际协议地址）**：互联网上每台主机（或网卡）的**“大楼门牌号”**。
   - **IPv4**：由 4 组 `0~255` 的数字组成（如 `110.242.68.66`），总共约 42.9 亿个地址，早已不够全世界设备分；
   - **IPv6**：新一代 128 位超长门牌号（如 `2408:871a:2100::1` 或本机回环 `::1`），多到可以给地球上每一粒沙子分配 IP。
2. **端口号（Port）**：同一台服务器上可能同时跑着 FastAPI 后端、PostgreSQL 数据库、Redis 缓存、Nginx 网关。光知道“大楼门牌号（IP）”还不够，必须指明**“房间号（端口）”**（范围 `0 ~ 65535`）才能把数据准确交给对应进程！
   - 行业约定俗成的“VIP 常用房间号”：HTTP 默认 **`80`**、HTTPS 默认 **`443`**、PostgreSQL 默认 **`5432`**、Redis 默认 **`6379`**、RabbitMQ 默认 **`5672`**。
   - 当你的浏览器主动发起请求时，操作系统会自动给你的浏览器临时分配一个随机的高位端口（如 `53151`），叫**临时端口（Ephemeral Port，用完即还的临时分机号）**。

#### 后端新手必懂的 3 个特殊 IP（踩坑率 90%！）

| 地址 | 学名与含义 | 后端工程使用场景 |
| :--- | :--- | :--- |
| **`127.0.0.1`**（IPv6 为 **`::1`**） | **回环地址（Loopback Address，自己连自己的内部闭环）** | 流量**压根不经过真实物理网卡**，只在操作系统内核里转一圈就发回自己。服务器监听 `127.0.0.1:8080` 时，**只有本机程序能访问**，局域网同事或外部容器连不进来——最适合本地安全调试！ |
| **`localhost`** | **本机域名** | 不是 IP，而是一个**域名**！操作系统默认会把它解析为 `127.0.0.1`（IPv4）或 `::1`（IPv6）。 |
| **`0.0.0.0`** | **全网卡通配监听地址（Bind All Interfaces）** | 当服务器监听 `0.0.0.0:8080` 时，表示“不管流量是从本机回环、局域网 Wi-Fi 还是 Docker 虚拟网卡进来的，只要找 8080 端口我都接！”——**在 Docker 容器内部启动 FastAPI/Uvicorn 时，必须监听 `0.0.0.0`！** |

> **联动回忆 `M01-L04`**：为什么在 Docker 容器里写 `uvicorn app:app --host 127.0.0.1 --port 8000`，即使配了 `-p 8000:8000` 端口映射，Windows 浏览器依然报 `Connection Reset / 无法访问`？因为容器有自己独立的“小房子”，容器里的 `127.0.0.1` 只接容器内部的流量，把来自宿主机网卡的流量拒之门外！改成 `--host 0.0.0.0` 就瞬间打通！

### 3.2 DNS 解析与本机 `hosts`：互联网的分布式通讯录

人类记不住 `110.242.68.66` 这种数字，更习惯记 `www.baidu.com` 这种**域名（Domain Name）**。把域名翻译成 IP 地址的系统，就是 **DNS（Domain Name System，域名系统）**——你可以把它想象成全球分级管理的“114 电话查号台”。

当你访问一个域名时，Windows 操作系统会按**从近到远、优先命中缓存**的顺序查地址：
1. **浏览器自身 DNS 缓存**（几分钟前刚查过就直接用）；
2. **操作系统 DNS 缓存 + 本机 `hosts` 文件**：在 Windows 11 上，这个纯文本文件位于 **`C:\Windows\System32\drivers\etc\hosts`**。它相当于你贴在电脑屏幕边上的“个人便签本”——只要这里写了一行 `127.0.0.1 dev.myshop.local`，系统就会**直接拦截并最高优先级生效**，根本不问外网 DNS！后端工程师经常用它把测试域名指向本机做联调；
3. **本地 DNS 递归解析器**（通常是路由器或运营商 DNS，如 `223.5.5.5` 阿里 DNS / `8.8.8.8` Google DNS）：如果它也没缓存，它会替你顺着 `根域名服务器（.） → 顶级域服务器（.com） → 权威域名服务器（example.com）` 一级一级查到最终 IP，并按对方指定的 **TTL（Time To Live，缓存存活时间，单位秒）** 缓存起来，返回给你。

> **为什么大型网站同一个域名在不同城市查出的 IP 不一样？**  
> 因为用了 **CDN（Content Delivery Network，内容分发网络，在全国各大城市机房提前部署分店节点）** 与智能 DNS：上海用户解析到上海机房 IP，北京用户解析到北京机房 IP，大幅降低网络延迟！

在 PowerShell 里你可以随时用 Windows 自带命令亲自体验 DNS 查询：

```powershell
nslookup www.baidu.com
```

**预期终端输出（视本地网络与所在城市，IP 会有所不同）**：

```text
Server:  UnKnown
Address:  192.168.1.1

Non-authoritative answer:
Name:    www.a.shifen.com
Addresses:  110.242.68.66
            110.242.68.4
Aliases:  www.baidu.com
```

---

## 4. 第二关：TCP 三次握手、四次挥手与 Keep-Alive（L2）

拿到对方的 IP 和端口后，怎么把数据安全送到对方手里？网络线路上随时可能发生丢包、乱序、断线重连。我们需要一条**可靠的传输管道**。

### 4.1 套接字（Socket）、TCP 与 UDP 极简对比

- **套接字（Socket）**：操作系统向应用程序暴露的**“网络插座/通信句柄”**。你的 Python 代码不需要懂网线电信号或 Wi-Fi 无线电波，只要向操作系统申请一个 `socket`，调 `connect()`、`sendall()`、`recv()`，剩下的打包、重传、校验全由操作系统内核自动代劳！
- **TCP（Transmission Control Protocol，传输控制协议）**：**面向连接、可靠、有序的字节流协议**。发包必有回执（ACK），丢包自动重传，乱序自动排好队，还有流量控制防止把对方撑爆。**HTTP/1.1、HTTP/2、PostgreSQL、Redis、RabbitMQ 全部运行在 TCP 之上！**
- **UDP（User Datagram Protocol，用户数据报协议）**：**无连接、不保证必达、但极低延迟**的“发短信/广播”协议。适合音视频通话、实时联机游戏，以及新一代 **HTTP/3（基于 UDP 上自己实现可靠传输的 QUIC 协议）**。

### 4.2 为什么 TCP 建立连接必须“三次握手”？（不能两次吗？）

**生活类比**：两个人用信号不太好的对讲机通话前，必须先互相确认**“我发的话你能听见，且你发的话我也能听见”**：

```mermaid
sequenceDiagram
    participant C as 客户端 (浏览器/Python)
    participant S as 服务端 (8080端口)
    Note over C,S: 【建立连接：三次握手 Three-Way Handshake】
    C->>S: ① SYN (seq=x) — "喂，我想连你，听得见吗？"
    S->>C: ② SYN + ACK (ack=x+1, seq=y) — "听得见！我也要发给你，你听得见我吗？"
    C->>S: ③ ACK (ack=y+1) — "听得见！管道正式通车！"
    Note over C,S: 双向收发能力均已确认，开始传 HTTP 数据！
```

- **什么是 `SYN` / `ACK` / `FIN` / `RST` 与 `seq` / `ack`？** 它们是 TCP 数据包头部里的核心控制字段：
  - `SYN`（Synchronize）：请求同步建立连接；
  - `ACK`（Acknowledge）：确认“我收到你上一条消息了”；
  - `FIN`（Finish）：礼貌通知“我这边数据全发完了，准备挂断”；
  - `RST`（Reset）：异常强制断开（如对方端口根本没开、或进程突然崩溃，Python 会抛出 `ConnectionResetError`）；
  - `seq`（Sequence Number，序列号）与 `ack`（Acknowledgment Number，确认号）：TCP 给发出的每个字节都编了连续页码（`seq`），接收方回复 `ack = x + 1` 表示“第 `x` 号之前的都收齐了，请从第 `x + 1` 号接着发”——这就是 TCP 绝不丢包、绝不乱序的底层秘密！
- **直击面试灵魂追问：为什么不能“两次握手”？**  
  1. **确认双工通信能力**：第 1 次确认了 `C→S` 通；第 2 次确认了 `S→C` 通；但第 2 次发完时，**服务端还不知道客户端到底收没收到自己的回复**！只有收到第 3 次 `ACK`，服务端才敢确认“双向都通了”。
  2. **防止历史失效连接浪费资源**：假设客户端 10 秒前发的旧 `SYN` 包在网络里迷路迟到了，如果两次握手就建连，服务端一收到旧包就会立刻分配内存建立连接并傻傻空等，白白耗尽服务器资源！三次握手下，客户端收到莫名其妙的旧 `SYN+ACK` 会直接发 `RST` 拒绝。

### 4.3 为什么断开连接需要“四次挥手”？（为什么比握手多一次？）

因为 TCP 是**全双工（Full-Duplex，双向独立车道）**的——**客户端说“我发完了”，不代表服务端也把响应发完了！**

```mermaid
sequenceDiagram
    participant C as 客户端 (主动关闭方)
    participant S as 服务端 (被动关闭方)
    Note over C,S: 【优雅断开：四次挥手 Four-Way Wavehand】
    C->>S: ① FIN — "我请求发完了，我要关闭我这边的发送通道"
    S->>C: ② ACK — "收到！等等我，我手里还有最后几 KB 响应没发完"
    Note over S: 服务端把剩余数据全部发完...
    S->>C: ③ FIN — "好了，我这边也发完了，关闭我的发送通道！"
    C->>S: ④ ACK — "收到！拜拜！"
    Note over C: 客户端进入 TIME_WAIT 状态等待 2MSL 后彻底释放端口
```

> **后端高并发必懂概念：`TIME_WAIT` 与 `2MSL`**  
> 主动关闭连接的一方在发完第 4 次 `ACK` 后，不会立刻销毁连接记录，而是进入 **`TIME_WAIT`** 状态短暂等待 **`2MSL`**（**`MSL`，Maximum Segment Lifetime，单个数据包在网络中最多能存活的寿命，通常 30 秒~2 分钟**；等两倍寿命，是为了确保最后一个 `ACK` 即使丢包也能重发、且网络里残存的迷路旧包全部消散）。  
> **线上事故预警**：如果你的后端服务疯狂用**短连接**去请求下游接口（每秒新建并主动关闭几千个连接），本机就会堆积数万个 `TIME_WAIT` 连接，把操作系统仅有的几万个临时端口全部耗光，最终爆出无法建连的灾难！——**这就是必须使用 Keep-Alive 与连接池的铁证！**

### 4.4 什么是 RTT 与 Keep-Alive 连接复用？

- **往返时间（RTT，Round-Trip Time）**：一个数据包从你的电脑飞到服务器、再飞回来一趟所需的物理时间（局域网约 `< 1 ms`，同城约 `5~10 ms`，跨省约 `30~50 ms`，跨国约 `150~250 ms`）。
- **短连接（HTTP/1.0 默认，`Connection: close`）**：每发 1 条 HTTP 请求，都要完整经历“三次握手（至少 1 个 RTT）→ 收发 HTTP（1 个 RTT）→ 四次挥手”。如果有 200 个请求，就要重复建拆 200 次 TCP 管道！
- **长连接复用（HTTP/1.1 默认，`Connection: keep-alive`）**：**只做 1 次三次握手**，建立好这根 TCP 管道后先别急着挂断，连续在这根管道里一问一答发完几十上百个 HTTP 请求，直到空闲超时或显式说 `Connection: close` 再四次挥手！

> 稍后我们将在 **Demo 2 的实验 3** 里亲手用 200 次真实请求跑出震撼的实测数据！

---

## 5. 第三关：HTTP 报文结构与手写原生 Socket HTTP 服务器（L1 / L2）

现在来撕掉 HTTP 的神秘面纱！

**HTTP（Hypertext Transfer Protocol，超文本传输协议）** 是运行在 TCP 管道之上的**应用层约定**。在 HTTP/1.1 中，它根本不是什么天书，而是**严格遵守“行分隔符 `\r\n`（CRLF，回车+换行）+ 空行 `\r\n\r\n` 分隔头部与正文”的纯文本报文**！

### 5.1 一眼看穿 HTTP 请求报文 & 响应报文长相

#### HTTP 请求报文（Client → Server）
```http
POST /api/echo?lang=python HTTP/1.1\r\n           <-- ① 请求行：方法(Method) + 路径与查询参数(Target) + 协议版本
Host: 127.0.0.1:8080\r\n                          <-- ② 请求头(Headers)：键值对，字段名大小写不敏感
Content-Type: application/json; charset=utf-8\r\n
Content-Length: 27\r\n                            <-- 关键！声明下方请求体精确有 27 个【字节】
Connection: keep-alive\r\n
\r\n                                              <-- ③ 空行（\r\n\r\n）：头部结束的绝对分界线！
{"msg": "你好，HTTP！"}                            <-- ④ 请求体(Body)：共 27 字节 UTF-8 数据
```

#### HTTP 响应报文（Server → Client）
```http
HTTP/1.1 201 Created\r\n                          <-- ① 状态行：协议版本 + 状态码 + 原因短语
Content-Type: application/json; charset=utf-8\r\n <-- ② 响应头(Headers)
Content-Length: 82\r\n
Connection: keep-alive\r\n
\r\n                                              <-- ③ 空行（\r\n\r\n）
{"received_bytes": 27, "received_chars": 19, "echo": "{\"msg\": \"你好，HTTP！\"}"}  <-- ④ 响应体(Body)
```

### 5.2 后端工程师必须脱口而出的 HTTP 方法与 11 个高频状态码

#### 常用 HTTP 方法（Method）与幂等性初识
- **`GET`**：查询/获取资源（请求体通常为空，参数放 URL 查询字符串 `?page=1&size=20`）。**安全且幂等**（**幂等性 Idempotency**：连续执行 1 次和连续执行 10 次，对服务器数据产生的最终副作用完全相同）。
- **`POST`**：创建新资源或提交非幂等业务动作（如下单、扣款；请求体携带 JSON 数据）。**默认不幂等**（手抖点两次可能下两笔单，M06-L02 将专攻幂等键防重！）。
- **`PUT`**：全量替换更新指定资源（幂等）。
- **`PATCH`**：局部修改指定资源的部分字段（如只改用户昵称）。
- **`DELETE`**：删除指定资源（幂等）。

#### 5 大状态码家族 & 后端高频 11 个状态码速查表

| 家族 | 状态码 | 英文全称 | 大白话含义与真实后端排错直觉 |
| :---: | :---: | :--- | :--- |
| **2xx 成功** | **`200`** | `OK` | 请求成功（查询、更新、删除常规成功）。 |
| **2xx 成功** | **`201`** | `Created` | 创建成功（`POST` 新建用户、订单等资源时的规范返回值）。 |
| **3xx 重定向** | **`302`** | `Found` | 临时重定向：响应头带 `Location: 新地址`，浏览器会自动再去请求新地址（**项目 2 短链服务 `P2-mini-url-shortener` 跳转的核心原理！**）。 |
| **4xx 客户端错** | **`400`** | `Bad Request` | 请求语法或业务参数非法（如 JSON 缺字段、数量传了负数）。 |
| **4xx 客户端错** | **`401`** | `Unauthorized` | **未认证（你是谁？）**：没带登录 Token，或 Token 已过期/伪造，需要重新登录。 |
| **4xx 客户端错** | **`403`** | `Forbidden` | **无权限（我知道你是谁，但不准进！）**：已登录普通用户试图调用管理员删库接口。 |
| **4xx 客户端错** | **`404`** | `Not Found` | 路径写错，或请求的商品/订单 ID 不存在。 |
| **4xx 客户端错** | **`429`** | `Too Many Requests` | 触发限流（刷太快了，请稍后再试；M06-L03 限流中间件的标准返回码）。 |
| **5xx 服务端错** | **`500`** | `Internal Server Error` | 后端代码抛出未捕获异常（如 `ZeroDivisionError`、DB 崩溃）——看到 500 立刻查后端日志！ |
| **5xx 服务端错** | **`502`** | `Bad Gateway` | 网关（如 Nginx）把请求转发给后端 FastAPI，但后端进程挂了/拒接/回了非法数据。 |
| **5xx 服务端错** | **`504`** | `Gateway Timeout` | 网关等后端回复等超时了（典型原因：后端出现慢 SQL 或死锁卡死！）。 |

### 5.3 为什么手写 HTTP 不能只调一次 `conn.recv(4096)`？（TCP 字节流与粘包/拆包）

这是 0 基础从脚本走向网络编程的第一道核心坎：

> **天真写法（极易出线上 Bug）**：`data = conn.recv(4096)`，以为调一次就刚好收到完整的一条 HTTP 请求。  
> **残酷真相**：TCP 就像一根**连续流淌的自来水管（字节流 Byte Stream）**，它**完全不知道**你的 HTTP 消息哪里开始、哪里结束！
> - **拆包**：发一个 10 KB 的 JSON POST，第 1 次 `recv(4096)` 可能只收到请求头，正文还在路上！直接解析就会报 `JSONDecodeError`！
> - **粘包**：在 Keep-Alive 长连接里，客户端快速连续发了请求 A 和请求 B，第 1 次 `recv(4096)` 可能把“完整请求 A + 请求 B 的前半截”一口气全吐给你！如果你直接把多出来的半截扔掉，请求 B 就彻底毁了！

**工业界标准切分协议（我们的 Demo 1 严格实现了这一套逻辑）**：
1. 维护一个连接级缓冲区 `buffer = bytearray()`；
2. 循环 `recv` 往 `buffer` 里追加，直到找到请求头结束符 **`b"\r\n\r\n"`**；
3. 解析头部拿到 **`Content-Length`**（单位：**字节**！）；
4. 继续循环 `recv` 直到 `len(buffer) >= Content-Length`，精准切出前 `Content-Length` 个字节作为请求体；
5. **把 `buffer` 里多余的字节原封不动留着**，供下一次 Keep-Alive 循环直接解析下一条请求！

```text
TCP 水管送进 buffer 的原始字节流（假设两条请求粘在一起到达）：
┌───────────────────────────┬────────┬───────────────────────┬──────────────────────────┐
│ 请求 1 头 (含 CL: 12)     │ \r\n\r\n │ 请求 1 正文 (12 字节) │ 请求 2 头 (前半截...)    │
└───────────────────────────┴────────┴───────────────────────┴──────────────────────────┘
  ◄─── ① 找到 \r\n\r\n 切出头部 ───►   ◄── ② 按 CL 切出正文 ──►  ◄── ③ 原封不动留在 buffer ──►
```

### 5.4 Demo 1 实战：零框架手写原生 Socket HTTP/1.1 服务器

下面给出 `demos/M04/L01/raw_socket_http.py` 的完整代码（无任何省略）：

```python
# 文件路径：demos/M04/L01/raw_socket_http.py
"""
M04-L01 核心 L2 Demo 1：不用任何 Web 框架，用 Python 原生 socket 手写极简 HTTP/1.1 服务器

实验目的：
  1. 彻底打破 HTTP 的“黑盒魔法”：亲眼看到浏览器、curl 或 Python 客户端发来的请求，
     本质上只是一段严格按 `\\r\\n`（回车+换行）格式拼接的纯文本字节流！
  2. 直观演示 TCP 字节流边界处理：先读到空行 `\\r\\n\\r\\n` 拿到完整请求头，
     再严格按 `Content-Length`（字节数，而非字符数）读取请求体。
  3. 直观演示 HTTP/1.1 Keep-Alive（长连接复用）：同一个 TCP 连接可以连续处理多条 HTTP 请求，
     只有当客户端声明 `Connection: close` 或空闲超时时才断开 TCP 连接。
  4. 亲手构造常见状态码响应：200 OK、201 Created、302 Found、400 Bad Request、404 Not Found。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  方式 A（默认：启动真实服务器，供浏览器 / curl.exe / 另一个终端访问）：
      python .\\demos\\M04\\L01\\raw_socket_http.py
  方式 B（快速自检模式：自动在随机端口启动并自测 GET/POST/Keep-Alive 后退出）：
      python .\\demos\\M04\\L01\\raw_socket_http.py --self-test
"""

from __future__ import annotations

import argparse
import json
import socket
import threading
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

HEADER_END = b"\r\n\r\n"
MAX_HEADER_BYTES = 64 * 1024  # 限制请求头最大 64 KB，防止恶意超大头部撑爆内存
IDLE_TIMEOUT_SEC = 10.0

STATUS_REASONS: dict[int, str] = {
    200: "OK",
    201: "Created",
    302: "Found",
    400: "Bad Request",
    404: "Not Found",
    405: "Method Not Allowed",
}


@dataclass(slots=True)
class HttpRequest:
    """解析后的结构化 HTTP 请求对象。"""

    method: str
    target: str
    version: str
    headers: dict[str, str]
    body: bytes
    raw_head: bytes


def recv_http_request(conn: socket.socket, buffer: bytearray) -> HttpRequest | None:
    """
    从 TCP 字节流中精确切分出“一条完整”的 HTTP 请求。

    为什么不能只写一次 `conn.recv(4096)` 就完事？
    因为 TCP 是“无边界的字节流”（像水管里的水流），一个请求可能被拆成两段到达（拆包），
    或者 Keep-Alive 管道里两条请求紧挨着一起到达（粘包）！
    我们必须：
      1. 不断读取，直到缓冲区出现 `\\r\\n\\r\\n`（请求头与请求体的分界空行）；
      2. 解析请求头中的 `Content-Length`；
      3. 继续读取直到缓冲区攒够 `Content-Length` 个请求体字节，多余字节留在 buffer 留给下一条请求。
    """
    # 1. 读取直到找到请求头结束标记 \r\n\r\n
    while HEADER_END not in buffer:
        chunk = conn.recv(4096)
        if not chunk:
            return None  # 对端已优雅关闭连接（TCP FIN）
        buffer.extend(chunk)
        if len(buffer) > MAX_HEADER_BYTES:
            raise ValueError("HTTP 请求头超过 64KB 安全上限")

    header_end_idx = buffer.index(HEADER_END)
    raw_head = bytes(buffer[:header_end_idx])
    del buffer[: header_end_idx + len(HEADER_END)]

    # 2. 解析请求行与请求头（HTTP 规范规定头部使用 ASCII/ISO-8859-1）
    lines = raw_head.decode("iso-8859-1").split("\r\n")
    if not lines or not lines[0].strip():
        raise ValueError("空的 HTTP 请求行")

    request_line_parts = lines[0].split(" ")
    if len(request_line_parts) != 3:
        raise ValueError(f"非法的 HTTP 请求行: {lines[0]!r}")
    method, target, version = request_line_parts

    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        name, value = line.split(":", 1)
        # HTTP 头部字段名大小写不敏感（如 Content-Length 与 content-length 等价）
        headers[name.strip().lower()] = value.strip()

    # 3. 根据 Content-Length 精确读取请求体字节数
    content_length = int(headers.get("content-length", "0"))
    if content_length < 0:
        raise ValueError("非法的负数 Content-Length")

    while len(buffer) < content_length:
        chunk = conn.recv(min(4096, content_length - len(buffer)))
        if not chunk:
            raise ValueError("请求体未收完整，客户端提前断开了连接")
        buffer.extend(chunk)

    body = bytes(buffer[:content_length])
    del buffer[:content_length]

    return HttpRequest(
        method=method.upper(),
        target=target,
        version=version,
        headers=headers,
        body=body,
        raw_head=raw_head,
    )


def build_http_response(
    status_code: int,
    body: bytes,
    *,
    content_type: str = "text/plain; charset=utf-8",
    extra_headers: dict[str, str] | None = None,
    keep_alive: bool = True,
) -> bytes:
    """
    严格按 HTTP/1.1 协议格式手拼原始响应字节流：
      状态行 + \\r\\n + 若干响应头 + \\r\\n + 空行(\\r\\n) + 响应体字节
    """
    reason = STATUS_REASONS.get(status_code, "Unknown")
    headers: dict[str, str] = {
        "Content-Type": content_type,
        # 铁律：Content-Length 必须是【字节数 len(body)】，绝不能是【字符数 len(str)】！
        # 中文在 UTF-8 中每个汉字占 3 字节，算错会导致浏览器截断正文或死等超时！
        "Content-Length": str(len(body)),
        "Connection": "keep-alive" if keep_alive else "close",
        "X-Powered-By": "RawPythonSocket/1.1",
    }
    if extra_headers:
        headers.update(extra_headers)

    head_lines = [f"HTTP/1.1 {status_code} {reason}"]
    for key, val in headers.items():
        head_lines.append(f"{key}: {val}")

    raw_head = ("\r\n".join(head_lines) + "\r\n\r\n").encode("iso-8859-1")
    return raw_head + body


def route_request(req: HttpRequest, conn_id: int, req_seq: int, keep_alive: bool) -> bytes:
    """极简路由分发器：演示常见 HTTP 方法与状态码。"""
    parsed = urlsplit(req.target)
    path = parsed.path
    query = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}
    trace_headers = {
        "X-TCP-Conn-Id": str(conn_id),
        "X-Conn-Request-Seq": str(req_seq),
    }

    if req.method == "GET" and path == "/":
        headers_rows = "\n".join(
            f"<li><code>{k}</code>: {v}</li>" for k, v in sorted(req.headers.items())
        )
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>Raw Socket HTTP/1.1 Server</title></head>
<body style="font-family: Segoe UI, sans-serif; max-width: 760px; margin: 40px auto; line-height: 1.6;">
  <h1>🎉 你正在访问一个零框架、纯原生 Socket 手写的 HTTP 服务器！</h1>
  <p>当前 TCP 连接编号：<strong>#{conn_id}</strong> ｜ 本连接第 <strong>{req_seq}</strong> 次请求（Keep-Alive={keep_alive}）</p>
  <p>试试点击其他路由：
    <a href="/api/ping?from=browser">/api/ping (200 JSON)</a> ｜
    <a href="/old-path">/old-path (302 重定向)</a> ｜
    <a href="/not-found-demo">/not-found-demo (404)</a>
  </p>
  <h2>服务器亲眼收到的浏览器请求头：</h2>
  <ul>{headers_rows}</ul>
</body>
</html>"""
        return build_http_response(
            200,
            html.encode("utf-8"),
            content_type="text/html; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "GET" and path == "/api/ping":
        payload = {
            "ok": True,
            "message": "pong from raw socket!",
            "tcp_conn_id": conn_id,
            "req_seq_on_conn": req_seq,
            "query": query,
        }
        return build_http_response(
            200,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "POST" and path == "/api/echo":
        body_text = req.body.decode("utf-8", errors="replace")
        payload = {
            "status": "created",
            "received_bytes": len(req.body),
            "received_chars": len(body_text),
            "echo_text": body_text,
            "tcp_conn_id": conn_id,
            "req_seq_on_conn": req_seq,
        }
        return build_http_response(
            201,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if req.method == "GET" and path == "/old-path":
        return build_http_response(
            302,
            b"Redirecting to /api/ping\n",
            content_type="text/plain; charset=utf-8",
            extra_headers={**trace_headers, "Location": "/api/ping"},
            keep_alive=keep_alive,
        )

    error_payload = {
        "error": "Not Found",
        "method": req.method,
        "path": path,
        "hint": "可用路由：GET /, GET /api/ping, POST /api/echo, GET /old-path",
    }
    return build_http_response(
        404,
        json.dumps(error_payload, ensure_ascii=False).encode("utf-8"),
        content_type="application/json; charset=utf-8",
        extra_headers=trace_headers,
        keep_alive=keep_alive,
    )


def should_keep_alive(req: HttpRequest) -> bool:
    """判断本条请求处理完后是否复用当前 TCP 连接。"""
    conn_header = req.headers.get("connection", "").lower()
    if req.version == "HTTP/1.1":
        # HTTP/1.1 默认开启 Keep-Alive，除非显式声明 Connection: close
        return conn_header != "close"
    # HTTP/1.0 默认短连接，除非显式声明 Connection: keep-alive
    return conn_header == "keep-alive"


def handle_client(
    conn: socket.socket,
    addr: tuple[str, int],
    conn_id: int,
    *,
    verbose: bool = True,
) -> None:
    """处理单条 TCP 连接（支持 Keep-Alive 循环复用）。"""
    conn.settimeout(IDLE_TIMEOUT_SEC)
    buffer = bytearray()
    req_seq = 0

    if verbose:
        print(f"\n[+] TCP 连接 #{conn_id} 已建立（已完成三次握手）<- 客户端 {addr[0]}:{addr[1]}")

    try:
        while True:
            try:
                req = recv_http_request(conn, buffer)
            except TimeoutError:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 空闲超过 {IDLE_TIMEOUT_SEC:.0f}s，服务端主动关闭。")
                break
            except ValueError as exc:
                err_resp = build_http_response(
                    400,
                    f"400 Bad Request: {exc}\n".encode("utf-8"),
                    keep_alive=False,
                )
                conn.sendall(err_resp)
                break

            if req is None:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 已被客户端优雅关闭（四次挥手完成）。")
                break

            req_seq += 1
            keep_alive = should_keep_alive(req)

            if verbose:
                print(f"\n{'-' * 68}")
                print(
                    f"[TCP 连接 #{conn_id} | 第 {req_seq} 次请求] "
                    f"{req.method} {req.target} {req.version} (Keep-Alive={keep_alive})"
                )
                print("  >>> 原始 HTTP 请求报文头（逐行还原）：")
                for line in req.raw_head.decode("iso-8859-1").split("\r\n"):
                    print(f"      {line}")
                if req.body:
                    print(f"  >>> 请求体（{len(req.body)} 字节）：{req.body.decode('utf-8', errors='replace')}")
                print("-" * 68)

            response_bytes = route_request(req, conn_id, req_seq, keep_alive)
            conn.sendall(response_bytes)

            if not keep_alive:
                if verbose:
                    print(f"[-] TCP 连接 #{conn_id} 收到 Connection: close，响应后关闭连接。")
                break
    except ConnectionResetError:
        if verbose:
            print(f"[!] TCP 连接 #{conn_id} 被客户端强制重置（RST）。")
    finally:
        conn.close()


def run_server(host: str, port: int, *, verbose: bool = True) -> None:
    """启动原生 Socket HTTP/1.1 监听循环。"""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((host, port))
    server_sock.listen(128)
    # Windows 下设置短超时，保证按下 Ctrl+C 时主循环能立刻响应退出！
    server_sock.settimeout(0.5)

    print("=" * 72)
    print(f" 原生 Socket HTTP/1.1 服务器已启动 -> http://{host}:{port}")
    print("=" * 72)
    print(" 试试在浏览器或另一个 PowerShell 终端里访问：")
    print(f"   1. 浏览器打开：http://{host}:{port}/")
    print(f"   2. GET JSON  ：curl.exe -i http://{host}:{port}/api/ping?user=alice")
    print(f'   3. POST 报文 ：curl.exe -i -X POST http://{host}:{port}/api/echo -d "hello=raw_socket"')
    print(f"   4. 302 跳转  ：curl.exe -i http://{host}:{port}/old-path")
    print(" 按 Ctrl+C 停止服务器。\n")

    conn_counter = 0
    try:
        while True:
            try:
                client_conn, client_addr = server_sock.accept()
            except TimeoutError:
                continue
            conn_counter += 1
            worker = threading.Thread(
                target=handle_client,
                args=(client_conn, client_addr, conn_counter),
                kwargs={"verbose": verbose},
                daemon=True,
            )
            worker.start()
    except KeyboardInterrupt:
        print("\n[停止] 收到 Ctrl+C，原生 Socket HTTP 服务器已安全关闭。")
    finally:
        server_sock.close()


def run_self_test() -> None:
    """一键自检模式：本地起一个随机端口临时服务器，用同一根 TCP 管道连续发两条 HTTP 请求。"""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind(("127.0.0.1", 0))
    server_sock.listen(8)
    _, actual_port = server_sock.getsockname()

    def accept_once() -> None:
        conn, addr = server_sock.accept()
        handle_client(conn, addr, conn_id=1, verbose=True)

    thread = threading.Thread(target=accept_once, daemon=True)
    thread.start()

    print(f"[自检模式] 临时服务器已监听 127.0.0.1:{actual_port}，正在复用同一条 TCP 连接发送 2 次请求...")
    with socket.create_connection(("127.0.0.1", actual_port), timeout=3.0) as client:
        # 第 1 次请求：GET /api/ping（默认 Keep-Alive，不断开连接）
        req1 = (
            f"GET /api/ping?mode=selftest HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{actual_port}\r\n"
            f"User-Agent: RawSocketSelfTest/1.0\r\n"
            f"\r\n"
        ).encode("ascii")
        client.sendall(req1)
        resp1 = client.recv(4096)
        print("\n[客户端收到响应 1]\n" + resp1.decode("utf-8"))

        # 第 2 次请求：复用同一根 TCP 管道发 POST 中文，并在这次声明 Connection: close
        body_bytes = json.dumps({"greeting": "你好，HTTP/1.1！"}, ensure_ascii=False).encode("utf-8")
        req2 = (
            f"POST /api/echo HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{actual_port}\r\n"
            f"Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body_bytes)}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        ).encode("ascii") + body_bytes
        client.sendall(req2)
        resp2 = client.recv(4096)
        print("\n[客户端收到响应 2]\n" + resp2.decode("utf-8"))

    thread.join(timeout=2.0)
    server_sock.close()
    time.sleep(0.05)
    print("\n[自检完成] 同一条 TCP 连接成功连续处理了 2 次 HTTP 请求并优雅关闭！")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L01 原生 Socket 极简 HTTP/1.1 服务器")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1 仅本机可访问）")
    parser.add_argument("--port", type=int, default=8080, help="监听端口（默认 8080）")
    parser.add_argument("--self-test", action="store_true", help="运行一次自动收发自检后退出")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
    else:
        run_server(args.host, args.port, verbose=True)


if __name__ == "__main__":
    main()
```

> **代码细节顺手科普（拆掉每一行“网络暗号”）**：
> - **`socket.AF_INET` 与 `socket.SOCK_STREAM`**：前者代表使用 **IPv4 地址族**，后者代表使用**面向连接的字节流协议（TCP）**（如果是 UDP 则填 `SOCK_DGRAM`）；
> - **`SO_REUSEADDR` 与 `listen(128)`**：`SO_REUSEADDR` 允许服务重启时快速复用处于 `TIME_WAIT` 的端口；`listen(128)` 中的 `128` 是**全连接等待队列长度（Backlog）**，最多允许 128 个刚握完手的客户端排队等 `accept()` 接待；
> - **为什么请求头用 `iso-8859-1` 解码、正文用 `utf-8`？**：HTTP/1.1 标准（RFC 9110）规定请求头只允许 ASCII/拉丁字符（`iso-8859-1` 永远不会抛解码异常），而请求体 JSON/HTML 正文则采用 `UTF-8` 编码承载中文；
> - **自检模式里的 `bind(("127.0.0.1", 0))`**：把端口填成 **`0`** 是向操作系统说“请你随便挑一个当前完全空闲的随机端口分给我”，然后通过 `getsockname()` 拿回实际分配的端口号，彻底杜绝自检端口冲突！

#### 第一步：先跑一键自检模式（亲眼看原始 HTTP 请求/响应与 Keep-Alive）

```powershell
python .\demos\M04\L01\raw_socket_http.py --self-test
```

**预期终端输出**：

```text
[自检模式] 临时服务器已监听 127.0.0.1:53150，正在复用同一条 TCP 连接发送 2 次请求...

[+] TCP 连接 #1 已建立（已完成三次握手）<- 客户端 127.0.0.1:53151

--------------------------------------------------------------------
[TCP 连接 #1 | 第 1 次请求] GET /api/ping?mode=selftest HTTP/1.1 (Keep-Alive=True)
  >>> 原始 HTTP 请求报文头（逐行还原）：
      GET /api/ping?mode=selftest HTTP/1.1
      Host: 127.0.0.1:53150
      User-Agent: RawSocketSelfTest/1.0
--------------------------------------------------------------------

[客户端收到响应 1]
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 119
Connection: keep-alive
X-Powered-By: RawPythonSocket/1.1
X-TCP-Conn-Id: 1
X-Conn-Request-Seq: 1

{"ok": true, "message": "pong from raw socket!", "tcp_conn_id": 1, "req_seq_on_conn": 1, "query": {"mode": "selftest"}}

--------------------------------------------------------------------
[TCP 连接 #1 | 第 2 次请求] POST /api/echo HTTP/1.1 (Keep-Alive=False)
  >>> 原始 HTTP 请求报文头（逐行还原）：
      POST /api/echo HTTP/1.1
      Host: 127.0.0.1:53150
      Content-Type: application/json; charset=utf-8
      Content-Length: 36
      Connection: close
  >>> 请求体（36 字节）：{"greeting": "你好，HTTP/1.1！"}
--------------------------------------------------------------------
[-] TCP 连接 #1 收到 Connection: close，响应后关闭连接。

[客户端收到响应 2]
HTTP/1.1 201 Created
Content-Type: application/json; charset=utf-8
Content-Length: 162
Connection: close
X-Powered-By: RawPythonSocket/1.1
X-TCP-Conn-Id: 1
X-Conn-Request-Seq: 2

{"status": "created", "received_bytes": 36, "received_chars": 28, "echo_text": "{\"greeting\": \"你好，HTTP/1.1！\"}", "tcp_conn_id": 1, "req_seq_on_conn": 2}

[自检完成] 同一条 TCP 连接成功连续处理了 2 次 HTTP 请求并优雅关闭！
```

> **请盯住这 2 个黄金细节**：
> 1. `X-TCP-Conn-Id` 两次都是 **`1`**，而 `X-Conn-Request-Seq` 从 **`1`** 变成了 **`2`**——实锤证明两条 HTTP 请求复用了同一根 TCP 管道！
> 2. 第 2 次请求的 `{"greeting": "你好，HTTP/1.1！"}` 只有 **`28` 个字符**，但 `Content-Length` 是 **`36` 个字节**（因为 4 个中文字符/全角标点 `你`、`好`、`，`、`！` 在 UTF-8 中各占 3 字节，比 ASCII 多了 `4 × 2 = 8` 字节）！

#### 第二步：亲手用 Chrome/Edge 浏览器 + `curl.exe` 访问你自己的服务器！

在终端 1 启动常驻服务器：

```powershell
python .\demos\M04\L01\raw_socket_http.py
```

然后打开浏览器访问 **`http://127.0.0.1:8080/`**，你不仅会在浏览器看到 HTML 页面，还会在终端 1 里亲眼捕获到浏览器发来的完整原始请求头（甚至还会发现浏览器自动顺手发了一条 `GET /favicon.ico` 请求——那是浏览器主动来要标签页左上角的小图标文件！）。

也可以另开一个 PowerShell 终端 2，用 Windows 11 内置的真实 **`curl.exe`**（注意必须加 `.exe`，原因见第 7 节坑 1！）发请求观察原始响应头：

```powershell
curl.exe -i http://127.0.0.1:8080/api/ping?user=alice
```

**预期终端 2 输出**：

```text
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Content-Length: 115
Connection: keep-alive
X-Powered-By: RawPythonSocket/1.1
X-TCP-Conn-Id: 2
X-Conn-Request-Seq: 1

{"ok": true, "message": "pong from raw socket!", "tcp_conn_id": 2, "req_seq_on_conn": 1, "query": {"user": "alice"}}
```

测试完毕后，回到终端 1 按 **`Ctrl + C`** 安全停止服务器。

---

## 6. 第四关：HTTPS / TLS 加密握手本质与协议全景实测（L2）

刚才我们在终端里把 `raw_socket_http.py` 的请求内容看得一清二楚——这正是普通 **明文 HTTP** 的致命软肋！

如果你在咖啡馆连接公共 Wi-Fi 登录网银，数据包要经过 Wi-Fi 路由器、宽带运营商、沿途十几台交换机。用明文 HTTP 发送密码，沿途任何一个节点抓包，就能一眼看到你的账号密码甚至偷偷把网页里的收款账号替换掉——这就是 **中间人攻击（MITM，Man-in-the-Middle Attack）**！

**HTTPS（HTTP Secure）** 的本质极其优雅：**它没有重写 HTTP，而是在 TCP 和 HTTP 之间插了一层加密与验身保护壳——TLS（Transport Layer Security，传输层安全协议，旧称 SSL）**！

### 6.1 大白话讲透 HTTPS 解决的三大问题

| 威胁 | TLS 的核心武器 | 通俗生活类比 |
| :--- | :--- | :--- |
| **1. 防窃听（机密性）** | **混合加密（非对称握手换密钥 + 对称加密传正文）** | 先用“保险箱寄钥匙”的办法安全商量好一把只有你俩知道的**临时对称会话密钥**，之后聊天全部用这把高速密码本加密！ |
| **2. 防篡改（完整性）** | **认证加密（AEAD，Authenticated Encryption with Associated Data，把“加密”与“防篡改封条 MAC”合二为一，如 AES-GCM）** | 每段密文都贴了一张防拆封条，中途哪怕被黑客改了 1 个比特，接收方验封条立刻报错丢弃！ |
| **3. 防冒充（身份认证）** | **CA 数字证书（Digital Certificate）** | 防止假银行冒充真银行给你递假公钥！由操作系统预先信任的权威公证处（**CA，Certificate Authority**）给真银行的公钥盖上无法伪造的数字印章！ |

### 6.2 灵魂拷问：为什么 HTTPS 不全程用对称加密，也不全程用非对称加密？

1. **对称加密（Symmetric Encryption，如 AES-GCM、ChaCha20）**：加密和解密用**同一把钥匙**。优点是**极快**（每秒可加密数 GB 数据）；缺点是——**开局怎么把这把钥匙安全交到对方手里？** 直接明文发钥匙，黑客半路截走就全完了！
2. **非对称加密（Asymmetric Encryption，如 RSA / 椭圆曲线 ECDHE）**：每人有一对数学关联的钥匙——**公钥（Public Key，全网公开，只能用来锁/验证）**和**私钥（Private Key，死死藏在服务器里，只有它能解/签名）**。优点是解决了“陌生人首次安全交换秘密”的世纪难题；缺点是**计算开销比对称加密慢成百上千倍**，拿它加密几百 MB 的视频服务器瞬间 CPU 100%！
3. **HTTPS 的天才组合（混合加密）**：
   - **握手阶段（仅 1~2 个 RTT）**：客户端先发 `ClientHello`，并在其中带上 **SNI（Server Name Indication，服务器名称指示——告诉服务器“我要访问的是哪个域名”，让只有 1 个 IP 的云服务器也能同时托管几十个不同域名的 HTTPS 证书！）** → 服务器亮出 **CA 颁发的数字证书**（内含域名、有效期、服务器公钥与 CA 数字签名）→ 客户端用操作系统内置的**受信任根 CA 证书库**验明正身（防假网站！）→ 双方通过 **ECDHE（椭圆曲线密钥交换算法）** 在黑客眼皮底下安全算出同一把**临时对称会话密钥**！
   - **数据传输阶段**：握手结束！从此之后所有 HTTP 请求头和 JSON 正文，全部用刚才商量好的**对称会话密钥（AES-GCM）**高速加密传输！

```mermaid
sequenceDiagram
    participant C as 客户端 (内置受信任根 CA 列表)
    participant S as HTTPS 服务器 (持有私钥 + CA 证书)
    Note over C,S: 前提：TCP 三次握手已完成
    C->>S: ① ClientHello（支持的 TLS 版本、加密套件、客户端随机数 + SNI 域名）
    S->>C: ② ServerHello + 数字证书（含服务器公钥与 CA 签名）+ 密钥交换参数
    Note over C: 用系统根 CA 验证证书真伪、域名匹配、未过期！<br/>独立计算出相同的【临时对称会话密钥】
    C->>S: ③ 密钥交换参数 + Finished（加密确认）
    Note over S: 独立计算出相同的【临时对称会话密钥】
    S->>C: ④ Finished（加密确认）
    Note over C,S: TLS 握手完成！后续所有 HTTP 报文全部用对称会话密钥高速加密传输！
```

> **顺手补充一个高阶常识：HTTP/1.1 → HTTP/2 → HTTP/3 演进脉络**  
> - **HTTP/1.1**（本节手写版）：纯文本、支持 Keep-Alive，但在同一条 TCP 连接里必须**一问一答排队**（前一个慢请求堵住后面的快请求，叫**应用层队头阻塞**）；
> - **HTTP/2**：二进制分帧、头部压缩、**单条 TCP 连接内多路复用（Multiplexing，多条请求/响应交错并行发送互不等待）**；
> - **HTTP/3**：底层抛弃 TCP 改用 **UDP + QUIC**，彻底消灭 TCP 丢包导致的传输层队头阻塞，且握手更快！  
> **但无论进化到 HTTP/2 还是 HTTP/3，你今天学透的 Method、URL、Headers、Body、Status Code 语义完全一脉相承！**

### 6.3 Demo 2 实战：DNS 解析 + 原始 HTTP 报文 + Keep-Alive 200 次对比 + TLS 透视

下面给出 `demos/M04/L01/http_client_probe.py` 的完整代码（无任何省略，全离线开箱可跑，且支持 `--tls-host` 实测公网证书）：

```python
# 文件路径：demos/M04/L01/http_client_probe.py
"""
M04-L01 核心 L2 Demo 2：网络协议全景探测器（DNS 解析 + 原始 HTTP 报文 + Keep-Alive 实测 + HTTPS/TLS 透视）

实验设计（4 个层层递进的实证实验）：
  1. 实验 1（DNS 解析直觉）：用 socket.getaddrinfo() 观测域名如何被翻译成 IP 地址与端口。
  2. 实验 2（剥开 HTTP 原始报文）：用原生 TCP socket 手拼 GET / POST(中文 UTF-8) / 302 / 404，
     直观呈现请求行、请求头、空行(\\r\\n\\r\\n)、Content-Length 字节数陷阱与状态码。
  3. 实验 3（短连接 vs Keep-Alive 连接复用实测对比）：
     连续发 200 次 HTTP 请求，对比“每次新建 TCP 连接(Connection: close)”与“1 条 TCP 连接复用(Keep-Alive)”
     在 TCP 握手次数与总耗时上的显著差距，并推算真实公网 30ms RTT 下的延迟鸿沟！
  4. 实验 4（HTTPS / TLS 加密本质与证书检查）：
     - 离线部分：检查本机 OpenSSL 版本与系统受信任根 CA 证书库规模，并演示“明文窃听 vs 会话密钥加密”；
     - 可选在线探针（加 `--tls-host www.baidu.com`）：真实完成一次公网 TLS 握手，打印协议版本、加密套件与证书详情！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
  默认（全离线自包含运行，自动起临时本地服务完成全部 4 个实验）：
      python .\\demos\\M04\\L01\\http_client_probe.py
  进阶（同时对真实公网 HTTPS 站点执行 TLS 证书与加密套件探测）：
      python .\\demos\\M04\\L01\\http_client_probe.py --tls-host www.baidu.com
  连接你自己在另一个终端手动启动的 raw_socket_http.py（127.0.0.1:8080）：
      python .\\demos\\M04\\L01\\http_client_probe.py --external-port 8080
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import socket
import ssl
import threading
import time
from dataclasses import dataclass

HEADER_END = b"\r\n\r\n"


def section(title: str) -> None:
    print(f"\n{'=' * 74}")
    print(f" {title}")
    print("=" * 74)


@dataclass(slots=True)
class RawHttpResponse:
    """客户端解析出的原始 HTTP 响应。"""

    status_line: str
    status_code: int
    headers: dict[str, str]
    body: bytes
    raw_head: bytes


def recv_http_response(sock: socket.socket, buffer: bytearray) -> RawHttpResponse:
    """严格按 HTTP/1.1 协议从 TCP 字节流中读取一条完整响应（支持 Keep-Alive 复用）。"""
    while HEADER_END not in buffer:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("服务端提前关闭了连接")
        buffer.extend(chunk)

    end_idx = buffer.index(HEADER_END)
    raw_head = bytes(buffer[:end_idx])
    del buffer[: end_idx + len(HEADER_END)]

    lines = raw_head.decode("iso-8859-1").split("\r\n")
    status_line = lines[0]
    status_code = int(status_line.split(" ", 2)[1])

    headers: dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    content_length = int(headers.get("content-length", "0"))
    while len(buffer) < content_length:
        chunk = sock.recv(min(4096, content_length - len(buffer)))
        if not chunk:
            break
        buffer.extend(chunk)

    body = bytes(buffer[:content_length])
    del buffer[:content_length]
    return RawHttpResponse(
        status_line=status_line,
        status_code=status_code,
        headers=headers,
        body=body,
        raw_head=raw_head,
    )


class EmbeddedMiniHttpServer:
    """
    自包含的轻量级本地 HTTP/1.1 演示服务端（仅在未指定 --external-port 时后台启动）。
    精确统计建立过的 TCP 连接总数与处理过的 HTTP 请求总数，供实验 2 和实验 3 实证使用。
    """

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(128)
        self._sock.settimeout(0.2)
        self.host, self.port = self._sock.getsockname()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.tcp_connections_accepted = 0
        self.http_requests_handled = 0
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        self._sock.close()

    def reset_counters(self) -> None:
        with self._lock:
            self.tcp_connections_accepted = 0
            self.http_requests_handled = 0

    def _serve_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with self._lock:
                self.tcp_connections_accepted += 1
                conn_id = self.tcp_connections_accepted
            threading.Thread(target=self._handle_conn, args=(conn, conn_id), daemon=True).start()

    def _handle_conn(self, conn: socket.socket, conn_id: int) -> None:
        conn.settimeout(3.0)
        buf = bytearray()
        seq = 0
        try:
            while not self._stop.is_set():
                while HEADER_END not in buf:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    buf.extend(chunk)
                end_idx = buf.index(HEADER_END)
                head_text = bytes(buf[:end_idx]).decode("iso-8859-1")
                del buf[: end_idx + len(HEADER_END)]

                lines = head_text.split("\r\n")
                method, target, _ = lines[0].split(" ", 2)
                headers: dict[str, str] = {}
                for line in lines[1:]:
                    if ":" in line:
                        k, v = line.split(":", 1)
                        headers[k.strip().lower()] = v.strip()

                cl = int(headers.get("content-length", "0"))
                while len(buf) < cl:
                    chunk = conn.recv(min(4096, cl - len(buf)))
                    if not chunk:
                        return
                    buf.extend(chunk)
                body = bytes(buf[:cl])
                del buf[:cl]

                seq += 1
                with self._lock:
                    self.http_requests_handled += 1

                keep_alive = headers.get("connection", "").lower() != "close"
                conn_val = "keep-alive" if keep_alive else "close"

                if method == "GET" and target.startswith("/api/ping"):
                    status = "200 OK"
                    resp_body = json.dumps(
                        {"ok": True, "conn_id": conn_id, "seq": seq},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"
                elif method == "POST" and target == "/api/echo":
                    status = "201 Created"
                    text = body.decode("utf-8", errors="replace")
                    resp_body = json.dumps(
                        {"received_bytes": len(body), "received_chars": len(text), "echo": text},
                        ensure_ascii=False,
                    ).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"
                elif method == "GET" and target == "/old-path":
                    status = "302 Found"
                    resp_body = b"Moved temporarily"
                    extra = "Content-Type: text/plain; charset=utf-8\r\nLocation: /api/ping\r\n"
                else:
                    status = "404 Not Found"
                    resp_body = json.dumps({"error": "Not Found", "path": target}).encode("utf-8")
                    extra = "Content-Type: application/json; charset=utf-8\r\n"

                raw_resp = (
                    f"HTTP/1.1 {status}\r\n"
                    f"{extra}"
                    f"Content-Length: {len(resp_body)}\r\n"
                    f"Connection: {conn_val}\r\n"
                    f"X-TCP-Conn-Id: {conn_id}\r\n"
                    f"X-Conn-Request-Seq: {seq}\r\n"
                    f"\r\n"
                ).encode("iso-8859-1") + resp_body
                conn.sendall(raw_resp)
                if not keep_alive:
                    return
        except (TimeoutError, OSError):
            return
        finally:
            conn.close()


def demo_1_dns_resolution(host_to_resolve: str) -> None:
    section("实验 1：DNS 解析透视 —— 域名是怎么变成 IP 地址和端口的？")
    print(f"  本机主机名（Hostname）: {socket.gethostname()}")

    infos = socket.getaddrinfo("localhost", 8080, type=socket.SOCK_STREAM)
    print("  解析 'localhost:8080' 的操作系统返回结果：")
    for family, _, _, _, sockaddr in infos:
        ver = "IPv6" if family == socket.AF_INET6 else "IPv4"
        print(f"    - [{ver}] 目标地址 = {sockaddr[0]} , 端口 = {sockaddr[1]}")

    if host_to_resolve:
        print(f"\n  尝试向 DNS 解析公网域名 '{host_to_resolve}:443' ...")
        try:
            t0 = time.perf_counter()
            ext_infos = socket.getaddrinfo(host_to_resolve, 443, type=socket.SOCK_STREAM)
            cost_ms = (time.perf_counter() - t0) * 1000
            seen: set[str] = set()
            for family, _, _, _, sockaddr in ext_infos:
                ip = str(sockaddr[0])
                if ip not in seen:
                    seen.add(ip)
                    ver = "IPv6" if family == socket.AF_INET6 else "IPv4"
                    print(f"    - [{ver}] {host_to_resolve} -> {ip}:443（耗时 {cost_ms:.1f} ms）")
        except OSError as exc:
            print(f"    [离线/网络受限提示] 无法解析公网域名 {host_to_resolve}（{exc}），不影响后续离线实验。")


def demo_2_raw_http_messages(host: str, port: int) -> None:
    section("实验 2：剥开 HTTP 外壳 —— 用原生 TCP Socket 手拼 4 种典型 HTTP 报文")

    def visualize_crlf(raw: bytes) -> str:
        return raw.decode("utf-8", errors="replace").replace("\r\n", "\\r\\n\n      ")

    with socket.create_connection((host, port), timeout=3.0) as sock:
        buf = bytearray()

        # 1) GET 200 OK
        req_get = (
            f"GET /api/ping?lang=python HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"User-Agent: ProbeClient/1.0\r\n"
            f"\r\n"
        ).encode("ascii")
        sock.sendall(req_get)
        resp_get = recv_http_response(sock, buf)
        print("  [用例 A：GET /api/ping -> 200 OK]")
        print(f"    发出的原始请求：\n      {visualize_crlf(req_get).strip()}")
        print(f"    收到的状态行  ：{resp_get.status_line}")
        print(f"    收到的响应体  ：{resp_get.body.decode('utf-8')}")

        # 2) POST 201 Created（重点演示 UTF-8 字节数 vs 字符数！）
        cn_text = '{"msg": "你好，HTTP！"}'
        body_bytes = cn_text.encode("utf-8")
        req_post = (
            f"POST /api/echo HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body_bytes)}\r\n"
            f"\r\n"
        ).encode("ascii") + body_bytes
        sock.sendall(req_post)
        resp_post = recv_http_response(sock, buf)
        print("\n  [用例 B：POST /api/echo（含中文 UTF-8）-> 201 Created]")
        print(
            f"    铁律验证：字符串 len(cn_text) = {len(cn_text)} 字符，"
            f"但 UTF-8 编码后 len(body_bytes) = {len(body_bytes)} 字节（Content-Length 必须填字节数！）"
        )
        print(f"    收到的状态行  ：{resp_post.status_line}")
        print(f"    收到的响应体  ：{resp_post.body.decode('utf-8')}")

        # 3) GET 302 Found（重定向）
        req_302 = f"GET /old-path HTTP/1.1\r\nHost: {host}:{port}\r\n\r\n".encode("ascii")
        sock.sendall(req_302)
        resp_302 = recv_http_response(sock, buf)
        print("\n  [用例 C：GET /old-path -> 302 Found（临时重定向）]")
        print(f"    收到的状态行  ：{resp_302.status_line}")
        print(f"    Location 响应头：{resp_302.headers.get('location')}（浏览器看到 302 会自动再发一次请求去新地址）")

        # 4) GET 404 Not Found（并在最后一次请求显式声明 Connection: close）
        req_404 = (
            f"GET /no-such-page HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        ).encode("ascii")
        sock.sendall(req_404)
        resp_404 = recv_http_response(sock, buf)
        print("\n  [用例 D：GET /no-such-page -> 404 Not Found]")
        print(f"    收到的状态行  ：{resp_404.status_line}")
        print(f"    收到的响应体  ：{resp_404.body.decode('utf-8')}")
        print(
            f"    复用证实      ：上述 4 次不同请求全部走了同一条 TCP 连接（X-TCP-Conn-Id="
            f"{resp_404.headers.get('x-tcp-conn-id')}，请求序号从 1 递增到 {resp_404.headers.get('x-conn-request-seq')}）！"
        )


def demo_3_short_vs_keepalive(
    host: str,
    port: int,
    server: EmbeddedMiniHttpServer | None,
    count: int = 200,
) -> None:
    section(f"实验 3（L2 核心实证）：短连接（Connection: close）vs 长连接（Keep-Alive）发送 {count} 次请求")

    # 模式 A：短连接 —— 每次请求都新建 TCP 连接（重复经历三次握手 + 四次挥手！）
    if server is not None:
        server.reset_counters()
    req_close = (
        f"GET /api/ping HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Connection: close\r\n"
        f"\r\n"
    ).encode("ascii")

    t0 = time.perf_counter()
    for _ in range(count):
        with socket.create_connection((host, port), timeout=3.0) as sock:
            sock.sendall(req_close)
            resp = recv_http_response(sock, bytearray())
            assert resp.status_code == 200
    short_ms = (time.perf_counter() - t0) * 1000
    short_tcp_conns = server.tcp_connections_accepted if server is not None else count

    # 模式 B：HTTP/1.1 Keep-Alive —— 只建立 1 次 TCP 连接，在同一根管道里发完所有请求！
    if server is not None:
        server.reset_counters()
    req_keep = (
        f"GET /api/ping HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        f"Connection: keep-alive\r\n"
        f"\r\n"
    ).encode("ascii")

    t0 = time.perf_counter()
    with socket.create_connection((host, port), timeout=3.0) as sock:
        buf = bytearray()
        for _ in range(count):
            sock.sendall(req_keep)
            resp = recv_http_response(sock, buf)
            assert resp.status_code == 200
    keep_ms = (time.perf_counter() - t0) * 1000
    keep_tcp_conns = server.tcp_connections_accepted if server is not None else 1

    speedup = short_ms / keep_ms if keep_ms > 0 else 0.0
    print(f"  [模式 A：短连接 close]      新建 TCP 连接 = {short_tcp_conns:>3d} 次 | 总耗时 = {short_ms:>7.2f} ms")
    print(f"  [模式 B：长连接 Keep-Alive] 新建 TCP 连接 = {keep_tcp_conns:>3d} 次 | 总耗时 = {keep_ms:>7.2f} ms")
    print(f"  >>> 实测结论：即使在本机回环零网络延迟下，Keep-Alive 也提速了约 {speedup:.1f}x，且省掉了 {short_tcp_conns - keep_tcp_conns} 次握手/挥手！")

    # 公网推演（假设跨省往返延迟 RTT = 30 ms，且每次新建连接需多耗至少 1 个 RTT 做 TCP 握手，HTTPS 还要加 1~2 个 RTT 做 TLS！）
    wan_rtt_ms = 30.0
    wasted_tcp_sec = (count - 1) * wan_rtt_ms / 1000.0
    wasted_https_sec = (count - 1) * (wan_rtt_ms * 2) / 1000.0
    print(
        f"  >>> 真实公网推演（假设 RTT = {wan_rtt_ms:.0f} ms）："
        f"200 次 HTTP 短连接光 TCP 握手就会白白多浪费 {wasted_tcp_sec:.2f} 秒；"
        f"若是 HTTPS 短连接，还会再多浪费 {wasted_https_sec:.2f} 秒（含 TLS 握手）！"
    )


def _toy_xor_stream(data: bytes, session_key: bytes) -> bytes:
    """
    仅供教学演示的极简流密码模拟（绝不可用于真实生产！生产 TLS 1.3 使用 AES-256-GCM 或 ChaCha20-Poly1305）。
    用来直观展示“有相同会话密钥就能加密/解密，窃听者没有密钥看到的只是乱码”。
    """
    keystream = hashlib.sha256(session_key).digest()
    return bytes(b ^ keystream[i % len(keystream)] for i, b in enumerate(data))


def demo_4_https_tls_insight(tls_host: str) -> None:
    section("实验 4（L2 核心原理）：HTTPS / TLS 加密握手本质与真实证书探针")

    # Part A：本机 OpenSSL 与系统根 CA 证书库（100% 离线可观测）
    ctx = ssl.create_default_context()
    stats = ctx.cert_store_stats()
    print(f"  1) 本机 Python 底层加密引擎：{ssl.OPENSSL_VERSION}")
    print(
        f"  2) 本机操作系统内置受信任根 CA 证书库统计：{stats} "
        "（浏览器和 Python 就是靠这份内置“官方公证处名单”验证网站真伪的！）"
    )

    # Part B：直观对比明文 HTTP vs 加密 HTTPS（教学概念模型）
    secret_payload = b"POST /api/login | user=alice&password=SuperSecretPassword123"
    session_key = secrets.token_bytes(32)
    ciphertext = _toy_xor_stream(secret_payload, session_key)
    auth_tag = hmac.new(session_key, ciphertext, hashlib.sha256).hexdigest()[:16]
    decrypted = _toy_xor_stream(ciphertext, session_key)

    print("\n  3) 窃听者视角对比（为什么登录/支付必须用 HTTPS）：")
    print(f"     [明文 HTTP 抓包] 路由器和咖啡馆 Wi-Fi 一眼看穿 -> {secret_payload.decode('utf-8')}")
    print(f"     [HTTPS 密文抓包] 窃听者只能看到乱码与完整性标签 -> {ciphertext.hex()[:48]}... (MAC={auth_tag})")
    print(f"     [服务端用会话密钥解密] 还原结果一致 -> {decrypted == secret_payload}")
    print(
        "     （注：真实 TLS 1.3 握手先用非对称加密/ECDHE 交换临时会话密钥 + CA 证书验明正身，"
        "再用 AES-GCM / ChaCha20-Poly1305 高速加密正文并防篡改。）"
    )

    # Part C：可选真实公网 TLS 握手探针
    if not tls_host:
        print(
            "\n  4) [提示] 如需对真实公网网站实测 TLS 握手并查看其数字证书，可运行：\n"
            "     python .\\demos\\M04\\L01\\http_client_probe.py --tls-host www.baidu.com"
        )
        return

    print(f"\n  4) 正在对真实公网站点 https://{tls_host}:443 发起 TLS 握手探测...")
    try:
        t0 = time.perf_counter()
        with socket.create_connection((tls_host, 443), timeout=5.0) as raw_sock:
            # server_hostname 用于 TLS SNI（允许同一台服务器 IP 托管多个不同域名的 HTTPS 证书）
            with ctx.wrap_socket(raw_sock, server_hostname=tls_host) as tls_sock:
                handshake_ms = (time.perf_counter() - t0) * 1000
                cert = tls_sock.getpeercert()
                cipher = tls_sock.cipher()
                print(f"     - TCP + TLS 握手总耗时：{handshake_ms:.1f} ms")
                print(f"     - 协商成功的 TLS 版本  ：{tls_sock.version()}")
                if cipher:
                    print(f"     - 协商成功的加密套件   ：{cipher[0]}（密钥强度 {cipher[2]} bits）")
                if cert:
                    subject = dict(item[0] for item in cert.get("subject", ()))
                    issuer = dict(item[0] for item in cert.get("issuer", ()))
                    san = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
                    print(f"     - 证书主体（给谁发的）：{subject.get('commonName', 'N/A')}")
                    print(f"     - 颁发机构（哪家 CA） ：{issuer.get('organizationName', issuer.get('commonName', 'N/A'))}")
                    print(f"     - 证书有效期          ：{cert.get('notBefore')} ~ {cert.get('notAfter')}")
                    print(f"     - 覆盖域名（前 5 个） ：{san[:5]}")
    except (OSError, ssl.SSLError) as exc:
        print(f"     [离线或网络受限提示] 无法完成对 {tls_host}:443 的公网 TLS 握手：{exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="M04-L01 网络协议全景探测器")
    parser.add_argument(
        "--external-port",
        type=int,
        default=0,
        help="连接你在另一个终端手动启动的 raw_socket_http.py 端口（如 8080）；默认 0 表示自动启内置本地服务",
    )
    parser.add_argument(
        "--requests",
        type=int,
        default=200,
        help="实验 3 短连接 vs Keep-Alive 压测请求次数（默认 200）",
    )
    parser.add_argument(
        "--tls-host",
        default="",
        help="可选：指定一个公网域名（如 www.baidu.com）实时探测 DNS 与 TLS 证书",
    )
    args = parser.parse_args()

    embedded: EmbeddedMiniHttpServer | None = None
    if args.external_port > 0:
        target_host, target_port = "127.0.0.1", args.external_port
        print(f"[模式] 将连接外部本地服务器 http://{target_host}:{target_port}")
    else:
        embedded = EmbeddedMiniHttpServer()
        embedded.start()
        target_host, target_port = embedded.host, embedded.port
        print(f"[模式] 已自动启动内置本地 HTTP/1.1 演示服务 -> http://{target_host}:{target_port}")

    try:
        demo_1_dns_resolution(args.tls_host)
        demo_2_raw_http_messages(target_host, target_port)
        demo_3_short_vs_keepalive(target_host, target_port, embedded, count=args.requests)
        demo_4_https_tls_insight(args.tls_host)
    finally:
        if embedded is not None:
            embedded.stop()

    print("\n[全部 4 组网络协议实证实验完成]")


if __name__ == "__main__":
    main()
```

#### 运行 Demo 2（含实时公网 TLS 证书探测）

```powershell
python .\demos\M04\L01\http_client_probe.py --tls-host www.baidu.com
```

> 若当前处于完全离线环境，去掉 `--tls-host www.baidu.com` 即可 100% 离线运行前 4 组核心实验。  
> **双终端联动玩法**：你也可以先在终端 1 启动 `python .\demos\M04\L01\raw_socket_http.py`，再在终端 2 运行 `python .\demos\M04\L01\http_client_probe.py --external-port 8080 --requests 10`，亲眼在终端 1 实时刷屏见证短连接连续建 10 条 TCP 连接 vs Keep-Alive 只建 1 条连接的震撼画面！

**预期终端输出（Windows 11 本地实测真实数据）**：

```text
[模式] 已自动启动内置本地 HTTP/1.1 演示服务 -> http://127.0.0.1:53408

==========================================================================
 实验 1：DNS 解析透视 —— 域名是怎么变成 IP 地址和端口的？
==========================================================================
  本机主机名（Hostname）: YourPC
  解析 'localhost:8080' 的操作系统返回结果：
    - [IPv6] 目标地址 = ::1 , 端口 = 8080
    - [IPv4] 目标地址 = 127.0.0.1 , 端口 = 8080

  尝试向 DNS 解析公网域名 'www.baidu.com:443' ...
    - [IPv4] www.baidu.com -> 110.242.68.66:443（耗时 4.2 ms）

==========================================================================
 实验 2：剥开 HTTP 外壳 —— 用原生 TCP Socket 手拼 4 种典型 HTTP 报文
==========================================================================
  [用例 A：GET /api/ping -> 200 OK]
    发出的原始请求：
      GET /api/ping?lang=python HTTP/1.1\r\n
      Host: 127.0.0.1:53408\r\n
      User-Agent: ProbeClient/1.0\r\n
      \r\n
    收到的状态行  ：HTTP/1.1 200 OK
    收到的响应体  ：{"ok": true, "conn_id": 1, "seq": 1}

  [用例 B：POST /api/echo（含中文 UTF-8）-> 201 Created]
    铁律验证：字符串 len(cn_text) = 19 字符，但 UTF-8 编码后 len(body_bytes) = 27 字节（Content-Length 必须填字节数！）
    收到的状态行  ：HTTP/1.1 201 Created
    收到的响应体  ：{"received_bytes": 27, "received_chars": 19, "echo": "{\"msg\": \"你好，HTTP！\"}"}

  [用例 C：GET /old-path -> 302 Found（临时重定向）]
    收到的状态行  ：HTTP/1.1 302 Found
    Location 响应头：/api/ping（浏览器看到 302 会自动再发一次请求去新地址）

  [用例 D：GET /no-such-page -> 404 Not Found]
    收到的状态行  ：HTTP/1.1 404 Not Found
    收到的响应体  ：{"error": "Not Found", "path": "/no-such-page"}
    复用证实      ：上述 4 次不同请求全部走了同一条 TCP 连接（X-TCP-Conn-Id=1，请求序号从 1 递增到 4）！

==========================================================================
 实验 3（L2 核心实证）：短连接（Connection: close）vs 长连接（Keep-Alive）发送 200 次请求
==========================================================================
  [模式 A：短连接 close]      新建 TCP 连接 = 200 次 | 总耗时 = 2535.72 ms
  [模式 B：长连接 Keep-Alive] 新建 TCP 连接 =   1 次 | 总耗时 =   10.18 ms
  >>> 实测结论：即使在本机回环零网络延迟下，Keep-Alive 也提速了约 249.1x，且省掉了 199 次握手/挥手！
  >>> 真实公网推演（假设 RTT = 30 ms）：200 次 HTTP 短连接光 TCP 握手就会白白多浪费 5.97 秒；若是 HTTPS 短连接，还会再多浪费 11.94 秒（含 TLS 握手）！

==========================================================================
 实验 4（L2 核心原理）：HTTPS / TLS 加密握手本质与真实证书探针
==========================================================================
  1) 本机 Python 底层加密引擎：OpenSSL 3.x.x ...
  2) 本机操作系统内置受信任根 CA 证书库统计：{'x509': 155, 'crl': 0, 'x509_ca': 153} （浏览器和 Python 就是靠这份内置“官方公证处名单”验证网站真伪的！）

  3) 窃听者视角对比（为什么登录/支付必须用 HTTPS）：
     [明文 HTTP 抓包] 路由器和咖啡馆 Wi-Fi 一眼看穿 -> POST /api/login | user=alice&password=SuperSecretPassword123
     [HTTPS 密文抓包] 窃听者只能看到乱码与完整性标签 -> 572606d71b772329866d74187cf9ad8923be5da981b85c24... (MAC=3d91a760d2d80c19)
     [服务端用会话密钥解密] 还原结果一致 -> True
     （注：真实 TLS 1.3 握手先用非对称加密/ECDHE 交换临时会话密钥 + CA 证书验明正身，再用 AES-GCM / ChaCha20-Poly1305 高速加密正文并防篡改。）

  4) 正在对真实公网站点 https://www.baidu.com:443 发起 TLS 握手探测...
     - TCP + TLS 握手总耗时：57.8 ms
     - 协商成功的 TLS 版本  ：TLSv1.2
     - 协商成功的加密套件   ：ECDHE-RSA-AES128-GCM-SHA256（密钥强度 128 bits）
     - 证书主体（给谁发的）：baidu.com
     - 颁发机构（哪家 CA） ：GlobalSign nv-sa
     - 证书有效期          ：Jul  9 02:32:55 2026 GMT ~ Jan 24 02:32:55 2027 GMT
     - 覆盖域名（前 5 个） ：['baidu.com', 'click.hm.baidu.com', 'baifubao.com', 'www.baidu.cn', 'www.baidu.com.cn']

[全部 4 组网络协议实证实验完成]
```

> **实验 4 输出里的 3 个关键名词顺手解读**：
> - **OpenSSL**：全世界应用最广泛的开源密码学与 TLS 底层引擎，Python 标准库 `ssl` 底层直接调用它；
> - **加密套件（Cipher Suite）**：如 `ECDHE-RSA-AES128-GCM-SHA256`，一串字符浓缩了本次连接协商好的全套密码方案（`ECDHE` 密钥交换 + `RSA` 证书签名认证 + `AES128-GCM` 对称认证加密 + `SHA256` 哈希）；
> - **覆盖域名（SAN，Subject Alternative Name，主题备用名称）**：一张大厂 HTTPS 证书往往可以同时保护多个关联子域名（如 `baidu.com`、`www.baidu.cn` 等）。
>
> **后端工程直觉升华（Why 决定架构生死）**：  
> 1. **连接池铁律（实验 3 启示）**：看到 **`2535 ms` vs `10 ms`（快了上百倍）** 的实测差距了吗？  
>    - **天真写法（生产事故源）**：在循环里反复写 `httpx.get("https://api.partner.com/...")` 或 `requests.get(...)`——每一次调用都在默默新建 TCP 连接 + 做完整 TLS 握手 + 丢弃连接，把服务器拖慢几十倍还制造满屏 `TIME_WAIT`！  
>    - **工业界标准写法**：复用同一个 **`httpx.Client()`**（同步）或 **`httpx.AsyncClient()`**（异步），它底层自动维护 **HTTP Keep-Alive 连接池（Connection Pool）**，让上千次请求丝滑复用寥寥几根已经握好手的加密管道！
> 2. **安全铁律（实验 4 启示）——生产环境绝不可写 `verify=False`！**  
>    新手调外部 HTTPS 接口遇到 `SSLCertVerificationError` 证书校验报错时，千万不要图省事在网上抄一句 `httpx.get(url, verify=False)`！关掉证书校验意味着你**亲手拆掉了防中间人攻击（MITM）的大门**，任何局域网黑客都能伪造假证书偷走你的 API 密钥和用户数据！正确做法是排查系统时间是否正确、或将企业内部 CA 证书显式配置给 `verify="/path/to/corp-ca.pem"`。

---

## 7. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因分析 | Windows 11 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在 PowerShell 敲 `curl -i http://127.0.0.1:8080/api/ping` 报错：`找不到与参数名称“i”匹配的参数` | Windows PowerShell 5.1 把 `curl` 默认设成了自带命令 `Invoke-WebRequest` 的**别名**，根本不是 Linux/Mac 上那个真 `curl`！ | **牢记永远敲完整可执行文件名 `curl.exe`**！例如：`curl.exe -i http://127.0.0.1:8080/api/ping`。 |
| **坑 2** | 启动 `raw_socket_http.py` 报错：`OSError: [WinError 10048] 通常每个套接字地址(协议/网络地址/端口)只允许使用一次` | `8080` 端口已经被另一个终端或后台进程占用了。 | ① 换端口启动：`python .\demos\M04\L01\raw_socket_http.py --port 8081`；<br>② 或在 PowerShell 查出真凶 PID 并结束：<br>`Get-NetTCPConnection -LocalPort 8080 \| Select-Object OwningProcess`<br>`Get-Process -Id <PID>` |
| **坑 3** | 自己写原生 `socket` 服务器时，在 Windows 终端狂按 **`Ctrl + C`** 竟然毫无反应、卡死关不掉！ | Windows 内核上阻塞的 `server_sock.accept()` 默认不会立刻响应 Python 的 `KeyboardInterrupt` 信号。 | 像我们 Demo 1 里那样给监听套接字加一句 **`server_sock.settimeout(0.5)`** 并在 `while True` 里捕获 `TimeoutError: continue`，`Ctrl + C` 就能在 0.5 秒内丝滑退出！ |
| **坑 4** | Docker 容器里服务启动成功了，但 Windows 浏览器打开 `http://127.0.0.1:8080` 却连不上 | 容器内服务监听了 `127.0.0.1`（仅容器内部闭环），把宿主机映射进来的流量拒之门外。 | 容器内所有 Web 服务（FastAPI/Uvicorn/Flask）必须绑定 **`--host 0.0.0.0`**！ |
| **坑 5** | 修改了 `C:\Windows\System32\drivers\etc\hosts` 却保存失败，或者改完后浏览器还是访问旧 IP | ① `hosts` 属系统受保护文件需管理员权限；② Windows 和浏览器有 DNS 缓存未过期。 | ① 用管理员身份打开记事本/VS Code 修改；② 在 PowerShell 执行 **`ipconfig /flushdns`** 清空系统 DNS 缓存。 |
| **坑 6** | 在 PowerShell 用 `curl.exe -X POST ... -d '{"msg":"你好"}'` 发 JSON 报错或中文乱码 | Windows PowerShell 5.1 的双引号/单引号传给外部 `.exe` 时的转义规则与 Linux Bash 不同。 | 推荐优先用 Python（`httpx` / `json.dumps`）发复杂 JSON；若必须用 `curl.exe`，可把 JSON 存成 UTF-8 文件后用 `curl.exe -X POST -H "Content-Type: application/json" --data-binary "@body.json" http://127.0.0.1:8080/api/echo`。 |

---

## 8. 分层练习、参考答案与自测 DoD

### 8.1 基础巩固题（3 题）

**题 1（HTTP 报文排错：揪出 3 个致命错误）**：  
下面是一段新手手拼的原始 HTTP 响应字节串，试图返回中文 `"你好世界"`，里面藏了 **3 个致命协议错误**，请全部找出来并修复：
```python
body = "你好世界"
resp = (
    "HTTP/1.1 200 OK\n"
    "Content-Type: text/plain\n"
    f"Content-Length: {len(body)}\n"
    f"{body}"
).encode("utf-8")
```

**题 2（后端状态码精准选型）**：  
请为下面 5 个真实后端场景选出最规范的 HTTP 状态码（从 `200 / 201 / 302 / 400 / 401 / 403 / 404 / 429 / 500 / 502 / 504` 中选择）：
1. 用户提交 `POST /api/orders` 成功创建了一笔新订单；
2. 用户未携带 `Authorization` 登录令牌访问 `/api/me`；
3. 普通会员小李带着有效登录令牌，试图调用管理员专属接口 `DELETE /api/users/99`；
4. 某爬虫每秒疯狂刷商品详情页 500 次，被限流中间件拦截；
5. Nginx 网关把请求转给 FastAPI 后，FastAPI 因为数据库死锁 60 秒没有任何回音，Nginx 放弃等待返回错误。

**题 3（Keep-Alive 与 RTT 延迟计算）**：  
假设你的 Python 后端部署在上海，需要串行调用北京某第三方 HTTPS 接口 **100 次**，两地单次网络往返延迟 `RTT = 30 ms`，对方接口内部纯处理耗时 `10 ms`：
- 若每次调用都新建短连接（1 次 TCP 握手 `1 RTT` + 1 次 TLS 1.3 握手 `1 RTT` + 1 次 HTTP 业务收发 `1 RTT + 10ms`），100 次总耗时约多少秒？
- 若复用 1 条 Keep-Alive 连接（仅第 1 次做 TCP+TLS 握手，后 99 次直接收发 HTTP），100 次总耗时约多少秒？省掉了多少时间？

---

### 8.2 进阶实战题（2 题｜亲手改代码 + 工业级实践）

**题 4（改造 `raw_socket_http.py`：新增路由与 `405 Method Not Allowed`）**：  
在 `demos/M04/L01/raw_socket_http.py` 的 `route_request()` 中尝试扩展两项真实后端能力（可在本地新建副本或改完测试）：
1. 新增 `GET /api/headers` 路由，把客户端发来的所有请求头以格式化 JSON 返回（状态码 `200 OK`）；
2. 当客户端用 `GET` 去访问只允许 `POST` 的 `/api/echo` 时，不要笼统返回 `404 Not Found`，而是返回规范的 **`405 Method Not Allowed`** 并在响应头里加上 **`Allow: POST`**！

**题 5（从原理落地到工程：`httpx.Client` 连接池 vs 每次新建连接）**：  
使用 `pyexpert` 环境中已安装的 `httpx` 库，针对你本机启动的 `raw_socket_http.py`（`http://127.0.0.1:8080/api/ping`），分别写出：
- **反面写法**：循环 100 次直接调 `httpx.get("http://127.0.0.1:8080/api/ping")`；
- **标准写法**：用 `with httpx.Client() as client:` 循环 100 次调 `client.get("http://127.0.0.1:8080/api/ping")`；
对比观察终端 1（服务器日志）里打印的 **`TCP 连接 #N`** 编号增长情况与两种写法的耗时差距！

---

### 8.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
隐藏的 **3 个致命错误**：
1. **换行符错误**：HTTP/1.1 规范要求行分隔符必须是 **`\r\n`（CRLF）**，而不是单 `\n`；
2. **缺少头部与正文的分隔空行**：头部与 `body` 之间必须有一个空行（即最后一个响应头后面跟 `\r\n\r\n`），否则客户端会把 `"你好世界"` 当成响应头解析导致报错；
3. **`Content-Length` 算成了字符数而非 UTF-8 字节数**：`len("你好世界")` 是 `4`，但 `"你好世界".encode("utf-8")` 是 **`12` 字节**！填 `4` 会导致客户端只读前 4 字节（把第 2 个汉字从中间劈开变成乱码，剩下 8 字节彻底丢失）！另外建议 `Content-Type` 补上 `; charset=utf-8`。

**修复代码**：
```python
body_bytes = "你好世界".encode("utf-8")
head_bytes = (
    "HTTP/1.1 200 OK\r\n"
    "Content-Type: text/plain; charset=utf-8\r\n"
    f"Content-Length: {len(body_bytes)}\r\n"
    "\r\n"
).encode("iso-8859-1")
resp = head_bytes + body_bytes
```

#### 题 2 参考答案
1. **`201 Created`**（资源创建成功）；
2. **`401 Unauthorized`**（未认证 / 缺少或无效登录凭证）；
3. **`403 Forbidden`**（已认证但角色权限不足）；
4. **`429 Too Many Requests`**（触发速率限制）；
5. **`504 Gateway Timeout`**（网关等待上游后端响应超时）。

#### 题 3 参考答案
- **短连接**：每次请求 = `1 RTT (TCP) + 1 RTT (TLS 1.3) + 1 RTT (HTTP) + 10ms = 3 × 30 + 10 = 100 ms`，100 次总耗时约 **`10.0 秒`**！
- **Keep-Alive 长连接**：第 1 次 `100 ms`，后 99 次只需 `1 RTT (HTTP) + 10ms = 40 ms`，总耗时 = `100 + 99 × 40 = 4060 ms ≈ 4.06 秒`！
- **省掉了约 `5.94 秒`（提速近 2.5 倍）**，且省掉了 99 次昂贵的非对称加密 TLS 握手 CPU 开销与 99 个 `TIME_WAIT` 端口占用！

#### 题 4 参考答案
在 `route_request()` 中加入以下两个分支即可：
```python
    if req.method == "GET" and path == "/api/headers":
        return build_http_response(
            200,
            json.dumps(req.headers, ensure_ascii=False, indent=2).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers=trace_headers,
            keep_alive=keep_alive,
        )

    if path == "/api/echo" and req.method != "POST":
        err = {"error": "Method Not Allowed", "allowed": ["POST"]}
        return build_http_response(
            405,
            json.dumps(err, ensure_ascii=False).encode("utf-8"),
            content_type="application/json; charset=utf-8",
            extra_headers={**trace_headers, "Allow": "POST"},
            keep_alive=keep_alive,
        )
```

#### 题 5 参考答案
```python
import time
import httpx

URL = "http://127.0.0.1:8080/api/ping"

# 反面写法：每次 httpx.get() 内部都会新建并销毁一个临时 Client（100 次 TCP 连接！）
t0 = time.perf_counter()
for _ in range(100):
    r = httpx.get(URL)
    assert r.status_code == 200
print(f"无连接池 httpx.get() × 100 耗时：{(time.perf_counter() - t0) * 1000:.2f} ms")

# 工业界标准写法：复用 httpx.Client() 连接池（全程只建 1 条 TCP 连接！）
t0 = time.perf_counter()
with httpx.Client() as client:
    for _ in range(100):
        r = client.get(URL)
        assert r.status_code == 200
print(f"复用 httpx.Client() × 100 耗时：{(time.perf_counter() - t0) * 1000:.2f} ms")
```
> **观测亮点**：看服务器终端日志，`httpx.get()` 会疯狂刷出 `TCP 连接 #1` 一直到 `#100`，而 `with httpx.Client()` 全程只会出现 **1 条新建连接**，请求序号从 1 飙到 100，速度相差几十倍！

</details>

---

### 8.4 自测验收清单（DoD）

完成以下 4 项确认打勾，即可稳步进入 **`M04-L02`（关系型数据库建模与 PostgreSQL 核心 SQL）**：

- [ ] **跑通双 Demo**：成功运行 `raw_socket_http.py`（含浏览器/`curl.exe` 访问）与 `http_client_probe.py`，亲眼观测到原始 HTTP 请求头、`Content-Length` UTF-8 字节数与 Keep-Alive 上百倍提速实测。
- [ ] **读懂报文与状态码**：能不查笔记写出一条合法的 `HTTP/1.1` 请求/响应报文，并准确说出 `200/201/302/400/401/403/404/429/500/502/504` 的真实业务含义。
- [ ] **讲透 TCP 与 Keep-Alive**：能用自己的话解释三次握手/四次挥手、TCP 字节流为何会粘包拆包，以及为什么后端调外部接口必须复用 `httpx.Client` 连接池。
- [ ] **讲透 HTTPS 混合加密**：能清晰说明对称加密、非对称加密（ECDHE）和 CA 数字证书在 HTTPS 握手与传输中各自不可替代的作用。
