# M04-L05 自学者视角审查报告与优化记录

> **审查对象**：`docs/M04_backend_infra/M04-L05_redis_structures_and_internals.md`、`demos/M04/L05/docker-compose.yml`、`demos/M04/L05/redis_structures_lab.py`、`demos/M04/L05/pipeline_bench.py`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`RESP2` 具体帧格式、`OOM`/`FIFO`/`TCP_NODELAY`、`写时复制 Copy-on-Write`、`fsync()`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（第 1.2 节缺少交互式 `redis-cli --raw` 亲手试敲指引） | 低 | 已补充即敲即试指引 |
| 3. 认知跨度检查 | 1 处（第 3.1 节解释 `ZSet` 底层为何同时采用“哈希表 + 跳表”双结构） | 低 | 已补充 2 句精辟解读 |
| 4. 深度与原理检查 | 0 处（覆盖单线程事件循环 + `epoll`、`UNLINK`/`SCAN`、惰性+定期删除、LRU vs LFU 抗扫描污染、RDB+AOF 混合持久化与 `Pipeline` 批量原则） | — | 通过 |
| 5. 文码一致性检查 | 0 处（3 份磁盘文件与文档内嵌代码块经脚本逐字节校验 100% 一致） | — | 通过 |
| 6. 验收有效性检查 | 0 处（含 5 场景结构选型、LRU/LFU 抗污染分析、AOF 刷盘取舍、ZSet 分页与 `Pipeline` 批量预热代码实战） | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 2 节第 4 条）**：提到 `RESP2` 协议但未给出具体帧示例，阅读 `MiniRespClient` 时缺少直观对照。
   - **修复方案**：补充 `GET foo` 的 RESP2 帧原文 `*2\r\n$3\r\nGET\r\n$3\r\nfoo\r\n` 解释，与 `M04-L01` HTTP 文本帧自然呼应。
2. **问题 2（第 4.2 节表格 & 第 5 节代码）**：`OOM`、`TCP_NODELAY`、`FIFO` 缺少首次大白话说明。
   - **修复方案**：在 4.2 节展开 `OOM（Out Of Memory，内存溢出）`，在 5 节末尾顺手科普 `TCP_NODELAY` 与 `FIFO`。
3. **问题 3（第 4.3 节）**：`写时复制（Copy-on-Write）` 仅列名字未解释机制。
   - **修复方案**：用 1 句大白话讲透父子进程共享内存页、仅修改时才复制的高效原理。
4. **问题 4（第 7.3 节题 3 答案）**：补充 `fsync()` 的括号大白话解释。

### 维度二：步骤连贯性检查
5. **问题 5（第 1.2 节）**：增补 `docker compose ... exec redis redis-cli --raw` 交互式试敲指引（含中文测试 `SET hi "你好Redis"`），让 0 基础学员第一时间体验 Redis 实时响应。

### 维度三：认知跨度检查
6. **问题 6（第 3.1 节）**：补充解惑 `ZSet` 底层为何同时维护“哈希表（$O(1)$ 查成员分数）”和“跳表（$O(\log N + K)$ 按分取 Top-N）”。

### 维度四、五、六审查结论
- 3 份磁盘文件（`docker-compose.yml`、`redis_structures_lab.py`、`pipeline_bench.py`）与文档内嵌源码经脚本逐字节校验 **100% 完全一致**。

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **真实 Docker Redis 7 全流程实测**：
  - `python .\demos\M04\L05\redis_structures_lab.py`：退出码 `0`，全部 6 组实验精准运行（`SET NX EX 2` 2.2s 自动过期、`HINCRBY` 原子加分、`LTRIM 0 2` 定长留 3 条、`SINTER/SDIFF` 交差集、`ZINCRBY` 让 `short:pg16` 登顶 Top-5 热榜、`CONFIG GET` 验证 `64 MB` + `allkeys-lru` + `AOF=yes`）；
  - `python .\demos\M04\L05\pipeline_bench.py`：退出码 `0`，10,000 条 `SET` 逐条发耗时 **`3349.23 ms`（`2,986 ops/s`）** vs `Pipeline`（每批 1,000 条，10 次往返）仅耗时 **`52.62 ms`（`190,044 ops/s`，实测提速 `63.7x`！）**，并自动 `UNLINK` 清理压测 Key；
  - 验证完毕后已执行 `docker compose -f .\demos\M04\L05\docker-compose.yml down -v` 清理容器与数据卷。
- **`.gitignore` 与 `git status` 检查**：本单元未产生本地临时垃圾文件，根目录 `.gitignore` 已含 `dump.rdb` 与 `redis_data/`，无需增补。
