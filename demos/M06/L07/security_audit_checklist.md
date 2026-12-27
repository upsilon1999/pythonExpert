# P3-flash-commerce OWASP API Security Top 10（2023）生产安全基线自检清单

> **审计对象**：`projects/p3_flash_commerce/`（**MS-4 完整毕业交付版 v4.0.0**）  
> **参考标准**：[OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/)  
> **使用方式**：每次上线发版或面试系统设计答辩前逐项核对，每一条均映射到本仓库真实代码与自动化测试！

| OWASP API 2023 风险编号 | 风险名称（中英文） | P3 落地防御措施（精确到代码文件） | 自动化验收测试覆盖 | 状态 |
| :--- | :--- | :--- | :--- | :---: |
| **API1:2023** | **失效的对象级授权（BOLA / IDOR 水平越权）** | `services/order_service.py` 中 `get_order` / `pay_order` / `cancel_order` / `complete_order` 均严格校验 `order.user_id == actor_user_id or actor_role == "admin"`，严禁仅靠 URL 里的 `order_id` 返回数据。 | `tests/test_products_and_orders.py`<br>`tests/test_security_baseline.py` | ✅ 已通过 |
| **API2:2023** | **失效的身份认证（Broken Authentication）** | ① `core/security.py` 使用 Argon2id/scrypt 加盐慢哈希（禁用明文/MD5）与 `hmac.compare_digest` 防时序攻击；<br>② 双 Token 轮换 + Redis `jti` 黑名单吊销；<br>③ `core/config.py` 新增生产环境弱 JWT 密钥熔断器（禁止默认占位密钥启动）。 | `tests/test_auth_rbac.py`<br>`tests/test_security_baseline.py` | ✅ 已通过 |
| **API3:2023** | **失效的对象属性级授权（BOPLA / 过度暴露与批量赋值）** | 严格区分输入/输出 Pydantic v2 Schema：`UserPublic` 绝不返回 `password_hash`；`OrderCreateRequest` 不接受客户端传入价格或状态（单价一律由后端查库决定，状态由 FSM 状态机控制）。 | `tests/test_auth_rbac.py`<br>`tests/test_products_and_orders.py` | ✅ 已通过 |
| **API4:2023** | **无限制的资源消耗（Rate Limiting / 大包攻击）** | ① `repositories/rate_limiter.py` 用 Redis + Lua 分布式令牌桶保护秒杀入口（超限返回 `429` + `Retry-After`）；<br>② `deploy/nginx.conf` 配置 `client_max_body_size 1m` 与严格连接/读写超时；<br>③ 列表查询强制游标分页且 `limit <= 100`。 | `tests/test_rate_limiting.py`<br>`tests/test_products_and_orders.py` | ✅ 已通过 |
| **API5:2023** | **失效的功能级授权（BFLA / 垂直越权）** | `api/dependencies.py` 封装 `require_roles(UserRole.OPERATOR, UserRole.ADMIN)` 依赖守卫，保护商品上架、调库存、秒杀预热、订单发货等管理接口。 | `tests/test_auth_rbac.py`<br>`tests/test_products_and_orders.py` | ✅ 已通过 |
| **API6:2023** | **敏感业务流程滥用（秒杀超卖与黄牛刷单）** | ① Redis Lua 原子预扣零超卖 + `buyers` Set 一人一单防刷（且超时关单时不清空 `buyers` 防恶意锁库存）；<br>② `Idempotency-Key` 幂等键防重发与载荷篡改冲突校验（`409`）。 | `tests/test_flash_sale_and_idempotency.py`<br>`tests/test_outbox_and_timeout_cancel.py` | ✅ 已通过 |
| **API7:2023** | **服务端请求伪造（SSRF）** | `core/security_utils.py` 提供 `validate_safe_outbound_url()`，严格白名单 `http/https`、禁内嵌凭证，并拦截回环（`127.0.0.1`/`::1`）、私有网段（`10/172.16/192.168`）与云元数据（`169.254.169.254`）。 | `tests/test_security_baseline.py`<br>`demos/M06/L07/owasp_idor_ssrf_lab.py` | ✅ 已通过 |
| **API8:2023** | **安全配置错误（CORS / 堆栈泄露 / 容器权限 / 探针暴露）** | ① `main.py` 精确白名单 `CORSMiddleware`（禁用 `*` + `credentials=True`）；<br>② `middleware.py` 自动注入 `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy` / `Permissions-Policy` 与鉴权 `Cache-Control: no-store`；<br>③ `error_handlers.py` 500 统一 RFC 7807 绝不泄露 Traceback；<br>④ `Dockerfile` 非 root `appuser(10001)` + `.dockerignore` 严防 `.env` 入镜；<br>⑤ `deploy/nginx.conf` 隐藏版本号并对外网 `location = /metrics` 返回 `403`；<br>⑥ `_debug/slow-trace` 默认关闭返回 `404`。 | `tests/test_observability_and_errors.py`<br>`tests/test_observability_pillars.py`<br>`tests/test_security_baseline.py` | ✅ 已通过 |
| **API9:2023** | **资产与接口版本管理不当（Improper Inventory Management）** | 全部业务接口统一挂载在显式版本前缀 `/api/v1/` 下；支持通过 `DOCS_ENABLED=false` 在生产环境一键关闭 `/docs` 与 `/redoc` 减少暴露面。 | `tests/test_security_baseline.py` | ✅ 已通过 |
| **API10:2023** | **SQL 注入与不安全第三方交互** | ① 全项目使用 SQLAlchemy 2.0 参数化绑定（零字符串拼接 SQL）；<br>② 外部 MQ 交互全面采用 Transactional Outbox 异步解耦，绝不在 DB 事务内阻塞等待外部服务。 | `tests/test_pg_integration.py`<br>`tests/test_outbox_and_timeout_cancel.py` | ✅ 已通过 |
