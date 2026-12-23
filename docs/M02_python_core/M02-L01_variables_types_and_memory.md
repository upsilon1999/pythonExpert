# M02-L01｜Python 的世界观：变量引用、基本类型与内存直觉

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 1 / 7 单元）  
> **前置依赖**：`M01-L02`（已能激活 `pyexpert` Conda 环境并在 PowerShell / VS Code 中运行 Python 脚本）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L01/object_and_typing_lab.py`（L2 Demo 1：对象三要素与动态强类型实验）
> - `demos/M02/L01/reference_model.py`（L2 Demo 2：变量“便利贴”引用模型、可变/不可变与 `is` vs `==`）
> - `demos/M02/L01/float_trap_decimal.py`（L2 Demo 3：浮点精度陷阱 `0.1 + 0.2 != 0.3` 与金融级金额计算方案）

---

## 0. 本节学习导航与知识点难度分析

恭喜你正式进入 **阶段二（M02）：Python 核心语法与工程化编程思维**！

很多编程入门教程第一节课只会教你“写 `x = 1` 就能存数字”，却刻意隐瞒了 Python 底层最核心的**内存与引用世界观**。结果学到后面写列表、函数、Web 接口时，频频遇到“我明明只改了 B，为什么 A 的数据跟着变了？”、“为什么 0.1 + 0.2 不等于 0.3？”这类让人怀疑人生的幽灵 Bug。

今天我们一上来就把这套底层世界观**一次讲透**——用直观的生活类比配合 3 个可独立运行的实证 Demo，让你在写下第一行正式业务代码之前，脑海里就自带“内存透视眼”。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| **L2 难点 1：动态强类型与对象模型** | `L2` | 搞混“动态类型”和“弱类型”，以为 Python 不写类型就能随便把字符串和数字直接相加；不理解为什么连数字 `25` 和空值 `None` 在 Python 里都是“对象”。 |
| 四大基本类型：`int` / `float` / `str` / `bool` 与 `None` | `L1` | ① 分不清字符串 `"100"` 和整数 `100`；② 在 Windows 路径字符串里写 `"\n"` 或 `"\demos"` 触发转义陷阱；③ 用 `== None` 而不是 `is None` 判断空值。 |
| **L2 难点 2：变量不是“盒子”而是“便利贴”（引用与 `id()`）** | `L2` | 受传统数学或 C 语言教材影响，误以为 `b = a` 是把盒子 `a` 里的东西复制一份放进盒子 `b`；遇到列表（`list`）赋值后修改 `b` 导致 `a` 同步被改时完全懵圈；分不清 `==` 与 `is` 的区别。 |
| **L2 难点 3：浮点精度陷阱与 `Decimal` / 整数分方案** | `L2` | 无法理解“小学一年级都知道 `0.1 + 0.2 = 0.3`，为什么顶级计算机却算错”；或者听说要用 `Decimal` 后，顺手写了 `Decimal(0.1)`（传了浮点数而不是字符串），结果照样踩坑；不知道 Python 内置 `round()` 默认不是小学四舍五入。 |

### 0.2 本节三个 L2 难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1：对象三要素与动态强类型** | 仓库里的每一件货物都有三项信息：**货架编号（`id`）**、**货物分类标签（`type`）**、**实际内容（`value`）**。强类型就像严谨的仓管员：你把“文字说明书”和“苹果”直接相加，他会当场拒绝，绝不胡乱拼凑。 | `demos/M02/L01/object_and_typing_lab.py` | 同一个变量名 `payload` 从 `100` 改为 `"100"` 后 `id` 与 `type` 都变了；执行 `"100" + 5` 立刻抛出 `TypeError`。 | Python 一切皆对象；类型长在**对象**身上而非变量名上（动态），且运算时拒绝隐式跨类型乱转（强类型）。 |
| **Demo 2：便利贴引用模型与 `is` vs `==`** | 变量名不是装东西的**盒子**，而是贴在物品上的**便利贴**。`cart_b = cart_a` 只是在同一个购物车上多贴了一张叫 `cart_b` 的便利贴——往里放显示器，撕开两张便利贴看到的都是同一辆车。 | `demos/M02/L01/reference_model.py` | 不可变对象 `b = b + 1` 后 `id(b)` 改变且 `a` 不受影响；可变对象 `cart_b.append(...)` 后 `cart_a` 与 `cart_b` 的 `id` 相同且双双被修改；`int('100000') is int('100000')` 为 `False`。 | 赋值语句永远是**绑定引用**而非拷贝数据；不可变对象只能新建再重绑，可变对象支持原地修改；`==` 比值、`is` 比内存地址。 |
| **Demo 3：浮点精度陷阱与金融解法** | 十进制里 `1 ÷ 3 = 0.333333...` 永远写不完，只能截断；同理，在电脑使用的二进制里，`0.1` 就是“写不完的无限循环小数”，只能截断存一个极其接近的近似值。 | `demos/M02/L01/float_trap_decimal.py` | `0.1 + 0.2 == 0.3` 为 `False`；累加 10,000 笔 `0.1` 得 `1000.0000000001588`；`Decimal("0.1")` 与整数“分”均 100% 精确；`round(2.5)` 得到 `2`。 | IEEE 754 二进制浮点数无法精确表达多数十进制小数；金融/电商金额计算严禁使用 `float`，必须用字符串构造 `Decimal` 或统一用整数“分”。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **建立正确内存心智模型**：能手绘出 `a = [1, 2]; b = a; b.append(3)` 与 `x = 1000; y = x; y = y + 1` 的内存引用示意图，彻底免疫“幽灵串改”困惑。
2. **准确驾驭基本类型与判等规则**：能清晰解释“动态强类型”含义，准确使用 `int`/`float`/`str`/`bool`/`None`、原始字符串 `r"..."`，并牢记“比值用 `==`，判空用 `is None`”。
3. **避开金融金额致命事故**：能从二进制底层解释为何 `0.1 + 0.2 != 0.3`，并熟练运用 `Decimal("...")`（配合 `ROUND_HALF_UP`）或“整数分”方案完成零误差金额运算。

---

## 1. 环境准备：激活 `pyexpert` 环境

在开始动手实验前，请先打开 Windows 11 的 PowerShell 终端，进入本课程工作区目录并激活你在 `M01-L02` 创建的 `pyexpert` Conda 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
```

**预期终端输出**：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
```

> **提示**：如果你的终端前面还没有出现 `(pyexpert)`，说明当前用的是系统全局或 `base` 环境，请先回顾 `M01-L02` 确认 `conda activate pyexpert` 成功后再继续。本节所有 Demo 均仅依赖 Python 标准库，在 Python 3.12+（含 3.13 / 3.14）上均可直接运行。

---

## 2. Python 的世界观：一切皆对象与动态强类型（L2）

### 2.1 四个必须吃透的基础术语

在写代码之前，先把这四个高频词彻底翻译成大白话：

- **对象（Object）**：Python 在电脑**内存（Memory，程序运行时临时存放数据的高速工作台）**里为每一份数据建好的“标准化包裹”。在 Python 里，**一切皆对象**——不只是复杂业务数据，就连整数 `25`、字符串 `"alice"`、甚至代表“什么都没有”的 `None`，全都是一个个独立的对象。
- **对象三要素（Identity / Type / Value）**：每个 Python 对象一出生就自带三项固定属性：
  1. **身份标识（Identity）**：对象在内存中的唯一门牌号（地址编号），用内置函数 `id(对象)` 查看，对象活着期间永不改变。
  2. **类型（Type）**：决定这个对象能做什么运算（比如数字能加减，字符串能拼接），用 `type(对象)` 查看。
  3. **值（Value）**：对象里装的具体数据内容（比如 `25` 或 `"alice"`）。
- **动态类型（Dynamic Typing）**：变量名本身**不绑定死类型**，程序跑起来后，同一个名字可以随时改指向不同类型的对象（今天指向整数 `100`，下一行指向字符串 `"100"`）。与之相对的是 **静态类型（Static Typing）**（如 C++ / Java / Go），必须在写代码时先声明 `int age = 25;`，之后绝不能把字符串塞给 `age`。
- **强类型（Strong Typing）**：虽然 Python 是动态类型，但它在运算时**非常讲原则**——绝不会偷偷把不兼容的类型乱转换成同一类型来蒙混过关（例如 `"100" + 5` 会当场报错拒绝）。与之相对的是 **弱类型（Weak Typing）**（如 JavaScript 中 `"100" + 5` 会悄悄把 `5` 变成字符串拼出 `"1005"`，`"100" - 5` 又变成数字 `95`，极易埋下隐蔽 Bug）。

> **一张表秒懂编程语言类型象限（后端面试高频题）**：
>
> | | **强类型（拒绝乱转）** | **弱类型（允许隐式乱转）** |
> | :--- | :--- | :--- |
> | **动态类型（运行期确定）** | **Python**、Ruby | JavaScript、PHP |
> | **静态类型（编译期写死）** | Java、Go、Rust | C（允许指针强转与隐式截断） |

```mermaid
flowchart LR
    subgraph Name["代码中的变量名（便利贴）"]
        V["payload"]
    end
    subgraph Mem["内存中的 Python 对象（标准包裹）"]
        Obj["id: 2349604503104（门牌号）\ntype: str（类型）\nvalue: '100'（具体值）"]
    end
    V -- "引用（指向）" --> Obj
```

### 2.2 动手实证 Demo 1：透视对象三要素与动态强类型

> **目标文件路径**：`demos/M02/L01/object_and_typing_lab.py`

下面这段脚本完整演示了对象三要素、动态重新绑定、强类型报错拦截，以及 `bool` 与 `None` 的两个高频底层真相（代码完整无省略）：

```python
r"""M02-L01 Demo 1：Python 对象模型（id/type/value）与动态强类型实验。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\object_and_typing_lab.py
"""


def inspect_object(label: str, obj: object) -> None:
    """打印任意 Python 对象的三要素：内存身份(id)、类型(type)、值(value)。"""
    print(f"  {label:<12} -> id={id(obj)} | type={type(obj).__name__:<8} | value={obj!r}")


def demo_object_trinity() -> None:
    """实验 1：一切皆对象——每个值在内存中都自带三张身份证信息。"""
    print("=" * 64)
    print("实验 1：Python 对象的三要素（id / type / value）")
    print("=" * 64)

    age = 25
    price = 19.9
    username = "alice"
    is_vip = True
    empty_value = None

    inspect_object("age", age)
    inspect_object("price", price)
    inspect_object("username", username)
    inspect_object("is_vip", is_vip)
    inspect_object("empty_value", empty_value)
    print()


def demo_dynamic_and_strong_typing() -> None:
    """实验 2：动态类型（变量名可改贴别的对象）vs 强类型（绝不偷偷乱转换）。"""
    print("=" * 64)
    print("实验 2：动态类型 vs 强类型")
    print("=" * 64)

    # 1) 动态类型：同一个变量名，运行时可以重新指向完全不同类型的对象
    payload = 100
    print("[动态类型] 初始绑定为整数：")
    inspect_object("payload", payload)

    payload = "100"
    print("[动态类型] 重新绑定为字符串（id 和 type 都变了）：")
    inspect_object("payload", payload)

    # 2) 强类型：不会像弱类型语言那样把 "100" 和 5 悄悄拼成 "1005" 或算成 105
    print("\n[强类型] 尝试直接计算 '100' + 5：")
    try:
        _ = "100" + 5  # type: ignore[operator]
    except TypeError as exc:
        print(f"  Python 立刻拒绝并报错 -> TypeError: {exc}")

    # 正确做法：显式转换类型，意图清晰、绝不含糊
    explicit_sum = int("100") + 5
    explicit_concat = "100" + str(5)
    print(f"  显式转整数相加 int('100') + 5  = {explicit_sum!r}")
    print(f"  显式转字符串拼接 '100' + str(5) = {explicit_concat!r}")
    print()


def demo_bool_and_none_facts() -> None:
    """实验 3：两个后端高频细节——bool 是 int 的子类，None 是全局唯一单例。"""
    print("=" * 64)
    print("实验 3：bool 与 None 的底层小真相")
    print("=" * 64)

    print(f"isinstance(True, int)  -> {isinstance(True, int)}")
    print(f"True == 1, False == 0  -> {True == 1}, {False == 0}")
    print(f"True + True + False    -> {True + True + False}  (统计列表里有多少个 True 常用技巧)")

    a = None
    b = None
    print(f"\nid(a) == id(b)         -> {id(a) == id(b)} (全程序只有一个 None 对象)")
    print(f"a is None              -> {a is None}  (工业界判断空值的唯一推荐写法)")


if __name__ == "__main__":
    demo_object_trinity()
    demo_dynamic_and_strong_typing()
    demo_bool_and_none_facts()
```

**运行命令**（PowerShell，位于仓库根目录）：

```powershell
python .\demos\M02\L01\object_and_typing_lab.py
```

**预期终端输出**（注：每台电脑每次运行时 `id=...` 的具体数字都会不同，属于正常现象，重点观察是否相等或变化）：

```text
================================================================
实验 1：Python 对象的三要素（id / type / value）
================================================================
  age          -> id=140726729107320 | type=int      | value=25
  price        -> id=2349602878544 | type=float    | value=19.9
  username     -> id=2349604500944 | type=str      | value='alice'
  is_vip       -> id=140726728192512 | type=bool     | value=True
  empty_value  -> id=140726728276576 | type=NoneType | value=None

================================================================
实验 2：动态类型 vs 强类型
================================================================
[动态类型] 初始绑定为整数：
  payload      -> id=140726729109720 | type=int      | value=100
[动态类型] 重新绑定为字符串（id 和 type 都变了）：
  payload      -> id=2349604503104 | type=str      | value='100'

[强类型] 尝试直接计算 '100' + 5：
  Python 立刻拒绝并报错 -> TypeError: can only concatenate str (not "int") to str
  显式转整数相加 int('100') + 5  = 105
  显式转字符串拼接 '100' + str(5) = '1005'

================================================================
实验 3：bool 与 None 的底层小真相
================================================================
isinstance(True, int)  -> True
True == 1, False == 0  -> True, True
True + True + False    -> 2  (统计列表里有多少个 True 常用技巧)

id(a) == id(b)         -> True (全程序只有一个 None 对象)
a is None              -> True  (工业界判断空值的唯一推荐写法)
```

> **代码细节顺手科普**（防止 0 基础遇到尚未学过的语法卡壳）：
> - `def 函数名(...):` 是定义**函数（Function，把一段可重复执行的步骤打包起个名字）**的语法；参数后面的 `: str` 和结尾的 `-> None` 是**类型注解（Type Hints，给程序员和检查工具看的类型提示，不影响运行）**，我们会在 `M02-L04` 和 `M02-L07` 系统精讲。
> - `isinstance(True, int)` 用来判断某个对象是不是某种类型（或其**子类（Subclass）**——即“继承了父类型全部能力的特殊类型”，比如 `bool` 是 `int` 的特殊子类）。
> - `f"..."` 叫 **f-string（格式化字符串字面量，Formatted String Literal）**：在字符串引号前加字母 `f`，就能在花括号 `{...}` 里直接嵌入变量或表达式，Python 会自动把结果填进去。`{obj!r}` 里的 `!r` 表示按“程序员调试格式”显示（例如字符串会带上单引号 `'alice'`，方便一眼区分 `'100'` 和 `100`）。
> - `try ... except TypeError:` 是异常捕获语法（`M02-L06` 精讲），这里用来接住报错并打印出来，防止脚本中途直接崩溃退出。
> - `if __name__ == "__main__":` 表示“只有直接运行这个脚本文件时，才执行下面缩进的代码”。

---

## 3. 五大基本数据角色：数值、字符串、布尔与 `None`（L1）

在后端开发中，所有复杂的用户信息、商品订单、**JSON（前后端接口之间最常用的纯文本数据交换格式）**报文，拆到最底层都是由以下五种基本角色拼装而成的。

### 3.1 整数（`int`）与浮点数（`float`）

- **整数（`int`，Integer）**：没有小数点的数，例如 `0`、`-42`、`10_000`。
  - **后端实用小技巧**：大数字可以用下划线分隔（如 `1_000_000` 代表一百万），Python 解释器会自动忽略下划线，但人眼可读性飙升！
  - **Python 的超能力**：与其他很多语言（如 C/Java 的 64 位整数超过上限后会发生**溢出（Overflow）**，就像里程表转满归零甚至变成负数）不同，Python 的 `int` 支持**任意精度（Arbitrary Precision）**——只要内存够，算 $10^{100}$ 也不会溢出。
- **浮点数（`float`，Floating-Point Number）**：带小数点的近似数，例如 `3.14`、`-0.5`、`1e-3`（科学计数法，即 `0.001`）。
- **除法运算符的两个新手必记区别**：
  - `/` 是**真除法（True Division）**：结果永远是 `float`，即使能整除（`10 / 2` 结果是 `5.0`，不是 `5`）。
  - `//` 是**整除 / 向下取整除法（Floor Division）**：只保留商的整数部分（`10 // 3` 是 `3`）；`%` 是**取余（Modulo）**（`10 % 3` 是 `1`），后端常用于分页计算、奇偶判断和“每隔 N 条执行一次”的周期逻辑。

### 3.2 字符串（`str`）：文本、转义与 Windows 路径陷阱

- **字符串（`str`，String）**：用单引号 `'...'` 或双引号 `"..."` 包起来的文本，在 Python 中单双引号完全等价（工程上推荐团队统一用双引号，后续 `Ruff` 会自动帮你统一）。多行文本可用三引号 `"""..."""`。
- **转义字符（Escape Sequence）**：反斜杠 `\` 在普通字符串里具有特殊含义，比如 `\n` 代表换行、`\t` 代表制表符（Tab）。
- **Windows 11 专属高危坑**：Windows 的文件路径天生使用反斜杠 `\`！如果你在普通字符串里写：
  ```python
  bad_path = "C:\new_folder\test.txt"  # 惨案：\n 被当成换行，\t 被当成制表符！
  ```
  **正确解法**：在引号前加一个 `r`，变成 **原始字符串（Raw String）**，告诉 Python“里面的反斜杠全部当普通字符，别做任何转义”：
  ```python
  good_path = r"C:\new_folder\test.txt"
  ```
  （更现代的跨平台路径处理库 `pathlib` 我们会在 `M02-L06` 重点学习。）

### 3.3 布尔值（`bool`）与空值单例（`None`）

- **布尔值（`bool`，Boolean）**：只有两个合法值——`True`（真）和 `False`（假），**首字母必须大写**（写 `true` 会直接报 `NameError`）。
  - 如 Demo 1 实验 3 所示，`bool` 在 Python 底层其实是 `int` 的子类（`True == 1`、`False == 0`），但日常写业务代码时请把它们严格当作逻辑真假使用，不要拿来做莫名其妙的加减法。
- **空值（`None`）**：代表“**暂无值 / 未设置 / 空缺**”，它的类型是 `NoneType`。
  - **注意区分**：`None` **不等于** `0`，也 **不等于** 空字符串 `""`！打个比方：用户余额是 `0` 表示“有余额字段且账上没钱”，而用户优惠券是 `None` 表示“根本没选优惠券”。
  - **单例（Singleton）**：整个 Python 程序运行期间，内存中**永远只有一个** `None` 对象，所有赋值为 `None` 的变量都指向这同一个地址。因此，工业界判断一个变量是不是空值，**永远写 `x is None` 或 `x is not None`**，而不要写 `x == None`。

### 3.4 显式类型转换（Explicit Type Conversion）

因为 Python 是强类型语言，当你从终端输入（`input()`）或网页表单收到字符串 `"42"` 时，必须先显式转换成目标类型再运算：

```powershell
python -c "print(int('42') + 8, float('3.14') * 2, str(200) + ' OK', bool(0), bool('hello'))"
```

**预期终端输出**：

```text
50 6.28 200 OK False True
```

> **速记**：`bool()` 把“空或零”转为 `False`（`0`、`0.0`、`""`、`None`、`[]`），把其他非空/非零值转为 `True`。下一节 `M02-L02` 讲条件分支时我们会把这条规则用活。

---

## 4. 核心突破：变量不是“盒子”，而是“便利贴”（L2）

这是 **0 基础转入 Python 编程最重要的一次思维升级**。如果你今天只记住一件事，请死死记住这一节。

### 4.1 两种截然不同的世界观

- **错误直觉（盒子模型）**：很多人以为 `a = 1000` 是“造了一个叫 `a` 的盒子，把 `1000` 装进去”，于是认为 `b = a` 是“再造一个叫 `b` 的盒子，把 `1000` 复制一份装进去”。
- **Python 真实机制（便利贴 / 引用模型）**：
  - 数据对象（`1000`、`["键盘", "鼠标"]`）独立存放在内存仓库里；
  - **变量名**只是一张写着名字的**便利贴（引用，Reference）**；
  - **赋值语句 `a = 对象`** 干的唯一一件事，就是把名为 `a` 的便利贴**贴到**那个对象上（术语叫 **名称绑定，Name Binding**）；
  - **`b = a`** 绝对**不会复制任何数据**！它只是拿出一张写着 `b` 的新便利贴，**贴到 `a` 当前指着的同一个对象上**！

### 4.2 可变对象（Mutable）vs 不可变对象（Immutable）

既然 `b = a` 让两张便利贴贴在了同一个对象上，为什么有时改 `b` 不影响 `a`，有时改 `b` 却把 `a` 也连累了？秘密在于对象本身能不能被**原地修改（In-place Mutation）**：

| 分类 | 代表类型 | 能不能在原内存地址上直接改内容？ | 修改时发生了什么？ |
| :--- | :--- | :---: | :--- |
| **不可变对象（Immutable）** | `int`、`float`、`str`、`bool`、`None`、`tuple` | **不能**（像刻在石碑上的字） | 执行 `b = b + 1` 时，Python 只能在内存里**新建一个 `1001` 对象**，再把便利贴 `b` 撕下来贴到 `1001` 上。原来的 `1000` 毫发无损，所以 `a` 完全不受影响。 |
| **可变对象（Mutable）** | `list`（列表）、`dict`（字典）、`set`（集合） | **能**（像一块可擦写的白板） | 执行 `cart_b.append("4K显示器")` 时，Python 直接在**同一个内存地址的白板**上追加内容！因为 `cart_a` 和 `cart_b` 贴在同一块白板上，双方看到的瞬间一起变了——这就是臭名昭著的 **别名效应 / 共享引用（Aliasing）**。 |

> **零基础语法小提示**：本节提前用到的方括号 `["机械键盘", "无线鼠标"]` 是 **列表（`list`）**，你可以先把它理解成一张可以随时增删条目的“购物清单”；`cart_b.append(...)` 表示往清单末尾追加一项，`cart_a.copy()` 表示照着抄出一份独立的新清单（`M02-L03` 会系统精讲四大容器）。

下面两张内存示意图请务必看懂（这就是 DoD 要求你能手画的核心图）：

```mermaid
flowchart LR
    subgraph Step1["不可变对象：a = 1000; b = a; b = b + 1"]
        direction LR
        A1["便利贴 a"] --> O1["int 对象: 1000\nid = 2007253300816"]
        B1["便利贴 b\n（撕下改贴新对象）"] --> O2["int 对象: 1001\nid = 2007254654768"]
    end
```

```mermaid
flowchart LR
    subgraph Step2["可变对象：cart_a = ['键盘', '鼠标']; cart_b = cart_a; cart_b.append('显示器')"]
        direction LR
        CA["便利贴 cart_a"] --> L1["同一个 list 对象\n['键盘', '鼠标', '显示器']\nid = 2007254220672"]
        CB["便利贴 cart_b"] --> L1
    end
```

### 4.3 动手实证 Demo 2：复现“幽灵串改”事故与 `is` vs `==`

> **目标文件路径**：`demos/M02/L01/reference_model.py`

```python
r"""M02-L01 Demo 2：变量是“便利贴”而不是“盒子”——引用模型、可变/不可变与 is vs ==。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\reference_model.py
"""


def demo_immutable_rebind() -> None:
    """实验 1：不可变对象（int / str）——修改变量其实是“撕下便利贴贴到新对象”。"""
    print("=" * 64)
    print("实验 1：不可变对象（int）赋值与“修改”的真相")
    print("=" * 64)

    a = 1000
    b = a  # 把便利贴 b 也贴到同一个 1000 对象上
    print(f"初始状态: a={a}, id(a)={id(a)}")
    print(f"          b={b}, id(b)={id(b)} | a is b -> {a is b}")

    b = b + 1  # 整数不可变：在内存中新建对象 1001，再把 b 改贴到 1001
    print("\n执行 b = b + 1 之后：")
    print(f"          a={a}, id(a)={id(a)} (原地未动)")
    print(f"          b={b}, id(b)={id(b)} (贴到了全新对象)")
    print(f"          a is b -> {a is b}")
    print()


def demo_mutable_aliasing_bug() -> None:
    """实验 2：可变对象（list）——两个便利贴贴在同一个列表上，引发“幽灵串改”。"""
    print("=" * 64)
    print("实验 2：可变对象（list）共享引用导致的“幽灵串改”事故")
    print("=" * 64)

    cart_a = ["机械键盘", "无线鼠标"]
    cart_b = cart_a  # 危险！并没有复制一份新列表，只是多贴了一张便利贴

    print(f"初始: cart_a={cart_a}, id={id(cart_a)}")
    print(f"      cart_b={cart_b}, id={id(cart_b)} | cart_a is cart_b -> {cart_a is cart_b}")

    # 只操作 cart_b，原地追加商品
    cart_b.append("4K显示器")

    print("\n执行 cart_b.append('4K显示器') 之后：")
    print(f"      cart_a={cart_a}, id={id(cart_a)}  <-- 惨案：cart_a 也被改了！")
    print(f"      cart_b={cart_b}, id={id(cart_b)}")

    # 正确做法：明确创建独立副本
    cart_c = cart_a.copy()
    cart_c.append("降噪耳机")
    print("\n使用 cart_a.copy() 创建独立副本并修改 cart_c 之后：")
    print(f"      cart_a={cart_a}, id={id(cart_a)}")
    print(f"      cart_c={cart_c}, id={id(cart_c)}")
    print(f"      cart_a is cart_c -> {cart_a is cart_c} (不同内存地址)")
    print()


def demo_equality_vs_identity() -> None:
    """实验 3：==（长得一样）vs is（是不是同一个对象），以及小整数缓存陷阱。"""
    print("=" * 64)
    print("实验 3：== vs is，以及为什么严禁用 is 比较数字")
    print("=" * 64)

    list_1 = [1, 2, 3]
    list_2 = [1, 2, 3]
    print(f"list_1 == list_2 -> {list_1 == list_2} (内容相等)")
    print(f"list_1 is list_2 -> {list_1 is list_2} (内存地址不同: {id(list_1)} vs {id(list_2)})")

    # CPython 会预先缓存 [-5, 256] 范围内的小整数，但大整数每次动态运算会新建对象
    small_x = int("100")
    small_y = int("100")
    big_x = int("100000")
    big_y = int("100000")

    print("\nCPython 小整数缓存陷阱（演示用，切勿依赖此特性）：")
    print(f"  int('100') is int('100')       -> {small_x is small_y} (命中 [-5, 256] 缓存池)")
    print(f"  int('100000') is int('100000') -> {big_x is big_y} (超出缓存，各自新建对象！)")
    print(f"  int('100000') == int('100000') -> {big_x == big_y} (比值请永远用 ==)")


if __name__ == "__main__":
    demo_immutable_rebind()
    demo_mutable_aliasing_bug()
    demo_equality_vs_identity()
```

**运行命令**：

```powershell
python .\demos\M02\L01\reference_model.py
```

**预期终端输出**（`id` 具体数值每次运行不同，重点核对前后 `id` 是否一致及 `True/False`）：

```text
================================================================
实验 1：不可变对象（int）赋值与“修改”的真相
================================================================
初始状态: a=1000, id(a)=2007253300816
          b=1000, id(b)=2007253300816 | a is b -> True

执行 b = b + 1 之后：
          a=1000, id(a)=2007253300816 (原地未动)
          b=1001, id(b)=2007254654768 (贴到了全新对象)
          a is b -> False

================================================================
实验 2：可变对象（list）共享引用导致的“幽灵串改”事故
================================================================
初始: cart_a=['机械键盘', '无线鼠标'], id=2007254220672
      cart_b=['机械键盘', '无线鼠标'], id=2007254220672 | cart_a is cart_b -> True

执行 cart_b.append('4K显示器') 之后：
      cart_a=['机械键盘', '无线鼠标', '4K显示器'], id=2007254220672  <-- 惨案：cart_a 也被改了！
      cart_b=['机械键盘', '无线鼠标', '4K显示器'], id=2007254220672

使用 cart_a.copy() 创建独立副本并修改 cart_c 之后：
      cart_a=['机械键盘', '无线鼠标', '4K显示器'], id=2007254220672
      cart_c=['机械键盘', '无线鼠标', '4K显示器', '降噪耳机'], id=2007255023168
      cart_a is cart_c -> False (不同内存地址)

================================================================
实验 3：== vs is，以及为什么严禁用 is 比较数字
================================================================
list_1 == list_2 -> True (内容相等)
list_1 is list_2 -> False (内存地址不同: 2007254220672 vs 2007255023168)

CPython 小整数缓存陷阱（演示用，切勿依赖此特性）：
  int('100') is int('100')       -> True (命中 [-5, 256] 缓存池)
  int('100000') is int('100000') -> False (超出缓存，各自新建对象！)
  int('100000') == int('100000') -> True (比值请永远用 ==)
```

### 4.4 工程铁律：`==` 与 `is` 绝对不能混用

- **`==`（值相等，Value Equality）**：问的是“这两个东西**长得一不一样**？”（两张不同的一百元纸币，`==` 为 `True`）。
- **`is`（身份同一，Identity Equality）**：问的是“这两个便利贴贴的是不是**内存中同一个对象**？”（本质等价于 `id(a) == id(b)`；在 CPython 中，`id()` 返回的整数正是对象在内存中的实际地址编号，Python 语言规范保证它在对象存活期间全局唯一；两张不同的一百元纸币，`is` 为 `False`）。

**为什么线上代码严禁用 `is` 比较数字或字符串？**
因为官方解释器 **CPython**（用 C 语言实现的标准 Python 解释器）为了省内存，启动时会提前建好一个 **小整数缓存池（Small Integer Cache）**，把 `[-5, 256]` 之间的常用整数缓存起来复用。如果你在测试环境用小数字 `100` 写了 `if user_id is 100:`，恰好碰巧跑通了；可一上线遇到真实用户 `user_id = 100000`，立刻静默失效酿成线上事故！

> **一句话死规律**：
> - 比较数值、字符串、列表内容：**永远用 `==` / `!=`**。
> - 判断 `None`（以及极少数单例检查）：**永远用 `is None` / `is not None`**。

---

## 5. 金融级防坑：浮点精度陷阱与 `Decimal` / 整数分方案（L2）

### 5.1 为什么顶级计算机算不对 `0.1 + 0.2`？

这不是 Python 的 Bug，而是几乎所有现代编程语言（C、Java、Go、JavaScript、Python）共同遵循的 **IEEE 754 双精度浮点数标准（64-bit Double-Precision Floating-Point）** 的数学必然结果。

用十进制的常识一秒秒懂：
- 在我们熟悉的**十进制**里，`1/3 = 0.3333333333...` 永远写不完，如果你纸上只能写 6 位小数，就只能截断存成 `0.333333`，乘以 3 就会变成 `0.999999` 而不是 `1`。
- 电脑底层只有 `0` 和 `1`，使用的是**二进制**。在二进制里，分母只要不是 2 的整数次幂（例如 `0.1 = 1/10`、`0.2 = 1/5`），全都是**无限循环小数**：
  - 十进制 `0.1` 转成二进制是 `0.0001100110011001100110011...`（`0011` 无限循环）。
- 64 位 `float` 只有 53 位有效二进制精度，存不下无限位，只能在末尾**截断舍入**。于是 `0.1` 和 `0.2` 在内存里存的都是带极微误差的近似值，两者一相加，误差叠加就冒出了著名的 `0.30000000000000004`！

### 5.2 动手实证 Demo 3：复现电商对账惨案与两种工业级解法

> **目标文件路径**：`demos/M02/L01/float_trap_decimal.py`

```python
r"""M02-L01 Demo 3：浮点精度陷阱（0.1 + 0.2 != 0.3）与金融级金额计算方案。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L01\float_trap_decimal.py
"""

from decimal import ROUND_HALF_UP, Decimal


def demo_ieee754_truth() -> None:
    """实验 1：揭开 0.1 + 0.2 != 0.3 的二进制底层真相。"""
    print("=" * 64)
    print("实验 1：为什么 0.1 + 0.2 不等于 0.3？")
    print("=" * 64)

    result = 0.1 + 0.2
    print(f"0.1 + 0.2           = {result!r}")
    print(f"0.1 + 0.2 == 0.3    -> {result == 0.3}")
    print("\n把它们在内存里的真实近似值展开到小数点后 20 位：")
    print(f"  0.1 实际存的是: {0.1:.20f}")
    print(f"  0.2 实际存的是: {0.2:.20f}")
    print(f"  0.3 实际存的是: {0.3:.20f}")
    print(f"  和  实际算出来: {result:.20f}")
    print()


def demo_ecommerce_float_disaster() -> None:
    """实验 2：用 float 算电商订单总额引发的真实金额漂移事故。"""
    print("=" * 64)
    print("实验 2：电商对账惨案——10,000 笔 0.1 元订单累加")
    print("=" * 64)

    # 场景 A：满减门槛判断失败（用户买了 0.1 + 0.2 元，判断能否抵扣 0.3 元券）
    paid = 0.1 + 0.2
    expected = 0.3
    print(f"[场景 A] 精确核销校验 (0.1 + 0.2 == 0.3): {paid == expected}  <-- 对账失败！")

    # 场景 B：10,000 笔 0.1 元订单用 float 累加
    float_total = 0.0
    for _ in range(10_000):
        float_total += 0.1
    print(f"[场景 B] 10,000 笔 0.1 元累加 (float):   {float_total!r} (应为 1000.0)")
    print(f"         与 1000.0 的误差:               {float_total - 1000.0:+.16f}")
    print()


def demo_industrial_solutions() -> None:
    """实验 3：工业界金融金额计算的两种标准解法（Decimal 与 整数分）。"""
    print("=" * 64)
    print("实验 3：工业界两大标准解法——Decimal（字符串构造）与 整数分（int）")
    print("=" * 64)

    # 解法 1：Decimal（铁律：必须传字符串，严禁传 float！）
    d1 = Decimal("0.1")
    d2 = Decimal("0.2")
    d3 = Decimal("0.3")
    print("[解法 1] Decimal 字符串构造：")
    print(f"  Decimal('0.1') + Decimal('0.2') == Decimal('0.3') -> {d1 + d2 == d3}")

    decimal_total = Decimal("0")
    for _ in range(10_000):
        decimal_total += Decimal("0.1")
    print(f"  10,000 笔 0.1 元累加 (Decimal): {decimal_total}")

    # 反面教材：千万不要把 float 直接塞给 Decimal！
    bad_decimal = Decimal(0.1)
    print(f"\n[新手必踩坑] Decimal(0.1) 直接传 float 的后果：")
    print(f"  Decimal(0.1) = {bad_decimal}")

    # 金融四舍五入：显式指定 ROUND_HALF_UP（普通四舍五入），避开 Python 默认的银行家舍入
    print("\n[金融舍入规范] 内置 round() 默认用银行家舍入（四舍六入五成双）：")
    print(f"  round(2.5) = {round(2.5)}  |  round(3.5) = {round(3.5)}  (2.5 竟然舍成了 2！)")
    price_2_5 = Decimal("2.505").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    print(f"  Decimal('2.505').quantize('0.01', ROUND_HALF_UP) = {price_2_5}")

    # 解法 2：统一用整数“分（cents）”存储和计算（微信支付 / Stripe API 常用方案）
    print("\n[解法 2] 整数“分”方案（无任何小数，天然 100% 精确且运算极快）：")
    unit_price_cents = 10  # 0.10 元 = 10 分
    total_cents = sum(unit_price_cents for _ in range(10_000))
    print(f"  10,000 笔 10 分累加 = {total_cents} 分（展示给前端：{total_cents / 100:.2f} 元）")


if __name__ == "__main__":
    demo_ieee754_truth()
    demo_ecommerce_float_disaster()
    demo_industrial_solutions()
```

**运行命令**：

```powershell
python .\demos\M02\L01\float_trap_decimal.py
```

**预期终端输出**：

```text
================================================================
实验 1：为什么 0.1 + 0.2 不等于 0.3？
================================================================
0.1 + 0.2           = 0.30000000000000004
0.1 + 0.2 == 0.3    -> False

把它们在内存里的真实近似值展开到小数点后 20 位：
  0.1 实际存的是: 0.10000000000000000555
  0.2 实际存的是: 0.20000000000000001110
  0.3 实际存的是: 0.29999999999999998890
  和  实际算出来: 0.30000000000000004441

================================================================
实验 2：电商对账惨案——10,000 笔 0.1 元订单累加
================================================================
[场景 A] 精确核销校验 (0.1 + 0.2 == 0.3): False  <-- 对账失败！
[场景 B] 10,000 笔 0.1 元累加 (float):   1000.0000000001588 (应为 1000.0)
         与 1000.0 的误差:               +0.0000000001588205

================================================================
实验 3：工业界两大标准解法——Decimal（字符串构造）与 整数分（int）
================================================================
[解法 1] Decimal 字符串构造：
  Decimal('0.1') + Decimal('0.2') == Decimal('0.3') -> True
  10,000 笔 0.1 元累加 (Decimal): 1000.0

[新手必踩坑] Decimal(0.1) 直接传 float 的后果：
  Decimal(0.1) = 0.1000000000000000055511151231257827021181583404541015625

[金融舍入规范] 内置 round() 默认用银行家舍入（四舍六入五成双）：
  round(2.5) = 2  |  round(3.5) = 4  (2.5 竟然舍成了 2！)
  Decimal('2.505').quantize('0.01', ROUND_HALF_UP) = 2.51

[解法 2] 整数“分”方案（无任何小数，天然 100% 精确且运算极快）：
  10,000 笔 10 分累加 = 100000 分（展示给前端：1000.00 元）
```

> **代码细节顺手科普**：
> - `for _ in range(10_000):` 表示把下面缩进的代码重复执行 `10,000` 次（`M02-L02` 会系统精讲循环）；下划线 `_` 是 Python 社区的通用习惯，表示“这里只关心循环次数，用不到循环变量本身”。
> - `.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` 表示把高精度小数按 `"0.01"`（两位小数）的模板和普通四舍五入规则做精确修约。

### 5.3 后端架构师的金额选型决策表

| 方案 | 适用场景 | 核心优势 | 必守红线 |
| :--- | :--- | :--- | :--- |
| **`Decimal`（十进制精确小数）** | 电商账单、汇率换算、税率/利息计算、需要保留多位小数的金融系统（对应 PostgreSQL `NUMERIC(12, 2)`） | 完全按人类十进制精确运算，支持通过 `.quantize(..., rounding=ROUND_HALF_UP)` 严格控制舍入规则 | **必须用字符串构造** `Decimal("19.90")`，绝不能写 `Decimal(19.90)`！ |
| **整数“分”（`int`，Cents）** | 支付网关（微信支付、Stripe）、高并发秒杀系统（如我们后期的旗舰项目 `P3-flash-commerce`） | 全程纯整数运算，无任何精度误差、CPU 速度比 `Decimal` 快数倍、Redis 原子扣减/累加极其方便 | 变量命名必须自带单位后缀（如 `amount_cents` / `price_fen`），严禁含糊地只叫 `price`！ |
| **`float`（浮点数）** | 科学计算、机器学习、图形坐标、耗时统计（如 `0.123 秒`）等**允许极微误差**的场景 | 硬件级加速、内存占用小 | **绝对禁止**用于一切涉及钱、账务、精确核销的业务！ |

> **顺便记住“银行家舍入法（Banker's Rounding）”**：Python 内置的 `round()` 默认遵循“四舍六入，五看奇偶（凑成最近的偶数）”——所以 `round(2.5)` 得 `2`、`round(3.5)` 得 `4`。这是统计学为了减少大量数据舍入偏差设计的规则；但面向用户的价格展示与财务结算通常要求传统四舍五入，必须显式使用 `Decimal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`。

---

## 6. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 一键修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 运行脚本出现 `SyntaxWarning: "\d" is an invalid escape sequence` | Python 3.12+ 加强了语法警告：在普通字符串或三引号注释里写了 Windows 反斜杠路径（如 `".\demos\..."`），`\d` 不是合法转义字符。 | 在字符串引号前加上 `r` 变为原始字符串（`r".\demos\..."`），或者在 Python 路径里统一用正斜杠 `"./demos/..."`（Windows 上的 Python 完全支持正斜杠）。 |
| **坑 2** | 在 PowerShell 里用 `python -c "print('hi')"` 时引号报错或中文乱码 | ① PowerShell 5.1 对嵌套双引号的解析规则与 Linux Bash 不同；② 终端代码页未切到 UTF-8。 | ① 外层用双引号、内层字符串用单引号（如 `python -c "print('hello')"`）；稍复杂的代码直接写进 `.py` 文件运行；② 确认已执行 `M01-L01` 的 UTF-8 配置，或临时运行 `chcp 65001`。 |
| **坑 3** | 敲 `python` 时弹出 Microsoft Store 商店或报 `The file cannot be accessed by the system` | 未激活 Conda 环境，系统命中了 Windows 11 自带的 `WindowsApps\python.exe` 应用商店占位符。 | 执行 `conda activate pyexpert`，再用 `Get-Command python` 确认路径已指向 `miniconda3\envs\pyexpert\python.exe`。 |
| **坑 4** | 写 `Decimal("0.1") + 0.2` 报 `TypeError: unsupported operand type(s) for +: 'decimal.Decimal' and 'float'` | Python 故意禁止 `Decimal` 与 `float` 直接混算，防止你把不精确的二进制噪声悄悄混进高精度账本里。 | 把参与运算的另一方也改为 `Decimal("0.2")`（或整数 `2`，`Decimal` 允许与精确的 `int` 运算）。 |
| **坑 5** | 写 `a = 1000; b = 1000; print(a is b)` 在脚本文件里输出 `True`，但在交互式命令行里输出 `False` | 同一个 `.py` 文件编译时，Python 编译器会对**同一代码块内的相同常量**做“常量折叠优化”（发现写了两个一模一样的字面量 `1000`，为省内存自动合并成同一个对象），而运行时动态生成的 `int("1000")` 不会共享。 | 彻底放弃用 `is` 比较数值的念头——比值永远用 `==`，绝不依赖解释器内部缓存或编译优化细节。 |

---

## 7. 分层练习与验收闭环

### 基础巩固题（3 题）

**题 1（内存引用手绘预测）**  
先**不运行代码**，用纸笔画出下面代码的内存便利贴指向，预测 3 行 `print` 的输出结果，然后再在终端验证你的判断是否 100% 正确：

```python
x = 500
y = x
y += 10
print("1:", x, y, x is y)

tags_a = ["python", "backend"]
tags_b = tags_a
tags_b.append("fastapi")
print("2:", tags_a, tags_b, tags_a is tags_b)

tags_c = tags_a.copy()
print("3:", tags_a == tags_c, tags_a is tags_c)
```

**题 2（类型识别与强类型纠错）**  
后端接口从前端收到两个字符串：`unit_price = "29.90"` 和 `quantity = "3"`。
1. 如果直接写 `unit_price * quantity` 会发生什么报错？如果写 `unit_price * 3` 又会发生什么出人意料的结果？
2. 请写出使用 `Decimal` 计算总价并保留两位小数（普通四舍五入）的正确代码。

**题 3（Windows 路径与空值规范）**  
找出下面这段新手代码中的 **3 处工程隐患**并给出修复版：

```python
log_path = "E:\workspace\new_logs\today.log"
discount = None
if discount == None:
    total = 19.9 * 3
    print(total)
```

---

### 进阶思考 / 实战题（2 题）

**题 4（真实线上事故排查：浅复制与嵌套列表）**  
某电商系统有一个默认套餐模板 `default_bundle = ["主机", ["普通鼠标", "普通键盘"]]`。开发者用 `user_bundle = default_bundle.copy()` 给 VIP 用户复制了一份套餐，然后执行 `user_bundle[1].append("电竞鼠标垫")`。
- 请先用“便利贴模型”推理：`default_bundle` 会不会被污染？为什么？（提示：列表里的元素本身也是便利贴！）
- 这为你埋下了下一单元 `M02-L03`（浅拷贝 vs 深拷贝）的伏笔，请思考如何验证你的猜想。

**题 5（架构师权衡：为什么微信支付和 Stripe API 都用整数“分”而不是字符串小数？）**  
在设计高并发秒杀后端（我们未来的旗舰项目 `P3-flash-commerce`）时，商品价格存在数据库和 Redis 中，你面临两种方案：
- 方案 A：统一存整数 `price_cents: int`（例如 `1990` 表示 `19.90` 元）；
- 方案 B：统一存 `Decimal`（数据库 `NUMERIC(12, 2)`，JSON 里用字符串 `"19.90"` 传输）。

请结合本节所学，从**精度、序列化（Serialization，即把内存里的对象转换成能通过网络发送或存入文件的文本/字节格式；注意 JSON 没有原生 Decimal 类型）、计算性能、以及多币种/金融利率场景局限性**四个维度，说明你会在什么场景选 A、什么场景选 B。

---

### 参考答案（点击展开核对）

<details>
<summary>点击展开 5 道题完整参考答案与解析</summary>

#### 题 1 答案
```text
1: 500 510 False
2: ['python', 'backend', 'fastapi'] ['python', 'backend', 'fastapi'] True
3: True False
```
**解析**：
- `int` 不可变，`y += 10` 新建对象 `510` 并改贴 `y`，`x` 仍指向 `500`。
- `list` 可变，`tags_b = tags_a` 共享同一内存地址，`.append()` 原地修改后双方同步看到新元素。
- `.copy()` 新建了一个内容相同的独立列表对象，所以 `==` 为 `True`，`is` 为 `False`。

#### 题 2 答案
1. `unit_price * quantity`（字符串乘字符串）会立刻抛出 `TypeError: can't multiply sequence by non-int of type 'str'`；而 `unit_price * 3`（字符串乘整数）不会报错，而是把字符串重复拼接 3 次，得到荒谬的 `"29.9029.9029.90"`！
2. 正确代码：
```python
from decimal import ROUND_HALF_UP, Decimal

unit_price = Decimal("29.90")
quantity = int("3")
total = (unit_price * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
print(total)  # 输出: 89.70
```

#### 题 3 答案
3 处隐患：
1. `"E:\workspace\new_logs\today.log"` 中的 `\n` 和 `\t` 会被转义成换行符与制表符，应改为原始字符串 `r"E:\workspace\new_logs\today.log"`（或使用正斜杠）。
2. `if discount == None:` 不符合 Python 规范，应改为 `if discount is None:`。
3. 金额计算 `19.9 * 3` 使用了 `float`，实际得到 `59.7`（而 `19.9 * 6` 会得到 `119.39999999999999`），应改为 `Decimal("19.9") * 3` 或整数分 `1990 * 3`。

#### 题 4 答案
**会被污染！**  
因为 `default_bundle.copy()` 只复制了**最外层列表**的壳子，壳子里面的第 1 个元素依然是指向那个内层列表 `["普通鼠标", "普通键盘"]` 的**同一张便利贴**（`id(default_bundle[1]) == id(user_bundle[1])`）。所以修改内层列表会同时串改原模板！  
这就是 **浅拷贝（Shallow Copy）** 的边界；要彻底隔离嵌套可变对象，需要使用标准库 `copy.deepcopy()`（我们将在 `M02-L03` 配合完整实测 Demo 深入剖析）。

#### 题 5 答案
- **选方案 A（整数“分”）的场景**：电商商品定价、支付网关、秒杀扣款、Redis 计数器。因为 JSON 原生支持整数、纯整数运算速度极快且零精度误差，Redis 的 `INCRBY` / `DECRBY` 也只支持整数。
- **选方案 B（`Decimal`）的场景**：涉及**小于最小货币单位**或**连续乘除利率/汇率/税率**的财务系统（例如年化利率 `0.0385`、单价 `0.0025` 元/次的云 API 计费、多币种汇率换算）。这类场景无法简单乘以 100 变整数，必须用 `Decimal` 配合明确的舍入策略（如 `ROUND_HALF_UP`）与数据库 `NUMERIC` 类型，对外 JSON 接口则以字符串 `"19.90"` 传输以防前端 JavaScript `Number`（同样是 IEEE 754 `float`）丢精度。

</details>

---

### 本节自测验收清单（DoD）

请在勾选全部 4 项后，再进入下一单元 `M02-L02`：

- [ ] 已在本地激活 `pyexpert` 环境并亲手运行 `demos/M02/L01/` 下的全部 3 个 Demo 脚本，看懂每一行输出。
- [ ] 能不看文档，用自己的话向别人解释清楚“变量是便利贴而不是盒子”，并画出 `a = [1, 2]; b = a; b.append(3)` 的内存引用图。
- [ ] 能准确说出 `==` 与 `is` 的本质区别，以及为何必须写 `is None` 而严禁写 `x is 1000`。
- [ ] 能向面试官解释清楚 `0.1 + 0.2 != 0.3` 的二进制根源，并说明为何电商金额必须用 `Decimal("...")`（字符串构造）或整数“分”。
