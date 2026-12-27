# P3-flash-commerce（旗舰贯穿项目｜M05-L04 MS-1 起步版：用户认证与 RBAC）

高并发秒杀与订单履约后端系统，贯穿 **M05-L04 ~ M06-L07** 按工业界真实演进路径分 4 个里程碑（MS-1 ~ MS-4）持续迭代：
- **MS-1（规范单体 · `M05-L04 ~ M05-L07`）**：用户认证/JWT/RBAC（`M05-L04` 已落地）→ 全局异常与结构化日志（`M05-L05`）→ 事务回滚异步集成测试（`M05-L06`）→ 商品/库存/下单与分页整合（`M05-L07`）；
- **MS-2（高并发防超卖 · `M06-L01 ~ M06-L03`）**：缓存防击穿 + Redis Lua 原子预扣 + 幂等与限流 + Locust 压测；
- **MS-3（异步削峰与事件驱动 · `M06-L04`）**：RabbitMQ + Celery + Outbox 发件箱 + DLX 15 分钟超时关单；
- **MS-4（生产容器化与可观测性 · `M06-L05 ~ M06-L07`）**：多阶段 Dockerfile + Nginx + Prometheus/Grafana/Jaeger + OWASP 安全加固。

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p3_flash_commerce
conda activate p3-flash-commerce  # 若尚未创建：conda env create -f .\environment.yml

# 1. 运行认证与 RBAC 自动化异步测试（毫秒级零 Docker 全绿）
pytest -v

# 2. 复制配置模板并一键启动 PostgreSQL 16 (15443) + Redis 7 (16393)
Copy-Item .\.env.example .\.env
docker compose up -d --wait

# 3. 使用 Alembic 执行数据库建表与零漂移校验
alembic upgrade head
alembic check

# 4. 启动 FastAPI 开发服务器，访问 http://127.0.0.1:8000/docs 体验注册、双 Token 与 RBAC！
uvicorn flash_commerce.main:app --app-dir src --reload --host 127.0.0.1 --port 8000

# 5. 学完后清理中间件容器
docker compose down -v
```
