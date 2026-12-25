# M03-L05 自学者视角审查报告与优化记录

> **审查对象**：`docs/M03_python_internals/M03-L05_threads_processes_and_p1_final.md`、`demos/M03/L05/`、`projects/p1_log_inspector/`（v1.0.0 最终版）  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 3 处（`Map-Reduce`、`seek/tell`、`math.isqrt`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 2 处（Demo 1 对称加减抵消导致错账复现不稳定 + `benchmark.py` docstring `\p` 转义警告） | 高 | 已彻底修复并实测通过 |
| 3. 认知跨度检查 | 0 处 | — | 通过 |
| 4. 深度与原理检查 | 1 处（`benchmark.py` 初稿测单核耗时期间开着 `tracemalloc` 导致不公平虚高加速比） | 高 | 已重构为公平基准对比 |
| 5. 文码一致性检查 | 2 处（`benchmark.py` 行宽超 100 字符触发 Ruff `E501` + Demo 2 预期加速比注释对齐） | 低 | 已全部修复（100% 对齐） |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查
1. **问题 1（第 4.1 节）**：多处出现 `Map-Reduce`，但未在首次详解处给出大白话定义。
   - **修复方案**：在 4.1 节首段补充 `**Map-Reduce（映射-归约并行范式：Map 阶段拆块并行算局部摘要，Reduce 阶段合并全局报告）**`。
2. **问题 2（第 4.1 节）**：直接提到 `seek()` 和 `tell()`，0 基础读者不了解它们为什么能零内存跳过前几百 MB。
   - **修复方案**：在 4.1 节要点 2 中补充一句话解释（`seek(字节偏移)` 瞬移文件游标、`tell()` 读取当前精确字节位置）。
3. **问题 3（Demo 2 `thread_vs_process_bench.py`）**：用到 `math.isqrt(n)` 未加注释。
   - **修复方案**：在 Demo 2 代码与文档同步补充行内注释“整数平方根（试除法只需查到 sqrt(n) 即可）”。

### 维度二：步骤连贯性检查（本地实测暴露并根治）
4. **问题 4（Demo 1 `race_condition_bank.py` 复现稳定性）**：初稿采用“每线程同时 `+1` 又 `-1`”，在高速 32 核 CPU 上对称丢更新偶尔相互抵消导致偶发 `AssertionError`。
   - **修复方案**：重构为“10 线程由 `threading.Barrier` 齐声起跑，各执行 5,000 次单向 `+1` 存款（理论 50,000 元）”，任何一次丢更新都严格不可抵消！本地实测稳定复现资金从 50,000 元蒸发至 ~5,003 元（蒸发 44,997 元），加 `Lock` 后 100% 精准等于 50,000 元。
5. **问题 5（`projects/p1_log_inspector/benchmark.py` 转义警告）**：初稿 docstring 中 `.\projects\p1_log_inspector` 在 Python 3.12+ 触发 `SyntaxWarning: "\p" is an invalid escape sequence`。
   - **修复方案**：将 docstring 改为原始字符串 `r"""..."""`，彻底消除警告。

### 维度三：认知跨度检查
- 顺序由“竞态条件时序图 → Lock 修复 → 进程内存隔离 → Windows `spawn` 三铁律 → 线程池 vs 进程池实测 → Map-Reduce 字节分片架构图”层层递进，认知阶梯平滑。**本维度审查通过。**

### 维度四：深度与原理检查（关键基准公平性修复）
6. **问题 6（`projects/p1_log_inspector/benchmark.py` 测量偏差）**：初稿把 `tracemalloc.start()` 包在了单核计时阶段而未包多核阶段，导致单核耗时被 `tracemalloc` 钩子拖慢至 19.00 s，算出了不真实的 `8.75x` 虚假加速比！
   - **修复方案**：将单核/多核耗时对比全部放在**关闭 `tracemalloc` 的同等纯净条件**下测量（实测 `7.06 s` vs `2.09 s`，真实加速比 **`3.38x`**），再单独跑一趟 `tracemalloc` 验证主进程峰值内存（**`3.39 MB < 50 MB`**），并在文档 4.3 节把这一性能测试反踩坑经验分享给学员！

### 维度五：文码一致性检查
7. **问题 7（`benchmark.py` Ruff 行宽规范）**：将 `benchmark.py` 中 4 处超过 100 字符的 `print` 语句拆行对齐，确保在 `projects/p1_log_inspector/` 中执行 `ruff check .` 零警告。
8. **问题 8（Demo 2 docstring 加速比文案）**：将 `~3x+` 调整为与 64 万素数实测一致的 `实测明显提速 ~2.5x+`，并核对 P1 文件数（14 个 `.py`）与测试总数（`11+7+3+5+4=30` 条）与文档 100% 对齐。

### 维度六：验收有效性检查
- 3 道基础题（并发模型选型、Windows `spawn` 炸机双错排查、转账防死锁全局加锁序）+ 2 道进阶实战题（`as_completed` 异常隔离收集 + P1 200 MB 多核扩展与阿姆达尔定律思考）+ P1 最终版完整毕业 Gate，完美达成 DoD。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **M03-L05 全部 Demo 实测结果**：
  - `demos/M03/L05/race_condition_bank.py`：退出码 `0`，无锁存款 50,000 元蒸发 **44,997 元**，加 `Lock` 偏差 **0 元**，多进程全局变量完全隔离；
  - `demos/M03/L05/thread_vs_process_bench.py`：退出码 `0`，CPU 密集（素数）进程池 **2.53x** 吊打线程池 **0.95x**；I/O 密集线程池 **3.97x** 优于进程池 **3.25x**。
- **P1 最终版（v1.0.0）实测结果**：
  - 全量字节码编译（`compileall`）零错误、零警告；
  - 多进程单元测试（`compute_file_chunks` 无缝零腰斩覆盖、`analyze_log_file_parallel` 与单核 100% 等价、空文件/非法 `--workers`/CLI `--workers`）全部通过（累计 30 项全绿）；
  - `benchmark.py --size-mb 100 --workers 4`（102.0 MB / 178 万行）：单核 **7.06 s**（主进程峰值内存 **3.39 MB < 50 MB**）vs 4 进程 **2.09 s**（加速比 **3.38x**），结果 100% 一致。
- **`.gitignore` 与 `git status` 检查**：
  - `benchmark.py` 使用 `tempfile.TemporaryDirectory()` 自动清理 100 MB 临时日志，仓库干净无残留；根目录 `.gitignore` 规则完整适用，无需增补。
