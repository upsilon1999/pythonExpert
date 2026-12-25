# M03-L06 自学者视角审查报告与优化记录

> **审查对象**：`docs/M03_python_internals/M03-L06_asyncio_event_loop_and_coroutines.md`、`demos/M03/L06/`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 4 处（`栈内存`、`WebSocket`、`loop.run_in_executor`、`Uvicorn Async Worker`） | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（坑 3 类型注解 `set[asyncio.Task]` 缺少泛型参数） | 低 | 已修复为 `set[asyncio.Task[object]]` |
| 3. 认知跨度检查 | 1 处（Demo 1 中 `gather(*(gen))` 星号解包与 `threading.get_ident()` 缺少科普） | 中 | 已全部修复 |
| 4. 深度与原理检查 | 1 处（题 4 补充 `sem` 与 `timeout` 内外嵌套顺序的架构取舍） | 低 | 已优化增强 |
| 5. 文码一致性检查 | 0 处 | — | 通过（100% 对齐） |
| 6. 验收有效性检查 | 0 处 | — | 通过（含 M03 阶段毕业总验收 Gate） |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 0 节）**：直接提到 `栈内存`，前文 M03-L04 只解释过堆内存。
   - **修复方案**：补充 `栈内存（Stack，操作系统专门分配给每个线程用于存放函数调用层级与局部变量的私密内存区）`。
2. **问题 2（第 3.1 节）**：出现 `WebSocket 连接` 未作大白话说明。
   - **修复方案**：改为 `WebSocket 长连接（如实时聊天室推送）`。
3. **问题 3（第 3.2 节表格）**：仅写了缩写 `loop.run_in_executor`，0 基础读者不知道怎么调用。
   - **修复方案**：直接给出完整的一行现代写法 `await asyncio.get_running_loop().run_in_executor(process_pool, cpu_fn, arg)`。
4. **问题 4（第 4 节表格）**：直接提到 `Uvicorn Async Worker` 未提示所属后续章节。
   - **修复方案**：改为 `M06-L05 将学习的生产级 ASGI 服务器组合（Gunicorn + 4 × Uvicorn Async Worker）`。

### 维度二：步骤连贯性检查
5. **问题 5（第 5 节 坑 3）**：在 `mypy --strict` 模式下，`set[asyncio.Task]` 会因缺少泛型参数报错。
   - **修复方案**：修正为 `set[asyncio.Task[object]]`。

### 维度三：认知跨度检查
6. **问题 6（第 2.3 节 Demo 1 代码细节）**：`asyncio.gather(*(async_fetch(i, delay) for i in range(100)))` 的星号解包与 `threading.get_ident()` 缺少当场提示。
   - **修复方案**：在 2.3 节增加“代码细节顺手科普”块，关联复习 `M02-L04` 参数解包并解释 `threading.get_ident()` 用于验证 100 协程同处 1 个线程。

### 维度四：深度与原理检查
7. **问题 7（第 6.3 节 题 4 参考答案）**：补充了 `async with sem:` 与 `async with asyncio.timeout(...):` 内外嵌套顺序对“排队时间是否计入超时预算”的真实后端架构取舍，直达资深后端视野。

### 维度五：文码一致性检查
- 核对文档内嵌源码、文件名与实测终端输出与 `demos/M03/L06/async_vs_sync_io.py`、`blocking_loop_disaster.py` 100% 一致。**本维度审查通过。**

### 维度六：验收有效性检查
- 3 道基础题（假异步改造、FastAPI 阻塞毒药逐行识别、`Semaphore` 批数与串行等价推导）+ 2 道进阶实战题（限流 + 单任务超时熔断抓取器、`TaskGroup` 自动取消 + `except*` 异常组捕获）+ **M03 阶段毕业总验收 Gate（4 大核心维度）**，圆满收官 M03 阶段。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **全部 2 个 L3 Demo 本地实测结果**：
  - `demos/M03/L06/async_vs_sync_io.py`：退出码 `0`，100 个 0.5s 慢请求单线程实测 **`0.515 s`（加速约 97 倍，仅用 1 个 OS 线程）**；顺序 `await` 假异步 `0.786 s` vs `TaskGroup` `0.160 s`；`Semaphore(5)` 峰值同时在飞数严格为 `5`；`asyncio.timeout(0.1)` 精准熔断；
  - `demos/M03/L06/blocking_loop_disaster.py`：退出码 `0`，同步 `time.sleep(0.8)` 将 100ms 心跳卡死至 **`816.0 ms`**；改用原生 `asyncio.sleep(0.8)`（最大 `114.5 ms`）或 `asyncio.to_thread()`（最大 `113.4 ms`）后心跳全程丝滑无阻塞。
- **`.gitignore` 与 `git status` 检查**：
  - 本单元均为纯内存异步演示脚本与文档，无磁盘垃圾文件生成；根目录 `.gitignore` 规则完全适用，无需增补。
