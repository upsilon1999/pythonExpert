# M06-L05 自学者视角审查报告与优化记录

> **审查对象**：`docs/M06_senior_backend/M06-L05_docker_multistage_nginx_and_cicd.md`、`demos/M06/L05/`、`projects/p3_flash_commerce/`（**P3 Milestone 4 生产容器化与 Nginx 网关演进版 v3.1.0**）、`.github/workflows/ci.yml`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`musl libc / glibc / manylinux Wheel`、`Segfault / SIGTERM / fcntl / uvloop / httptools`、`epoll / CIS Docker Benchmark`、`GHCR/ACR / Buildx / GHA 缓存 / workflow_dispatch / trap EXIT`） | 低~中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（5.2 节本地 `yaml.safe_load` 校验命令未注明需在 `p3-flash-commerce` 环境中运行；其余 PowerShell / Docker Desktop / 双 profile 成对启停全部顺畅） | 低 | 已修复 |
| 3. 认知跨度检查 | 1 处（4.1 节仅口头描述 P3 `/healthz` 与 `/readyz` 改造，未展示完整 `main.py` 源码及 `asyncio.timeout(2.0)` 超时兜底设计） | 中 | 已修复 |
| 4. 深度与原理检查 | 0 处（深度讲透多阶段构建与层缓存级联失效、为何选 `slim` 非 `alpine`、为何用 `urllib` 零外置依赖做 `HEALTHCHECK`、容器内 Nginx `worker_processes auto` 多进程独立轮询/熔断实测踩坑、非幂等 `POST` 禁重试原则、`migrate` 一次性迁移容器防 DDL 并发锁冲突与连接池配比公式） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 **13 份**内嵌源码经自动化脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖层缓存排错、Liveness 查 DB 导致雪崩事故诊断、`non_idempotent` 重复下单风险、停 Redis 实测 `/healthz` 200 vs `/readyz` 503 动手题以及多副本连接池算账题） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 1.1 节）**：`musl libc`、`glibc`、`manylinux Wheel` 缺少 0 基础大白话解释。
   - **修复方案**：补充说明 `glibc / musl libc` 是不同 Linux 发行版用来调用操作系统功能的底层基础 C 函数库，`manylinux Wheel` 是官方提前编译好、下载即装免编译的通用 Linux Python 安装包。
2. **问题 2（第 2 节）**：`段错误（Segfault）`、`SIGTERM`、`uvloop`、`httptools`、`fcntl` 直接出现而未给出通俗解释。
   - **修复方案**：逐一补充大白话定义，并将 `SIGTERM`（礼貌关机通知信号）与 `M06-L04` 讲过的 `SIGKILL`（强制强杀信号）建立关联记忆。
3. **问题 3（第 3.2 & 4.1 节）**：`epoll` 与 `CIS Docker Benchmark` 缺少直觉释义。
   - **修复方案**：分别补充“Linux 内核高效 I/O 事件多路复用机制”与“国际公认的容器安全加固基线标准”。
4. **问题 4（第 5 节）**：`GHCR/ACR`、`workflow_dispatch`、`services:`、`Docker Buildx`、`GHA 缓存` 与 `trap ... EXIT` 对初次接触 GitHub Actions 的学员存在门槛。
   - **修复方案**：展开 `GHCR/ACR` 全称，并在 5.1 节下方新增「读懂下方 YAML 中 4 个高价值工业语法」说明框。

### 维度二 & 三：步骤连贯性与认知跨度检查
5. **问题 5（第 4.1 节）**：仅用文字总结 `/healthz` 与 `/readyz` 实现，未在文档内嵌入 `projects/p3_flash_commerce/src/flash_commerce/main.py` 完整代码。
   - **修复方案**：完整嵌入 `main.py` 并重点剖析 `async with asyncio.timeout(2.0):` 防止慢 DB 拖死探针本身的设计。
6. **问题 6（第 5.2 节）**：本地 YAML 校验命令依赖 `PyYAML`，补充提示需在已激活的 `p3-flash-commerce` Conda 环境中执行。

### 收尾 `.gitignore` 与工程化细节检查
7. **问题 7（实测捕获的真实 Nginx 坑 & Compose 优化）**：
   - 首次实测 `demos/M06/L05/` 时，因宿主机多核导致 `worker_processes auto` 派生出 16+ 个独立 Nginx Worker（开源版 Nginx 进程间不共享轮询指针与 `max_fails` 计数），出现 10 次短连接全打 `api-1` 的经典现象！已将实验室与 P3 `nginx.conf` 统一优化为容器适配的 `worker_processes 1;`，并把这一宝贵实战原理写进正文与踩坑清单！
   - 为 `demos/M06/L05/docker-compose.yml` 与 `projects/p3_flash_commerce/docker-compose.yml` 中的多副本服务补齐 `build:` 声明，消除本地首次 `--build` 时对私有镜像名尝试远程拉取的提示。
   - **`.gitignore` 审计**：检查 `git status -s`，根目录 `.gitignore` 已完备覆盖 `.env*`、`__pycache__/`、`.pytest_cache/`、`docker-compose.override.yml` 等规则，零垃圾文件残留；同时在 `demos/M06/L05/` 与 `projects/p3_flash_commerce/` 均配备了独立的 `.dockerignore`。

---

## 3. 本地实测验证记录
- **L2 多阶段镜像瘦身与 Nginx 高可用实验室（`demos/M06/L05/`，Windows 11 + Docker 29.6.2）**：
  - 镜像体积对比：`pyexpert-m06-l05-app:naive` **`1.71 GB`** → `pyexpert-m06-l05-app:multistage` **`255 MB`**（直降 **85.1%**！）；
  - 安全用户校验：`naive` 为 `uid=0(root)` → `multistage` 为 **`uid=10001(appuser)`**；
  - `verify_lb_and_failover.py --mode lb --count 10`：严格 **50/50** 轮询 `{'api-1': 5, 'api-2': 5}`，运行用户均为 `appuser(uid=10001)`；`/large-json` 启用 Gzip 后从 `25542 bytes` 压缩至 `699 bytes`（节省 **97.3%** 带宽，`Server: nginx` 隐藏版本号）；
  - `docker compose stop api-1` 后 `verify_lb_and_failover.py --mode failover --count 8`：成功 **`8/8`、失败 `0`**，前 2 次触发 `max_fails=2` 自动转发至 `api-2`，后续直连 `api-2`；验证后已 `down -v` 清理。
- **旗舰项目 3（`P3-flash-commerce` MS-4 容器化与网关演进版 v3.1.0）全链路实测**：
  - `docker compose --profile prod --profile mq up -d --build --wait` 全栈 6 个运行容器（`postgres` / `redis` / `rabbitmq` / `app-1` / `app-2` / `nginx`）全 `healthy`，一次性迁移容器 `migrate` 成功退出；
  - P3 生产镜像 `pyexpert-p3-flash-commerce:3.1.0` 体积 **`356 MB`**，运行身份 **`uid=10001(appuser)`**；
  - Nginx 唯一入口 `http://127.0.0.1:18080` 实测：`/nginx-health` 200、6 次 `/healthz` 严格交替命中 `p3-app-1` / `p3-app-2`（3/3）、`/readyz` 返回 `{"status":"ready","checks":{"postgres":"ok","redis":"ok"}}`；停掉 `app-1` 后 4/4 请求 `HTTP 200` 无缝切流至 `p3-app-2`；
  - Alembic 零漂移校验：`alembic check` 输出 `No new upgrade operations detected.`；
  - 全套测试（三容器在线）：**`29 passed in 9.42s`**（含新增 3 条 `/healthz` & `/readyz` 探针单元测试）；
  - 清理停容器复测：`docker compose --profile prod --profile mq down -v` 后 `pytest -v` 输出 **`20 passed, 9 skipped in 15.14s`**，`docker ps` 零残留容器。
- **CI/Compose YAML 语法校验**：`.github/workflows/ci.yml`（3 个 Job：`lint-and-typecheck`, `test-p3`, `docker-build-smoke`）及两份 `docker-compose.yml` 均通过 `yaml.safe_load` 解析校验。
- **文码一致性检查**：全部 **13 份**内嵌源码与磁盘真实文件逐字节比对 `exact_match=True`（100% 一致）。
