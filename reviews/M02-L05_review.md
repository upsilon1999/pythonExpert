# M02-L05 自学者视角审查报告与优化记录

> **审查对象**：`docs/M02_python_core/M02-L05_oop_and_data_modeling.md`、`demos/M02/L05/`  
> **审查角色**：0 基础、逻辑严谨、爱较真、使用 Windows 11 的自学者  
> **审查依据**：`MASTER_PLAN.md` 第 5 节“第三步：6 维审查清单”

---

## 1. 六维审查结论总览

| 审查维度 | 初稿发现问题数 | 严重程度 | 处理状态 |
| :--- | :---: | :---: | :---: |
| 1. 黑话泄露检查 | 6 处 | 中 | 已全部修复 |
| 2. 步骤连贯性检查 | 0 处（已全量实测验证） | — | 通过 |
| 3. 认知跨度检查 | 1 处 | 中 | 已全部修复 |
| 4. 深度与原理检查 | 1 处 | 中 | 已全部修复 |
| 5. 文码一致性检查 | 0 处 | — | 通过（100% 对齐） |
| 6. 验收有效性检查 | 0 处 | — | 通过 |

---

## 2. 逐项挑刺清单与具体修改方案

### 维度一：黑话泄露检查（突然冒出未解释的术语）
1. **问题 1（第 2.1 节）**：提到“大驼峰命名法 `PascalCase`”，未向 0 基础读者说明写法规则。
   - **修复方案**：补充说明（“每个单词首字母大写、不用下划线连接，例如 `BankAccount`”）。
2. **问题 2（第 3.2 节）**：直接提到实例的 `__dict__`，0 基础学员不清楚它是什么。
   - **修复方案**：补充释义 `**__dict__（存放该实例所有属性名和值的内部字典）**`。
3. **问题 3（第 3.3 节 Demo 2 源码）**：使用了 `isinstance(other, MoneyManual)` 与捕获 `FrozenInstanceError`，正文未专门科普。
   - **修复方案**：在 Demo 2 下方新增“代码细节顺手科普”，通俗解释 `isinstance` 与 `FrozenInstanceError`（`AttributeError` 的子类）。
4. **问题 4（第 4.1 节）**：出现工程黑话“多维度正交变化”。
   - **修复方案**：替换为大白话“**多维度独立变化（彼此互不干扰，可以任意排列组合）**”。
5. **问题 5（第 4.3 节 科普区）**：提到 `ORM 模型`、`Pydantic Schema`，虽为前瞻提示但缺少简短解释。
   - **修复方案**：补充括号释义（“数据库表映射类”“接口数据校验模型”）。
6. **问题 6（第 6.3 节 题 3 参考答案）**：`sum((c.discount_amount for c in self.coupons), Decimal("0.00"))` 中为何要传第二个参数 `Decimal("0.00")` 未说明。
   - **修复方案**：在代码中补加一行清晰注释（防止列表为空时 `sum` 返回整数 `0` 而非 `Decimal("0.00")`）。

### 维度二：步骤连贯性检查（Windows 11 实操防卡壳）
- 3 个 Demo 脚本与练习题 2 的 PowerShell 单行命令均在 Windows 11 PowerShell 下实测通过，预期输出与真实终端 100% 吻合。**本维度审查通过。**

### 维度三：认知跨度检查
7. **问题 7（第 4.1 节 缺少正面浅层继承与 `super()` 极简示例）**：初稿只展示了继承爆炸的反面教材，没有展示在合理场景下子类如何通过 `super().__init__()` 复用父类初始化逻辑，导致自学者缺少“合理浅层继承长什么样”的直观参照。
   - **修复方案**：在 4.1 节补充 4 行 `VIPAccount(BankAccount)` + `super().__init__()` 极简示例，形成“合理浅层继承 vs 继承爆炸 vs 组合重构”的完整认知闭环。

### 维度四：深度与原理检查
8. **问题 8（`NotImplemented` vs `NotImplementedError` 易混淆概念）**：Demo 2 的 `__eq__` 返回了 `NotImplemented`，而 Demo 3 的 `BasePayment` 抛出了 `NotImplementedError`，0 基础且爱钻研的自学者极易混淆这两者的区别。
   - **修复方案**：在 Demo 3 下方的科普区新增专门条目，清晰拆解 `NotImplemented`（比较魔术方法返回值）与 `NotImplementedError`（抽象方法占位异常）的本质差异。

### 维度五：文码一致性检查
- 核对 `demos/M02/L05/` 下 3 个 `.py` 文件与教学文档内嵌代码，文件名、编号、源码、运行命令与预期输出 100% 一致。**本维度审查通过。**

### 维度六：验收有效性检查
- 3 道基础巩固题（可变类属性排错、`@dataclass(frozen=True)` PowerShell 实测、值对象 + `@property` 实付金额计算）+ 2 道进阶实战题（组合 + `Protocol` 告警通知服务与无网络 Mock 自测、`frozen=True` 嵌套可变 `list` 深度思辨）+ 5 项 DoD 验收清单，能有效区分“看懂概念”与“真正具备现代数据建模与解耦能力”。**本维度审查通过。**

---

## 3. 本地实测验证与 `.gitignore` 检查记录
- **语法编译校验**：`python -m py_compile .\demos\M02\L05\oop_basics_and_class_attr_trap.py .\demos\M02\L05\dataclass_magic.py .\demos\M02\L05\composition_over_inheritance.py` 退出码 `0`。
- **全脚本与练习命令实测**：
  - 3 个 Demo 脚本全部在 Windows 11 PowerShell 下运行通过（含全部 `assert` 断言）；
  - 练习题 2 的 PowerShell 单行 `@dataclass(frozen=True)` 命令实测输出 `True 2`，与参考答案 100% 一致。
- **`.gitignore` 检查**：本单元仅新增纯 Python `.py` 脚本与 Markdown 文档，未引入新的缓存目录、数据卷或密钥模板；根目录 `.gitignore` 已覆盖 `__pycache__/` 与 `*.py[cod]`，无需新增忽略规则。
