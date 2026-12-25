# M03-L03 自学者视角审查报告与优化记录

> **审查对象**：`docs/M03_python_internals/M03-L03_context_managers_and_resources.md`、`demos/M03/L03/`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :--- |
| 1. 黑话泄露检查 | 5 处 | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 2 处（题 3 遗留垃圾文件隐患 + 题 4 漏测“原本存在”分支） | 中 | 已彻底修复 |
| 3. 认知跨度检查 | 1 处（`gen.throw()` 缺少直观心智模型） | 中 | 已全部修复 |
| 4. 深度与原理检查 | 1 处（Demo 2 中 `conn.begin()` 位于 `try:` 之外的微缝隙泄漏隐患） | 高 | 已彻底修复并补充说明 |
| 5. 文码一致性检查 | 0 处（修复 `conn.begin()` 后已同步更新文档源码） | — | 通过（100% 对齐） |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 0 节）**：直接提到 `网络套接字（Socket）`、`打桩（Mock）`、`504 超时`，以及后文反复出现的 `文件句柄`，0 基础学员首次见到缺少简短大白话解释。
   - **修复方案**：在第 0 节列表中补充 `文件句柄`、`Socket`、`Mock` 的大白话解释，并将 `504 超时` 写明为 `504 网关超时`。
2. **问题 2（第 3.1 节）**：提到 `TCP + 身份认证握手`（TCP 将在 `M04-L01` 详讲）。
   - **修复方案**：改为 `TCP 网络连接与身份认证握手`，避免前置黑话卡顿。
3. **问题 3（第 3.3 节）**：出现 `异步取消 CancelledError` 未提示出处。
   - **修复方案**：补充 `（将在 M03-L06 学到的异步任务取消信号）`。
4. **问题 4（第 5.3 节 题 4 参考答案）**：注释出现 `哨兵对象` 但未解释为何用 `object()`。
   - **修复方案**：明确注释为 `哨兵对象（Sentinel）：一个独一无二、绝不会与任何字符串合法值撞车的占位标记`。

### 维度二：步骤连贯性检查（Windows 11 实操防卡壳）
5. **问题 5（第 5.3 节 题 3 参考答案）**：直接写 `Path("config.json")` 会在学员当前工作区留下未清理的 `config.json` 测试文件。
   - **修复方案**：改用 `with tempfile.TemporaryDirectory() as td:` 包裹并加断言校验，跑完零垃圾残留。
6. **问题 6（第 5.3 节 题 4 参考答案）**：题干明确要求验证“原本存在 vs 原本不存在”两种恢复情况，初稿参考答案只断言了“原本不存在”分支。
   - **修复方案**：补全“原本已存在 `DEMO_EXIST_KEY='prod'` → 临时覆盖为 `'staging'` → 退出后恢复 `'prod'`”完整验证用例。

### 维度三：认知跨度检查
7. **问题 7（第 2.2 节 `@contextmanager` 异常回抛机制）**：初稿直接抛出 `gen.throw()`，对刚学完 `M03-L01` 的学员略显突兀。
   - **修复方案**：先用一句直观心智模型铺垫——“可以把 `yield` 想象成把整个 `with` 缩进代码块原地塞进 `yield` 这一行位置去执行”，再括号点出底层 `throw()` 机制，阅读丝滑无卡顿。

### 维度四：深度与原理检查（关键工程隐患修复）
8. **问题 8（Demo 2 `connection_pool_ctx.py` 第 108 行 `conn.begin()` 位置隐患）**：初稿将 `conn.begin()` 放在 `try:` 之前；在真实生产中，若刚借出的连接断网导致 `conn.begin()` 自身抛异常，会绕过 `finally: self.release(conn)` 造成极隐蔽的连接泄漏！
   - **修复方案**：将 `conn.begin()` 移入 `try:` 块内紧贴 `yield conn` 之前，同步更新教学文档内嵌源码，并在 3.3 节科普块中专门强调这一资深后端细节。

### 维度五：文码一致性检查
- 同步对齐 `demos/M03/L03/connection_pool_ctx.py` 与 `docs/M03_python_internals/M03-L03_context_managers_and_resources.md` 的 `transaction()` 源码，复跑全部 2 个 Demo 验证通过。**本维度审查通过。**

### 维度六：验收有效性检查
- 3 道基础题（双方式实现 `Timer`、`__exit__` 条件抑制异常预测、Windows `WinError 32` 排错）+ 2 道工业级进阶题（`temp_env` 现场精准还原与 `ExitStack` 动态多文件防泄漏），直击 `MASTER_PLAN.md` 的 DoD 要求。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **全部 2 个 Demo 实测结果（修改后复跑验证通过）**：
  - `demos/M03/L03/ctx_protocol_and_contextlib.py`：退出码 `0`，验证 `__exit__` 返回 `False` vs `True`、`@contextmanager` 漏写 `try...finally` 导致锁泄漏、`suppress` 与 `ExitStack` 动态关闭 3 个文件句柄；
  - `demos/M03/L03/connection_pool_ctx.py`：退出码 `0`，复现不用 `with` 时 3 次异常打穿 3 槽位连接池，验证类协议 `pool.connection()` 零泄漏与 `@contextmanager` `pool.transaction()` 自动 `COMMIT` / `ROLLBACK` + 归还连接。
- **`.gitignore` 与 `git status` 检查**：
  - Demo 1 的临时文件在 `tempfile.TemporaryDirectory()` 中自动清理，仓库无运行期垃圾产出；根目录 `.gitignore` 规则完整适用，无需增补。
