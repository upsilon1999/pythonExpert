# Python 后端体系化自学进度表（PROGRESS）

> **权威总纲**：[`MASTER_PLAN.md`](./MASTER_PLAN.md)  
> **总单元数**：38 单元（M01 ~ M06）  
> **当前进度**：**38 / 38 已完成（100.0% · 🎉 全课程圆满收官！）**  
> **最近更新**：2026-12-27（完成终极收官单元 `M06-L07` 交付，**正式毕业交付旗舰项目 P3 Milestone 4 完整版 v4.0.0！** 攻克 `cProfile`/火焰图 CPU 热点 161.4× 优化、`tracemalloc` 快照定位内存泄漏、OWASP API Top 10 全项目安全加固（安全头/白名单 CORS/生产弱密钥熔断/SSRF 防御/Nginx 封锁公网 `/metrics`）与系统设计架构复盘，全套 **44 条测试 11.04s 全绿**！）

---

## 阶段一（M01）：计算机通识与现代开发环境基石（4 / 4）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 环境 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M01-L01** | 破除黑框恐惧：Windows PowerShell、文件系统与环境变量 | ✅ 已完成 | `docs/M01_foundation/M01-L01_powershell_and_env.md` | `demos/M01/L01/`、`env/init_powershell_profile.ps1` | `reviews/M01-L01_review.md` |
| **M01-L02** | 环境隔离与工程纪律：Conda 与 VS Code 调试入门 | ✅ 已完成 | `docs/M01_foundation/M01-L02_conda_and_vscode_debug.md` | `demos/M01/L02/`、`env/environment.base.yml` | `reviews/M01-L02_review.md` |
| **M01-L03** | 代码时光机：Git 核心原理与分支协作工作流 | ✅ 已完成 | `docs/M01_foundation/M01-L03_git_core_and_workflow.md` | `demos/M01/L03/`、`.gitignore` | `reviews/M01-L03_review.md` |
| **M01-L04** | 一键拥有基础设施：Docker 核心概念与 Compose 入门 | ✅ 已完成 | `docs/M01_foundation/M01-L04_docker_and_compose.md` | `demos/M01/L04/`、`env/docker-compose.base.yml` | `reviews/M01-L04_review.md` |

## 阶段二（M02）：Python 核心语法与工程化编程思维（7 / 7）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 项目 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M02-L01** | Python 的世界观：变量引用、基本类型与内存直觉 | ✅ 已完成 | `docs/M02_python_core/M02-L01_variables_types_and_memory.md` | `demos/M02/L01/` | `reviews/M02-L01_review.md` |
| **M02-L02** | 程序骨架：条件分支、循环控制与逻辑抽象 | ✅ 已完成 | `docs/M02_python_core/M02-L02_control_flow_and_logic.md` | `demos/M02/L02/` | `reviews/M02-L02_review.md` |
| **M02-L03** | 四大容器数据结构与时间复杂度直觉 | ✅ 已完成 | `docs/M02_python_core/M02-L03_containers_and_complexity.md` | `demos/M02/L03/` | `reviews/M02-L03_review.md` |
| **M02-L04** | 函数与作用域：模块化思维的起点 | ✅ 已完成 | `docs/M02_python_core/M02-L04_functions_and_scope.md` | `demos/M02/L04/` | `reviews/M02-L04_review.md` |
| **M02-L05** | 面向对象编程（OOP）与现代数据建模 | ✅ 已完成 | `docs/M02_python_core/M02-L05_oop_and_data_modeling.md` | `demos/M02/L05/` | `reviews/M02-L05_review.md` |
| **M02-L06** | 异常治理、文件 I/O 与模块化包管理 | ✅ 已完成 | `docs/M02_python_core/M02-L06_exceptions_io_and_modules.md` | `demos/M02/L06/` | `reviews/M02-L06_review.md` |
| **M02-L07** | 工程化起手式：类型注解、Ruff 规范与 pytest 测试（+ P1 基础版） | ✅ 已完成 | `docs/M02_python_core/M02-L07_typing_ruff_pytest_and_p1.md` | `demos/M02/L07/`、`projects/p1_log_inspector/` | `reviews/M02-L07_review.md` |

## 阶段三（M03）：Python 进阶特性与运行时底层原理（6 / 6）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 项目 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M03-L01** | 迭代器、生成器与惰性流式计算 | ✅ 已完成 | `docs/M03_python_internals/M03-L01_iterators_generators_and_streaming.md` | `demos/M03/L01/`、`projects/p1_log_inspector/`（流式升级版 v0.2.0） | `reviews/M03-L01_review.md` |
| **M03-L02** | 闭包与装饰器：面向切面编程（AOP）思维 | ✅ 已完成 | `docs/M03_python_internals/M03-L02_closures_and_decorators.md` | `demos/M03/L02/` | `reviews/M03-L02_review.md` |
| **M03-L03** | 上下文管理器与资源生命周期安全 | ✅ 已完成 | `docs/M03_python_internals/M03-L03_context_managers_and_resources.md` | `demos/M03/L03/` | `reviews/M03-L03_review.md` |
| **M03-L04** | 深入 CPython：内存管理、垃圾回收与 GIL 真相 | ✅ 已完成 | `docs/M03_python_internals/M03-L04_cpython_memory_gc_and_gil.md` | `demos/M03/L04/` | `reviews/M03-L04_review.md` |
| **M03-L05** | 并发模型实战：多线程 vs 多进程与竞态条件（+ P1 最终版） | ✅ 已完成 | `docs/M03_python_internals/M03-L05_threads_processes_and_p1_final.md` | `demos/M03/L05/`、`projects/p1_log_inspector/`（最终版 v1.0.0） | `reviews/M03-L05_review.md` |
| **M03-L06** | 现代 Python 并发核心：`asyncio` 事件循环与协程 | ✅ 已完成 | `docs/M03_python_internals/M03-L06_asyncio_event_loop_and_coroutines.md` | `demos/M03/L06/` | `reviews/M03-L06_review.md` |

## 阶段四（M04）：后端基石——网络协议、数据库、缓存与消息队列（7 / 7）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 项目 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M04-L01** | 从回车到响应：DNS、TCP 与 HTTP/HTTPS 协议全景 | ✅ 已完成 | `docs/M04_backend_infra/M04-L01_dns_tcp_http_https.md` | `demos/M04/L01/` | `reviews/M04-L01_review.md` |
| **M04-L02** | 关系型数据库建模与 PostgreSQL 核心 SQL | ✅ 已完成 | `docs/M04_backend_infra/M04-L02_relational_modeling_and_postgres_sql.md` | `demos/M04/L02/` | `reviews/M04-L02_review.md` |
| **M04-L03** | 数据库性能命脉：B+Tree 索引与执行计划调优 | ✅ 已完成 | `docs/M04_backend_infra/M04-L03_btree_index_and_explain_tuning.md` | `demos/M04/L03/` | `reviews/M04-L03_review.md` |
| **M04-L04** | 并发数据一致性：事务 ACID、隔离级别与锁机制 | ✅ 已完成 | `docs/M04_backend_infra/M04-L04_transactions_mvcc_and_locks.md` | `demos/M04/L04/` | `reviews/M04-L04_review.md` |
| **M04-L05** | 内存加速引擎：Redis 核心数据结构与典型应用场景 | ✅ 已完成 | `docs/M04_backend_infra/M04-L05_redis_structures_and_internals.md` | `demos/M04/L05/` | `reviews/M04-L05_review.md` |
| **M04-L06** | 缓存设计模式与初步防坑（+ 启动 P2 短链存储原型） | ✅ 已完成 | `docs/M04_backend_infra/M04-L06_cache_aside_and_p2_prototype.md` | `demos/M04/L06/`、`projects/p2_url_shortener/`（v0.1.0 原型） | `reviews/M04-L06_review.md` |
| **M04-L07** | 系统解耦与异步削峰：消息队列与 RabbitMQ 原理 | ✅ 已完成 | `docs/M04_backend_infra/M04-L07_message_queue_and_rabbitmq.md` | `demos/M04/L07/` | `reviews/M04-L07_review.md` |

## 阶段五（M05）：现代 Python Web 工程化实战（7 / 7）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 项目 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M05-L01** | FastAPI 核心：ASGI、路由、Pydantic v2 校验与 OpenAPI | ✅ 已完成 | `docs/M05_web_engineering/M05-L01_fastapi_asgi_pydantic_openapi.md` | `demos/M05/L01/` | `reviews/M05-L01_review.md` |
| **M05-L02** | 企业级工程结构：分层架构与依赖注入（DI） | ✅ 已完成 | `docs/M05_web_engineering/M05-L02_layered_architecture_and_di.md` | `demos/M05/L02/layered_di_demo/` | `reviews/M05-L02_review.md` |
| **M05-L03** | 异步数据持久层：SQLAlchemy 2.0 Async 与 Alembic 迁移（+ P2 最终版） | ✅ 已完成 | `docs/M05_web_engineering/M05-L03_sqlalchemy_async_alembic_and_p2.md` | `demos/M05/L03/async_orm_n_plus_1/`、`projects/p2_url_shortener/`（v1.0.0 最终版） | `reviews/M05-L03_review.md` |
| **M05-L04** | 身份认证与权限控制：密码学基础、JWT 与 RBAC（+ 启动 P3 MS-1） | ✅ 已完成 | `docs/M05_web_engineering/M05-L04_auth_cryptography_jwt_and_rbac.md` | `demos/M05/L04/jwt_rbac_demo/`、`projects/p3_flash_commerce/`（MS-1 认证与 RBAC 起步版） | `reviews/M05-L04_review.md` |
| **M05-L05** | 可维护性基石：统一响应、全局异常治理与结构化日志 | ✅ 已完成 | `docs/M05_web_engineering/M05-L05_unified_errors_middleware_and_logging.md` | `demos/M05/L05/observability_middleware/`、`projects/p3_flash_commerce/`（MS-1 v0.2.0 接入全局异常与 JSON 日志） | `reviews/M05-L05_review.md` |
| **M05-L06** | 工业级测试体系：异步集成测试与事务回滚隔离 | ✅ 已完成 | `docs/M05_web_engineering/M05-L06_async_integration_testing_and_rollback.md` | `demos/M05/L06/async_integration_test/`、`projects/p3_flash_commerce/`（MS-1 v0.3.0 接入 PG Savepoint 集成测试） | `reviews/M05-L06_review.md` |
| **M05-L07** | 项目 3 里程碑 1 整合：电商核心单体（MS-1）设计与代码评审 | ✅ 已完成 | `docs/M05_web_engineering/M05-L07_p3_ms1_ecommerce_monolith_and_review.md` | `demos/M05/L07/`、`projects/p3_flash_commerce/`（**MS-1 规范单体完整版 v1.0.0**） | `reviews/M05-L07_review.md` |

## 阶段六（M06）：资深后端进阶——高并发、分布式、容器化与可观测性（7 / 7）

| 单元编号 | 单元主题 | 状态 | 教学文档 | 配套 Demo / 项目 | 审查档案 |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **M06-L01** | 高并发缓存架构：三大灾难（穿透/击穿/雪崩）与双写一致性 | ✅ 已完成 | `docs/M06_senior_backend/M06-L01_high_concurrency_cache_and_consistency.md` | `demos/M06/L01/`、`projects/p3_flash_commerce/`（**MS-2 v1.1.0 商品详情防击穿缓存改造**） | `reviews/M06-L01_review.md` |
| **M06-L02** | 分布式锁、原子 Lua 脚本与接口幂等性设计 | ✅ 已完成 | `docs/M06_senior_backend/M06-L02_distributed_locks_lua_and_idempotency.md` | `demos/M06/L02/`、`projects/p3_flash_commerce/`（**MS-2 v1.2.0 Redis Lua 零超卖 + Idempotency-Key 幂等下单**） | `reviews/M06-L02_review.md` |
| **M06-L03** | 系统自保与抗压验证：限流算法与 Locust 压测实战（+ P3 MS-2） | ✅ 已完成 | `docs/M06_senior_backend/M06-L03_rate_limiting_resilience_and_locust.md` | `demos/M06/L03/`、`projects/p3_flash_commerce/`（**MS-2 高并发防超卖完整版 v2.0.0 + Locust 压测**） | `reviews/M06-L03_review.md` |
| **M06-L04** | 异步任务与可靠事件驱动：Celery + RabbitMQ + Outbox（+ P3 MS-3） | ✅ 已完成 | `docs/M06_senior_backend/M06-L04_celery_rabbitmq_and_outbox.md` | `demos/M06/L04/outbox_pattern_demo/`、`projects/p3_flash_commerce/`（**MS-3 事件驱动与可靠异步完整版 v3.0.0**） | `reviews/M06-L04_review.md` |
| **M06-L05** | 生产级容器化部署：多阶段 Dockerfile、Nginx 网关与 CI/CD | ✅ 已完成 | `docs/M06_senior_backend/M06-L05_docker_multistage_nginx_and_cicd.md` | `demos/M06/L05/`、`projects/p3_flash_commerce/`（**MS-4 容器化与 Nginx 网关版 v3.1.0**）、`.github/workflows/ci.yml` | `reviews/M06-L05_review.md` |
| **M06-L06** | 生产级可观测性三大支柱：Metrics、Logs 与 Tracing | ✅ 已完成 | `docs/M06_senior_backend/M06-L06_observability_metrics_logs_and_tracing.md` | `demos/M06/L06/`、`projects/p3_flash_commerce/`（**MS-4 可观测性三大支柱版 v3.2.0 · `--profile obs`**） | `reviews/M06-L06_review.md` |
| **M06-L07** | 资深后端终极素养：性能剖析、内存排障与 OWASP 安全加固（+ P3 MS-4） | ✅ 已完成 | `docs/M06_senior_backend/M06-L07_profiling_memory_owasp_and_capstone.md` | `demos/M06/L07/`、`projects/p3_flash_commerce/`（**MS-4 完整毕业交付版 v4.0.0 🎉**） | `reviews/M06-L07_review.md` |
