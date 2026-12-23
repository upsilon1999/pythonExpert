# M02-L02 自学者视角审查报告与优化记录

> **审查对象**：`docs/M02_python_core/M02-L02_control_flow_and_logic.md`、`demos/M02/L02/`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :---: |
| 1. 黑话泄露检查 | 5 处 | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 1 处 | 低~中 | 已全部修复 |
| 3. 认知跨度检查 | 1 处 | 低 | 已全部修复 |
| 4. 深度与原理检查 | 2 处 | 中~高 | 已全部修复 |
| 5. 文码一致性检查 | 0 处 | — | 100% 对齐 |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 3.1 节）**：直接使用了 `range(n)`（且练习题 2 用了 `range(2, int(n ** 0.5) + 1)`），但未对 0 基础学员交代 `range(start, stop)` 的“左闭右开”规则。
   - **修复方案**：在第 3.1 节补充 `range(start, stop, step)` 的“左闭右开”通俗举例（`range(5)` 生成 `0..4`，`range(1, 4)` 生成 `1..3`），顺带解释它如何避免“差 1 错误（Off-by-one Error）”。
2. **问题 2（第 3.4 节 Demo 2）**：代码中出现 `dangerous_ports = {22, 23, 3389}`（`set` 集合），但前面第 2.2 节刚把 `{}` 介绍为“空字典”，0 基础学员容易混淆“带花括号没冒号是什么”。
   - **修复方案**：在 Demo 2 下方的“代码细节顺手科普”中明确区分集合 `{22, 23, 3389}`、空字典 `{}` 与空集合 `set()`，并预告 `M02-L03` 详解。
3. **问题 3（第 5 节 Demo 3）**：函数签名中出现 `scripted_inputs: list[str] | None = None`，属于后续 `M02-L04`/`M02-L07` 才系统讲的默认参数与联合类型写法。
   - **修复方案**：在 Demo 3 下方的“代码细节顺手科普”补充一句话释义。
4. **问题 4（第 6 节 坑 4）**：直接出现“字典序”未做大白话解释。
   - **修复方案**：补充通俗括号解释（“像查英文字典一样逐个字符比大小，第一位 `'9'` 排在 `'1'` 后面”）。
5. **问题 5（第 7 节 题 4 解析）**：出现英文 `Review` 未附中文释义。
   - **修复方案**：修改为 `代码评审（Code Review）`。

### 维度二：步骤连贯性检查（Windows 11 实操防卡壳）
6. **问题 6（第 5 节 Demo 3 交互体验）**：初稿中 `cli_calculator_loop.py` 交互模式下未捕获 `KeyboardInterrupt` / `EOFError`，用户在 Windows PowerShell 按 `Ctrl + C` 退出时会弹出红色 Traceback 堆栈，对 0 基础学员不够友好。
   - **修复方案**：在 `run_calculator()` 中为 `input()` 加上 `try ... except (KeyboardInterrupt, EOFError):` 优雅打印退出统计并 `break`，同步更新教学文档代码并复测通过。

### 维度三：认知跨度检查
7. **问题 7（第 4.2 节）**：部分了解过 Python 3.10+ 新特性的爱钻研自学者，学到查表法时会疑惑“为什么不用 `match / case`”。
   - **修复方案**：在第 4.2 节“查表法”下方新增简短补充，说明简单键值映射用字典更简洁且易外置配置，而 `match / case` 更适合复杂结构模式解构。

### 维度四：深度与原理检查
8. **问题 8（核心工程缺陷：第 4.3 节 Demo 1 `refactor_nesting.py`）**：初稿中虽然宣称“新增会员等级只需修改 1 张字典表 `TIER_DISCOUNT_RATES`”，但函数内部却藏了第二张局部字典 `tier_labels = {"vip": ..., "gold": ..., "silver": ...}`！如果学员真的只往 `TIER_DISCOUNT_RATES` 新增 `"diamond"`，运行到 `tier_labels[member_tier]` 时会直接抛出 `KeyError` 崩溃！
   - **修复方案**：合并为单一真相源（Single Source of Truth）字典 `TIER_DISCOUNT_RULES: dict[str, tuple[Decimal, str]]`，将折扣率与中文称号绑定在同一个条目中，真正做到“新增会员等级只需改 1 张表的 1 行数据”，并同步更新流程图、代码与科普说明。
9. **问题 9（实测拦截的细节 Bug）**：初版首次运行 `refactor_nesting.py` 时，内建的 `assert old_res == new_res` 立刻捕获了 `'黄金会员立减 10%'` 与 `'黄金 会员立减 10%'` 的空格不一致问题，验证了“重构前先写等价性断言”的工程价值。

### 维度五：文码一致性检查
- 逐行比对 `docs/M02_python_core/M02-L02_control_flow_and_logic.md` 中嵌入的 3 份完整源码、命令行与预期输出，确认与 `demos/M02/L02/refactor_nesting.py`、`loop_idioms_lab.py`、`cli_calculator_loop.py` 100% 一致。

### 维度六：验收有效性检查
- 3 道基础巩固题（含 PowerShell 实测验证的短路单行命令、`for...else` 质数检测、`enumerate + zip(..., strict=True)`）+ 2 道进阶实战题（4 层嵌套卫语句重构、升级计算器支持 `clear` 与 `operator` 函数查表）+ 4 项 DoD 清单，能有效检验是否真正内化控制流与逻辑抽象思维。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **语法编译校验**：`python -m py_compile .\demos\M02\L02\refactor_nesting.py .\demos\M02\L02\loop_idioms_lab.py .\demos\M02\L02\cli_calculator_loop.py` 退出码 `0`（零警告）。
- **全脚本与练习命令实测**：3 个 Demo 脚本（含 9 组 `assert` 等价性断言与 `--demo` 自动状态机回放）以及练习题 1 的 PowerShell 单行验证命令 `python -c "print(bool('False'), bool([0]), 0 and (1 / 0), '' or 'guest')"` 均在本地 Windows 11 PowerShell 下实测通过，输出与文档 100% 一致。
- **`.gitignore` 检查**：本单元仅引入纯 Python `.py` 文件与 Markdown 文档，未引入新的缓存目录、数据卷或密钥模板；根目录 `.gitignore` 已覆盖 `__pycache__/` 与 `*.py[cod]`，无需新增忽略规则。
