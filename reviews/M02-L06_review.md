# M02-L06 自学者视角审查报告与优化记录

> **审查对象**：`docs/M02_python_core/M02-L06_exceptions_io_and_modules.md`、`demos/M02/L06/`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :---: |
| 1. 黑话泄露检查 | 5 处 | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处（实测中发现 `runpy` 警告） | 中 | 已根治修复（引入 `__main__.py`） |
| 3. 认知跨度检查 | 1 处 | 中 | 已全部修复 |
| 4. 深度与原理检查 | 1 处 | 中 | 已全部修复 |
| 5. 文码一致性检查 | 0 处 | — | 通过（100% 对齐） |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 2.3 节 科普区）**：直接出现“序列化 / 反序列化”未附通俗释义。
   - **修复方案**：补充大白话解释（序列化 = 内存数据结构转可存盘/传输文本；反序列化 = 文本还原回内存 Python 对象）。
2. **问题 2（第 3.2 节 第 2 条）**：提到“500 告警”未说明 `500` 的含义（HTTP 协议在 M04-L01 才讲）。
   - **修复方案**：补充为 `**HTTP 500（服务器内部错误）** 告警`。
3. **问题 3（第 3.3 节 Demo 2 源码）**：使用了 `traceback.format_exception(err)`，未顺带说明 `traceback` 模块的作用。
   - **修复方案**：在 Demo 2 科普区新增第 3 条说明 `traceback` 是标准库提取与格式化错误堆栈的工具模块。
4. **问题 4（第 6.2 节 题 4）**：直接提及 `decimal.InvalidOperation`，0 基础读者不清楚触发条件。
   - **修复方案**：补充说明（“传入 `"N/A"` 等非法文本给 `Decimal(...)` 时抛出的专属异常”）。
5. **问题 5（第 6.3 节 题 5 参考答案）**：出现图论黑话“有向无环图 DAG”未解释。
   - **修复方案**：补充释义（“依赖箭头只能单向流动、绝不首尾相接形成死循环的结构”）。

### 维度二：步骤连贯性检查（Windows 11 实操防卡壳）
6. **问题 6（Demo 3 `python -m` 运行时的 `runpy` 警告）**：初期尝试用 `python -m mini_shop.service` 运行时，因 `mini_shop/__init__.py` 提前导入了 `mini_shop.service`，实测触发了 `<frozen runpy>: RuntimeWarning`。
   - **修复方案**：按工业界标准为 `mini_shop` 包新增专属命令行入口文件 `src/mini_shop/__main__.py`，并改用 `python -m mini_shop` 执行；实测零警告、输出完全干净，同时顺带教会了学员 `python -m pytest` 背后的 `__main__.py` 原理。

### 维度三：认知跨度检查
7. **问题 7（第 4.1 节 `import` 查找顺序缺少视觉总图）**：纯文字罗列 4 条查找顺序对 0 基础读者略显抽象。
   - **修复方案**：在 4.1 节补充一张 `flowchart LR` Mermaid 查找流程图（`sys.modules` → `sys.path[0]` → `PYTHONPATH` → 标准库/`site-packages` → `ModuleNotFoundError`），一眼看穿导入排错路径。

### 维度四：深度与原理检查
8. **问题 8（第 3.1 节 `finally` 隐藏陷阱）**：爱钻研的自学者容易追问“如果在 `finally` 里写 `return` 会发生什么？”
   - **修复方案**：在 3.1 节 Mermaid 图下方补充高危警告——绝不在 `finally` 里写 `return`，否则会静默覆盖 `try`/`else` 的返回值甚至吞掉未捕获的异常。

### 维度五：文码一致性检查
- 核对 `demos/M02/L06/` 下 `pathlib_io_demo.py`、`exception_chaining.py` 以及 `pkg_import_lab/` 全部 5 个文件与教学文档内嵌源码，文件路径、代码内容与预期终端输出 100% 逐字一致。**本维度审查通过。**

### 维度六：验收有效性检查
- 3 道基础题（四段式轨迹判读、PowerShell `PYTHONPATH` 实操、`pathlib` + JSON 安全加载器）+ 2 道进阶题（局部容错 + 显式错误上报 CSV 汇总器、循环导入底层推演与 DAG 架构破解）+ 5 项 DoD 清单，直接衔接下一节 P1 日志分析工具开发。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **语法编译校验**：`demos/M02/L06/` 全部 7 个 `.py` 文件通过 `python -m py_compile` 校验（退出码 `0`）。
- **全脚本与命令行实测**：
  - `pathlib_io_demo.py`、`exception_chaining.py`、`pkg_import_lab/run_import_lab.py` 全部通过（含所有 `assert`）；
  - 直接运行 `src/mini_shop/service.py` 实测精准复现 `ModuleNotFoundError`；
  - `$env:PYTHONPATH` + `python -m mini_shop` 实测零警告通过；
  - 练习题 2 的 PowerShell 单行导入调用命令实测输出 `{'sku': 'SKU-99', 'quantity': '3', 'total': '150.00 CNY'}`，与参考答案 100% 一致。
- **`.gitignore` 检查**：Demo 1 使用 `tempfile.TemporaryDirectory` 在系统临时目录读写并自动清理，未在仓库产生任何临时数据文件；根目录 `.gitignore` 已覆盖 `__pycache__/` 与 `*.py[cod]`，无需新增规则。
