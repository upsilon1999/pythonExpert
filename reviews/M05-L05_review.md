# M05-L05 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L05_unified_errors_middleware_and_logging.md`、`demos/M05/L05/observability_middleware/request_id_and_errors_lab.py`、`projects/p3_flash_commerce/`（MS-1 v0.2.0 全局异常与结构化日志升级）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`ELK / Loki / CloudWatch`、纯 ASGI 代码中的 `http.response.start` 与 `ContextVar.set/reset`、练习题答案中的 `DoS` 与 `CRLF`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 0 处（安装命令、Lab 实测、P3 7 条测试全部闭环顺畅） | — | 通过 |
| 3. 认知跨度检查 | 0 处（配齐 Starlette 四层异常洋葱 Mermaid 图，把 500 冒泡出用户中间件的隐蔽原理讲得一清二楚） | — | 通过 |
| 4. 深度与原理检查 | 0 处（涵盖 RFC 7807/9457、`ContextVar` vs `threading.local()`、纯 ASGI vs `BaseHTTPMiddleware`、`ServerErrorMiddleware` 洋葱坑双写 `scope["state"]`、Pydantic v2 `ctx` 异常清洗与 PII 日志脱敏） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份内嵌磁盘文件与教学文档代码块经脚本逐字节比对 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 `ContextVar` vs `threading.local()` 串台分析、`StarletteHTTPException` 继承陷阱、日志敏感字段排雷、慢请求 500ms 自动升 warning 动手题与 `X-Request-ID` 防注入思考） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 0.1 节）**：`ELK / Loki / CloudWatch` 对 0 基础读者略显陌生。
   - **修复方案**：补齐“主流集中日志平台（如开源 ELK / Grafana Loki 或 AWS CloudWatch）”的直观说明。
2. **问题 2（第 4.1 节代码细节科普）**：纯 ASGI 中间件中的 `http.response.start` 与 `ctx_token = REQUEST_ID_CTX.set(...) / reset(...)` 缺少逐行原理科普。
   - **修复方案**：在「代码细节顺手科普」顶部增补 2 条核心原理说明，讲透 ASGI 双消息模型与 `ContextVar` 令牌还原机制。
3. **问题 3（第 6.3 节 题 5 答案）**：`DoS` 与 `CRLF` 缺少通俗括号释义。
   - **修复方案**：补齐 `DoS（拒绝服务攻击）` 与 `CRLF（回车换行符 \r\n，HTTP 协议分隔请求头的边界字符）` 解释。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **L2 核心实验室实测（`request_id_and_errors_lab.py`）**：
  - 首次运行实测当场捕获了 Starlette 最外层 `ServerErrorMiddleware` 导致 500 响应中 `ContextVar` 已重置为 `"-"` 的真实生产大坑！随后在中间件引入 `scope["state"]["request_id"]`（`request.state.request_id`）双写保护并同步沉淀进教学文档第 2.2 节洋葱架构图与第 5 节踩坑清单；
  - 修复后复测退出码 `0`：3 个并发请求交错产出 20 条 JSON 日志，客户端 500 响应严格符合 RFC 7807、保留 `request_id: "req-crash-003"` 且零 Traceback 泄露，按 `request_id == "req-crash-003"` 精准还原全部 7 步崩溃轨迹（含服务端完整 `ZeroDivisionError` 堆栈）。
- **旗舰项目 3（`P3-flash-commerce` MS-1 v0.2.0）实测**：
  - `pytest -v`：**`7 passed in 1.37s`**（原有 4 组认证/RBAC 测试 + 新增 3 组 `X-Request-ID`、RFC 7807 错误体与 500 防泄密测试 100% 全绿）；
  - `routers/auth.py` 彻底清除所有重复 `try/except`，全部交由 `core/error_handlers.py` 统一翻译。
- **文码一致性与 `.gitignore` 检查**：3 份文档内嵌源码与磁盘文件逐字节比对 `exact_match=True`（100% 一致）；工作区无临时垃圾文件残留，`.gitignore` 无需修改。
