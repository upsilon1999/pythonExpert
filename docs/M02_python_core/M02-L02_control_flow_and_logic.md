# M02-L02｜程序骨架：条件分支、循环控制与逻辑抽象

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 2 / 7 单元）  
> **前置依赖**：`M02-L01`（已理解 Python 对象模型、基本类型、`is None` 与 `Decimal`）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L02/refactor_nesting.py`（L2 Demo 1：5 层嵌套“箭头代码”重构为卫语句 + 查表法）
> - `demos/M02/L02/loop_idioms_lab.py`（L1/L2 Demo 2：真值测试陷阱、短路求值、`for...else` 与 `enumerate`/`zip` 惯用法）
> - `demos/M02/L02/cli_calculator_loop.py`（实战 Demo 3：带输入校验的命令行计算器 / 状态机循环）

---

## 0. 本节学习导航与知识点难度分析

上一节 `M02-L01` 我们建立了 Python 的**数据世界观**（变量是贴在对象上的便利贴、金额要用 `Decimal`）。但光有数据，程序还只是一堆静止的积木；真正让程序“活起来”、能像后端服务那样**做判断、做重复处理、做状态流转**的骨架，就是本节的主题——**控制流（Control Flow，决定代码按什么顺序、满足什么条件才执行以及重复执行多少次的规则）**。

很多初学者把 `if`、`for`、`while` 当成简单的语法背诵，结果一写复杂业务，代码里立刻长出 5 层、7 层像金字塔一样的嵌套 `if`，改一行崩一片；或者在判断库存为 `0` 时误用 `if not stock:`，酿成真实的线上事故。

今天我们不仅把条件与循环语法一次讲透，更要直接植入资深后端工程师的核心逻辑抽象武器——**卫语句（Guard Clause）**、**查表法（Lookup Table）**与**状态机循环**。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| `if / elif / else` 与真值测试（Truthy / Falsy） | `L1` | ① 不适应 Python 用“4 个空格缩进”而非大括号 `{}` 划定代码块；② 误用 `if not x:` 判空，导致合法的数值 `0`、空字符串 `""` 被当成 `None`（未传参）拦截；③ 没理解 `and`/`or` 的**短路求值**机制，甚至误用 `x or 默认值` 覆盖了合法的 `0`。 |
| `for / while` 与 `break / continue / else` | `L1` | ① 分不清 `break`（彻底跳出当前循环）与 `continue`（仅跳过本轮剩余代码、继续下一轮）；② 写 `while` 忘了更新终止条件导致**死循环**；③ 看到 `for...else` 时误以为“循环一次都没执行才走 `else`”，实际上它是“**没有被 `break` 打断**才走 `else`”。 |
| **L2 难点：卫语句（Guard Clause）与查表法消除深层嵌套** | `L2` | 初学者习惯按“顺向思维”写代码（“如果登录了，再如果没取消，再如果满 100……”），不知不觉把主干逻辑埋进 5 层缩进的“箭头代码”深坑里；重构时不敢把条件取反并提前 `return`，担心改坏原有业务逻辑。 |
| `enumerate` / `zip` 惯用法 | `L1` | 习惯像 C/Java 那样手写 `for i in range(len(items)):` 再用 `items[i]` 取值，既啰嗦又容易下标越界；用 `zip()` 配对两个列表时，不知道长度不一致会被**静默截断丢数据**（必须配合 `strict=True`）。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L2）：嵌套地狱重构** | **机场安检口**：正常人绝不会把登机口套在安检套间里的套间里的套间里；而是设一排顺序安检门——没身份证请回、带违禁品请回、登机口关闭请回，最后走到尽头的旅客 100% 合法登机。折扣规则就像墙上的**价目表**，按等级直接查，不用口头背 10 句 `if/elif`。 | `demos/M02/L02/refactor_nesting.py` | 9 组覆盖正常与异常边界的测试用例，`assert old_res == new_res` 全部通过；最大条件嵌套深度从 **5 层降为 1 层**。 | **卫语句（Fail-Fast 提前返回）**大幅降低**圈复杂度**与大脑认知负荷；**查表法**将易变的业务规则从代码分支解耦为纯数据映射。 |
| **Demo 2：真值陷阱、短路与地道循环** | **快递包裹验收**：包裹里装了“0 颗糖”（`stock = 0`）和“根本没寄包裹”（`stock = None`）是两码事；而 `for...else` 就像保安巡逻一整栋楼，只要中途拉响警报（`break`）就不写“今日无异常”报告（`else`）。 | `demos/M02/L02/loop_idioms_lab.py` | `if not 0` 错误拦截售罄库存、`0 or 30` 错把 0 改成 30；`total > 0 and err/total` 短路防除零；`zip(..., strict=True)` 捕获长度不一致抛出 `ValueError`。 | Python 真值协议、短路求值顺序、`for...else` 的无 `break` 触发机制，以及防御性编程（宁可早报错，绝不静默丢数据）。 |
| **Demo 3（DoD 实战）：命令行计算器状态机** | **银行叫号机 / 点餐台**：机器一直开着等下一位顾客（`while True`），空按回车不理会（`continue`），格式不对直接退回重填（卫语句），顾客按“退出”才关机（`break`）。 | `demos/M02/L02/cli_calculator_loop.py` | 运行 `--demo` 自动回放 9 条混合指令：精确算出 `0.1 + 0.2 = 0.3`，优雅拦截除零、非法运算符与乱码字符，记录 `history` 并正常退出。 | `while True` + 卫语句 + `continue`/`break` 是命令行工具、交互式协议与后台事件循环最经典的**状态机骨架**。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **写出健壮的条件判断**：彻底分清 Truthy/Falsy 与 `is None`，熟练运用链式比较、短路求值，不再写出把 `0` 当成“空”的 Bug。
2. **掌握卫语句 + 查表法重构思维**：看到 3 层以上的嵌套 `if`，能条件反射般用“提前返回 + 数据字典”将其拍平，并保证重构前后行为 100% 等价。
3. **熟练驾驭循环与状态机**：能用 `enumerate`/`zip(..., strict=True)` 写出地道 Python 循环，并独立写出带完整输入校验的命令行计算器/状态机循环。

---

## 1. 环境准备：确认终端与 `pyexpert` 环境

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境：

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

---

## 2. 条件分支与真值测试：让程序做出准确判断（L1）

### 2.1 `if / elif / else` 与缩进规则

在 Python 中，**代码块（Code Block，归属于同一个条件或循环的一组连续语句）**不是像 C/Java/JS 那样用大括号 `{ ... }` 包起来的，而是靠**冒号 `:` + 统一缩进（严格约定 4 个空格）**来界定的。

- **`if`**：如果条件成立，执行下面缩进的代码。
- **`elif`**（`else if` 的缩写）：否则，如果另一个条件成立，执行这一段（可以写 0 个或多个）。
- **`else`**：前面所有条件都不成立时兜底执行（可选，最多 1 个）。

此外，Python 还有两个极其优雅的原生语法：
1. **链式比较（Chained Comparison）**：数学里怎么写，Python 就怎么写！比如判断价格是否在 0 到 100 之间，可以直接写 `0 < price <= 100`（等价于 `0 < price and price <= 100`，而且 `price` 只计算一次）。
2. **条件表达式（Conditional Expression，又称三元运算符）**：用于极简的二选一赋值，格式为 `值A if 条件 else 值B`：
   ```python
   status_text = "已通过" if score >= 60 else "未通过"
   ```
   > **工程纪律**：三元表达式只适合**一行能看清**的简单二选一，**严禁套娃嵌套**（例如 `a if c1 else b if c2 else d`），否则可读性灾难。

### 2.2 真值测试（Truthy / Falsy）与“把 0 当成空”的线上事故

在 `if 条件:` 后面，你不一定非要放 `True` 或 `False`——Python 允许放**任何对象**，并自动按照内置规则判断它是“真”还是“假”，这套规则叫做**真值测试（Truth Value Testing）**。

你只需要死记 **“哪些值是假（Falsy）”**，其余所有值全是真（Truthy）：

| 类别 | 被判定为 **Falsy（假）** 的值 | 容易踩坑的 **Truthy（真）** 反例 |
| :--- | :--- | :--- |
| 布尔与空值 | `False`、`None` | — |
| 数值零 | `0`、`0.0`、`Decimal("0")` | `-1`（负数也是真！） |
| 空容器 / 空字符串 | `""`（空串）、`[]`（空列表）、`{}`（空字典）、`()`（空元组）、`set()`（空集合） | `"0"`（非空字符串！）、`" "`（空格字符串！）、`[0]`（含一个元素 0 的列表！） |

> **后端高频线上事故预警**：
> 假设前端调用“修改商品库存”接口，传入 JSON 字段 `stock`。
> - 如果前端传 `stock = 0`，业务含义是“**商品卖光了，把库存改成 0**”；
> - 如果前端没传（解析为 `stock = None`），业务含义才是“**缺少必填参数，报错**”。
>
> 如果你偷懒写了 `if not stock:`，因为 `0` 是 Falsy，商品卖光时就会直接报错，导致商家永远无法把库存清零！**铁律：判断“是不是空值（缺失）”永远只写 `if x is None:`，绝不用 `if not x:` 代替。**

### 2.3 逻辑运算符与短路求值（Short-Circuit Evaluation）

Python 用英文单词 `and`（且）、`or`（或）、`not`（非）组合多个条件，优先级从高到低是 `not > and > or`（拿不准时，**一律加圆括号**，既清晰又防错）。

更重要的是理解**短路求值（Short-Circuit Evaluation，只要左侧已经能确定整个表达式的最终结果，Python 就彻底跳过右侧不再执行）**：
- `A and B`：如果 `A` 为假，整体必为假，**直接返回 `A`，根本不执行 `B`**；只有 `A` 为真时才执行 `B`。
  - **实战妙用（防崩溃护盾）**：`total > 0 and (errors / total > 0.05)`。当 `total` 为 `0` 时，左侧为 `False`，右侧的除法不会执行，完美避开 `ZeroDivisionError`！
- `A or B`：如果 `A` 为真，整体必为真，**直接返回 `A`，不执行 `B`**；只有 `A` 为假时才返回 `B`。
  - **实战陷阱**：很多人喜欢用 `timeout = user_timeout or 30` 来设默认值。但如果用户刻意传 `user_timeout = 0`（表示“不超时”），因为 `0` 是 Falsy，`or` 会把它偷偷改写为 `30`！安全写法必须是：`timeout = 30 if user_timeout is None else user_timeout`。

---

## 3. 循环控制与地道 Pythonic 惯用法（L1）

当程序需要批量处理 1000 条订单、扫描端口或持续监听用户输入时，就要用到循环。Python 只有两种循环：`for` 和 `while`。

### 3.1 `for` 循环 vs `while` 循环：怎么选？

- **`for` 循环（遍历型循环）**：当你**已经有一批现成数据**（列表、字符串、字典、文件内容、或 `range(n)` 生成的数字序列）要逐个处理时，一律用 `for`。
  - 这里顺带认识两个高频概念：
    1. **可迭代对象（Iterable，能够按顺序一个接一个吐出元素的对象）**，比如字符串 `"abc"`、列表 `[1, 2, 3]`、`range(5)`。
    2. **`range(start, stop, step)` 的“左闭右开”规则**：包含起点 `start`（默认 `0`），**不包含**终点 `stop`。例如 `range(5)` 产生 `0, 1, 2, 3, 4`（共 5 个数），`range(1, 4)` 产生 `1, 2, 3`。这是编程界最经典的区间约定，能避免大量“差 1 错误（Off-by-one Error）”。
- **`while` 循环（条件型循环）**：当你**不知道总共要跑多少次**，只知道“只要某个条件还满足，就继续跑”（例如：持续读取用户输入直到敲 `quit`、网络请求失败后重试直到成功或用完次数），用 `while`。
  - **防死循环铁律**：写 `while` 循环时，必须确保循环体内部存在能让条件最终变为 `False` 的状态变更，或者存在明确的 `break` 退出分支。

### 3.2 `break`、`continue` 与容易被误解的 `for...else`

- **`break`**：立刻**终止整个当前循环**，跳到循环后面的下一行代码继续执行。
- **`continue`**：立刻**跳过本轮循环剩下的代码**，直接进入下一轮迭代。
- **`for...else` / `while...else`**：Python 独有的语法。初学者十有八九会看错它的意思！请把这里的 `else` 在心里翻译成 **`no break`（如果循环全程没有被 `break` 打断）**：

```mermaid
flowchart TD
    Start["开始 for 循环遍历元素"] --> HasNext{"还有下一个元素吗？"}
    HasNext -- "有" --> Body["执行循环体检查"]
    Body --> Hit{"触发 break？"}
    Hit -- "是（例如找到高危端口）" --> After["直接跳出循环\n（跳过 else 块！）"]
    Hit -- "否" --> HasNext
    HasNext -- "没有了（自然遍历结束）" --> ElseBlock["执行 else 块\n（全部安全，未触发 break）"]
    ElseBlock --> After
```

### 3.3 告别 `range(len(...))`：`enumerate` 与 `zip`

初学者从其他语言转来，常写出这样的“非地道”代码：
```python
# 不推荐：手动维护下标，啰嗦且容易写错
for i in range(len(endpoints)):
    print(i + 1, endpoints[i])
```

Python 标准库内置了两个神器，让你彻底告别手动下标：
1. **`enumerate(可迭代对象, start=0)`**：一边遍历元素，一边自动配发递增序号。传 `start=1` 就能直接按人类习惯从 1 开始编号。
2. **`zip(序列A, 序列B, strict=True)`**：像拉链一样把多个序列按位置两两配对。
   - **重要工程规范（Python 3.10+）**：默认 `zip(a, b)` 在两个序列长度不一致时，会**悄悄丢掉长序列多出来的尾巴**，极易在后端批量对账时酿成静默丢数据事故！只要业务上要求两组数据长度必须一致，**务必加上 `strict=True`**，一旦长度对不上立刻抛出 `ValueError` 报警止损。

### 3.4 动手实证 Demo 2：真值陷阱、短路求值与循环惯用法

> **目标文件路径**：`demos/M02/L02/loop_idioms_lab.py`

```python
r"""M02-L02 Demo 2：真值测试陷阱、短路求值、for...else 与 enumerate/zip 惯用法。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L02\loop_idioms_lab.py
"""


def demo_truthiness_trap() -> None:
    """实验 1：Truthy/Falsy 真值测试，以及把 0 当成 None 的经典线上 Bug。"""
    print("=" * 68)
    print("实验 1：Truthy / Falsy 真值测试与 0 vs None 致命陷阱")
    print("=" * 68)

    samples = [0, 0.0, "", [], {}, None, False, "0", [0], -1, "hello"]
    falsy_items = [repr(x) for x in samples if not x]
    truthy_items = [repr(x) for x in samples if x]
    print(f"  被判定为 Falsy（假）的值 : {', '.join(falsy_items)}")
    print(f"  被判定为 Truthy（真）的值: {', '.join(truthy_items)}")
    print()

    # 真实后端场景：前端传来商品库存字段，0 表示售罄，None 表示未填写
    for stock in (15, 0, None):
        # 错误写法：if not stock 把合法的 0 也当成“未传参”
        buggy_msg = "报错：缺少 stock 字段" if not stock else f"更新库存为 {stock}"
        # 正确写法：判空只认 is None
        safe_msg = "报错：缺少 stock 字段" if stock is None else f"更新库存为 {stock}"
        print(f"  stock={stock!r:<4} | 错误写法(if not): {buggy_msg:<16} | 正确写法(is None): {safe_msg}")
    print()


def demo_short_circuit() -> None:
    """实验 2：逻辑短路求值（and / or）如何保护代码不崩溃，以及 or 的默认值陷阱。"""
    print("=" * 68)
    print("实验 2：短路求值（Short-Circuit）护航与 or 默认值陷阱")
    print("=" * 68)

    for total_requests, error_count in ((100, 3), (0, 0)):
        # 当 total_requests == 0 时，左侧为 False，右侧除法根本不会执行，避免 ZeroDivisionError
        is_high_error = total_requests > 0 and (error_count / total_requests > 0.05)
        print(f"  请求={total_requests:<3}, 错误={error_count:<2} -> 是否触发告警: {is_high_error}（未触发除零崩溃）")

    print()
    # or 设默认值的隐蔽坑：用户设置了 0 秒超时（表示不限制），用 or 会被错改成默认值 30
    user_timeout: int | None = 0
    buggy_timeout = user_timeout or 30
    safe_timeout = 30 if user_timeout is None else user_timeout
    print(f"  用户显式传 timeout=0 | 错误写法(x or 30): {buggy_timeout} | 正确写法(is None): {safe_timeout}")
    print()


def demo_for_else() -> None:
    """实验 3：for...else 的真相——循环“没有被 break 打断”才执行 else。"""
    print("=" * 68)
    print("实验 3：for...else 语义实测（没有触发 break 才执行 else）")
    print("=" * 68)

    dangerous_ports = {22, 23, 3389}
    scan_batches = [
        ("测试机 A（开放 80/443/8080）", [80, 443, 8080]),
        ("测试机 B（开放 80/22/443）", [80, 22, 443]),
    ]

    for host_name, open_ports in scan_batches:
        print(f"  正在巡检 {host_name}:")
        for port in open_ports:
            if port in dangerous_ports:
                print(f"    [告警] 发现高危端口 {port}，立即中断巡检（break）！")
                break
        else:
            # 只有整个 for 循环自然跑完、从未执行 break 时，才会进入这里
            print("    [安全] 全部端口扫描完毕，未发现高危端口（触发 else）。")
    print()


def demo_enumerate_and_zip() -> None:
    """实验 4：用 enumerate 和 zip(..., strict=True) 写出地道 Pythonic 循环。"""
    print("=" * 68)
    print("实验 4：enumerate 编号遍历与 zip(..., strict=True) 防静默丢数据")
    print("=" * 68)

    endpoints = ["/api/v1/login", "/api/v1/orders", "/api/v1/pay"]
    print("  [enumerate] 带序号打印接口列表（start=1 符合人类阅读习惯）:")
    for idx, path in enumerate(endpoints, start=1):
        print(f"    {idx}. {path}")

    print()
    skus = ["机械键盘", "人体工学椅", "4K 显示器"]
    prices = [399, 1299, 1899]
    print("  [zip] 并行配对商品名与价格:")
    for sku, price in zip(skus, prices, strict=True):
        print(f"    商品: {sku:<8} | 价格: {price} 元")

    print()
    # 演示长度不一致时：默认 zip 会静默截断，strict=True（Python 3.10+）会立刻报错止损
    short_prices = [399, 1299]
    silent_pairs = list(zip(skus, short_prices))
    print(f"  [危险] 默认 zip 遇到长度不一致会悄悄丢掉末尾元素: {silent_pairs}")
    try:
        list(zip(skus, short_prices, strict=True))
    except ValueError as err:
        print(f"  [安全] zip(..., strict=True) 立刻捕获数据错位 -> ValueError: {err}")


def main() -> None:
    demo_truthiness_trap()
    demo_short_circuit()
    demo_for_else()
    demo_enumerate_and_zip()


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行：

```powershell
python .\demos\M02\L02\loop_idioms_lab.py
```

**预期终端输出**：

```text
====================================================================
实验 1：Truthy / Falsy 真值测试与 0 vs None 致命陷阱
====================================================================
  被判定为 Falsy（假）的值 : 0, 0.0, '', [], {}, None, False
  被判定为 Truthy（真）的值: '0', [0], -1, 'hello'

  stock=15   | 错误写法(if not): 更新库存为 15         | 正确写法(is None): 更新库存为 15
  stock=0    | 错误写法(if not): 报错：缺少 stock 字段   | 正确写法(is None): 更新库存为 0
  stock=None | 错误写法(if not): 报错：缺少 stock 字段   | 正确写法(is None): 报错：缺少 stock 字段

====================================================================
实验 2：短路求值（Short-Circuit）护航与 or 默认值陷阱
====================================================================
  请求=100, 错误=3  -> 是否触发告警: False（未触发除零崩溃）
  请求=0  , 错误=0  -> 是否触发告警: False（未触发除零崩溃）

  用户显式传 timeout=0 | 错误写法(x or 30): 30 | 正确写法(is None): 0

====================================================================
实验 3：for...else 语义实测（没有触发 break 才执行 else）
====================================================================
  正在巡检 测试机 A（开放 80/443/8080）:
    [安全] 全部端口扫描完毕，未发现高危端口（触发 else）。
  正在巡检 测试机 B（开放 80/22/443）:
    [告警] 发现高危端口 22，立即中断巡检（break）！

====================================================================
实验 4：enumerate 编号遍历与 zip(..., strict=True) 防静默丢数据
====================================================================
  [enumerate] 带序号打印接口列表（start=1 符合人类阅读习惯）:
    1. /api/v1/login
    2. /api/v1/orders
    3. /api/v1/pay

  [zip] 并行配对商品名与价格:
    商品: 机械键盘     | 价格: 399 元
    商品: 人体工学椅    | 价格: 1299 元
    商品: 4K 显示器   | 价格: 1899 元

  [危险] 默认 zip 遇到长度不一致会悄悄丢掉末尾元素: [('机械键盘', 399), ('人体工学椅', 1299)]
  [安全] zip(..., strict=True) 立刻捕获数据错位 -> ValueError: zip() argument 2 is shorter than argument 1
```

> **代码细节顺手科普（零黑盒原则）**：
> - **`[repr(x) for x in samples if not x]`**：这叫**列表推导式（List Comprehension）**，是“用一行代码把符合条件的元素筛选出来组成新列表”的简写，下一节 `M02-L03` 会系统精讲。
> - **`dangerous_ports = {22, 23, 3389}`**：用花括号 `{}` 但**里面没有冒号**的结构叫**集合（`set`，无序且自动去重，用来判断 `x in 集合` 速度极快）**；而空 `{}` 默认是空字典 `dict`，空集合必须写成 `set()`（下一节 `M02-L03` 详解）。
> - **`for host_name, open_ports in scan_batches:`**：这叫**序列解包（Unpacking）**，因为 `scan_batches` 里每一项都是一个包含 2 个元素的元组 `(主机名, 端口列表)`，Python 可以直接用逗号同时拆开赋给两个变量。
> - **`try ... except ValueError as err:`**：异常捕获语句（`M02-L06` 系统精讲），这里用来在程序不崩溃的前提下，把 `zip(..., strict=True)` 抛出的错误抓出来打印给你看。

---

## 4. 核心工程思维：卫语句与查表法消除“嵌套地狱”（L2）

### 4.1 什么是“箭头代码”与“圈复杂度”？

在真实后端业务（如电商下单、风控审核、会员折扣计算）中，一个接口往往要检查 5~8 个前置条件。如果按照最直觉的“正向嵌套”写下去，代码缩进会一路向右偏移，再一路向左收回来，远远看去像一个向右指的箭头 `>`——软件工程里把这种反模式称为**箭头代码（Arrow Code）**。

箭头代码有三大致命危害：
1. **大脑栈溢出**：读到第 5 层 `if` 时，你必须同时在大脑里记住前面 4 层“分别满足了什么条件”，才能看懂眼前这一行。
2. **`else` 找不着爹**：一个 `if` 在第 10 行，它对应的 `else` 被挤到了第 45 行，改错缩进一格就会直接把业务逻辑改串位。
3. **圈复杂度（Cyclomatic Complexity，衡量一段代码里有多少条独立执行路径的工程指标）失控**：嵌套越深、分支越碎，测试就越难覆盖全，线上 Bug 率指数级上升。

### 4.2 两把拍平代码的手术刀：卫语句 + 查表法

资深后端工程师面对多层条件校验时，会立刻动用两把手术刀：

1. **卫语句（Guard Clause，又称“提前返回 / Early Return”或“快速失败 / Fail Fast”）**：
   - **核心动作**：把原来正向的 `if 合法:` **取反**成 `if 不合法: return 错误结果`。
   - **生活类比**：就像机场安检口——每一道关卡只负责拦下不合格的人；凡是能顺着走廊走到函数最底部的人，100% 是已经通过全部校验的合法请求，主干业务清爽如白纸！
2. **查表法（Lookup Table / Table-Driven Design）**：
   - **核心动作**：把一长串结构相似的 `if tier == "vip": ... elif tier == "gold": ... elif tier == "silver": ...` 替换成一张**字典映射表（`dict`，键值对查询表，`M02-L03` 会深入底层原理）**。
   - **工程收益**：未来运营要求新增“黑钻会员（`diamond`）打 8 折”，你只需要往字典表里**加一行数据**，完全不用动核心计算函数的逻辑分支！
   - **顺带一提（Python 3.10+ 的 `match / case`）**：Python 3.10 起引入了**结构模式匹配（`match / case`）**，但对于“一个键对应一个值”的简单映射，**字典查表法更短、更快且可直接外置到配置文件/数据库**；`match / case` 更适合用来拆解结构复杂的嵌套字典或自定义对象。

```mermaid
flowchart LR
    subgraph Bad["反面教材：5 层嵌套箭头代码"]
        A1["if 账号激活"] --> A2["if 订单未取消"]
        A2 --> A3["if 金额>0"]
        A3 --> A4["if 满100元"]
        A4 --> A5["if/elif 5种会员等级"]
    end

    subgraph Good["工业标准：卫语句安检 + 查表法"]
        G1["安检1: 未激活? -> 立刻return"] --> G2["安检2: 已取消? -> 立刻return"]
        G2 --> G3["安检3: 金额<=0? -> 立刻return"]
        G3 --> G4["安检4: <100元? -> 立刻return"]
        G4 --> G5["查字典表 TIER_DISCOUNT_RULES"]
        G5 --> G6["主干逻辑：1行算出折扣"]
    end
```

### 4.3 动手实证 Demo 1：5 层嵌套订单折扣判定重构

> **目标文件路径**：`demos/M02/L02/refactor_nesting.py`

下面这段脚本同时保留了“5 层嵌套旧版”和“卫语句 + 查表法新版”，并用 **9 组边界用例**做逐一断言（`assert`），确保重构既拍平了结构，又 100% 不改变任何业务行为：

```python
r"""M02-L02 Demo 1：嵌套地狱重构——用卫语句（Guard Clause）+ 查表法消除 5 层嵌套。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    python .\demos\M02\L02\refactor_nesting.py
"""

from decimal import Decimal, ROUND_HALF_UP

# 会员等级折扣查表（单一真相源：把折扣率与展示文案统一沉淀为一张数据映射表）
TIER_DISCOUNT_RULES: dict[str, tuple[Decimal, str]] = {
    "vip": (Decimal("0.15"), "VIP 会员"),
    "gold": (Decimal("0.10"), "黄金会员"),
    "silver": (Decimal("0.05"), "白银会员"),
    "normal": (Decimal("0.00"), "普通会员"),
}

MIN_DISCOUNT_AMOUNT = Decimal("100.00")


def _quantize_money(amount: Decimal) -> Decimal:
    """将金额按商业四舍五入规则精确修约到分（两位小数）。"""
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_discount_nested(
    *,
    user_active: bool,
    order_status: str,
    order_amount: Decimal,
    member_tier: str,
) -> tuple[bool, Decimal, str]:
    """【反面教材】5 层深层嵌套的“箭头代码（Arrow Code）”。

    返回: (是否允许享受折扣, 折扣金额, 说明原因)
    """
    if user_active:
        if order_status != "cancelled":
            if order_amount > Decimal("0"):
                if order_amount >= MIN_DISCOUNT_AMOUNT:
                    if member_tier == "vip":
                        discount = _quantize_money(order_amount * Decimal("0.15"))
                        return True, discount, "VIP 会员立减 15%"
                    elif member_tier == "gold":
                        discount = _quantize_money(order_amount * Decimal("0.10"))
                        return True, discount, "黄金会员立减 10%"
                    elif member_tier == "silver":
                        discount = _quantize_money(order_amount * Decimal("0.05"))
                        return True, discount, "白银会员立减 5%"
                    elif member_tier == "normal":
                        return False, Decimal("0.00"), "普通会员暂无专属折扣"
                    else:
                        return False, Decimal("0.00"), f"未知会员等级: {member_tier}"
                else:
                    return False, Decimal("0.00"), "订单金额未满 100.00 元门槛"
            else:
                return False, Decimal("0.00"), "订单金额必须大于 0"
        else:
            return False, Decimal("0.00"), "已取消的订单不可参与折扣"
    else:
        return False, Decimal("0.00"), "账号未激活或已冻结"


def calculate_discount_clean(
    *,
    user_active: bool,
    order_status: str,
    order_amount: Decimal,
    member_tier: str,
) -> tuple[bool, Decimal, str]:
    """【工业级重构】卫语句（Guard Clause）提前拦截 + 查表法（Lookup Table）。

    核心优势：
    1. 所有异常/边界条件在顶部“安检口”直接 return 拦截，最大嵌套深度从 5 层降为 1 层；
    2. 新增会员等级（如 diamond）只需往 TIER_DISCOUNT_RULES 字典加一行，无需改核心逻辑。
    """
    # --- 卫语句区：一关不过，立刻拦下（Fail Fast） ---
    if not user_active:
        return False, Decimal("0.00"), "账号未激活或已冻结"

    if order_status == "cancelled":
        return False, Decimal("0.00"), "已取消的订单不可参与折扣"

    if order_amount <= Decimal("0"):
        return False, Decimal("0.00"), "订单金额必须大于 0"

    if order_amount < MIN_DISCOUNT_AMOUNT:
        return False, Decimal("0.00"), "订单金额未满 100.00 元门槛"

    # --- 查表法区：数据驱动代替冗长 elif 链 ---
    rule = TIER_DISCOUNT_RULES.get(member_tier)
    if rule is None:
        return False, Decimal("0.00"), f"未知会员等级: {member_tier}"

    rate, tier_label = rule
    if rate == Decimal("0"):
        return False, Decimal("0.00"), f"{tier_label}暂无专属折扣"

    # --- 主干业务区：走到这里的数据 100% 合法，逻辑一眼看穿 ---
    discount = _quantize_money(order_amount * rate)
    percent = int(rate * 100)
    return True, discount, f"{tier_label}立减 {percent}%"


def main() -> None:
    print("=" * 72)
    print("M02-L02 Demo 1：5 层嵌套箭头代码 vs 卫语句 + 查表法 等价性实测")
    print("=" * 72)

    test_cases = [
        ("正常 VIP 订单", True, "pending", Decimal("299.90"), "vip"),
        ("正常黄金会员订单", True, "pending", Decimal("150.00"), "gold"),
        ("正常白银会员订单", True, "pending", Decimal("100.00"), "silver"),
        ("普通会员无折扣", True, "pending", Decimal("500.00"), "normal"),
        ("未满 100 元门槛", True, "pending", Decimal("99.99"), "vip"),
        ("非法 0 元订单", True, "pending", Decimal("0.00"), "vip"),
        ("已取消订单", True, "cancelled", Decimal("200.00"), "gold"),
        ("已冻结账号", False, "pending", Decimal("200.00"), "vip"),
        ("未知会员等级", True, "pending", Decimal("200.00"), "diamond"),
    ]

    for case_name, active, status, amount, tier in test_cases:
        old_res = calculate_discount_nested(
            user_active=active,
            order_status=status,
            order_amount=amount,
            member_tier=tier,
        )
        new_res = calculate_discount_clean(
            user_active=active,
            order_status=status,
            order_amount=amount,
            member_tier=tier,
        )
        assert old_res == new_res, f"重构行为不一致！{old_res} != {new_res}"

        eligible, discount, reason = new_res
        tag = "通过" if eligible else "拦截"
        print(f"[{tag}] {case_name:<12} | 折扣={discount:>6} 元 | 说明={reason}")

    print("-" * 72)
    print("全部 9 组用例断言通过：重构前后结果 100% 一致！")
    print("结构对比：最大条件嵌套深度 5 层 -> 1 层；新增会员等级仅需修改 1 张字典表。")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行：

```powershell
python .\demos\M02\L02\refactor_nesting.py
```

**预期终端输出**：

```text
========================================================================
M02-L02 Demo 1：5 层嵌套箭头代码 vs 卫语句 + 查表法 等价性实测
========================================================================
[通过] 正常 VIP 订单    | 折扣= 44.99 元 | 说明=VIP 会员立减 15%
[通过] 正常黄金会员订单     | 折扣= 15.00 元 | 说明=黄金会员立减 10%
[通过] 正常白银会员订单     | 折扣=  5.00 元 | 说明=白银会员立减 5%
[拦截] 普通会员无折扣      | 折扣=  0.00 元 | 说明=普通会员暂无专属折扣
[拦截] 未满 100 元门槛   | 折扣=  0.00 元 | 说明=订单金额未满 100.00 元门槛
[拦截] 非法 0 元订单     | 折扣=  0.00 元 | 说明=订单金额必须大于 0
[拦截] 已取消订单        | 折扣=  0.00 元 | 说明=已取消的订单不可参与折扣
[拦截] 已冻结账号        | 折扣=  0.00 元 | 说明=账号未激活或已冻结
[拦截] 未知会员等级       | 折扣=  0.00 元 | 说明=未知会员等级: diamond
------------------------------------------------------------------------
全部 9 组用例断言通过：重构前后结果 100% 一致！
结构对比：最大条件嵌套深度 5 层 -> 1 层；新增会员等级仅需修改 1 张字典表。
```

> **代码细节顺手科普**：
> - **函数参数里的单独星号 `*`**：强制调用方必须写参数名（如 `user_active=active`），防止四个参数传错顺序（`M02-L04` 会详细讲解）。
> - **`TIER_DISCOUNT_RULES.get(member_tier)`**：字典的安全查找方法——找不到键时不会报错崩溃，而是温和地返回 `None`，正好配合后面的 `if rule is None:` 卫语句拦截！而且我们把折扣率与中文称号合并进同一张字典（**单一真相源 / Single Source of Truth**），彻底杜绝“改了一张表忘了改另一张表”导致报错的隐患。
> - **`assert 条件, 错误信息`**：**断言（Assertion）**，用于开发与测试期自动校验“某个结果必须为真”，一旦不满足就会立刻报错停下。

---

## 5. 综合实战：用 `while True` + 卫语句打造命令行计算器状态机

现在我们把本节所有知识（`while True`、`continue`/`break`、卫语句、`enumerate`、`Decimal`）融合成一个真正能用的小型**状态机（State Machine，根据当前收到的指令或输入，按固定规则切换行为并持续响应的程序结构）**——带完整输入校验的精密命令行计算器。

> **目标文件路径**：`demos/M02/L02/cli_calculator_loop.py`

```python
r"""M02-L02 Demo 3：带输入校验的命令行计算器（while True + 卫语句 + 状态机循环）。

运行方式（Windows 11 PowerShell，位于仓库根目录）：
    # 1. 自动演示模式（无需手动输入，直接观摩完整交互与异常校验）：
    python .\demos\M02\L02\cli_calculator_loop.py --demo

    # 2. 真实交互模式（你可以亲自敲入表达式，如 0.1 + 0.2，输入 quit 退出）：
    python .\demos\M02\L02\cli_calculator_loop.py
"""

import sys
from decimal import Decimal, InvalidOperation


SUPPORTED_OPS = {"+", "-", "*", "/"}


def evaluate_expression(raw_line: str) -> tuple[bool, str]:
    """解析并计算形如 '<数字A> <运算符> <数字B>' 的表达式。

    使用卫语句逐层拦截非法输入，返回 (是否成功, 结果或错误提示)。
    """
    parts = raw_line.strip().split()
    if len(parts) != 3:
        return False, "格式错误：请输入 3 段内容，并用空格隔开，例如：0.1 + 0.2"

    left_text, operator, right_text = parts

    if operator not in SUPPORTED_OPS:
        return False, f"不支持的运算符 '{operator}'，当前仅支持：+ - * /"

    try:
        left = Decimal(left_text)
        right = Decimal(right_text)
    except InvalidOperation:
        return False, f"数字解析失败：'{left_text}' 或 '{right_text}' 不是合法数字"

    if operator == "/" and right == Decimal("0"):
        return False, "数学错误：除数不能为 0"

    if operator == "+":
        result = left + right
    elif operator == "-":
        result = left - right
    elif operator == "*":
        result = left * right
    else:
        result = left / right

    return True, f"{left} {operator} {right} = {result}"


def run_calculator(scripted_inputs: list[str] | None = None) -> None:
    """运行命令行计算器状态机循环。

    参数 scripted_inputs 不为 None 时，按顺序回放预设指令（用于自动化演示与测试）；
    为 None 时，进入真实的 input() 交互模式。
    """
    print("=" * 64)
    print("精密命令行计算器（基于 Decimal，输入 help 查看帮助，quit 退出）")
    print("=" * 64)

    history: list[str] = []
    step_index = 0

    while True:
        # 1. 获取输入（兼容回放模式与真实键盘输入）
        if scripted_inputs is not None:
            if step_index >= len(scripted_inputs):
                break
            raw_line = scripted_inputs[step_index]
            step_index += 1
            print(f"\ncalc> {raw_line}")
        else:
            try:
                raw_line = input("\ncalc> ")
            except (KeyboardInterrupt, EOFError):
                print(f"\n检测到中断信号，已安全退出。本次共完成 {len(history)} 次有效计算。")
                break

        command = raw_line.strip().lower()

        # 2. 卫语句：空行直接跳过，进入下一轮循环
        if not command:
            continue

        # 3. 状态机控制指令
        if command in {"quit", "exit", "q"}:
            print(f"再见！本次会话共完成 {len(history)} 次有效计算。")
            break

        if command == "help":
            print("用法：<数字> <运算符> <数字>（例如：0.1 + 0.2），支持 + - * /")
            print("指令：help（帮助）| history（历史记录）| quit（退出）")
            continue

        if command == "history":
            if not history:
                print("暂无计算历史。")
            else:
                for idx, record in enumerate(history, start=1):
                    print(f"  {idx}. {record}")
            continue

        # 4. 正常业务计算
        ok, message = evaluate_expression(raw_line)
        if not ok:
            print(f"[校验拦截] {message}")
            continue

        history.append(message)
        print(f"[计算结果] {message}")


def main() -> None:
    if "--demo" in sys.argv:
        demo_commands = [
            "help",
            "",
            "0.1 + 0.2",
            "100 / 0",
            "10 ^ 2",
            "abc + 5",
            "199.90 * 3",
            "history",
            "quit",
        ]
        run_calculator(scripted_inputs=demo_commands)
    else:
        run_calculator()


if __name__ == "__main__":
    main()
```

先运行自动演示模式观摩全流程：

```powershell
python .\demos\M02\L02\cli_calculator_loop.py --demo
```

**预期终端输出**：

```text
================================================================
精密命令行计算器（基于 Decimal，输入 help 查看帮助，quit 退出）
================================================================

calc> help
用法：<数字> <运算符> <数字>（例如：0.1 + 0.2），支持 + - * /
指令：help（帮助）| history（历史记录）| quit（退出）

calc> 

calc> 0.1 + 0.2
[计算结果] 0.1 + 0.2 = 0.3

calc> 100 / 0
[校验拦截] 数学错误：除数不能为 0

calc> 10 ^ 2
[校验拦截] 不支持的运算符 '^'，当前仅支持：+ - * /

calc> abc + 5
[校验拦截] 数字解析失败：'abc' 或 '5' 不是合法数字

calc> 199.90 * 3
[计算结果] 199.90 * 3 = 599.70

calc> history
  1. 0.1 + 0.2 = 0.3
  2. 199.90 * 3 = 599.70

calc> quit
再见！本次会话共完成 2 次有效计算。
```

接着你可以不带 `--demo` 亲自体验交互模式（输入 `quit` 或按 `Ctrl + C` 随时退出）：

```powershell
python .\demos\M02\L02\cli_calculator_loop.py
```

> **代码细节顺手科普**：
> - **`scripted_inputs: list[str] | None = None`**：表示这个参数既可以传入字符串列表，也可以不传（默认取 `None`），竖线 `|` 表示“或”（`M02-L04` 与 `M02-L07` 详解）。
> - **`sys.argv`**：Python 用来获取**命令行参数**的列表。当你运行 `python .\demos\M02\L02\cli_calculator_loop.py --demo` 时，`sys.argv` 就是 `['.\\demos\\M02\\L02\\cli_calculator_loop.py', '--demo']`，所以 `"--demo" in sys.argv` 为 `True`。
> - **`raw_line.strip().split()`**：`.strip()` 去掉首尾多余空格/换行符；`.split()` 按空白字符把字符串切分成单词列表（例如 `"0.1 + 0.2"` 切成 `["0.1", "+", "0.2"]`）。

---

## 6. Windows 11 常见报错与排错指南（踩坑清单）

| 常见坑 / 报错现象 | 根因剖析 | 正确解法 |
| :--- | :--- | :--- |
| **坑 1：`IndentationError` 或 `TabError: inconsistent use of tabs and spaces`** | 在同一个代码块里混用了 `Tab` 键和空格，或者某一行多/少敲了一个空格。 | 在 VS Code 右下角确认缩进显示为 `Spaces: 4`；全选后右键 `Format Document`（或按 `Shift + Alt + F`）自动统一为 4 空格。 |
| **坑 2：`SyntaxError: invalid character '：' (U+FF1A)`** | 在 Windows 11 上开启了中文输入法，把 `if` 后面的英文冒号 `:` 敲成了中文全角冒号 `：`（或中文引号 `“”`）。 | 写代码时切换为英文半角输入法；VS Code 会用醒目的黄色框标出中文标点，一眼即可发现。 |
| **坑 3：一边遍历列表一边 `.remove()` 删除元素，结果漏删** | 列表元素被删后，后面的元素会整体往前挪一位，导致 `for` 循环的内部游标直接跳过紧挨着的下一个元素！ | **绝不在遍历原列表时原地增删元素**。改为构造新列表：`kept = [x for x in items if 保留条件]`。 |
| **坑 4：`input()` 读进来的数字做比较或相加时报错或拼接** | `input()` 返回的值**永远是字符串 `str`**！`"10" + "20"` 会得到 `"1020"`，`"9" > "10"` 按**字典序（像查英文字典一样逐个字符比大小，第一位 `'9'` 排在 `'1'` 后面）**居然是 `True`！ | 拿到 `input()` 后先做合法性校验，再显式转成 `int()` 或 `Decimal()`（如 Demo 3 所示）。 |
| **坑 5：不小心写出 `while True` 死循环卡死终端** | 循环里忘了写 `break` 或终止条件永远不变，终端光标一直闪或疯狂刷屏。 | 在 Windows PowerShell 中直接按 **`Ctrl + C`** 发送中断信号（触发 `KeyboardInterrupt`）即可强行终止程序，绝不用关掉整个终端窗口。 |
| **坑 6：把 `=`（赋值）和 `==`（判等）写混** | 写了 `if x = 5:` 导致 `SyntaxError: invalid syntax`。 | 牢记单等号 `=` 是“贴便利贴（赋值）”，双等号 `==` 才是“问两个值相不相等”。 |

---

## 7. 分层练习与自测验收闭环

### 基础巩固题

1. **真值与短路火眼金睛**：不运行代码，请先人肉推断下面 4 个表达式的结果，再用 `python -c` 验证：
   - `bool("False")`
   - `bool([0])`
   - `0 and (1 / 0)`
   - `"" or "guest"`
2. **手写 `for...else` 质数检测**：给定一个大于 1 的整数 `n`（例如 `29` 和 `35`），用 `for d in range(2, int(n ** 0.5) + 1):` 搭配 `break` 与 `else`，打印 `n` 是质数还是合数（如果是合数，顺带打印找到的第一个因子）。
3. **`enumerate` + `zip` 对账脚本**：给定两个列表 `order_ids = ["ORD-101", "ORD-102", "ORD-103"]` 和 `amounts = [Decimal("88.50"), Decimal("199.00"), Decimal("45.00")]`，用 `enumerate(zip(..., strict=True), start=1)` 打印出带序号的订单清单，并顺带跳过金额小于 `50` 元的订单（使用 `continue`）。

### 进阶思考与实战题

4. **卫语句重构实战**：把下面这段 4 层嵌套的“接口限流与鉴权检查”函数，用卫语句重构为最大嵌套深度为 1 层的扁平函数，并思考：**如果以后要加第 5 个校验（例如检查 IP 是否在黑名单），哪种结构改起来更安全？**
   ```python
   def can_call_api(user_logged_in: bool, is_banned: bool, quota_left: int, role: str) -> tuple[bool, str]:
       if user_logged_in:
           if not is_banned:
               if quota_left > 0:
                   if role in {"admin", "pro"}:
                       return True, "允许调用高级接口"
                   else:
                       return False, "权限不足：仅 pro/admin 可调用"
               else:
                   return False, "今日调用配额已用尽"
           else:
               return False, "账号已被封禁"
       else:
           return False, "请先登录"
   ```
5. **升级 Demo 3 计算器**：复制 `demos/M02/L02/cli_calculator_loop.py` 的思路，为它新增两项能力：
   - 支持 **`clear` 指令**：清空当前 `history` 列表并提示“历史已清空”；
   - 支持 **查表法替代 `if/elif` 四则运算分支**（提示：可思考或者预告查阅 Python 标准库 `operator` 模块的 `add/sub/mul/truediv`，思考为什么用字典映射函数比一长串 `elif` 更好扩展）。

<details>
<summary>点击展开参考答案与解析</summary>

1. **第 1 题解析**：
   - `bool("False")` → `True`（非空字符串一律为真，哪怕里面写的单词是 `"False"`！）。
   - `bool([0])` → `True`（列表里有 1 个元素，非空列表一律为真）。
   - `0 and (1 / 0)` → `0`（短路求值：左侧 `0` 为 Falsy，直接返回 `0`，右侧 `1 / 0` 根本不执行，不会报除零错）。
   - `"" or "guest"` → `"guest"`（左侧 `""` 为 Falsy，返回右侧默认值）。
   - PowerShell 验证命令：
     ```powershell
     python -c "print(bool('False'), bool([0]), 0 and (1 / 0), '' or 'guest')"
     ```
     预期输出：`True True 0 guest`

2. **第 2 题参考实现**：
   ```python
   for n in (29, 35):
       for d in range(2, int(n ** 0.5) + 1):
           if n % d == 0:
               print(f"{n} 是合数（可被 {d} 整除）")
               break
       else:
           print(f"{n} 是质数")
   ```

3. **第 3 题参考实现**：
   ```python
   from decimal import Decimal

   order_ids = ["ORD-101", "ORD-102", "ORD-103"]
   amounts = [Decimal("88.50"), Decimal("199.00"), Decimal("45.00")]

   for idx, (oid, amt) in enumerate(zip(order_ids, amounts, strict=True), start=1):
       if amt < Decimal("50"):
           continue
       print(f"{idx}. 订单 {oid} | 金额 {amt} 元")
   ```

4. **第 4 题参考重构**：
   ```python
   def can_call_api(user_logged_in: bool, is_banned: bool, quota_left: int, role: str) -> tuple[bool, str]:
       if not user_logged_in:
           return False, "请先登录"
       if is_banned:
           return False, "账号已被封禁"
       if quota_left <= 0:
           return False, "今日调用配额已用尽"
       if role not in {"admin", "pro"}:
           return False, "权限不足：仅 pro/admin 可调用"
       return True, "允许调用高级接口"
   ```
   **架构思考**：使用卫语句后，新增“IP 黑名单检查”只需在合适顺序插入 2 行 `if ip_blocked: return False, ...`，无需挪动任何已有代码的缩进，Git Diff 只有干净的 `+2` 行，极大降低代码评审（Code Review）成本和改错缩进的风险。

5. **第 5 题核心片段提示**：
   ```python
   import operator

   OP_FUNCS = {
       "+": operator.add,
       "-": operator.sub,
       "*": operator.mul,
       "/": operator.truediv,
   }
   # 计算阶段可直接替换为：result = OP_FUNCS[operator_symbol](left, right)
   # 状态机循环中新增：
   # if command == "clear":
   #     history.clear()
   #     print("计算历史已清空。")
   #     continue
   ```
   （这就是把“函数当作一等公民放进字典查表”的进阶威力，我们将在 `M02-L04` 深入拆解！）

</details>

---

### 自测验收清单（Definition of Done）

完成以下全部 4 项勾选，即可进入下一节 `M02-L03`（四大容器数据结构与时间复杂度直觉）：

- [ ] 我已在本地成功跑通 `refactor_nesting.py`、`loop_idioms_lab.py` 和 `cli_calculator_loop.py --demo`，并亲自体验了计算器的交互模式。
- [ ] 我能脱口说出“为什么判断字段缺失必须用 `is None` 而不能用 `if not x:`”，并能举出 `stock = 0` 的反例。
- [ ] 我能用自己的话解释 `for...else` 中 `else` 的真正触发条件（没有被 `break` 打断），以及 `zip(..., strict=True)` 的防坑价值。
- [ ] 我能独立将任意 4 层嵌套的 `if/else` 业务函数，用“卫语句 + 查表法”拍平为单层缩进结构。
