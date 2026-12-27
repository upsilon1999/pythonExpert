# M06-L07 自学者视角审查报告与优化记录

> **审查对象**：`docs/M06_senior_backend/M06-L07_profiling_memory_owasp_and_capstone.md`、`demos/M06/L07/`、`projects/p3_flash_commerce/`（**P3 Milestone 4 完整毕业交付版 v4.0.0 🎉**）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`XSS / Webhook`、`Referrer-Policy / Permissions-Policy`、`Redis Cluster / Sentinel / PgBouncer`、`SYS_PTRACE`） | 低 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（3.1 节预期输出耗时 `9.6s` 与实测 `11.04s` 略有差异；另外顺手为 `.github/workflows/ci.yml` 冒烟步骤补齐非占位 `JWT_SECRET_KEY`，确保启用生产弱密钥熔断后 CI 100% 绿灯！） | 低~中 | 已全部修复 |
| 3. 认知跨度检查 | 0 处（配齐“时间审计 & 仓库盘点”“酒店房卡 & 门卫核验”两大生活类比、P3 MS-1 ~ MS-4 演进 Mermaid 全景图及 4S 系统设计面试框架） | — | 通过 |
| 4. 深度与原理检查 | 0 处（深度拆解 `cProfile` 插桩 vs `py-spy` 采样差异、火焰图“看宽不看高”、CPython 常量折叠干扰内存测试的真实细节、`tracemalloc` 快照定位、OWASP API Top 10 逐项映射到 P3 真实代码与架构 Trade-off） | — | 通过 |
| 5. 文码一致性检查 | 0 处（全部 **4 份**内嵌源码经自动化脚本逐字节比对 100% `exact_match=True`） | — | 通过 |
| 6. 验收有效性检查 | 0 处（覆盖火焰图与 `tottime/cumtime` 辨析、BFLA vs BOLA 精准归类、SSRF 绕过载荷列举、`deque(maxlen=100)` 动手治漏与 3 分钟 7 层秒杀防线终面答辩） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 2 节）**：`XSS` 与 `Webhook 回调` 首次出现缺少 0 基础中文释义。
   - **修复方案**：分别补充“Cross-Site Scripting 跨站脚本攻击”与“事件发生时由服务端主动向外部地址发 HTTP 通知的机制”。
2. **问题 2（第 3 节）**：`Referrer-Policy` 与 `Permissions-Policy` 未解释具体防御作用。
   - **修复方案**：补充各自一句话大白话功能说明（防完整带参 URL 泄露 / 禁用摄像头定位等无关硬件权限）。
3. **问题 3（第 4 节 & 第 5 节）**：`Redis Cluster / Sentinel`、`PgBouncer` 与 `SYS_PTRACE` 缺少括注释义。
   - **修复方案**：全部补充通俗中文括注。

### 维度二：实测发现与工程级修复
4. **问题 4（`demos/M06/L07/profiling_flamegraph_lab.py` CPython 常量折叠细节）**：初版内存泄漏实验写 `"X" * 4096` 被 CPython 字节码编译器做了常量折叠复用同一字符串对象，改为动态字符串 `f"req-{batch_id:06d}-" + ("X" * 4080)` 后真实分配 `+2426 KiB` 并精准锁定行号 `:136`！
5. **问题 5（`.github/workflows/ci.yml` 与生产弱密钥熔断协同）**：启用 OWASP API2 生产弱 JWT 密钥熔断器后，同步在 CI 冒烟步骤显式注入非占位强随机 `JWT_SECRET_KEY`，保障 GitHub Actions CI 流水线全绿！
6. **`.gitignore` 审计**：`git check-ignore -v demos/M06/L07/flamegraph_cpu_hotspots.svg` 命中 `.gitignore:48:flamegraph*.svg`，临时火焰图产物自动屏蔽，仓库状态洁净零污染！

---

## 3. 本地实测验证记录
- **L3 性能剖析与内存泄漏实验室（`demos/M06/L07/profiling_flamegraph_lab.py`）**：
  - CPU 热点优化：`170.77 ms` → **`1.06 ms`（提速 `161.4×`）**，计算结果 100% 等价（`205200.00`），成功导出 `flamegraph_cpu_hotspots.svg`；
  - `tracemalloc` 快照对比：精准定位 `#1 profiling_flamegraph_lab.py:136: size=2628 KiB (+2426 KiB), count=650 (+600), average=4140 B`。
- **L2/L3 OWASP 攻防实验室（`demos/M06/L07/owasp_idor_ssrf_lab.py`）**：
  - IDOR 水平越权复现（`HTTP 200` 泄露他人手机号/地址）→ 权属校验修复（`HTTP 403` 拦截，本人与管理员 `200` 放行）；
  - SSRF 防御器成功拦截全部 6 类恶意地址（`127.0.0.1`、`169.254.169.254`、`10.0.0.5`、`[::1]`、`file://`、`localhost`）并放行合法公网 HTTPS。
- **旗舰项目 3（`P3-flash-commerce` MS-4 完整毕业交付版 v4.0.0）全栈终验收**：
  - `docker compose --profile prod --profile obs --profile mq up -d --build --wait` 全栈 9 容器全 `healthy`、`migrate` 成功退出；
  - 实测 OWASP 安全响应头完整生效（`X-Content-Type-Options=nosniff`、`X-Frame-Options=DENY`、`Referrer-Policy=strict-origin-when-cross-origin`）；
  - 实测 Nginx 公网访问 `/metrics` 返回 **`HTTP 403`**，同时内网 Prometheus 双靶机（`app-1:8000/metrics`、`app-2:8000/metrics`）均保持 **`health=up`**；
  - Alembic 零漂移校验：`alembic upgrade head` + `alembic check`（`No new upgrade operations detected.`）；
  - 全套自动化测试：**`44 passed in 11.04s`**（含新增 13 条 OWASP API Top 10 安全基线测试），清理容器后 `docker ps` 零残留。
- **文码一致性检查**：全部 **4 份**内嵌源码与磁盘真实文件逐字节比对 `exact_match=True`（100% 一致）。
