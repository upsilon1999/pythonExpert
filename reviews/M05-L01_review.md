# M05-L01 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L01_fastapi_asgi_pydantic_openapi.md`、`demos/M05/L01/fastapi_basics_app.py`、`demos/M05/L01/verify_api.py`、`demos/M05/L01/asgi_concurrency_lab.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（第 0.1 节前置出现的 `RESTful`/`Swagger UI`/`OpenAPI 3.1`、`Gunicorn`/`SDK`/`504 Gateway Timeout`、`反序列化`/`简单标量`、`RFC`/`ISO-8859-1`/`Worker`、以及代码中的 `from __future__ import annotations`/`PBKDF2-SHA256`/`# noqa: E402`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 4.3 节两条 `curl.exe` 命令因标准 JSON 末尾无换行符需提醒逐条敲入并确认终端 UTF-8） | 低 | 已补充提示 |
| 3. 认知跨度检查 | 1 处（第 4.1 节三层 Schema 隔离文字较密，直接跳到 250 行完整源码跨度略大） | 中 | 已补 Mermaid 三层 Schema 防泄密流转图 |
| 4. 深度与原理检查 | 0 处（深度覆盖 WSGI vs ASGI、`def` 线程池 40 上限 vs `async def` 主循环、Mass Assignment `extra="forbid"`、白名单脱敏与 `PATCH exclude_unset=True`） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块经 Python 脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 RESTful 纠错、静态/动态路由顺序捉虫、`def`/`async def` 选型、Decimal 商品定价与成本价防泄密实战、200 并发线程池天花板数学计算） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0.1 节）**：`RESTful API`、`Swagger UI`、`OpenAPI 3.1` 在学习导航表里首次出现，但解释留到了第 3 节和第 4.3 节。
   - **修复方案**：在 0.1 节首次出现处直接补齐简明括号白话解释，消除“先蹦黑话后解释”的阅读卡顿。
2. **问题 2（第 2.1 节 & 第 2.2 节）**：`Gunicorn`、`SDK` 与 `504 Gateway Timeout` 缺少首次释义。
   - **修复方案**：补齐 `Gunicorn（Linux 上经典的 Python 多进程 Web 服务器管理者）`、`SDK（Software Development Kit，软件开发工具包/现成客户端封装库）` 与 `（网关超时）`。
3. **问题 3（第 3.2 节）**：`反序列化` 出现早于第 4.1 节的 `序列化`，且 `简单标量` 偏学术。
   - **修复方案**：在 3.2 节当场解释 `反序列化（Deserialization，把网络传来的 JSON 文本解析还原成 Python 对象）`，并将 `简单标量` 改为 `基础单值类型`。
4. **问题 4（第 4.1 节 & 第 4.2 节代码细节科普）**：`RFC` 与 Demo 代码中出现的 `from __future__ import annotations`、加盐密码哈希 `PBKDF2-SHA256`、`# noqa: E402` 对 0 基础读者容易产生疑问。
   - **修复方案**：补齐 `RFC` 释义，并在「代码细节顺手科普」块中一次性讲清这 3 处代码细节。
5. **问题 5（第 5 节 坑 1 & 坑 6）**：补齐 `ISO-8859-1` 与 `Worker` 进程的大白话括号解释。

### 维度二：步骤连贯性检查
6. **问题 6（第 4.3 节）**：实测 `curl.exe -s` 请求 FastAPI JSON 响应时末尾无换行符，连续粘贴两行会拼在一起；且未配 UTF-8 控制台时中文可能异常。
   - **修复方案**：在第 4.3 节显式提醒逐条敲入并关联 `M01-L01` / `chcp 65001` 编码设置。

### 维度三：认知跨度检查
7. **问题 7（第 4.1 节）**：三层 Schema 隔离是本节最核心的工程思维，纯文字讲完立刻上 250 行完整文件容易让初学者迷失全貌。
   - **修复方案**：在 4.1 节末尾新增一张 **Mermaid 三层 Schema 数据流转与防泄密架构图**，直观对比 `UserCreate` 输入防线、`UserInDB` 内部密档与 `response_model=UserPublic` 白名单裁剪。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **本地 Windows 11 真实运行实测（FastAPI `0.115.14` + Pydantic `2.13.4` + Uvicorn `0.34.3` + httpx `0.28.1`）**：
  - `python .\demos\M05\L01\verify_api.py`：退出码 `0`，全部 6 项实证断言 100% 通过（实测复现 `/unsafe-leak` 泄露 `password_hash` 与 `internal_risk_score: 88`、安全版 `response_model=UserPublic` 自动脱敏、3 类 `422` 强校验拦截含 `extra_forbidden`、静态路由 `/me` 优先、`PATCH` 局部更新保留原 `email`、`DELETE` 返回 `204` 及 `/openapi.json` 自动生成 `3.1.0` 契约）；
  - `python .\demos\M05\L01\asgi_concurrency_lab.py`：退出码 `0`，5 并发 × 0.4s 模拟 I/O 实测结果：`async def + await` 为 **`0.41 s`（1 线程）**、`def + time.sleep` 为 **`0.42 s`（5 个 `AnyIO worker thread`）**、`async def + time.sleep` 毒药版恶化至 **`2.01 s`（1 主线程卡死）**；
  - 真实 Uvicorn 启动实测（`uvicorn fastapi_basics_app:app --app-dir .\demos\M05\L01 --host 127.0.0.1 --port 18001`）：`/health`、`GET /api/v1/users/1`（`curl.exe` 正常输出 UTF-8 中文 `"架构师小爱"`）、`/docs`（HTTP `200`）全部验通，并现场捕获了 Windows PowerShell 5.1 `Invoke-RestMethod` 中文乱码真坑写入第 5 节踩坑清单；
  - 3 份磁盘脚本与文档内嵌代码块经 Python 脚本逐字节比对 `exact_match=True`（100% 一致）。
- **`.gitignore` 与 `git status` 检查**：本单元未引入新的缓存/数据目录，根目录 `.gitignore` 已完整覆盖 `__pycache__/`、`*.py[cod]` 等规则，无需增补。
