# M05-L04 自学者视角审查报告与优化记录

> **审查对象**：`docs/M05_web_engineering/M05-L04_auth_cryptography_jwt_and_rbac.md`、`demos/M05/L04/jwt_rbac_demo/jwt_tamper_and_rbac_lab.py`、`projects/p3_flash_commerce/`（MS-1 认证与 RBAC 起步版）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处（`OWASP`、`侧信道`、`Base64URL`/`HMAC_SHA256`、JWT 代码中的 `sub`/`iat`/`exp`/`jti`/`WWW-Authenticate` 以及练习题中的 `水平越权 IDOR`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 4.3 节补充 Swagger UI 新注册账号默认为 `user` 角色，测 `/admin/ping` 收到 `403` 正是 RBAC 生效的预期提示） | 低 | 已补充提示 |
| 3. 认知跨度检查 | 0 处（配备双 Token 轮换 + Redis 吊销黑名单 Mermaid 时序图，逻辑清晰递进） | — | 通过 |
| 4. 深度与原理检查 | 0 处（涵盖 MD5 vs Argon2id/scrypt、常量时间比对防时序攻击、模糊报错防账号枚举、JWT 明文与 `alg=none` 算法白名单、`sub` 强制字符串、Refresh Rotation + Redis 剩余 TTL 黑名单、`HTTPBearer(auto_error=False)` 与 `401` vs `403`） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份内嵌磁盘文件与教学文档代码块经脚本逐字节比对 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 `401` vs `403` 与 JWT 明文辨析、3 处安全漏洞捉虫、Redis 黑名单 TTL 计算、防水平越权 IDOR 动手扩展与即时封禁架构权衡） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 1 节 & 第 2.1 节）**：`OWASP` 与 `侧信道漏洞` 首次出现缺少大白话解释。
   - **修复方案**：补齐 `OWASP（Open Worldwide Application Security Project，全球最权威的 Web 应用安全开放社区）` 与 `侧信道漏洞` 的通俗括号说明。
2. **问题 2（第 2.2 节）**：`Base64URL`、`HMAC_SHA256` 以及代码里的 3 字母 JWT 标准声明（`sub`/`iat`/`exp`/`jti`）与 `WWW-Authenticate: Bearer` 缺少速查释义。
   - **修复方案**：在 2.2 节补齐 `Base64URL` 与 `HMAC_SHA256` 通俗说明，并紧接增补「JWT 载荷常见 3 字母标准字段 & HTTP 认证头速查」清单。
3. **问题 3（第 6.2 节 题 4）**：首次提到 `水平越权 IDOR` 缺少一句背景定义。
   - **修复方案**：在题干开头补充“同级别普通用户 A 仅靠把 URL 里的 ID 改成 B 的编号就偷看到用户 B 的数据”的大白话释义。

### 维度二：步骤连贯性检查
4. **问题 4（第 4.3 节）**：补充 Swagger UI 测试预期提示，明确说明公开注册账号角色锁定为 `user`，访问 `/admin/ping` 返回 `403` 正是 RBAC 生效的预期现象，防止自学者误以为报错。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **L2/L3 安全实验室实测（`jwt_tamper_and_rbac_lab.py`）**：
  - 实测中先捕获并修复了 `$scrypt$` 解析 `split("$", maxsplit=4)` 索引错位 Bug，修复后退出码 `0`：实测 MD5 10,000 次 `5.16 ms` vs `scrypt` 单次 `34.3 ms`、伪造 `role=admin` 秒拒 `401 InvalidSignatureError`、Refresh 冒充 Access 与旧 `jti` 重放及注销后续期均秒拒 `401`、RBAC 精准区分 `401`/`403`/`200`。
- **旗舰项目 3（`P3-flash-commerce` MS-1）全链路实测**：
  - `pytest -v`：**`4 passed in 1.14s`**（防注册夹带 `role=admin` 批量赋值、篡改拒签、双 Token 轮换与注销吊销、三级角色 `401`/`403`/`200` 全覆盖）；
  - 真实 Docker PG 16 (`15443`) + Redis 7 (`16393`)：`alembic upgrade head`（`0001_create_users_table`）+ `alembic check`（输出 **`No new upgrade operations detected.`**）；
  - 真实 Uvicorn + PG 16 + Redis 7 端到端 HTTP 实测：注册 `201` → 登录 `200` → `/me` `200` → 买家访 `/admin/ping` `403` → `/refresh` 轮换 `200` → 旧 Refresh 重放被 Redis 黑名单拦截 `401` → `/logout` 注销 → 新 Refresh 续期被 Redis 黑名单拦截 `401` 全部验通，实验后已 `down -v` 清理容器与数据卷。
- **文码一致性与 `.gitignore` 检查**：3 份内嵌源码与磁盘文件逐字节比对 `exact_match=True`（100% 一致）；根目录 `.gitignore` 已完整覆盖 `.env`、`.pytest_cache/`、`__pycache__/`，无需增补规则。
