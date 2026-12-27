# M04-L01 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L01_dns_tcp_http_https.md`、`demos/M04/L01/raw_socket_http.py`、`demos/M04/L01/http_client_probe.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`seq`/`ack`、`2MSL`、`AF_INET`/`SOCK_STREAM`/`SO_REUSEADDR`/`iso-8859-1`/`port=0`、`AEAD`/`SNI`/`OpenSSL`/`Cipher Suite`/`SAN`、`favicon.ico`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 2 处（`curl.exe -d "你好HTTP"` 在未配 UTF-8 PowerShell 下可能乱码；缺少双终端联动 `--external-port 8080` 指引） | 中 | 已全部修复 |
| 3. 认知跨度检查 | 1 处（第 5.3 节 TCP 粘包/拆包 `buffer` 切片缺少直观图示） | 中 | 已补充字节流切分示意图 |
| 4. 深度与原理检查 | 1 处（第 6.3 节补充生产环境绝不可写 `verify=False` 的安全铁律） | 中 | 已优化增强 |
| 5. 文码一致性检查 | 1 处（文档内嵌 `http_client_probe.py` 中 `demo_3` 某一行 `print` 缩进多出 2 空格） | 低 | 已逐字节核对修复至 100% 一致 |
| 6. 验收有效性检查 | 0 处 | — | 通过（含报文排错、状态码选型、RTT 计算、手改服务器支持 405 与 `httpx.Client` 实测） |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 4.2 节 Mermaid 图）**：三次握手时序图中出现 `seq=x`、`ack=x+1`，正文只解释了 `SYN`/`ACK` 标志位，未解释序列号与确认号含义。
   - **修复方案**：在 4.2 节补充 `seq`（序列号）与 `ack`（确认号）的通俗解释，揭示 TCP 有序且不丢包的底层秘密。
2. **问题 2（第 4.3 节 Mermaid 图）**：四次挥手图中出现 `2MSL`，正文未解释 `MSL`。
   - **修复方案**：在 4.3 节展开 `MSL（Maximum Segment Lifetime，单个数据包在网络中最多能存活的寿命）` 及等待 `2MSL` 的工程目的。
3. **问题 3（第 5.4 节 Demo 1 源码）**：原生 `socket` 首次出现 `AF_INET`、`SOCK_STREAM`、`SO_REUSEADDR`、`listen(128)`、`iso-8859-1` 解码以及 `bind(("127.0.0.1", 0))`，爱钻研的 0 基础学员会卡壳。
   - **修复方案**：紧接 Demo 1 代码后新增「代码细节顺手科普（拆掉每一行“网络暗号”）」说明块，逐一用大白话拆透；同时补充 `GET /favicon.ico` 的括号解释。
4. **问题 4（第 6.1 / 6.2 节）**：`AEAD` 仅写缩写未展开，Mermaid 图中的 `SNI 域名` 正文未解释。
   - **修复方案**：在 6.1 节表格完整展开 `AEAD` 含义；在 6.2 节握手步骤中补充 `SNI（Server Name Indication，服务器名称指示）` 如何让单 IP 服务器托管多域名 HTTPS 证书。
5. **问题 5（第 6.3 节实验 4 输出）**：终端输出出现 `OpenSSL`、`加密套件（Cipher Suite）` 与 `SAN` 覆盖域名，缺少针对性科普。
   - **修复方案**：在 6.3 节终端输出下方增补「实验 4 输出里的 3 个关键名词顺手解读」。

### 维度二：步骤连贯性检查
6. **问题 6（`raw_socket_http.py` 启动提示命令）**：原提示 `curl.exe -i -X POST ... -d "你好HTTP"` 在尚未配置 UTF-8 的 Windows 11 PowerShell 5.1 默认代码页下可能出现编码差异。
   - **修复方案**：将 `raw_socket_http.py` 及文档内嵌源码的提示命令同步改为 100% 跨编码稳妥的 `curl.exe -i -X POST http://127.0.0.1:8080/api/echo -d "hello=raw_socket"`，而中文 UTF-8 字节数验证继续通过 `--self-test` 与 `http_client_probe.py` 精准呈现。
7. **问题 7（第 6.3 节双终端联动缺失）**：`http_client_probe.py` 已实现 `--external-port 8080` 参数，但正文未引导学员体验双终端联动。
   - **修复方案**：在 6.3 节补充“双终端联动玩法”操作提示，让学员在终端 1 亲眼实时观看短连接疯狂建连 vs Keep-Alive 仅建 1 条连接的直观对比。

### 维度三：认知跨度检查
8. **问题 8（第 5.3 节 TCP 粘包/拆包）**：纯文字描述 `buffer` 如何按 `\r\n\r\n` 和 `Content-Length` 切分粘包消息对 0 基础略显抽象。
   - **修复方案**：补画一张清晰直观的 TCP 字节流 `buffer` 切片示意图，一目了然展示“切头部 → 按 CL 切正文 → 剩余字节留给下一条请求”的全过程。

### 维度四：深度与原理检查
9. **问题 9（第 6.3 节工程安全视角）**：新手调外部 HTTPS API 遇到证书报错常盲目复制 `verify=False`。
   - **修复方案**：在 6.3 节“后端工程直觉升华”中新增第 2 条安全铁律，明确指出 `verify=False` 等价于放弃防中间人攻击，并给出配置企业 CA 证书的正确工程姿势。

### 维度五：文码一致性检查
10. **问题 10**：逐行比对发现文档内嵌 `http_client_probe.py` 第 347 行 `print` 比真实磁盘文件多 2 个空格，且同步更新 `raw_socket_http.py` 的 `curl.exe` 提示行后，通过脚本校验确认文档内嵌源码与磁盘文件 **100% 逐字节完全一致**。

### 维度六：验收有效性检查
- 3 道基础巩固题（手拼 HTTP 报文 3 处排错、5 场景状态码选型、跨省 HTTPS 短连接 vs Keep-Alive RTT 耗时计算）+ 2 道进阶实战题（手改 `raw_socket_http.py` 增加 `/api/headers` 与 `405 Method Not Allowed`、实测 `httpx.get()` vs `httpx.Client()` 连接池），均附完整可运行参考答案与 4 项 DoD 自测清单。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **全部 2 个 L2 核心 Demo 本地实测结果**：
  - `demos/M04/L01/raw_socket_http.py --self-test`：退出码 `0`，同一条 TCP 连接 `#1` 依次处理 `GET /api/ping`（`200 OK`, `req_seq=1`）与中文 UTF-8 `POST /api/echo`（`201 Created`, `36 字节 / 28 字符`, `req_seq=2`）并按 `Connection: close` 优雅断开；
  - `demos/M04/L01/http_client_probe.py`（离线自包含模式）：退出码 `0`，200 次请求短连接 `2667.64 ms`（200 次 TCP 建连）vs Keep-Alive `28.93 ms`（1 次 TCP 建连），提速 **`92.2x`**；
  - `demos/M04/L01/http_client_probe.py --tls-host www.baidu.com`（在线 TLS 探测模式）：退出码 `0`，Keep-Alive `10.18 ms` vs 短连接 `2535.72 ms`（提速 **`249.1x`**），成功完成公网 TLS 握手并打印协议版本、加密套件（`ECDHE-RSA-AES128-GCM-SHA256`）、CA 颁发机构（`GlobalSign nv-sa`）与证书有效期。
- **`.gitignore` 与 `git status` 检查**：
  - 本单元仅使用 Python 标准库（`socket`/`ssl`/`threading` 等），未引入新的缓存目录、临时数据卷或密钥文件；根目录 `.gitignore` 规则完全覆盖（已含 `*.pem`/`*.key`/`*.crt` 与 `__pycache__/`），无需增补。
