# M04-L06 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L06_cache_aside_and_p2_prototype.md`、`demos/M04/L06/`、`projects/p2_url_shortener/`（v0.1.0）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`MurmurHash`、`Base62` 进制本质、`依赖倒置`、`/docker-entrypoint-initdb.d/`） | 低 | 已全部修复 |
| 2. 步骤连贯性检查 | 2 处（题 4 硬编码 `file:///e:/...` 绝对路径影响跨机器便携性；补充 `pytest -v` 兼容提示） | 中 | 已全部修复 |
| 3. 认知跨度检查 | 1 处（第 1.1 节并发更新缓存乱序脏数据补充 4 步时间轴图示） | 低 | 已补充清晰时间线 |
| 4. 深度与原理检查 | 0 处（涵盖 Cache-Aside 读写删原因、前置校验+空值哨兵、错峰 TTL、短链 TTL 裁剪与 `M06-L01` 击穿预告） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份内嵌文件与磁盘源码经脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含写删原因问答、隐患改错、Base62 容量算术、P2 预热单测实战与击穿思考题） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 3.1 节）**：`MurmurHash`、`Base62` 进制原理、`依赖倒置（Dependency Inversion）` 缺少大白话说明。
   - **修复方案**：分别补充大白话括号解释（Base62 类比十进制转十六进制不断除 62 取余；依赖倒置即高层业务只依赖抽象协议不死绑实现）。
2. **问题 2（第 4 节 坑 5）**：解释 `/docker-entrypoint-initdb.d/` 为 PostgreSQL 官方镜像约定的首次空库初始化 SQL 目录。

### 维度二：步骤连贯性检查
3. **问题 3（第 5.2 节 题 4）**：文档内部硬编码了 `file:///e:/workspace/...` 盘符路径，若仓库被克隆到其他盘符会失效。
   - **修复方案**：改为标准相对路径行内代码 `` `projects/p2_url_shortener/src/url_shortener/service.py` ``。
4. **问题 4（第 3.3 节）**：补充在 `pyexpert` 环境中同样可直接执行 `pytest -v` 的兼容性提示。

### 维度三：认知跨度检查
5. **问题 5（第 1.1 节）**：将“并发更新缓存乱序覆盖成永久脏数据”拆解为直观的 `t1 -> t4` 4 步时间线示意图。

### 维度四、五、六审查结论
- 实测中主动发现并修复了 `projects/p2_url_shortener/src/url_shortener/backends.py` 中临时占位短码超出 `VARCHAR(16)` 长度的 Bug（改为 12 字符 `'_t' || left(md5(random()::text), 10)` 且不额外消耗自增序列），并优化 `base62.py` 偏移量使短码更具真实感（`13yng`）；
- 全部内嵌代码与磁盘文件经逐字节校验 **100% 完全一致**。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **`demos/M04/L06/cache_aside_demo.py`（真实 PG 16 + Redis 7 联调实测）**：
  - 退出码 `0`：1,000 次 90/10 热点查询 Redis 命中 **`980` 次（`98.0%`）**，仅回源 PG **`20` 次**（DB 压力降 **`98.0%`**）；
  - 改价写删一致验证通过；
  - 200 次恶意穿透（`-99` + `999999`）：无防护 200 次全打穿 PG vs 双重防线拦截 100 次负数 + 空值哨兵挡住 99 次，落到 PG 仅 **`1` 次**；
  - 预热 5 个爆款商品成功分配错峰随机 TTL（`311s / 303s / 331s / 318s / 310s`）。
- **`projects/p2_url_shortener/` v0.1.0 实测**：
  - `python -m unittest discover -s tests -v`：7 条测试全部通过（`0.001s`）；
  - `python -m url_shortener.cli --mode docker`（直连真实 PG 16 + Redis 7）：退出码 `0`，生成 5 条 Base62 短链并防重通过，550 次解析（500 热点 + 50 穿透）仅回源 DB **`6` 次**，ZSet 实时输出 Top-5 点击热榜，下架删缓存一致通过；
  - 全部测试后已对 `demos/M04/L06` 与 `projects/p2_url_shortener` 执行 `docker compose down -v` 清理临时容器与数据卷。
- **`.gitignore` 与 `git status` 检查**：`projects/p2_url_shortener/.env.example` 已正确被根目录 `.gitignore` 的 `!.env.example` 放行，未生成垃圾文件，无需增补规则。
