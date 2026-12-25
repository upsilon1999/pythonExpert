# M02-L04｜函数与作用域：模块化思维的起点

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 4 / 7 单元）  
> **前置依赖**：`M02-L03`（已掌握四大容器数据结构、`O(1)`/`O(n)` 性能直觉与浅拷贝/深拷贝）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L04/params_and_first_class.py`（L1/L2 Demo 1：参数传递全景、`*` 仅限关键字参数、`*args`/`**kwargs` 收集与解包、一等函数策略表与 `lambda` 合理边界）
> - `demos/M02/L04/mutable_default_trap.py`（L2 核心 Demo 2：可变默认参数 `def f(x=[])` 幽灵数据污染、`__defaults__` 实证、冻结时间戳坑与 `None` 哨兵标准修复）
> - `demos/M02/L04/legb_scope_lab.py`（L2 核心 Demo 3：LEGB 四层作用域查找链、`UnboundLocalError` 破案现场、`global`/`nonlocal` 对比与纯函数工业实践）

---

## 0. 本节学习导航与知识点难度分析

前三节你已经能用变量、分支循环和四大容器写出几十行的小脚本了。但如果一个电商后端系统有 50,000 行代码，总不能全写在一个从头跑到尾的脚本里——那样的代码一旦改错一行，整个系统都会雪崩，也根本没法多人协作。

把大问题拆成一块块**输入明确、职责单一、可重复调用的“乐高积木”**，这就是**模块化编程（Modular Programming，将复杂程序拆解为相互独立、各司其职的小模块来组装和维护的工程方法）**，而**函数（Function，把一段可复用的逻辑打包并起个名字，通过输入参数产出结果的最小积木单元）**正是模块化思维的起点。

但 Python 的函数远不只是“封装几行代码”这么简单。几乎每一个 Python 初学者甚至有 1~2 年经验的开发者，都在下面三个暗坑里摔过跟头：
1. **幽灵数据污染**：写了 `def add_item(x, cart=[]):`，测试一次完全正常，上线后用户 B 的购物车里竟莫名其妙出现了用户 A 的商品！
2. **离奇的 `UnboundLocalError`**：明明在文件顶部定义了全局变量 `count = 0`，函数里先读它再给它加 1，结果在“读取”那一行就直接报错说“局部变量未赋值”！
3. **满屏 `global` 与乱写 `lambda`**：函数偷偷读写外部全局变量，导致代码像一团纠缠的耳机线，改一处炸三处，单元测试根本没法写。

今天这节课，我们不仅要把函数的参数系统与作用域规则一次讲透，更要帮你建立资深后端工程师的**纯函数思维**与**一等函数抽象能力**——这是你后面学装饰器（`M03-L02`）、`pytest` 测试（`M02-L07`）与 FastAPI 路由依赖注入（`M05-L02`）的直接地基。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 参数传递（位置/关键字/默认/`*`/`*args`/`**kwargs`）与解包 | `L1` | ① 分不清**形参（定义时的占位名）**与**实参（调用时传入的真实值）**；② 看到 `*args`、`**kwargs` 以为 `args` 和 `kwargs` 是 Python 语法关键字（其实星号 `*` / `**` 才是语法，名字可以随便起）；③ 分不清“定义函数时的 `*`（打包收集）”与“调用函数时的 `*`（解包展开）”。 |
| **L2 难点 1：可变默认参数陷阱（`def f(x=[])`）** | `L2` | 0 基础直觉会以为“每次调用函数时，Python 都会重新执行一次 `cart=[]` 造一个新空列表”；实际上默认参数是在 **`def` 语句定义函数的那一瞬间**求值并存进函数对象里的，后续每次调用如果不传参，都会复用同一个对象！ |
| **L2 难点 2：LEGB 作用域规则与 `global`/`nonlocal`** | `L2` | ① 不理解为什么函数里能“读”全局变量，但一加一行赋值语句，连前面那行“读”都会炸出 `UnboundLocalError`；② 把变量命名为 `list`、`dict`、`len` 无意中遮蔽了内置函数，导致后面报莫名其妙的 `TypeError`；③ 滥用 `global` 修改全局状态，埋下难以排查的副作用。 |
| **L2 难点 3：一等函数与 `lambda` 合理边界** | `L2` | ① 习惯把函数当成“动作指令”，一时难以接受“函数本身也是一个可以装进变量、塞进字典的普通数据对象”；② 容易混淆 `fn`（函数对象本身）和 `fn()`（立刻执行函数并拿返回值）；③ 刚学会 `lambda` 就觉得很酷，把复杂逻辑硬塞进一行 `lambda`，导致代码可读性灾难。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1：参数全景、解包与一等函数策略表** | **快递填单与遥控器按键**：按顺序填单容易填错格（位置参数），写明字段名才保险（仅限关键字参数 `*`）；把“不同电器的遥控器”贴上标签放进收纳盒，按需取出再按下开关（一等函数存字典）。 | `demos/M02/L04/params_and_first_class.py` | 违规按位置传 `amount` 直接被 `TypeError` 拦截；`*targets` 收集为 `tuple`，`**metadata` 收集为 `dict`；打印 `fn_ref` 看到 `<function ...>`，通过字典按名称动态分发折扣策略。 | 参数签名契约防错机制；Python 中“函数是一等对象（`function` 类实例）”的运行时模型；`lambda` 仅作轻量回调的工程边界。 |
| **Demo 2（核心 L2）：可变默认参数 `def f(x=[])` 幽灵污染** | **超市门口的唯一公用购物车**：你以为每次进店系统都会新推一辆空车，其实超市开业那天（执行 `def`）只在门口放了一辆公用车，不自带篮子的人全往同一辆车里扔东西。 | `demos/M02/L04/mutable_default_trap.py` | 连续 3 次独立调用 `add_to_cart_buggy`，3 位用户的返回列表 `id()` 完全相同，且 `__defaults__` 里的列表从 `[]` 一路膨胀到 3 件商品；改用 `None` 哨兵后每次 `id()` 独立、`__defaults__` 恒为 `(None,)`。 | `def` 是可执行语句，默认参数表达式只在**定义期求值一次**并保存在函数对象的 `__defaults__` 元组中；可变对象会被所有调用共享。 |
| **Demo 3（核心 L2）：LEGB 作用域链与 `UnboundLocalError` 破案** | **四层找钥匙规则**：先摸自己口袋（Local）→ 再翻书桌抽屉（Enclosing）→ 再看客厅玄关（Global）→ 最后找物业备用箱（Built-in）；但只要你在口袋贴了“钥匙归我管”的标签（函数内有赋值），放进去前去摸就会直接抓空报错。 | `demos/M02/L04/legb_scope_lab.py` | 依次命中 L/E/G/B 四层；`buggy_increment` 在第一行读取时就抛出 `UnboundLocalError`；对比 `global`/`nonlocal` 与纯函数 `calc_order_total`。 | Python 在**编译期（Compile Time）**静态决定函数内每个变量名的归属作用域；纯函数消除隐蔽副作用的工程价值。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **写出防呆函数签名**：熟练运用位置参数、关键字参数、`*` 强制关键字参数、`*args`/`**kwargs` 与容器解包，避免调用方传反参数。
2. **彻底免疫可变默认参数 Bug**：能看着 `f.__defaults__` 解释为什么 `def f(x=[])` 和 `def f(t=datetime.now())` 是线上事故高发区，并肌肉记忆般地使用 `None` 哨兵模式。
3. **秒懂作用域报错**：遇到 `UnboundLocalError` 一眼定位根因，能准确说出 LEGB 查找顺序以及 `global` / `nonlocal` 的区别与克制原则。
4. **运用一等函数与纯函数思维**：能用“函数字典（策略表）”替代冗长的 `if/elif` 分支，合理使用 `lambda` 配合 `sorted()`，并能把依赖全局状态的耦合代码重构为职责单一、易测试的纯函数。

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

## 2. 函数基础与参数传递全景（L1）

### 2.1 函数的解剖图：签名、形参、实参与返回值

先看一个标准、规范的 Python 函数定义：

```python
from decimal import Decimal


def calc_discount(price: Decimal, rate: Decimal = Decimal("0.90")) -> Decimal:
    """按折扣率计算折后价。"""
    return (price * rate).quantize(Decimal("0.01"))
```

把这短短 4 行里的核心术语彻底对齐，绝不留模糊地带：
- **函数签名（Function Signature，函数的“对外接口说明书”，包含函数名、参数列表及可选的类型注解）**：即 `def calc_discount(price: Decimal, rate: Decimal = Decimal("0.90")) -> Decimal:` 这一行。
- **形参（Parameter，定义函数时写在括号里的占位变量名）**：上面例子中的 `price` 和 `rate`。
- **实参（Argument，真正调用函数时传进去的具体数据值）**：例如 `calc_discount(Decimal("100.00"))` 中的 `Decimal("100.00")`。
- **返回值（Return Value，函数执行完毕通过 `return` 交还给调用方的结果）**：如果一个函数里**没写 `return`**，或者只写了光秃秃的 `return`，Python 会默认返回 `None`（空值）；相应地，类型注解里用 `-> None` 表示“该函数只执行动作，不返回业务数据”。

> **新手常见误区：`print()` 不是 `return`！**  
> `print()` 只是把文字印在终端屏幕上给**人**看，它并不会把结果交回给**代码**。如果你在一个计算函数里只写了 `print(result)` 而忘了 `return result`，调用方拿到的将是 `None`，后面继续做加减就会直接报 `TypeError`！

### 2.2 参数形态全景与工业防错技巧

Python 的参数传递非常灵活，但定义函数时必须遵守从左到右的**语法顺序规则**：

```text
仅限位置参数(/)  ->  普通位置/关键字参数  ->  默认参数  ->  *args（或单独的 *）  ->  仅限关键字参数  ->  **kwargs
```

逐个拆解最常用的核心形态：

1. **位置参数（Positional Argument，按从左到右的顺序一一对号入座传值）**：
   - 如 `transfer("alice", "bob")`，第 1 个值给 `from_user`，第 2 个值给 `to_user`。
   - 进阶补充：如果你在参数列表里放一个斜杠 `/`，写在 **`/` 之前**的参数称为**仅限位置参数（Positional-Only Argument，只能按位置传、不能写成 `参数名=值`）**，常用于标准库或底层 API，避免未来改形参名破坏调用方。
2. **关键字参数（Keyword Argument，调用时明确写出 `参数名=值`，顺序可以打乱）**：
   - 如 `transfer(to_user="bob", from_user="alice")`，可读性极高。
   - **铁律**：调用时，所有位置参数必须写在关键字参数**前面**，否则报 `SyntaxError`。
3. **默认参数（Default Argument，定义时通过 `= 默认值` 预先给定兜底值，调用方不传时自动生效）**：
   - 如 `currency: str = "CNY"`。
   - **铁律**：在普通位置参数区，带默认值的形参必须写在无默认值的形参**后面**，否则报 `SyntaxError: parameter without a default follows parameter with a default`。
4. **仅限关键字参数（Keyword-Only Argument，写在参数列表里一个孤零零的 `*` 之后，强制调用方必须写 `参数名=值`）**：
   - **资深后端极力推荐的防呆利器！** 想象一个金融转账函数 `transfer_money(from_user, to_user, *, amount, currency="CNY")`：如果有人手滑写成 `transfer_money("alice", "bob", Decimal("100"))` 而没写 `amount=`，Python 会立刻报错拦截，绝不让你把金额、费率、开关布尔值传错位置！
5. **`*args`（可变位置参数，把调用方多传的位置参数统一“打包”成一个 `tuple` 元组）**：
   - 注意：**星号 `*` 才是语法，后面的名字叫什么都可以**（习惯上叫 `args`，也可以叫 `*targets`、`*order_ids`）。
6. **`**kwargs`（可变关键字参数，把调用方多传的 `key=value` 参数统一“打包”成一个 `dict` 字典）**：
   - 同样，**双星号 `**` 才是语法**，名字习惯叫 `kwargs`，也可以叫 `**metadata`、`**options`。

> **区分“定义时打包”与“调用时解包”**：
> - 写在 **`def foo(*items, **meta):`**（函数定义处）→ **打包收集**（把零散实参收进元组/字典）；
> - 写在 **`foo(*my_list, **my_dict)`**（函数调用处）→ **解包展开**（把现有列表拆成位置实参、把现有字典拆成关键字实参传给函数）。

### 2.3 一等函数（First-Class Function）与 `lambda` 的合理边界（L2）

在 Python 里，有一个极其优雅的核心设计：**函数是一等公民（First-Class Function，函数和整数、字符串、字典一样，都是普通的运行时对象）**。这意味着函数可以：
1. **赋值给变量**：`fn = discount_vip`（注意：**没有括号**！贴的是函数本身的便利贴，不会执行它）；
2. **放进容器（列表/字典）**：例如用字典建一张“策略路由表”，按会员等级直接取出对应的计算函数，彻底消灭 10 层 `if/elif`；
3. **作为参数传给另一个函数**：接收函数作为参数（或返回一个函数）的函数，称为**高阶函数（Higher-Order Function，以函数为输入或输出的函数）**，例如内置的 `sorted(orders, key=...)`；
4. **作为返回值返回**：这就是下一阶段 `M03-L02` 闭包与装饰器的直接基础！

而 **`lambda` 匿名函数（Lambda Expression，用单行表达式快速定义、没有正式名字的微型函数）**，语法为：

```python
lambda 参数1, 参数2: 单个返回值表达式
```

**工业界关于 `lambda` 的铁律（合理边界）**：
- ✅ **最佳舞台**：作为 `sorted()`、`min()`、`max()` 的 `key=` 简短提取器，例如 `sorted(orders, key=lambda o: o["amount"])`——用完即扔，不值得专门起名。
- ❌ **严禁滥用**：
  1. **不要把 `lambda` 赋值给变量**（如 `f = lambda x: x + 1`）——`ruff` 与 **PEP 8（Python 官方代码风格规范）** 会直接警告！要起名字就老老实实用 `def`，报错堆栈里还能显示清晰的函数名，而不是令人头大的 `<lambda>`；
  2. **不要把复杂分支、多层嵌套硬塞进 `lambda`**——超过 1 行或需要读超过 3 秒才能看懂的逻辑，一律拆成具名 `def` 函数。

### 2.4 Demo 1 实战：参数传递全景、解包与一等函数策略表

查看配套脚本 `demos/M02/L04/params_and_first_class.py` 完整源码：

```python
# 文件路径：demos/M02/L04/params_and_first_class.py
"""
M02-L04 Demo 1：参数传递全景、解包与一等函数 / lambda 边界

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\params_and_first_class.py
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：位置参数、关键字参数、默认值与仅限关键字参数（*）
# ---------------------------------------------------------------------------
def transfer_money(
    from_user: str,
    to_user: str,
    *,
    amount: Decimal,
    currency: str = "CNY",
    remark: str = "",
) -> dict[str, str]:
    """
    演示“*”之后的仅限关键字参数（Keyword-Only Arguments）：
    调用方必须显式写出 amount=...，彻底杜绝把金额、币种、备注传反的线上事故。
    """
    return {
        "from": from_user,
        "to": to_user,
        "amount": f"{amount:.2f} {currency}",
        "remark": remark or "(无备注)",
    }


def demo_parameters_and_keyword_only() -> None:
    section("实验 1：位置/关键字参数与 '*' 强制关键字防传反")

    # 正确调用：前两个按位置传，'*' 之后必须按关键字传
    receipt = transfer_money(
        "alice",
        "bob",
        amount=Decimal("199.50"),
        remark="聚餐AA",
    )
    print("正常转账回执:", receipt)

    # 故意把 amount 当成位置参数传入，验证 Python 会直接拦截
    try:
        transfer_money("alice", "bob", Decimal("199.50"))  # type: ignore[misc]
    except TypeError as err:
        print("违规按位置传 amount 被拦截:", repr(err))


# ---------------------------------------------------------------------------
# 实验 2：*args / **kwargs 打包收集 与 调用时解包
# ---------------------------------------------------------------------------
def build_audit_log(action: str, *targets: str, **metadata: object) -> dict[str, object]:
    """
    *targets 把多余的位置参数打包成一个 tuple（元组）；
    **metadata 把多余的关键字参数打包成一个 dict（字典）。
    """
    return {
        "action": action,
        "targets": targets,
        "targets_type": type(targets).__name__,
        "metadata": metadata,
        "metadata_type": type(metadata).__name__,
    }


def demo_args_kwargs_and_unpacking() -> None:
    section("实验 2：*args / **kwargs 收集与解包转发")

    # 1) 直接传入不定数量参数
    log1 = build_audit_log(
        "DELETE_ORDERS",
        "ORD-1001",
        "ORD-1002",
        "ORD-1003",
        operator="admin_01",
        ip="10.0.0.12",
    )
    print("打包收集结果:", log1)
    assert log1["targets"] == ("ORD-1001", "ORD-1002", "ORD-1003")
    assert log1["targets_type"] == "tuple"
    assert log1["metadata_type"] == "dict"

    # 2) 调用时使用 * 与 ** 把现有容器解包展开传给函数
    order_ids = ["ORD-2001", "ORD-2002"]
    extra_context: dict[str, object] = {"operator": "ops_02", "reason": "timeout"}
    log2 = build_audit_log("CANCEL_ORDERS", *order_ids, **extra_context)
    print("容器解包传入:", log2)
    assert log2["targets"] == ("ORD-2001", "ORD-2002")
    assert log2["metadata"] == {"operator": "ops_02", "reason": "timeout"}


# ---------------------------------------------------------------------------
# 实验 3：一等函数（First-Class Function）与策略路由表
# ---------------------------------------------------------------------------
def discount_normal(price: Decimal) -> Decimal:
    return price


def discount_vip(price: Decimal) -> Decimal:
    return (price * Decimal("0.85")).quantize(Decimal("0.01"))


def discount_flash(price: Decimal) -> Decimal:
    return max(price - Decimal("30.00"), Decimal("0.00"))


# 函数本身就是普通对象：不加括号时是“函数对象引用”，可以直接存进字典！
DISCOUNT_STRATEGIES: dict[str, Callable[[Decimal], Decimal]] = {
    "normal": discount_normal,
    "vip": discount_vip,
    "flash": discount_flash,
}


def apply_pricing(
    price: Decimal,
    strategy_fn: Callable[[Decimal], Decimal],
) -> Decimal:
    """高阶函数：接收另一个函数作为参数并调用它。"""
    return strategy_fn(price)


def demo_first_class_functions() -> None:
    section("实验 3：一等函数——函数也是对象（策略路由表）")

    # 关键区别：discount_vip 是函数对象本身；discount_vip(Decimal("100")) 是调用后的返回值
    fn_ref = discount_vip
    print("函数对象本身:", fn_ref, "| 名称:", fn_ref.__name__, "| 类型:", type(fn_ref).__name__)
    print("调用函数对象:", fn_ref(Decimal("100.00")))

    raw_price = Decimal("200.00")
    for level in ("normal", "vip", "flash"):
        strategy = DISCOUNT_STRATEGIES[level]
        final_price = apply_pricing(raw_price, strategy)
        print(f"  策略={level:<6} -> 原价 {raw_price} -> 折后 {final_price}")

    assert apply_pricing(Decimal("200.00"), DISCOUNT_STRATEGIES["vip"]) == Decimal("170.00")
    assert apply_pricing(Decimal("200.00"), DISCOUNT_STRATEGIES["flash"]) == Decimal("170.00")


# ---------------------------------------------------------------------------
# 实验 4：lambda 匿名函数的最佳舞台与合理边界
# ---------------------------------------------------------------------------
def demo_lambda_boundary() -> None:
    section("实验 4：lambda 的最佳舞台（排序 key）与合理边界")

    orders = [
        {"order_id": "ORD-01", "amount": Decimal("89.00"), "priority": 2},
        {"order_id": "ORD-02", "amount": Decimal("450.00"), "priority": 1},
        {"order_id": "ORD-03", "amount": Decimal("120.00"), "priority": 1},
    ]

    # 合理用法：简短、一次性、无需复用的排序提取器
    by_amount_desc = sorted(orders, key=lambda o: o["amount"], reverse=True)
    print("按金额降序:", [(o["order_id"], str(o["amount"])) for o in by_amount_desc])

    # 多字段排序：先按 priority 升序，同优先级再按 amount 降序
    by_priority_then_amount = sorted(
        orders,
        key=lambda o: (o["priority"], -o["amount"]),
    )
    print(
        "按优先级升序 + 金额降序:",
        [(o["order_id"], o["priority"], str(o["amount"])) for o in by_priority_then_amount],
    )

    assert [o["order_id"] for o in by_amount_desc] == ["ORD-02", "ORD-03", "ORD-01"]
    assert [o["order_id"] for o in by_priority_then_amount] == ["ORD-02", "ORD-03", "ORD-01"]
    print("\n工程边界提示：超过 1 行或需要复用的逻辑，一律用 def 具名函数，绝不硬塞 lambda！")


if __name__ == "__main__":
    demo_parameters_and_keyword_only()
    demo_args_kwargs_and_unpacking()
    demo_first_class_functions()
    demo_lambda_boundary()
    print("\n[OK] Demo 1 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M02\L04\params_and_first_class.py
```

**预期终端输出**（其中 `0x00000221...` 内存地址会随每次运行变化）：

```text
==================================================================
  实验 1：位置/关键字参数与 '*' 强制关键字防传反
==================================================================
正常转账回执: {'from': 'alice', 'to': 'bob', 'amount': '199.50 CNY', 'remark': '聚餐AA'}
违规按位置传 amount 被拦截: TypeError('transfer_money() takes 2 positional arguments but 3 were given')

==================================================================
  实验 2：*args / **kwargs 收集与解包转发
==================================================================
打包收集结果: {'action': 'DELETE_ORDERS', 'targets': ('ORD-1001', 'ORD-1002', 'ORD-1003'), 'targets_type': 'tuple', 'metadata': {'operator': 'admin_01', 'ip': '10.0.0.12'}, 'metadata_type': 'dict'}
容器解包传入: {'action': 'CANCEL_ORDERS', 'targets': ('ORD-2001', 'ORD-2002'), 'targets_type': 'tuple', 'metadata': {'operator': 'ops_02', 'reason': 'timeout'}, 'metadata_type': 'dict'}

==================================================================
  实验 3：一等函数——函数也是对象（策略路由表）
==================================================================
函数对象本身: <function discount_vip at 0x0000022172EE10C0> | 名称: discount_vip | 类型: function
调用函数对象: 85.00
  策略=normal -> 原价 200.00 -> 折后 200.00
  策略=vip    -> 原价 200.00 -> 折后 170.00
  策略=flash  -> 原价 200.00 -> 折后 170.00

==================================================================
  实验 4：lambda 的最佳舞台（排序 key）与合理边界
==================================================================
按金额降序: [('ORD-02', '450.00'), ('ORD-03', '120.00'), ('ORD-01', '89.00')]
按优先级升序 + 金额降序: [('ORD-02', 1, '450.00'), ('ORD-03', 1, '120.00'), ('ORD-01', 2, '89.00')]

工程边界提示：超过 1 行或需要复用的逻辑，一律用 def 具名函数，绝不硬塞 lambda！

[OK] Demo 1 全部实验与断言通过！
```

> **代码细节顺手科普（拒绝黑盒）**：
> 1. **`from __future__ import annotations`**：这是 Python 的未来特性导入，作用是让解释器推迟解析类型注解，使代码更稳定兼容现代简洁写法（如 `list[str] | None`），工程脚本中常放在文件最顶部。
> 2. **`Callable[[Decimal], Decimal]`**：这是 Python 的类型注解，意思是“一个可调用的函数对象，它接收 1 个 `Decimal` 参数，并返回一个 `Decimal` 结果”（将在 `M02-L07` 完整系统学习）。
> 3. **`# type: ignore[misc]`**：这是给静态类型检查工具 `mypy` 看的豁免注释（因为我们故意写了错误传参来演示拦截），Python 运行时会完全忽略注释。
> 4. **格式说明符与兜底表达式**：`f"{amount:.2f}"` 表示保留两位小数；`f"{level:<6}"` 表示左对齐并占 6 个字符宽度（让终端表格对齐）；`remark or "(无备注)"` 利用了空字符串 `""` 为假值（Falsy）的特性，当 `remark` 为空时自动兜底成 `"(无备注)"`。
> 5. **`quantize(Decimal("0.01"))`**：`Decimal` 对象的四舍五入方法，把金额精确规整到小数点后两位（分）。
> 6. **多字段排序小技巧 `key=lambda o: (o["priority"], -o["amount"])`**：Python 比较元组时会先比第 1 个元素，相等再比第 2 个元素；对数字取负号 `-o["amount"]` 就能在不改变 `priority` 升序的前提下，单独让 `amount` 按降序排列！

---

## 3. 核心难点 1：可变默认参数陷阱（L2）

这是 Python 面试和线上 Bug 排行榜里常年稳居 Top 3 的经典大坑。

### 3.1 生活类比：超市门口的“唯一公用购物车”

假设你在写一个电商加购函数：

```python
def add_to_cart_buggy(item: str, cart: list[str] = []) -> list[str]:
    cart.append(item)
    return cart
```

**0 基础最容易产生的错觉**：以为“每次调用 `add_to_cart_buggy("机械键盘")` 且没传 `cart` 时，Python 都会现造一个全新的空列表 `[]`”。

**真实发生的底层过程**：
在 Python 中，**`def` 是一条在模块加载时就会执行的可执行语句**。当 Python 解释器执行到 `def add_to_cart_buggy(...):` 这一行时，它会：
1. 在内存里创建一个 `function` 函数对象；
2. **立刻计算默认参数表达式 `[]`**，造出**唯一一个**空列表对象，把它存进这个函数对象的 **`__defaults__` 属性（一个保存该函数所有默认参数值的元组）**里！

以后不管你调用 3 次还是 300 万次这个函数，只要你不传 `cart`，Python 就会把 `__defaults__` 里那辆**唯一的公用购物车**递给你——Alice 放进键盘，Bob 拿到手发现里面已经有键盘，放进耳机后 Charlie 拿到手里面既有键盘又有耳机！

```mermaid
flowchart TD
    DEF["模块加载执行 def 时（仅执行 1 次）"] --> FN["创建函数对象 add_to_cart_buggy"]
    FN --> DEFAULTS["__defaults__ = ( 指向唯一列表对象 L0 , )"]
    L0["内存地址相同的唯一 list 对象 L0"]
    DEFAULTS --> L0

    C1["第 1 次调用 Alice：append('机械键盘')"] --> L0
    C2["第 2 次调用 Bob：append('降噪耳机')"] --> L0
    C3["第 3 次调用 Charlie：append('人体工学椅')"] --> L0
```

> **举一反三（更隐蔽的同类坑）**：  
> 凡是默认参数里写了**可变容器**（`[]`、`{}`、`set()`），或者写了**动态求值的函数调用**（如 `created_at: str = datetime.now().strftime(...)`），都会掉进同一个坑！后者会让所有订单的创建时间全部“冻结”在服务器启动的那一秒！

### 3.2 工业界唯一标准解法：`None` 哨兵模式（Sentinel Pattern）

**哨兵值（Sentinel Value，用来代表“调用方没有传参”这一信号的特殊占位值，在 Python 中最常用不可变的 `None`）**。

标准写法（请形成肌肉记忆）：

```python
def add_to_cart_safe(item: str, cart: list[str] | None = None) -> list[str]:
    if cart is None:
        cart = []  # 这行在函数体内部，每次调用都会创建一个全新的独立列表！
    cart.append(item)
    return cart
```

为什么这样就 100% 安全？
- `__defaults__` 里存的永远是全局唯一、不可变的空值对象 `(None,)`（在 Python 中 `None` 被称为**单例（Singleton，整个程序生命周期里内存中只存在唯一一份的对象）**）；
- `cart = []` 位于**函数体内部**，只有在**每次调用函数时**才会执行，保证每位用户拿到的都是全新内存地址的独立列表！

### 3.3 Demo 2 实战：幽灵数据污染实证与 `None` 哨兵修复

查看配套脚本 `demos/M02/L04/mutable_default_trap.py` 完整源码：

```python
# 文件路径：demos/M02/L04/mutable_default_trap.py
"""
M02-L04 Demo 2（核心 L2）：可变默认参数陷阱（def f(x=[]) 幽灵数据污染）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\mutable_default_trap.py
"""

from __future__ import annotations

import time
from datetime import datetime


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1（反面教材）：在默认参数里直接写可变容器 []
# ---------------------------------------------------------------------------
def add_to_cart_buggy(item: str, cart: list[str] = []) -> list[str]:  # noqa: B006
    """危险写法：默认参数 [] 在 def 定义时只创建一次，所有不传 cart 的调用共享它！"""
    cart.append(item)
    return cart


def demo_mutable_default_disaster() -> None:
    section("实验 1（事故复现）：三个独立用户竟然共用同一辆购物车")

    print("调用前 __defaults__:", add_to_cart_buggy.__defaults__)

    alice_cart = add_to_cart_buggy("机械键盘")
    print(
        f"第 1 次调用（Alice）: 返回={alice_cart}, "
        f"id={id(alice_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    bob_cart = add_to_cart_buggy("降噪耳机")
    print(
        f"第 2 次调用（Bob）  : 返回={bob_cart}, "
        f"id={id(bob_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    charlie_cart = add_to_cart_buggy("人体工学椅")
    print(
        f"第 3 次调用（Charlie）: 返回={charlie_cart}, "
        f"id={id(charlie_cart)}, __defaults__={add_to_cart_buggy.__defaults__}"
    )

    # 铁证：三位用户的购物车引用的是内存里同一个 list 对象！
    assert alice_cart is bob_cart is charlie_cart
    assert len(alice_cart) == 3
    print("事故结论：alice_cart is bob_cart is charlie_cart =", alice_cart is bob_cart is charlie_cart)


# ---------------------------------------------------------------------------
# 实验 2（更隐蔽的同类坑）：默认参数写函数调用，时间永远“冻结”在定义那一刻
# ---------------------------------------------------------------------------
def create_event_buggy(
    name: str,
    created_at: str = datetime.now().strftime("%H:%M:%S.%f"),
) -> dict[str, str]:
    """危险写法：datetime.now() 只在模块加载执行 def 时算了一次，后续永远不变！"""
    return {"name": name, "created_at": created_at}


def demo_frozen_timestamp_trap() -> None:
    section("实验 2（隐蔽同类坑）：默认时间戳被永远冻结在 def 执行瞬间")

    e1 = create_event_buggy("user_login")
    time.sleep(0.05)  # 故意等待 50 毫秒
    e2 = create_event_buggy("user_logout")

    print("事件 1:", e1)
    print("事件 2:", e2)
    print("两次间隔 50ms，时间戳居然完全相同:", e1["created_at"] == e2["created_at"])
    assert e1["created_at"] == e2["created_at"]


# ---------------------------------------------------------------------------
# 实验 3（工业标准解法）：None 哨兵模式（Sentinel Pattern）
# ---------------------------------------------------------------------------
def add_to_cart_safe(item: str, cart: list[str] | None = None) -> list[str]:
    """正确写法：默认值用不可变的 None，每次调用时按需创建全新列表。"""
    if cart is None:
        cart = []
    cart.append(item)
    return cart


def create_event_safe(name: str, created_at: str | None = None) -> dict[str, str]:
    """正确写法：未传入时间时，在函数体内部（每次调用期）实时获取当前时间。"""
    if created_at is None:
        created_at = datetime.now().strftime("%H:%M:%S.%f")
    return {"name": name, "created_at": created_at}


def demo_none_sentinel_fix() -> None:
    section("实验 3（标准修复）：None 哨兵模式彻底隔离每次调用")

    alice_cart = add_to_cart_safe("机械键盘")
    bob_cart = add_to_cart_safe("降噪耳机")
    charlie_cart = add_to_cart_safe("人体工学椅")

    print(f"Alice   : {alice_cart}, id={id(alice_cart)}")
    print(f"Bob     : {bob_cart}, id={id(bob_cart)}")
    print(f"Charlie : {charlie_cart}, id={id(charlie_cart)}")
    print("调用后 __defaults__ 始终干净:", add_to_cart_safe.__defaults__)

    assert alice_cart == ["机械键盘"]
    assert bob_cart == ["降噪耳机"]
    assert charlie_cart == ["人体工学椅"]
    assert alice_cart is not bob_cart and bob_cart is not charlie_cart
    assert add_to_cart_safe.__defaults__ == (None,)

    # 同时验证时间戳修复版
    e1 = create_event_safe("user_login")
    time.sleep(0.05)
    e2 = create_event_safe("user_logout")
    print("修复后事件 1:", e1)
    print("修复后事件 2:", e2)
    assert e1["created_at"] != e2["created_at"]


if __name__ == "__main__":
    demo_mutable_default_disaster()
    demo_frozen_timestamp_trap()
    demo_none_sentinel_fix()
    print("\n[OK] Demo 2 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M02\L04\mutable_default_trap.py
```

**预期终端输出**（`id` 数字和具体时间随你的电脑实时变化，请紧盯实验 1 的三个 `id` 完全相同，以及实验 3 的三个 `id` 互不相同）：

```text
==================================================================
  实验 1（事故复现）：三个独立用户竟然共用同一辆购物车
==================================================================
调用前 __defaults__: ([],)
第 1 次调用（Alice）: 返回=['机械键盘'], id=1461334242048, __defaults__=(['机械键盘'],)
第 2 次调用（Bob）  : 返回=['机械键盘', '降噪耳机'], id=1461334242048, __defaults__=(['机械键盘', '降噪耳机'],)
第 3 次调用（Charlie）: 返回=['机械键盘', '降噪耳机', '人体工学椅'], id=1461334242048, __defaults__=(['机械键盘', '降噪耳机', '人体工学椅'],)
事故结论：alice_cart is bob_cart is charlie_cart = True

==================================================================
  实验 2（隐蔽同类坑）：默认时间戳被永远冻结在 def 执行瞬间
==================================================================
事件 1: {'name': 'user_login', 'created_at': '23:31:15.645520'}
事件 2: {'name': 'user_logout', 'created_at': '23:31:15.645520'}
两次间隔 50ms，时间戳居然完全相同: True

==================================================================
  实验 3（标准修复）：None 哨兵模式彻底隔离每次调用
==================================================================
Alice   : ['机械键盘'], id=1461335181760
Bob     : ['降噪耳机'], id=1461335180416
Charlie : ['人体工学椅'], id=1461335193728
调用后 __defaults__ 始终干净: (None,)
修复后事件 1: {'name': 'user_login', 'created_at': '23:31:15.697714'}
修复后事件 2: {'name': 'user_logout', 'created_at': '23:31:15.748506'}

[OK] Demo 2 全部实验与断言通过！
```

> **代码细节顺手科普**：
> 1. **`# noqa: B006`**：`noqa` 是 "No Quality Assurance" 的缩写，告诉代码检查工具 `ruff`（`M02-L07` 会学）：“这行违反了 `B006`（禁止可变默认参数）规则，是我故意写的反面教材，请放行”。这也侧面说明：**工业级代码检查器会自动帮你抓出这个 Bug！**
> 2. **`datetime.now().strftime("%H:%M:%S.%f")`**：获取当前系统时间并格式化为 `时:分:秒.微秒` 字符串；`time.sleep(0.05)` 让程序暂停 0.05 秒（50 毫秒）。
> 3. **为什么写 `if cart is None:` 而不是 `if not cart:`？** 细心思考！如果调用方**特意传了一个空列表** `existing = []; add_to_cart_safe("键盘", existing)`，期望你往 `existing` 里追加商品：若你写了 `if not cart:`，空列表会被当成假值（Falsy），导致你新建了别的列表而没修改调用方的 `existing`！因此判断 `None` 永远用 **`is None`**！

---

## 4. 核心难点 2：LEGB 作用域规则与 `global` / `nonlocal`（L2）

### 4.1 什么是作用域与 LEGB 查找链？

**作用域（Scope，一个变量名在代码哪些区域“可见、能被找到”的有效范围）**，背后依托于**命名空间（Namespace，把“变量名”映射到“内存对象”的内部字典）**。

当你在函数里写下一个变量名（例如 `len`、`ENV_LABEL`、`count`）并尝试读取它时，Python 会严格按照 **LEGB** 四个字母的顺序，由内向外逐层寻找：

```mermaid
flowchart LR
    L["1. L - Local\n当前函数内部"] -->|找不到| E["2. E - Enclosing\n外层嵌套函数（若有）"]
    E -->|找不到| G["3. G - Global\n当前 .py 文件顶层"]
    G -->|找不到| B["4. B - Built-in\nPython 内置命名空间\n(len / print / list 等)"]
    B -->|还找不到| ERR["抛出 NameError"]
```

- **就近原则与遮蔽（Shadowing，内层作用域定义了和外层同名的变量，导致在内层只能看到自己的那份，把外层“挡住”了）**：
  - 函数内给同名变量赋值，**不会修改外层全局变量**，而只是在自己口袋里新建了一张同名便利贴。
  - **高危警告**：千万不要把自己的变量命名为 `list`、`dict`、`str`、`id`、`len`、`type`！它们都是 **B（Built-in）** 层的内置名字。如果你写了 `list = [1, 2, 3]`，你在 G/L 层遮蔽了内置的 `list`，后面再调用 `list((4, 5))` 时就会炸出 `TypeError: 'list' object is not callable`！

### 4.2 破案现场：为什么会触发 `UnboundLocalError`？

看下面这段看似无害的代码：

```python
global_request_count = 0

def buggy_increment() -> int:
    current = global_request_count  # 第 1 行：我只是想读一下全局变量啊！
    global_request_count = current + 1  # 第 2 行：再给它加 1
    return global_request_count
```

新手通常会困惑：“第 1 行读全局变量 `0`，第 2 行再新建局部变量 `1`，不是挺合理的吗？为什么第 1 行就直接报错了？”

**底层真相（关键认知跃迁）**：
Python 并不是运行到第 1 行才猜 `global_request_count` 属于哪一层！在函数**真正执行之前**的**编译期（Compile Time，Python 把 `.py` 源码翻译成内部字节码的准备阶段）**，编译器会扫描整个函数体：
- 只要它发现函数体**任何一行**对 `global_request_count` 做了赋值绑定（`=`、`+=`、`for x in ...`、`import ...` 等），就会把 `global_request_count` 在整个函数内**静态定性为局部变量（Local）**！
- 于是到了**运行期（Runtime，真正逐行执行函数代码时）**，执行到第 1 行读取 `global_request_count` 时，Python 直接去 Local 口袋里找，发现里面空空如也（第 2 行还没跑呢），立刻抛出 `UnboundLocalError`！

### 4.3 `global` vs `nonlocal` 与“纯函数”工程铁律

如果你**确实**需要在函数内部修改外层变量绑定，Python 提供了两个显式声明关键字：
- **`global x`**：告诉编译器“别把 `x` 当局部变量，我要直接读写当前 `.py` 模块顶层（G 层）的全局变量 `x`”。
- **`nonlocal x`**：用在嵌套函数里，告诉编译器“我要读写外层包裹函数（E 层）里的变量 `x`”（常用于小型状态机或**闭包（Closure，内层函数记住并随身携带外层函数变量的机制，将在 `M03-L02` 深入展开）**计数器）。

> **资深后端的忠告：把 `global` 当成“核按钮”，非必要绝不按！**  
> 为什么工业界极力排斥用 `global` 修改可变全局状态？
> 1. **隐式耦合（Implicit Coupling，两个模块表面上没传参、暗地里却通过全局变量互相牵连，让代码变成一团纠缠的面条 Spaghetti Code）**：看一个函数的签名 `def calc():`，你根本不知道它偷偷读了哪些全局变量、又改了哪些全局变量；
> 2. **测试噩梦**：测试用例 A 改了全局变量，导致紧接着跑的测试用例 B 莫名其妙失败；
> 3. **并发灾难**：后端服务在多线程或异步请求下，多个用户请求同时修改同一个全局变量会引发严重的**竞态条件（数据错乱）**（我们将在 `M03-L05` 实测复现！）。

**工业正解——纯函数（Pure Function，只依赖显式传入的参数、不修改外部任何状态、相同输入永远产出相同输出的函数）**：
- 数据怎么进？**通过函数参数显式传入**；
- 结果怎么出？**通过 `return` 显式返回**；
- **副作用（Side Effect，函数除了返回结果之外，还顺带修改了外部变量、写文件、改数据库或打印日志等改变外部世界的行为）**尽量集中到系统最外层的“边界函数”里，把核心业务逻辑写成干净的纯函数！

### 4.4 Demo 3 实战：LEGB 查找链、`UnboundLocalError` 破案与纯函数重构

查看配套脚本 `demos/M02/L04/legb_scope_lab.py` 完整源码：

```python
# 文件路径：demos/M02/L04/legb_scope_lab.py
"""
M02-L04 Demo 3（核心 L2）：LEGB 作用域规则、UnboundLocalError 破案与纯函数思维

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L04\\legb_scope_lab.py
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# 模块级全局变量（Global 作用域）
ENV_LABEL = "GLOBAL: production"
global_request_count = 0


# ---------------------------------------------------------------------------
# 实验 1：LEGB 四层查找顺序可视化（Local -> Enclosing -> Global -> Built-in）
# ---------------------------------------------------------------------------
def demo_legb_lookup() -> None:
    section("实验 1：LEGB 四层作用域查找顺序与就近遮蔽")

    enclosing_tag = "ENCLOSING: outer_function"

    def inner_worker() -> None:
        local_msg = "LOCAL: inner_worker"
        # 1. Local：直接命中本函数内部定义的变量
        print("命中 L (Local)    ->", local_msg)
        # 2. Enclosing：本层没有，向外层嵌套函数找
        print("命中 E (Enclosing)->", enclosing_tag)
        # 3. Global：外层函数也没有，向当前 .py 模块顶层找
        print("命中 G (Global)   ->", ENV_LABEL)
        # 4. Built-in：模块顶层也没有，最后向 Python 内置命名空间找（如 len）
        print("命中 B (Built-in) -> len('Python') =", len("Python"))

    inner_worker()

    # 演示“遮蔽（Shadowing）”：内层同名变量只遮住自己，不会改掉外层全局变量
    def shadow_demo() -> None:
        ENV_LABEL = "LOCAL: shadowed_staging"  # 这是全新的局部变量！
        print("函数内同名遮蔽    ->", ENV_LABEL)

    shadow_demo()
    print("函数外全局变量不变->", ENV_LABEL)
    assert ENV_LABEL == "GLOBAL: production"


# ---------------------------------------------------------------------------
# 实验 2（经典爆雷）：UnboundLocalError 破案现场
# ---------------------------------------------------------------------------
def buggy_increment() -> int:
    """
    看似“先读全局变量，再给它加 1”，实际会直接炸掉！
    原因：Python 在编译函数时，看到函数体里存在 `global_request_count = ...` 赋值语句，
    就会提前把 global_request_count 整函数定性为局部变量（Local）。
    于是执行到第一行读取时，这个局部变量还没被赋值，触发 UnboundLocalError！
    """
    current = global_request_count  # 这一行就会立刻报错！
    global_request_count = current + 1  # noqa: F841
    return global_request_count


def demo_unbound_local_error() -> None:
    section("实验 2（经典爆雷）：UnboundLocalError 破案现场")

    try:
        buggy_increment()
    except UnboundLocalError as err:
        print("成功复现经典报错:", repr(err))
        print("破案真相：只要函数体任何位置对某名字做了赋值，Python 在编译期就认定它是局部变量！")


# ---------------------------------------------------------------------------
# 实验 3：global 与 nonlocal 的作用差异
# ---------------------------------------------------------------------------
def increment_with_global() -> int:
    """使用 global 显式声明：我要修改模块顶层的全局变量（工程上应尽量克制）。"""
    global global_request_count
    global_request_count += 1
    return global_request_count


def make_nonlocal_counter(start: int = 0) -> Callable[[], int]:
    """使用 nonlocal 显式声明：我要修改外层嵌套函数（Enclosing）里的变量。"""
    count = start

    def next_id() -> int:
        nonlocal count
        count += 1
        return count

    return next_id


def demo_global_and_nonlocal() -> None:
    section("实验 3：global 改全局变量 vs nonlocal 改外层函数变量")

    print("调用前 global_request_count =", global_request_count)
    print("调用 global 修改第 1 次 ->", increment_with_global())
    print("调用 global 修改第 2 次 ->", increment_with_global())
    assert global_request_count == 2

    # 每个计数器实例拥有彼此隔离的 Enclosing 状态，比 global 干净得多
    order_seq = make_nonlocal_counter(100)
    user_seq = make_nonlocal_counter(0)
    print("order_seq 连续生成:", order_seq(), order_seq())
    print("user_seq  独立生成:", user_seq(), user_seq())
    assert order_seq() == 103
    assert user_seq() == 3


# ---------------------------------------------------------------------------
# 实验 4（工业最佳实践）：用纯函数替代隐蔽的全局状态修改
# ---------------------------------------------------------------------------
def calc_order_total(
    subtotal: Decimal,
    tax_rate: Decimal,
    shipping_fee: Decimal = Decimal("0.00"),
) -> Decimal:
    """
    纯函数（Pure Function）：
    1. 只依赖显式传入的参数（不偷看外部会变的全局变量）；
    2. 不修改任何外部状态（无副作用）；
    3. 相同输入永远得到完全相同的输出（极易做单元测试与并发执行）。
    """
    tax = (subtotal * tax_rate).quantize(Decimal("0.01"))
    return subtotal + tax + shipping_fee


def demo_pure_function() -> None:
    section("实验 4（工业正解）：纯函数——相同输入永远得到相同输出")

    total_a = calc_order_total(Decimal("100.00"), Decimal("0.06"), Decimal("10.00"))
    total_b = calc_order_total(Decimal("100.00"), Decimal("0.06"), Decimal("10.00"))
    print("第 1 次计算结果:", total_a)
    print("第 2 次计算结果:", total_b)
    assert total_a == total_b == Decimal("116.00")
    print("结论：尽量通过“参数输入 + return 输出”传递数据，把 global 留在万不得已的场景。")


if __name__ == "__main__":
    demo_legb_lookup()
    demo_unbound_local_error()
    demo_global_and_nonlocal()
    demo_pure_function()
    print("\n[OK] Demo 3 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 3：

```powershell
python .\demos\M02\L04\legb_scope_lab.py
```

**预期终端输出**：

```text
==================================================================
  实验 1：LEGB 四层作用域查找顺序与就近遮蔽
==================================================================
命中 L (Local)    -> LOCAL: inner_worker
命中 E (Enclosing)-> ENCLOSING: outer_function
命中 G (Global)   -> GLOBAL: production
命中 B (Built-in) -> len('Python') = 6
函数内同名遮蔽    -> LOCAL: shadowed_staging
函数外全局变量不变-> GLOBAL: production

==================================================================
  实验 2（经典爆雷）：UnboundLocalError 破案现场
==================================================================
成功复现经典报错: UnboundLocalError("cannot access local variable 'global_request_count' where it is not associated with a value")
破案真相：只要函数体任何位置对某名字做了赋值，Python 在编译期就认定它是局部变量！

==================================================================
  实验 3：global 改全局变量 vs nonlocal 改外层函数变量
==================================================================
调用前 global_request_count = 0
调用 global 修改第 1 次 -> 1
调用 global 修改第 2 次 -> 2
order_seq 连续生成: 101 102
user_seq  独立生成: 1 2

==================================================================
  实验 4（工业正解）：纯函数——相同输入永远得到相同输出
==================================================================
第 1 次计算结果: 116.00
第 2 次计算结果: 116.00
结论：尽量通过“参数输入 + return 输出”传递数据，把 global 留在万不得已的场景。

[OK] Demo 3 全部实验与断言通过！
```

> **代码细节顺手科普**：
> 1. **`# noqa: F841`**：同样是给 `ruff` 静态检查器的豁免标记（`F841` 表示“给局部变量赋值后可能没用到”），因为第 2 行在真实运行时根本走不到（第 1 行就抛异常了）。
> 2. **为什么修改全局列表 `GLOBAL_LIST.append(1)` 不需要写 `global`，但 `GLOBAL_LIST = []` 却要写 `global`？**  
>    结合 `M02-L01` 的“便利贴模型”瞬间秒懂：`GLOBAL_LIST.append(1)` **没有给变量名重新贴便利贴**，它只是顺着全局便利贴找到那个列表并往里塞元素（读取全局变量 + 原地修改对象），所以不会触发编译期局部变量判定；而 `GLOBAL_LIST = []` 是在**重新绑定变量名**，不写 `global` 就会变成局部变量！
> 3. **爱钻研追问：实验 3 中 `make_nonlocal_counter(100)` 明明已经 `return` 结束了，为什么它内部的 `count` 没有被销毁？**  
>    因为 Python 检测到返回的内层函数 `next_id` 引用了外层的 `count`，于是贴心地把 `count` 装进了一个挂在 `next_id` 身上的“随身小背包（闭包 Cell）”里让它继续存活。这就是下一阶段 `M03-L02` **闭包与装饰器**的核心机制！

---

## 5. 模块化思维：写出工业级好函数的 4 条黄金法则

学会了语法和底层坑，怎么判断一个函数写得“像不像资深工程师”？牢记这 4 条标准：

1. **单一职责原则（Single Responsibility Principle, SRP，一个函数只干一件清晰的事）**：
   - 如果一个函数既要读取文件、又要清洗脏数据、又要算折扣、还要发 HTTP 请求通知用户，它就是“上帝函数”。拆成 `load_orders()` → `filter_valid_orders()` → `calc_order_total()` → `send_notice()`，每块 15~30 行，一眼看懂！
2. **命名用“动宾短语”，见名知意**：
   - 普通函数：`calc_shipping_fee`、`parse_log_line`、`build_audit_log`；
   - 返回布尔值的判断函数：用 `is_` / `has_` / `can_` 开头，如 `is_valid_email`、`can_cancel_order`。
3. **默认不悄悄修改调用方传入的可变参数**：
   - 如果函数接收一个 `items: list[dict]`，除非函数名明确写了 `sort_in_place` 或 `append_to_cart`，否则尽量**不要原地修改调用方的列表**，而是返回一个新列表（避免让调用方莫名其妙数据被改）。
4. **控制参数数量与强制关键字**：
   - 参数超过 3~4 个时，把可选配置或容易混淆的同类型参数（如多个布尔开关、多个金额）放到 `*` 之后作为**仅限关键字参数**。

---

## 6. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型报错或诡异现象 | 根因剖析 | 正确修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | `SyntaxError: positional argument follows keyword argument` | 调用函数时把位置参数写在了关键字参数后面，例如 `f(a=1, 2)`。 | 把所有位置参数放到最前面，关键字参数统一放后面：`f(2, a=1)` 或全部写成关键字参数。 |
| **坑 2** | `TypeError: 'list' object is not callable`（或 `'int'`/`'dict'`） | 你在前面把变量命名成了 `list = [1, 2]`（或 `len = 10`），**遮蔽**了 Built-in 层的内置函数 `list()`。 | 绝对不要用内置类型/函数名（`list`/`dict`/`str`/`id`/`len`/`type`/`sum`）当变量名；改成 `items`、`length`、`user_id`。 |
| **坑 3** | 打印函数结果出现 `<function foo at 0x...>` 而不是计算值 | 忘了加括号 `()`！你传递/打印的是函数对象本身，没有调用它。 | 需要执行结果时写 `foo()`；只有要把函数本身存进字典或传给 `sorted(key=foo)` 时才不加括号。 |
| **坑 4** | 函数里读取全局变量突然报 `UnboundLocalError` | 函数体下面某行对同名变量做了赋值（如 `x += 1`），Python 在编译期把它整体定性成了局部变量。 | 首选改造成**纯函数**（通过参数传入 `x` 并 `return` 新值）；确实要改外层变量时才显式加 `global` 或 `nonlocal`。 |
| **坑 5** | 在 PowerShell 用 `python -c "..."` 单行验证函数时报错 `SyntaxError` | PowerShell 的双引号 `"..."` 会优先吞掉或转义里面的 `$` 和双引号，而且多行 `def` 缩进容易乱。 | 简短单行实验外层用双引号、内层字符串用单引号，多条语句用分号 `;` 分隔；涉及带缩进的 `def` 函数时，直接写进 `.py` 文件运行最省心！ |

---

## 7. 分层练习与自测验收闭环

### 7.1 基础巩固题（3 题）

**题 1（参数签名与解包判断）**：  
观察下面函数定义与 4 个调用，先不要运行，口算判断哪几个会成功、哪几个会报错（以及报什么错）：

```python
def register_user(username: str, /, email: str, *, role: str = "member", **extra: object) -> dict[str, object]:
    return {"username": username, "email": email, "role": role, "extra": extra}
```
> 提示：`/` 之前的参数（`username`）是**仅限位置参数（Positional-Only Argument，只能按位置传、不能写成 `username=...`）**，这是 Python 3.8+ 引入的与 `*` 相对的语法。

- 调用 A：`register_user("alice", "a@example.com")`
- 调用 B：`register_user("alice", email="a@example.com", role="admin", source="web")`
- 调用 C：`register_user(username="alice", email="a@example.com")`
- 调用 D：`register_user("alice", "a@example.com", "admin")`

**题 2（PowerShell 单行实测验证）**：  
在 Windows 11 PowerShell 中运行一条 `python -c` 命令，验证 `def f(x, box=[]): box.append(x); return box` 连续调用两次后 `f.__defaults__` 的内容。

**题 3（动手编码：一等函数运费策略表）**：  
编写一个纯函数模块（可新建临时练习脚本运行）：支持三种配送方式 `"standard"`（固定 10 元）、`"express"`（固定 25 元）、`"free_over_99"`（订单满 99 元免运费，否则 12 元）。要求：
1. 每种策略写成独立的纯函数（接收 `Decimal` 订单金额，返回 `Decimal` 运费）；
2. 用字典 `SHIPPING_STRATEGIES` 映射策略名与函数对象，不写 `if/elif` 链；
3. 主函数 `calc_shipping(order_amount: Decimal, *, method: str = "standard") -> Decimal` 强制 `method` 为仅限关键字参数；遇到未知策略名时抛出 `ValueError`。

---

### 7.2 进阶实战题（2 题）

**题 4（线上事故复盘：跨用户优惠券“幽灵串用”）**：  
某初创电商后台有如下发券函数，在本地单测只跑了 1 个用户全部通过，上线 10 分钟后大量普通用户反馈收到了“VIP 专属 100 元无门槛券”：

```python
def issue_coupons(user_id: str, is_vip: bool = False, coupons: list[str] = []) -> dict[str, object]:
    coupons.append("NEW_USER_10")
    if is_vip:
        coupons.append("VIP_100")
    return {"user_id": user_id, "coupons": coupons}
```
请回答：
1. 为什么先调用 `issue_coupons("u1", is_vip=True)`，再调用 `issue_coupons("u2", is_vip=False)` 时，普通用户 `u2` 竟然拿到了 `VIP_100`？
2. 如果调用方传入了自己已有的券列表 `my_coupons = ["OLD_5"]`，并调用 `issue_coupons("u3", coupons=my_coupons)`，你希望函数**不破坏调用方的原始列表 `my_coupons`**（即遵循第 5 节的“不悄悄修改调用方可变参数”法则），请写出既修复可变默认参数、又不污染外部列表的完整重构代码！

**题 5（架构重构：消灭 `global` 打造可测限流计数器）**：  
下面是一段强依赖 `global` 的请求限流代码，导致单元测试互相干扰、且无法同时为两个不同接口（`/login` 和 `/search`）分别计数：

```python
request_count = 0

def allow_request(limit: int) -> bool:
    global request_count
    if request_count >= limit:
        return False
    request_count += 1
    return True
```
请用本节学过的 **Enclosing + `nonlocal` 工厂函数**（参考 Demo 3 的 `make_nonlocal_counter`）重构它：编写 `create_rate_limiter(limit: int)`，返回一个相互完全隔离的检查函数，使得 `/login`（限额 2 次）与 `/search`（限额 5 次）互不干扰。

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **调用 A**：✅ 成功。返回 `{'username': 'alice', 'email': 'a@example.com', 'role': 'member', 'extra': {}}`。
- **调用 B**：✅ 成功。`username` 按位置传，`email` 与 `role` 按关键字传，多余的 `source="web"` 被 `**extra` 收集进 `{'source': 'web'}`。
- **调用 C**：❌ **报 `TypeError`**（`register_user() got some positional-only arguments passed as keyword arguments: 'username'`）！但注意：因为签名里有 `**extra`，`username="alice"` 实际上会先被收集进 `extra`，导致缺少必需的位置参数 `username`，在 Python 3.12+ 实际报 `TypeError: register_user() missing 1 required positional argument: 'username'`！
- **调用 D**：❌ **报 `TypeError`**（`register_user() takes 2 positional arguments but 3 were given`），因为 `role` 在 `*` 后面，必须写成 `role="admin"`。

#### 题 2 参考答案
在 Windows 11 PowerShell 中执行：
```powershell
python -c "def f(x, box=[]): box.append(x); return box`nprint(f(1), f(2), f.__defaults__)"
```
（或者用更稳妥的 `exec` 单行避免换行符差异）：
```powershell
python -c "exec('def f(x, box=[]):\n box.append(x)\n return box\nprint(f(1), f(2), f.__defaults__)')"
```
**预期输出**：
```text
[1, 2] [1, 2] ([1, 2],)
```
（思考一下为什么第一个打印也是 `[1, 2]` 而不是 `[1]`？因为 `print(f(1), f(2), ...)` 会先把 `f(1)` 和 `f(2)` 都算完，拿到的是**指向同一个列表的两个引用**，再统一打印！）

#### 题 3 参考答案
```python
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal


def fee_standard(order_amount: Decimal) -> Decimal:
    return Decimal("10.00")


def fee_express(order_amount: Decimal) -> Decimal:
    return Decimal("25.00")


def fee_free_over_99(order_amount: Decimal) -> Decimal:
    return Decimal("0.00") if order_amount >= Decimal("99.00") else Decimal("12.00")


SHIPPING_STRATEGIES: dict[str, Callable[[Decimal], Decimal]] = {
    "standard": fee_standard,
    "express": fee_express,
    "free_over_99": fee_free_over_99,
}


def calc_shipping(order_amount: Decimal, *, method: str = "standard") -> Decimal:
    strategy = SHIPPING_STRATEGIES.get(method)
    if strategy is None:
        raise ValueError(f"不支持的配送方式: {method!r}")
    return strategy(order_amount)


if __name__ == "__main__":
    assert calc_shipping(Decimal("50.00"), method="standard") == Decimal("10.00")
    assert calc_shipping(Decimal("120.00"), method="free_over_99") == Decimal("0.00")
    assert calc_shipping(Decimal("80.00"), method="free_over_99") == Decimal("12.00")
    print("题 3 策略表测试全部通过！")
```

#### 题 4 参考答案
1. **根因**：默认参数 `coupons: list[str] = []` 在 `def` 执行时只创建了一次。VIP 用户 `u1` 往这个公用列表里追加了 `"NEW_USER_10"` 和 `"VIP_100"`；随后普通用户 `u2` 没传 `coupons`，直接拿到了同一个列表并又追加了一条 `"NEW_USER_10"`，导致 `u2` 拿到了 `['NEW_USER_10', 'VIP_100', 'NEW_USER_10']`！
2. **安全重构代码（`None` 哨兵 + 防御性浅拷贝 `list(coupons)` 不破坏外部列表）**：
```python
from __future__ import annotations


def issue_coupons_safe(
    user_id: str,
    *,
    is_vip: bool = False,
    coupons: list[str] | None = None,
) -> dict[str, object]:
    # 关键：无论是 None 还是调用方传入的已有列表，都创建一个新副本再追加
    result_coupons = [] if coupons is None else list(coupons)
    result_coupons.append("NEW_USER_10")
    if is_vip:
        result_coupons.append("VIP_100")
    return {"user_id": user_id, "coupons": result_coupons}


if __name__ == "__main__":
    u1 = issue_coupons_safe("u1", is_vip=True)
    u2 = issue_coupons_safe("u2", is_vip=False)
    assert u1["coupons"] == ["NEW_USER_10", "VIP_100"]
    assert u2["coupons"] == ["NEW_USER_10"]

    existing = ["OLD_5"]
    u3 = issue_coupons_safe("u3", coupons=existing)
    assert u3["coupons"] == ["OLD_5", "NEW_USER_10"]
    assert existing == ["OLD_5"]  # 原始列表未被污染！
    print("题 4 修复验证通过！")
```

#### 题 5 参考答案
```python
from __future__ import annotations

from collections.abc import Callable


def create_rate_limiter(limit: int) -> Callable[[], bool]:
    used = 0

    def allow_request() -> bool:
        nonlocal used
        if used >= limit:
            return False
        used += 1
        return True

    return allow_request


if __name__ == "__main__":
    login_limiter = create_rate_limiter(limit=2)
    search_limiter = create_rate_limiter(limit=5)

    assert login_limiter() is True
    assert login_limiter() is True
    assert login_limiter() is False  # 第 3 次被限流

    # /search 拥有完全独立的计数状态，丝毫不受 /login 影响
    assert [search_limiter() for _ in range(6)] == [True, True, True, True, True, False]
    print("题 5 隔离限流器验证通过！")
```

</details>

---

### 7.4 本节自测验收清单（DoD）

完成以下全部 5 项打勾，即可正式进入下一节 `M02-L05`（面向对象编程与现代数据建模）：

- [ ] 已在 Windows 11 PowerShell 下完整跑通 `params_and_first_class.py`、`mutable_default_trap.py`、`legb_scope_lab.py` 并全部看到 `[OK]`。
- [ ] 能用自己的大白话解释 `def f(x=[])` 为什么会产生“幽灵残留数据”，并能脱口写出 `None` 哨兵模式修复代码。
- [ ] 能说出 LEGB 四个字母的完整含义与查找顺序，并解释为什么函数内“先读全局变量再赋值”会立刻触发 `UnboundLocalError`。
- [ ] 能清晰区分 `fn` 与 `fn()`，并能用“字典 + 一等函数”写出免 `if/elif` 的策略分发代码。
- [ ] 已独立完成至少 2 道基础题 + 1 道进阶实战题，并理解为什么核心业务逻辑应当尽量写成**纯函数**。
