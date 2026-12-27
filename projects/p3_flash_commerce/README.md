# P3-flash-commerce（旗舰贯穿项目｜MS-2 高并发防超卖完整版 v2.0.0）

高并发秒杀与订单履约后端系统，贯穿 **M05-L04 ~ M06-L07** 按工业界真实演进路径分 4 个里程碑（MS-1 ~ MS-4）持续迭代：
- **✅ MS-1（规范单体完整版 v1.0.0 · `M05-L04 ~ M05-L07`）**：
  - 用户认证、Argon2id/PBKDF2 慢哈希、双 Token 轮换与 Redis 黑名单吊销、RBAC 三级角色守卫（`M05-L04`）；
  - 全局 RFC 7807 错误契约、`X-Request-ID` 追踪中间件与 `structlog` JSON 日志（`M05-L05`）；
  - 真实 PostgreSQL 16 外层事务 + Savepoint 自动回滚异步集成测试体系（`M05-L06`）；
  - 商品与库存管理、Keyset 不透明游标分页、按主键升序锁库存原子下单、有限状态机（FSM）履约与水平越权（IDOR）防御（`M05-L07` 收官交付！）。
- **✅ MS-2（高并发防超卖完整版 v2.0.0 · `M06-L01 ~ M06-L03`）**：
  - 商品详情 Redis 7 防穿透/防击穿/防雪崩与双写失效一致性（`M06-L01`）；
  - 秒杀库存预热 + Redis Lua 原子预扣零超卖 + 一人一单防刷 + `Idempotency-Key` 幂等防重（`M06-L02`）；
  - Redis + Lua 分布式令牌桶限流（HTTP `429 Too Many Requests` + `Retry-After`）+ Locust 压测脚本与 MS-1 vs MS-2 自动化并发压测对比器（`M06-L03` 收官交付！）；
- **⬜ MS-3（异步削峰与事件驱动 · `M06-L04`）**：RabbitMQ + Celery + Outbox 发件箱 + DLX 15 分钟超时关单；
- **⬜ MS-4（生产容器化与可观测性 · `M06-L05 ~ M06-L07`）**：多阶段 Dockerfile + Nginx + Prometheus/Grafana/Jaeger + OWASP 安全加固。

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce  # 若尚未创建：conda env create -f .\environment.yml

# 1. 复制配置模板并一键启动 PostgreSQL 16 (15443) + Redis 7 (16393)
Copy-Item .\.env.example .\.env
docker compose up -d --wait

# 2. 使用 Alembic 执行数据库建表（users / products / orders / order_items）与零漂移校验
alembic upgrade head
alembic check

# 3. 运行全套 22 条异步测试（16 条高速内存/并发/限流测试 + 6 条真实 PG 16 / Redis 7 集成测试）
pytest -v

# 4. 一键运行 MS-1 直连 DB vs MS-2 Redis Lua + 限流 并发压测对比报告！
python .\loadtest\ms1_vs_ms2_benchmark.py

# 5. 或启动开发服务器并运行 Locust 阶梯压测（http://127.0.0.1:8089）
uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000
# 新开 PowerShell 窗口：locust -f .\loadtest\locustfile.py --host http://127.0.0.1:8000

# 6. 学完后清理中间件容器
docker compose down -v
```
