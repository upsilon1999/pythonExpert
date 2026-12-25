# M02-L05｜面向对象编程（OOP）与现代数据建模

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 5 / 7 单元）  
> **前置依赖**：`M02-L04`（已掌握函数参数、LEGB 作用域、一等函数与纯函数思维）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L05/oop_basics_and_class_attr_trap.py`（L1/L2 Demo 1：类与实例、`self` 本质、类属性可变容器串改陷阱与 `@property` 封装保护）
> - `demos/M02/L05/dataclass_magic.py`（L2 核心 Demo 2：普通类痛点、手写 `__repr__`/`__eq__`/`__hash__` 魔术方法剖析、以及现代 `@dataclass(frozen=True, slots=True)` 与 `field(default_factory=list)`）
> - `demos/M02/L05/composition_over_inheritance.py`（L2 核心 Demo 3：支付通道「微信/支付宝 × 扫码/免密」继承爆炸反面教材 vs **组合 + `Protocol` 鸭子类型**优雅重构）

---

## 0. 本节学习导航与知识点难度分析

上一节我们用函数把“动作”打包成了积木。但在真实后端业务里，很多**数据和操作这些数据的规则是紧紧绑在一起的**：比如一个“银行账户”，它既有余额数据，又有“存款必须大于 0、取款不能透支”的业务规则；一个“订单”，既有商品列表和总价，又有“添加商品自动累加总价”的行为。

把“**相关的数据**”和“**专属的操作规则**”打包成同一个独立单元的编程范式，叫做**面向对象编程（Object-Oriented Programming, OOP，以“对象”为核心载体，将数据与操作数据的方法封装在一起来组织复杂系统的思想）**。

不过，很多传统教材教 OOP 时，喜欢让你写 `Animal -> Dog -> GoldenRetriever` 这种动物园继承树，结果学员一进真实后端项目就踩中三大误区：
1. **滥用继承导致“类爆炸”**：遇到两个维度自由组合（例如“支付通道 × 认证方式”），硬写多层继承结果子类数量呈乘法暴涨；
2. **手写海量样板代码却忘了魔术方法**：写了个普通类存订单数据，结果打印日志全是 `<Order object at 0x...>`，两个字段一模一样的对象用 `==` 比较竟然是 `False`；
3. **把可变容器写成类属性**：和上一节“可变默认参数”如出一辙的线上事故——所有用户的对象竟然共享了同一个列表！

今天这节课，我们直接对标**现代 Python（3.12+）资深后端标准**：既把类、实例、封装与魔术方法底层讲透，又带你直接上手工业界高频利器 **`@dataclass`** 与 **`Protocol` 鸭子类型**，彻底掌握“**组合优于继承**”的架构设计原则。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 类、实例、`__init__`、`self`、类属性 vs 实例属性与 `@property` | `L1` | ① 搞不懂为什么每个方法第一个参数都要写 `self`，调用时却不传 `self`；② 分不清写在 `class` 下面（类属性）和写在 `__init__` 里 `self.xxx`（实例属性）的区别，把 `items = []` 写在类体里引发跨实例串改；③ 以为 Python 有像 Java 一样的硬性 `private` 关键字（其实 Python 靠单下划线 `_balance` 约定 + `@property` 保护）。 |
| **L2 难点 1：魔术方法（`__repr__`/`__eq__`/`__hash__`）与 `@dataclass`** | `L2` | ① 第一次见到双下划线 `__xxx__` 觉得神秘，不理解它们是 Python 解释器在特定时机自动回调的“协议钩子”；② 不理解为什么重写了 `__eq__` 后，对象放进 `set` 或当 `dict` 的 Key 时会突然报 `TypeError: unhashable type`；③ 在 `@dataclass` 里写 `items: list[str] = []` 直接报错，不懂 `field(default_factory=list)` 的意义。 |
| **L2 难点 2：组合优于继承（Composition over Inheritance）与 `Protocol` 鸭子类型** | `L2` | ① 受到“继承代表代码复用”的刻板印象影响，什么关系都想用继承，结果陷入 `M × N` 子类爆炸；② 习惯了“必须继承某个父类才算同一类对象”，刚接触 Python 的**鸭子类型（Duck Typing）**和 **`Protocol`（结构化接口）**时需要一次思维转换。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1：类与实例、`self`、类属性陷阱与 `@property`** | **建筑蓝图（类）vs 建好的房子（实例）**：蓝图只有一份，照着蓝图建的 A、B 两套房子各有各的家具（实例属性）；如果把客厅冰箱画成小区公用冰箱（可变类属性），A 放西瓜 B 打开就能看到！ | `demos/M02/L05/oop_basics_and_class_attr_trap.py` | `alice.balance = 999999` 触发 `AttributeError` 拦截；`ShoppingCartBuggy` 中 Alice 和 Bob 的 `items` 列表 `id()` 完全相同、数据互相串改；改放 `__init__` 后彻底隔离。 | `obj.method(x)` 本质是 `Class.method(obj, x)` 的语法糖；类属性属于类命名空间全类共享，实例属性存放在各自实例中。 |
| **Demo 2（核心 L2）：魔术方法剖析与现代 `@dataclass`** | **身份证与指纹校验**：普通对象默认只比“你俩是不是同一个人（内存地址 `is`）”，重写 `__eq__` 才是比“字段内容一不一样”；而要放进哈希柜（`set`/`dict`），必须保证“字段不可变 + 同值同指纹（`__hash__`）”。 | `demos/M02/L05/dataclass_magic.py` | `RawProduct` 打印乱码且 `p1 == p2` 为 `False`；手写三魔术方法后支持清晰打印与 `set` 去重；`@dataclass(frozen=True, slots=True)` 仅 3 行代码自动获得全部能力且拦截非法篡改。 | Python 数据模型协议（Dunder Methods）；哈希契约（`a == b ⇒ hash(a) == hash(b)`）；`@dataclass` 在类创建期自动生成样板方法。 |
| **Demo 3（核心 L2）：继承爆炸 vs 组合 + `Protocol` 鸭子类型** | **焊死的一体机（继承）vs USB 接口自由插拔（组合 + Protocol）**：把键盘、鼠标、显示器焊死成 16 种一体机极难维护；统一 USB 接口协议（`Protocol`），任何符合接口的设备（甚至测试假设备 `FakeChannel`）即插即用！ | `demos/M02/L05/composition_over_inheritance.py` | 继承版 2×2 需写 4 个死板类；组合版仅 2+2 块独立积木即可自由装配，且无需继承任何父类就能把 `FakeChannel` 无缝塞进 `PaymentService` 完成测试。 | “拥有（has-a）”组合将乘法复杂度 `M×N` 降为加法 `M+N`；`typing.Protocol` 实现零侵入的接口解耦（结构化子类型）。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **分清类、实例与封装**：能解释 `self` 的本质、彻底规避可变类属性串改坑，并用 `_attr` + `@property` 保护核心业务字段。
2. **熟练用 `@dataclass` 建模**：能根据场景精准选择普通 `@dataclass`、`field(default_factory=...)` 或不可变值对象 `@dataclass(frozen=True, slots=True)`，并讲清 `__repr__`/`__eq__`/`__hash__` 的联动关系。
3. **践行组合优于继承**：面对多维度变化的业务需求，能果断放弃多层继承，使用 `Protocol` + 组合装配出易扩展、易替换 Mock 的后端服务类。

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

## 2. 类、实例、封装与高危类属性陷阱（L1）

### 2.1 一张表吃透 OOP 基础术语

- **类（Class，造对象的“图纸/模具”）**：用 `class BankAccount:` 定义（类名遵循**大驼峰命名法 `PascalCase`**，即每个单词首字母大写、不用下划线连接，例如 `BankAccount`）。
- **实例（Instance，照着图纸造出来的“具体对象”）**：例如 `alice = BankAccount("Alice", Decimal("100.00"))`，这个创建过程称为**实例化（Instantiation）**。
- **属性（Attribute，挂在对象或类上的数据变量）**：如 `alice.owner`。
- **方法（Method，定义在类内部、用来操作对象数据的函数）**：如 `alice.deposit(Decimal("30.00"))`。
- **构造方法（`__init__`，实例化新对象时由 Python 自动调用的初始化方法）**：负责把初始数据贴到新造出来的对象身上。
- **`self`（指向“当前正在操作的这个具体实例”的引用变量）**：当你写 `alice.deposit(30)` 时，Python 在背后悄悄把它翻译成了 `BankAccount.deposit(alice, 30)`——把 `alice` 自动塞进第一个参数 `self`！这就是为什么定义方法时必须写 `self`，调用时却不用传！

### 2.2 封装（Encapsulation）与 `@property` 只读保护

**封装（Encapsulation，隐藏对象内部敏感数据，只暴露受控的业务方法来读写，防止外部代码把数据改乱）**是后端防 Bug 的第一道防线。

想象一下：如果外部代码可以直接写 `alice.balance = Decimal("-50000")`，银行系统就彻底乱套了。Python 标准的封装三步曲：
1. 把内部敏感字段加上**单下划线前缀**（如 `self._balance`）——这是 Python 社区铁律，意思是“内部受保护字段，外部请勿直接摸”；
2. 用 **`@property` 装饰器（把一个无参方法伪装成普通只读属性的语法糖，装饰器原理将在 `M03-L02` 深入学习）**暴露只读访问接口：外部可以优雅地读 `alice.balance`，但一旦尝试写 `alice.balance = ...` 就会直接抛出 `AttributeError`；
3. 所有合法的修改必须走带校验规则的业务方法 `deposit()` / `withdraw()`。

### 2.3 Demo 1 实战：类与实例、`self` 真相与可变类属性串改陷阱

查看配套脚本 `demos/M02/L05/oop_basics_and_class_attr_trap.py` 完整源码：

```python
# 文件路径：demos/M02/L05/oop_basics_and_class_attr_trap.py
"""
M02-L05 Demo 1：类与实例、self 本质、类属性串改陷阱与 @property 封装

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\oop_basics_and_class_attr_trap.py
"""

from __future__ import annotations

from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：类（蓝图）vs 实例（房子）与 @property 封装保护
# ---------------------------------------------------------------------------
class BankAccount:
    """银行账户类：演示构造初始化、封装保护（_balance）与只读属性（@property）。"""

    # 类属性（所有账户共享的常量，不可变类型放在类上很安全）
    CURRENCY: str = "CNY"

    def __init__(self, owner: str, initial_balance: Decimal = Decimal("0.00")) -> None:
        if initial_balance < Decimal("0.00"):
            raise ValueError("初始余额不能为负数")
        self.owner = owner
        # 单下划线前缀是 Python 社区约定：内部受保护属性，外部请勿直接篡改
        self._balance = initial_balance

    @property
    def balance(self) -> Decimal:
        """只读属性：外部可以像读普通属性一样写 account.balance，但不能直接赋值覆盖。"""
        return self._balance

    def deposit(self, amount: Decimal) -> None:
        if amount <= Decimal("0.00"):
            raise ValueError("存款金额必须大于 0")
        self._balance += amount

    def withdraw(self, amount: Decimal) -> None:
        if amount <= Decimal("0.00"):
            raise ValueError("取款金额必须大于 0")
        if amount > self._balance:
            raise ValueError(f"余额不足：当前 {self._balance}，尝试取款 {amount}")
        self._balance -= amount


def demo_class_instance_and_encapsulation() -> None:
    section("实验 1：类与实例、self 真相与 @property 封装防乱改")

    alice = BankAccount("Alice", Decimal("100.00"))
    bob = BankAccount("Bob", Decimal("50.00"))

    # self 的真相：alice.deposit(30) 等价于 BankAccount.deposit(alice, 30)
    alice.deposit(Decimal("30.00"))
    BankAccount.withdraw(bob, Decimal("20.00"))

    print(f"Alice 余额: {alice.balance} {alice.CURRENCY}")
    print(f"Bob   余额: {bob.balance} {bob.CURRENCY}")
    assert alice.balance == Decimal("130.00")
    assert bob.balance == Decimal("30.00")

    # 尝试绕过业务逻辑直接修改只读属性 -> 触发 AttributeError
    try:
        alice.balance = Decimal("999999.00")  # type: ignore[misc]
    except AttributeError as err:
        print("直接篡改只读 balance 被拦截:", repr(err))

    # 尝试超额取款 -> 被业务方法拦截
    try:
        bob.withdraw(Decimal("100.00"))
    except ValueError as err:
        print("超额取款被业务规则拦截:", repr(err))


# ---------------------------------------------------------------------------
# 实验 2（高危陷阱）：可变类属性导致“跨实例数据串改”
# ---------------------------------------------------------------------------
class ShoppingCartBuggy:
    """反面教材：把可变列表 [] 写成类属性，所有顾客的购物车竟共用同一个列表！"""

    items: list[str] = []  # 危险！定义在类体上，全类共享一份！

    def __init__(self, owner: str) -> None:
        self.owner = owner

    def add(self, sku: str) -> None:
        self.items.append(sku)


class ShoppingCartSafe:
    """正确写法：每个实例独享的可变状态，必须在 __init__ 里挂到 self 上！"""

    def __init__(self, owner: str) -> None:
        self.owner = owner
        self.items: list[str] = []  # 每次实例化都会新建独立列表


def demo_class_attribute_trap() -> None:
    section("实验 2（高危陷阱）：可变类属性引发跨实例串改 vs __init__ 正解")

    cart_a = ShoppingCartBuggy("Alice")
    cart_b = ShoppingCartBuggy("Bob")
    cart_a.add("机械键盘")
    cart_b.add("降噪耳机")

    print(f"[Buggy] Alice 购物车: {cart_a.items} (id={id(cart_a.items)})")
    print(f"[Buggy] Bob   购物车: {cart_b.items} (id={id(cart_b.items)})")
    print("[Buggy] 两人竟共享同一个列表:", cart_a.items is cart_b.items)
    assert cart_a.items is cart_b.items

    safe_a = ShoppingCartSafe("Alice")
    safe_b = ShoppingCartSafe("Bob")
    safe_a.items.append("机械键盘")
    safe_b.items.append("降噪耳机")

    print(f"[Safe ] Alice 购物车: {safe_a.items} (id={id(safe_a.items)})")
    print(f"[Safe ] Bob   购物车: {safe_b.items} (id={id(safe_b.items)})")
    assert safe_a.items == ["机械键盘"]
    assert safe_b.items == ["降噪耳机"]
    assert safe_a.items is not safe_b.items


if __name__ == "__main__":
    demo_class_instance_and_encapsulation()
    demo_class_attribute_trap()
    print("\n[OK] Demo 1 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M02\L05\oop_basics_and_class_attr_trap.py
```

**预期终端输出**（`id` 数字随机器运行变化，请盯住 `[Buggy]` 的两个 `id` 完全相同，而 `[Safe]` 互不相同）：

```text
==================================================================
  实验 1：类与实例、self 真相与 @property 封装防乱改
==================================================================
Alice 余额: 130.00 CNY
Bob   余额: 30.00 CNY
直接篡改只读 balance 被拦截: AttributeError("property 'balance' of 'BankAccount' object has no setter")
超额取款被业务规则拦截: ValueError('余额不足：当前 30.00，尝试取款 100.00')

==================================================================
  实验 2（高危陷阱）：可变类属性引发跨实例串改 vs __init__ 正解
==================================================================
[Buggy] Alice 购物车: ['机械键盘', '降噪耳机'] (id=2608596841216)
[Buggy] Bob   购物车: ['机械键盘', '降噪耳机'] (id=2608596841216)
[Buggy] 两人竟共享同一个列表: True
[Safe ] Alice 购物车: ['机械键盘'] (id=2608597760576)
[Safe ] Bob   购物车: ['降噪耳机'] (id=2608597719104)

[OK] Demo 1 全部实验与断言通过！
```

> **一条死规矩**：类体顶层只放**所有实例共享的不可变常量**（例如 `CURRENCY = "CNY"`）；任何属于单个实例的可变容器（`list`/`dict`/`set`），**必须**写在 `__init__` 里并挂到 `self.` 上（或者使用下面要学的 `@dataclass` + `field(default_factory=...)`）！

---

## 3. 核心难点 1：魔术方法与现代 `@dataclass` 数据建模（L2）

### 3.1 什么是魔术方法（Magic / Dunder Methods）？

在 Python 里，像 `__init__`、`__repr__`、`__eq__`、`__hash__` 这种**双下划线开头且双下划线结尾**的方法，统称为**魔术方法（Magic Method，也叫 Dunder Method——Double Underscore 的简称）**。它们不是让你直接去写 `obj.__repr__()` 手动调用的，而是 Python 语言预留的**协议插槽**——当你使用内置函数或运算符时，Python 会自动回调它们：

| 你写的代码 | Python 底层自动调用的魔术方法 | 它解决什么工程痛点 |
| :--- | :--- | :--- |
| `repr(obj)` / 调试器查看 / 列表里打印 | `__repr__(self)` | 告别天书 `<Order object at 0x...>`，输出清晰可读的调试信息（面向开发者）。注：若没写 `__str__`，`print(obj)` 也会默认退回使用 `__repr__`。 |
| `obj1 == obj2` | `__eq__(self, other)` | 默认 `==` 比较的是内存地址（等价于 `is`）；重写 `__eq__` 后可按业务字段“值相等”比较。 |
| `hash(obj)` / 放进 `set` 或当 `dict` 键 | `__hash__(self)` | 让自定义对象支持 $O(1)$ 哈希查找与集合自动去重。 |

> **关键底层契约（面试高频必考）**：  
> 1. **为什么重写了 `__eq__` 后，对象突然不能放进 `set` / 当 `dict` 键了？**  
>    因为哈希表有一条不可违背的铁律：**如果 `a == b`，那么 `hash(a)` 必须等于 `hash(b)`！** 普通对象默认按内存地址判等、也按内存地址算哈希；一旦你自定义了 `__eq__` 改成按字段判等，原来的地址哈希就失效了。Python 为了防止你的字典静默损坏，会自动把该类的 `__hash__` 置为 `None`（变成不可哈希），除非你显式实现与 `__eq__` 逻辑一致的 `__hash__`！  
> 2. **为什么 `__eq__` 里遇到不同类型时返回 `NotImplemented` 而不是 `False`？**  
>    `NotImplemented` 是 Python 内置的一个特殊哨兵对象，意思是“我不知道怎么跟这个类型比，请 Python 试试问问右边那个对象的 `__eq__`”；如果两边都返回 `NotImplemented`，Python 最终会自动给出 `False`。这是 Python 数据模型的标准礼仪！

### 3.2 现代 Python 数据建模神器：`@dataclass`

如果一个业务类有 8 个字段，每次都手写 `__init__`、`__repr__`、`__eq__`、`__hash__`，不仅枯燥还极易漏写字段出 Bug。Python 3.7+ 内置标准库 `dataclasses` 提供了 **`@dataclass`（数据类装饰器，只需声明字段与类型注解，就能在类定义期自动生成 `__init__`、`__repr__`、`__eq__` 等全套魔术方法的现代工具）**！

后端开发最常用的三个黄金参数：
1. **`field(default_factory=list)`**：在 `@dataclass` 中直接写 `items: list[str] = []` 会被 Python 直接报错拦截（它主动帮你挡掉了可变默认值陷阱！），正确写法是 `field(default_factory=list)`，意思是“每次实例化时调用一次 `list()` 造新列表”。
2. **`@dataclass(frozen=True)`**：把对象变成**不可变值对象（Value Object，一旦创建就禁止修改字段，纯粹靠字段值来标识身份的数据对象）**——比如坐标、金额、复合主键 `(sku, warehouse)`。加上 `frozen=True` 后，`@dataclass` 会**自动生成安全的 `__hash__`**，让它直接可以当 `dict` 键或放进 `set` 去重！
3. **`@dataclass(slots=True)`**（Python 3.10+ 新增）：取消每个普通实例背后默认偷偷维护的动态属性字典 **`__dict__`（存放该实例所有属性名和值的内部字典）**，改为固定内存槽位——不仅能**省 30%~50% 内存**、属性访问更快，还能防止手抖把 `self.price` 拼错成 `self.pirce` 悄悄挂出新属性！

### 3.3 Demo 2 实战：普通类 vs 手写魔术方法 vs 现代 `@dataclass`

查看配套脚本 `demos/M02/L05/dataclass_magic.py` 完整源码：

```python
# 文件路径：demos/M02/L05/dataclass_magic.py
"""
M02-L05 Demo 2（核心 L2）：魔术方法（__repr__/__eq__/__hash__）与现代 @dataclass

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\dataclass_magic.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 实验 1：不写魔术方法的普通类，到底有多“难用”？
# ---------------------------------------------------------------------------
class RawProduct:
    def __init__(self, sku: str, name: str, price: Decimal) -> None:
        self.sku = sku
        self.name = name
        self.price = price


def demo_raw_class_pain() -> None:
    section("实验 1：普通类不写魔术方法的两大痛点（难读 + 判等失效）")

    p1 = RawProduct("SKU-001", "机械键盘", Decimal("299.00"))
    p2 = RawProduct("SKU-001", "机械键盘", Decimal("299.00"))

    # 痛点 1：print 出来是天书般的内存地址，排查日志极其痛苦
    print("直接打印普通对象:", p1)
    # 痛点 2：默认 == 比较的是内存地址（is），字段一模一样也返回 False！
    print("字段完全相同的 p1 == p2:", p1 == p2)
    assert p1 != p2


# ---------------------------------------------------------------------------
# 实验 2：手写 __repr__ / __eq__ / __hash__ 揭开魔术方法底层真相
# ---------------------------------------------------------------------------
class MoneyManual:
    """手写三个核心魔术方法，演示对象如何支持清晰打印、值判等与集合去重。"""

    def __init__(self, amount: Decimal, currency: str = "CNY") -> None:
        self.amount = amount
        self.currency = currency

    def __repr__(self) -> str:
        return f"MoneyManual(amount={self.amount!r}, currency={self.currency!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MoneyManual):
            return NotImplemented
        return self.amount == other.amount and self.currency == other.currency

    def __hash__(self) -> int:
        # 哈希契约：如果 a == b，那么 hash(a) 必须等于 hash(b)！
        return hash((self.amount, self.currency))


def demo_manual_magic_methods() -> None:
    section("实验 2：手写 __repr__ / __eq__ / __hash__ 后的质变")

    m1 = MoneyManual(Decimal("99.00"), "CNY")
    m2 = MoneyManual(Decimal("99.00"), "CNY")
    m3 = MoneyManual(Decimal("99.00"), "USD")

    print("清晰可读的 __repr__:", m1)
    print("按值判等 m1 == m2:", m1 == m2, "| m1 == m3:", m1 == m3)
    print("可放进 set 自动去重:", {m1, m2, m3})

    assert m1 == m2
    assert m1 != m3
    assert len({m1, m2, m3}) == 2


# ---------------------------------------------------------------------------
# 实验 3：现代 Python 利器 @dataclass（告别样板代码 + frozen/slots/default_factory）
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class ProductKey:
    """
    不可变值对象（Value Object）：
    - frozen=True ：创建后禁止修改字段，且自动生成安全的 __hash__（可当 dict 键 / set 元素）
    - slots=True  ：取消实例动态 __dict__，显著降低内存占用并防拼错属性名
    """

    sku: str
    warehouse: str


@dataclass
class OrderDraft:
    """
    可变业务实体：
    - default_factory=list ：等价于每次实例化调用 list()，彻底规避可变默认值陷阱！
    """

    order_id: str
    user_id: str
    items: list[str] = field(default_factory=list)
    total: Decimal = Decimal("0.00")

    def add_item(self, name: str, price: Decimal) -> None:
        self.items.append(name)
        self.total += price


def demo_modern_dataclass() -> None:
    section("实验 3：现代 @dataclass（frozen 值对象 + default_factory 防坑）")

    # 1) 不可变值对象：自带 __repr__、__eq__、__hash__
    k1 = ProductKey(sku="SKU-001", warehouse="SH-01")
    k2 = ProductKey(sku="SKU-001", warehouse="SH-01")
    inventory = {k1: 120}
    print("ProductKey 打印:", k1)
    print("用等价 k2 查库存字典:", inventory[k2])
    assert k1 == k2 and inventory[k2] == 120

    # 尝试篡改 frozen 对象 -> 立即抛 FrozenInstanceError
    try:
        k1.sku = "SKU-999"  # type: ignore[misc]
    except Exception as err:
        print("篡改 frozen 对象被拦截:", type(err).__name__, "->", err)

    # 2) default_factory=list：每个订单草稿拥有独立列表，互不污染
    draft1 = OrderDraft(order_id="ORD-1", user_id="u1")
    draft2 = OrderDraft(order_id="ORD-2", user_id="u2")
    draft1.add_item("机械键盘", Decimal("299.00"))
    draft2.add_item("人体工学椅", Decimal("1299.00"))

    print("订单草稿 1:", draft1)
    print("订单草稿 2:", draft2)
    assert draft1.items == ["机械键盘"]
    assert draft2.items == ["人体工学椅"]
    assert draft1.items is not draft2.items


if __name__ == "__main__":
    demo_raw_class_pain()
    demo_manual_magic_methods()
    demo_modern_dataclass()
    print("\n[OK] Demo 2 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M02\L05\dataclass_magic.py
```

**预期终端输出**（内存地址会随运行变化）：

```text
==================================================================
  实验 1：普通类不写魔术方法的两大痛点（难读 + 判等失效）
==================================================================
直接打印普通对象: <__main__.RawProduct object at 0x0000020309040050>
字段完全相同的 p1 == p2: False

==================================================================
  实验 2：手写 __repr__ / __eq__ / __hash__ 后的质变
==================================================================
清晰可读的 __repr__: MoneyManual(amount=Decimal('99.00'), currency='CNY')
按值判等 m1 == m2: True | m1 == m3: False
可放进 set 自动去重: {MoneyManual(amount=Decimal('99.00'), currency='CNY'), MoneyManual(amount=Decimal('99.00'), currency='USD')}

==================================================================
  实验 3：现代 @dataclass（frozen 值对象 + default_factory 防坑）
==================================================================
ProductKey 打印: ProductKey(sku='SKU-001', warehouse='SH-01')
用等价 k2 查库存字典: 120
篡改 frozen 对象被拦截: FrozenInstanceError -> cannot assign to field 'sku'
订单草稿 1: OrderDraft(order_id='ORD-1', user_id='u1', items=['机械键盘'], total=Decimal('299.00'))
订单草稿 2: OrderDraft(order_id='ORD-2', user_id='u2', items=['人体工学椅'], total=Decimal('1299.00'))

[OK] Demo 2 全部实验与断言通过！
```

> **代码细节顺手科普（拒绝黑盒）**：
> 1. **`isinstance(other, MoneyManual)`**：Python 内置的类型检查函数，判断 `other` 是否是 `MoneyManual`（或其子类）的实例，返回 `True` 或 `False`。
> 2. **`FrozenInstanceError`**：`@dataclass(frozen=True)` 专属的只读保护异常（本质上是 `AttributeError` 的子类），一旦尝试给冻结实例的字段重新赋值就会立刻触发。

---

## 4. 核心难点 2：组合优于继承与 `Protocol` 鸭子类型（L2）

### 4.1 什么是继承？为什么滥用继承会导致“类爆炸”？

**继承（Inheritance，子类自动获得父类的属性和方法，并可以扩展或重写（Override）其中部分行为的机制）**表达的是一种严格的 **“is-a（是一种）”** 关系。比如 `class CustomError(Exception):`（自定义异常“是一种”异常）是非常合理的浅层继承（下一节 `M02-L06` 会用）；当子类需要在父类初始化的基础上扩展新字段时，使用内置的 **`super()`（调用父类方法的桥梁）**：

```python
class VIPAccount(BankAccount):
    def __init__(self, owner: str, initial_balance: Decimal, vip_level: int) -> None:
        super().__init__(owner, initial_balance)  # 复用父类的余额校验与初始化逻辑
        self.vip_level = vip_level
```

但在真实业务开发中，需求往往是**多维度独立变化（彼此互不干扰，可以任意排列组合）**的。以电商支付为例，同时存在两个独立变化维度：
- **维度 1（支付通道）**：微信支付、支付宝、银联、Apple Pay（$M$ 种）；
- **维度 2（认证方式）**：扫码确认、小额免密、刷脸验证、指纹验证（$N$ 种）。

如果你用继承去硬凑它们的组合，就会触发**类爆炸（Class Explosion，子类数量随着需求维度呈乘法 $M \times N$ 失控增长的架构灾难）**：

```mermaid
flowchart TD
    subgraph BAD["反面教材：继承爆炸（M × N = 乘法失控）"]
        BP["BasePayment"] --> W1["WeChatQRCodePayment"]
        BP --> W2["WeChatPasswordlessPayment"]
        BP --> A1["AlipayQRCodePayment"]
        BP --> A2["AlipayPasswordlessPayment"]
    end

    subgraph GOOD["工业正解：组合 + Protocol（M + N = 加法扩展）"]
        PS["PaymentService\n(拥有 channel + auth)"] -->|has-a| PC["PaymentChannel 协议\nWeChat / Alipay / Fake"]
        PS -->|has-a| AS["AuthStrategy 协议\nQRCode / Passwordless"]
    end
```

- **继承版**：4 个通道 × 4 种认证 = **16 个子类**，改一行微信签名逻辑要改 4 个文件！
- **组合版**：4 个通道 + 4 种认证 = **8 个互不干扰的独立积木**，由 `PaymentService` 通过 **“has-a（拥有一个）”** 关系在运行时自由装配！

### 4.2 鸭子类型与 `typing.Protocol`：现代 Python 的优雅接口

Python 社区有一句名言：**“如果它走起来像鸭子、叫起来像鸭子，那它就是一只鸭子。”** 这就是**鸭子类型（Duck Typing，不关心对象继承自哪个父类，只关心它有没有实现我们需要的方法和属性）**。

在早期 Python 中，鸭子类型虽然灵活，但 IDE 和静态检查器看不懂“你到底需要哪些方法”。于是 Python 3.8+ 引入了 **`typing.Protocol`（协议类，一种声明“能力清单”的结构化接口：任何类只要实现了清单里的方法，无需显式继承该协议，就会被自动认定为合规实现）**——术语叫**结构化子类型（Structural Subtyping）**。

它的工程威力巨大：
1. **零侵入解耦**：`WeChatChannel` 和 `AlipayChannel` 根本不需要 `class WeChatChannel(PaymentChannel):` 去强绑定父类，第三方库里的类只要签名匹配也能直接接入；
2. **单元测试极度丝滑**：测试 `PaymentService` 时，随手写一个 4 行的 `FakeChannel` 传进去，就能在不调用真实微信支付接口、不花一分钱的情况下测完所有下单逻辑！这也是我们后面 `M05-L02`（FastAPI 分层架构与依赖注入）的核心基石！

### 4.3 Demo 3 实战：支付系统继承爆炸 vs 组合 + `Protocol` 重构

查看配套脚本 `demos/M02/L05/composition_over_inheritance.py` 完整源码：

```python
# 文件路径：demos/M02/L05/composition_over_inheritance.py
"""
M02-L05 Demo 3（核心 L2）：继承爆炸 vs 组合优于继承（Composition + Protocol）

业务场景：电商支付系统需要支持两个独立变化维度：
  1) 支付通道（微信支付 / 支付宝 / 未来新增 Apple Pay）
  2) 认证扣款方式（扫码确认 / 免密代扣 / 未来新增刷脸支付）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L05\\composition_over_inheritance.py
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ===========================================================================
# 反面教材：用多层继承硬凑组合 -> 类爆炸（M 个通道 × N 种认证 = M*N 个子类！）
# ===========================================================================
class BasePayment:
    def pay(self, amount: Decimal) -> str:
        raise NotImplementedError


class WeChatQRCodePayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 微信支付 + 扫码确认 -> 扣款 {amount:.2f} 元"


class WeChatPasswordlessPayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 微信支付 + 免密代扣 -> 扣款 {amount:.2f} 元"


class AlipayQRCodePayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 支付宝   + 扫码确认 -> 扣款 {amount:.2f} 元"


class AlipayPasswordlessPayment(BasePayment):
    def pay(self, amount: Decimal) -> str:
        return f"[继承版] 支付宝   + 免密代扣 -> 扣款 {amount:.2f} 元"


# 如果明天产品经理要加“银联、ApplePay”和“刷脸、指纹”：
# 4 个通道 × 4 种认证 = 16 个子类！改一行微信日志逻辑要改 4 个类！


# ===========================================================================
# 工业正解：组合优于继承（Composition）+ Protocol 鸭子类型接口
# ===========================================================================
class PaymentChannel(Protocol):
    """支付通道协议：只要实现了 channel_name 和 charge 方法，就自动满足该协议！"""

    channel_name: str

    def charge(self, amount: Decimal) -> str: ...


class AuthStrategy(Protocol):
    """认证方式协议：无需显式继承，只需提供同名同签名的方法即可（结构化子类型）。"""

    def verify(self, user_id: str, amount: Decimal) -> str: ...


# --- 维度 1：独立的支付通道积木（新增通道只需加 1 个类） ---
class WeChatChannel:
    channel_name = "微信支付"

    def charge(self, amount: Decimal) -> str:
        return f"调用微信网关扣款 {amount:.2f} 元"


class AlipayChannel:
    channel_name = "支付宝"

    def charge(self, amount: Decimal) -> str:
        return f"调用支付宝网关扣款 {amount:.2f} 元"


# --- 维度 2：独立的认证方式积木（新增认证只需加 1 个类） ---
class QRCodeAuth:
    def verify(self, user_id: str, amount: Decimal) -> str:
        return f"用户 {user_id} 扫码验证通过"


class PasswordlessAuth:
    def __init__(self, max_limit: Decimal = Decimal("200.00")) -> None:
        self.max_limit = max_limit

    def verify(self, user_id: str, amount: Decimal) -> str:
        if amount > self.max_limit:
            raise ValueError(f"金额 {amount} 超过免密上限 {self.max_limit}")
        return f"用户 {user_id} 小额免密放行"


# --- 核心服务：通过“组合（has-a）”自由装配两块积木 ---
@dataclass
class PaymentService:
    """
    组合（Composition）：PaymentService 既不是微信也不是扫码，
    它“拥有（has-a）”一个通道对象和一个认证对象，像插拔乐高一样自由组合！
    """

    channel: PaymentChannel
    auth: AuthStrategy

    def checkout(self, user_id: str, amount: Decimal) -> str:
        auth_log = self.auth.verify(user_id, amount)
        charge_log = self.channel.charge(amount)
        return f"[组合版] [{self.channel.channel_name}] {auth_log} -> {charge_log}"


def demo_inheritance_vs_composition() -> None:
    section("对比 1：继承版（2×2 就要写 4 个死板子类，扩展即爆炸）")
    for payment in (
        WeChatQRCodePayment(),
        WeChatPasswordlessPayment(),
        AlipayQRCodePayment(),
        AlipayPasswordlessPayment(),
    ):
        print(" ", payment.pay(Decimal("88.00")))

    section("对比 2：组合 + Protocol 版（2+2 块积木自由装配出 4 种能力）")
    wechat_qr = PaymentService(channel=WeChatChannel(), auth=QRCodeAuth())
    alipay_fast = PaymentService(
        channel=AlipayChannel(),
        auth=PasswordlessAuth(max_limit=Decimal("200.00")),
    )

    r1 = wechat_qr.checkout("u_1001", Decimal("599.00"))
    r2 = alipay_fast.checkout("u_1002", Decimal("88.00"))
    print(" ", r1)
    print(" ", r2)
    assert "微信支付" in r1 and "扫码验证通过" in r1
    assert "支付宝" in r2 and "小额免密放行" in r2

    # 验证免密超额拦截
    try:
        alipay_fast.checkout("u_1002", Decimal("500.00"))
    except ValueError as err:
        print("  超额免密拦截:", repr(err))

    section("对比 3：零侵入热插拔——单元测试用 FakeChannel 替换真实支付网关")

    class FakeChannel:
        """无需继承任何父类！只要长着 channel_name 和 charge，就是合格的 PaymentChannel。"""

        channel_name = "测试模拟网关"

        def charge(self, amount: Decimal) -> str:
            return f"模拟扣款 {amount:.2f} 元（不发真实网络请求）"

    test_svc = PaymentService(channel=FakeChannel(), auth=QRCodeAuth())
    r3 = test_svc.checkout("test_user", Decimal("1.00"))
    print(" ", r3)
    assert "测试模拟网关" in r3


if __name__ == "__main__":
    demo_inheritance_vs_composition()
    print("\n[OK] Demo 3 全部实验与断言通过！")
```

在 PowerShell 中运行 Demo 3：

```powershell
python .\demos\M02\L05\composition_over_inheritance.py
```

**预期终端输出**：

```text
==================================================================
  对比 1：继承版（2×2 就要写 4 个死板子类，扩展即爆炸）
==================================================================
  [继承版] 微信支付 + 扫码确认 -> 扣款 88.00 元
  [继承版] 微信支付 + 免密代扣 -> 扣款 88.00 元
  [继承版] 支付宝   + 扫码确认 -> 扣款 88.00 元
  [继承版] 支付宝   + 免密代扣 -> 扣款 88.00 元

==================================================================
  对比 2：组合 + Protocol 版（2+2 块积木自由装配出 4 种能力）
==================================================================
  [组合版] [微信支付] 用户 u_1001 扫码验证通过 -> 调用微信网关扣款 599.00 元
  [组合版] [支付宝] 用户 u_1002 小额免密放行 -> 调用支付宝网关扣款 88.00 元
  超额免密拦截: ValueError('金额 500.00 超过免密上限 200.00')

==================================================================
  对比 3：零侵入热插拔——单元测试用 FakeChannel 替换真实支付网关
==================================================================
  [组合版] [测试模拟网关] 用户 test_user 扫码验证通过 -> 模拟扣款 1.00 元（不发真实网络请求）

[OK] Demo 3 全部实验与断言通过！
```

> **代码细节顺手科普**：
> 1. **`def charge(self, amount: Decimal) -> str: ...` 里的三个点 `...` 是什么？**  
>    它不是“此处省略”，而是 Python 合法的内置字面量 **省略号（Ellipsis）**！在 `Protocol` 接口定义中，用 `...` 代替 `pass` 表示“这里只声明方法签名契约，具体实现由各个类自己去写”。
> 2. **警惕长相极其相似的双胞胎：`NotImplemented` vs `NotImplementedError`！**  
>    - **`NotImplemented`**（Demo 2 的 `__eq__` 里用了 `return NotImplemented`）：是一个**特殊返回值**，用于比较/运算魔术方法，礼貌告诉 Python“我不会跟这个类型比较，请试试调用对方的方法”；
>    - **`NotImplementedError`**（Demo 3 的 `BasePayment` 里用了 `raise NotImplementedError`）：是一个**异常类**，用于基类抽象方法占位，提醒子类“你必须重写这个方法，否则调用就直接崩溃报错”！
> 3. **什么时候该用继承，什么时候该用组合？**  
>    - **仅在严格 `is-a` 且层次极浅（1~2 层）时用继承**：如自定义异常继承 `Exception`、SQLAlchemy ORM 模型（数据库表映射类）继承 `Base`、Pydantic Schema（接口数据校验模型）继承 `BaseModel`；
>    - **凡是业务逻辑复用、多维度组合、未来可能需要替换实现（如支付/通知/存储）**：一律用 **组合 + `Protocol`**！

---

## 5. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 典型报错或诡异现象 | 根因剖析 | 正确修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | `TypeError: Foo.bar() takes 1 positional argument but 2 were given` | 定义类方法时忘了在第一个位置写 `self`！调用 `obj.bar(10)` 时 Python 自动传入 `(obj, 10)` 两个参数，而方法只声明了 1 个参数。 | 给实例方法补上第一个参数 `def bar(self, x):`。 |
| **坑 2** | `ValueError: mutable default <class 'list'> for field items is not allowed: use default_factory` | 在 `@dataclass` 里直接写了 `items: list[str] = []`，被 Python 主动拦下。 | 改用 `items: list[str] = field(default_factory=list)`（别忘了导入 `field`）。 |
| **坑 3** | `TypeError: unhashable type: 'Order'`（把自定义对象放进 `set` 或当 `dict` 键时） | 普通 `@dataclass`（默认 `frozen=False`）或手写了 `__eq__` 的类，会自动把 `__hash__` 设为 `None`，防止可变对象放进哈希表后被改坏。 | 如果它是不可变值对象，直接改用 `@dataclass(frozen=True)` 自动生成安全 `__hash__`；可变实体不应作为字典键，请改用它的唯一 ID（如 `order.order_id`）当键！ |
| **坑 4** | 两个不同实例的列表/字典数据竟然互相串改 | 把 `items = []` 定义在了 `class` 顶层（类属性），而不是 `__init__` 里的 `self.items = []`（实例属性）。 | 所有实例独享的可变状态一律在 `__init__` 里初始化，或使用 `@dataclass` + `field(default_factory=...)`。 |
| **坑 5** | 写了 `Protocol` 但传错对象时 Python 运行期没在传参那一刻就报错 | `Protocol` 默认是给 IDE 和 `mypy` 做的**静态类型检查**，Python 运行期按鸭子类型直到真正调用缺失的方法时才报 `AttributeError`。 | 搭配 `mypy`（`M02-L07` 实操）在代码运行前 0 成本静态扫出所有接口不匹配问题！ |

---

## 6. 分层练习与自测验收闭环

### 6.1 基础巩固题（3 题）

**题 1（概念辨析与排错）**：  
下面这段代码哪里有 Bug？运行后会打印什么结果？该如何用最现代的方式改写？

```python
class TagManager:
    tags: list[str] = []

    def add_tag(self, tag: str) -> None:
        self.tags.append(tag)

m1 = TagManager()
m2 = TagManager()
m1.add_tag("python")
print(m2.tags)
```

**题 2（PowerShell 单行实测：`@dataclass` 判等与 `frozen` 哈希）**：  
在 Windows 11 PowerShell 中用 `python -c` 编写单行命令：定义一个 `@dataclass(frozen=True)` 的 `Point(x: int, y: int)`，验证 `Point(1, 2) == Point(1, 2)` 为 `True`，且 `len({Point(1, 2), Point(1, 2), Point(3, 4)}) == 2`。

**题 3（动手编码：不可变值对象与受控实体）**：  
设计一个 `@dataclass(frozen=True, slots=True)` 的值对象 `CouponCode(code: str, discount_amount: Decimal)`，以及一个普通 `@dataclass` 的 `OrderSummary(order_id: str, subtotal: Decimal, coupons: list[CouponCode] = field(default_factory=list))`。要求为 `OrderSummary` 添加一个 `@property` 只读属性 `final_amount -> Decimal`，自动计算扣减所有优惠券后的应付金额（最低为 `Decimal("0.00")`，不可为负）。

---

### 6.2 进阶实战题（2 题）

**题 4（架构实战：组合 + `Protocol` 设计多渠道告警通知服务）**：  
后端运维监控系统需要在触发故障时发送告警，且包含两个独立维度：
- **消息格式化器（`AlertFormatter` Protocol）**：`format(title: str, detail: str) -> str`，实现两种：`PlainTextFormatter`（纯文本）与 `MarkdownFormatter`（带 `**加粗**` 标题）；
- **发送通道（`AlertSender` Protocol）**：`send(message: str) -> str`，实现两种：`EmailSender` 与 `WeComSender`（企业微信）。

请用 `@dataclass` 编写 `AlertService(formatter: AlertFormatter, sender: AlertSender)`，提供 `notify(title: str, detail: str) -> str` 方法，并验证可以自由组合出“Markdown + 企业微信”与“纯文本 + 邮件”，同时写一个 `InMemorySender`（把发出的消息存进内部列表，不发真实网络请求）完成无网络自测！

**题 5（深度思考：什么时候不该用 `@dataclass(frozen=True)`？）**：  
假设你给一个 `@dataclass(frozen=True)` 类写了一个字段 `tags: list[str] = field(default_factory=list)`：
1. 你能执行 `obj.tags = ["new"]` 吗？为什么？
2. 你能执行 `obj.tags.append("new")` 吗？为什么？
3. 这个对象还能安全放进 `set` 里吗？如果希望“彻底不可变且可哈希”，`tags` 应该改用什么容器类型？

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
- **Bug 根因**：`tags: list[str] = []` 写在了类体顶层，变成了**可变类属性**，导致 `m1` 和 `m2` 共享同一个列表对象。
- **运行结果**：打印 `['python']`（`m2` 明明没加过标签，却莫名出现了 `m1` 加的标签）。
- **现代改写**：
```python
from dataclasses import dataclass, field


@dataclass
class TagManager:
    tags: list[str] = field(default_factory=list)

    def add_tag(self, tag: str) -> None:
        self.tags.append(tag)
```

#### 题 2 参考答案
在 Windows 11 PowerShell 中执行：
```powershell
python -c "from dataclasses import dataclass`n@dataclass(frozen=True)`nclass Point: x: int; y: int`np1, p2, p3 = Point(1, 2), Point(1, 2), Point(3, 4)`nprint(p1 == p2, len({p1, p2, p3}))"
```
**预期输出**：
```text
True 2
```

#### 题 3 参考答案
```python
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class CouponCode:
    code: str
    discount_amount: Decimal


@dataclass
class OrderSummary:
    order_id: str
    subtotal: Decimal
    coupons: list[CouponCode] = field(default_factory=list)

    @property
    def final_amount(self) -> Decimal:
        # 注意：sum 第二个参数传入 Decimal("0.00") 作为初始值，防止列表为空时返回整数 0
        total_discount = sum((c.discount_amount for c in self.coupons), Decimal("0.00"))
        return max(self.subtotal - total_discount, Decimal("0.00"))


if __name__ == "__main__":
    order = OrderSummary("ORD-100", Decimal("100.00"))
    order.coupons.append(CouponCode("NEW20", Decimal("20.00")))
    order.coupons.append(CouponCode("VIP90", Decimal("90.00")))
    assert order.final_amount == Decimal("0.00")
    print("题 3 验证通过，实付金额:", order.final_amount)
```

#### 题 4 参考答案
```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class AlertFormatter(Protocol):
    def format(self, title: str, detail: str) -> str: ...


class AlertSender(Protocol):
    def send(self, message: str) -> str: ...


class PlainTextFormatter:
    def format(self, title: str, detail: str) -> str:
        return f"[{title}] {detail}"


class MarkdownFormatter:
    def format(self, title: str, detail: str) -> str:
        return f"**{title}**\n> {detail}"


class EmailSender:
    def send(self, message: str) -> str:
        return f"[Email已发] {message}"


class WeComSender:
    def send(self, message: str) -> str:
        return f"[企业微信已发] {message}"


@dataclass
class InMemorySender:
    sent_messages: list[str] = field(default_factory=list)

    def send(self, message: str) -> str:
        self.sent_messages.append(message)
        return f"[内存记录] 共 {len(self.sent_messages)} 条"


@dataclass
class AlertService:
    formatter: AlertFormatter
    sender: AlertSender

    def notify(self, title: str, detail: str) -> str:
        text = self.formatter.format(title, detail)
        return self.sender.send(text)


if __name__ == "__main__":
    mem = InMemorySender()
    svc = AlertService(formatter=MarkdownFormatter(), sender=mem)
    svc.notify("DB延迟告警", "PostgreSQL P99 超过 500ms")
    assert len(mem.sent_messages) == 1
    assert "**DB延迟告警**" in mem.sent_messages[0]
    print("题 4 组合告警服务自测通过:", mem.sent_messages)
```

#### 题 5 参考答案
1. **不能**执行 `obj.tags = ["new"]`：`frozen=True` 禁止给实例的任何属性重新贴便利贴（赋值），会抛 `FrozenInstanceError`。
2. **可以**执行 `obj.tags.append("new")`：和 `M02-L03` 学过的“元组套列表”原理完全一致！`frozen` 只锁住了外层属性槽位不让换绑，但里面的 `list` 本身依然是可变对象！
3. **不能**放进 `set` 里！因为 `@dataclass(frozen=True)` 自动生成的 `__hash__` 会对所有字段组成的元组求哈希，遇到里面的 `list` 会立刻报 `TypeError: unhashable type: 'list'`。要做到“彻底不可变且可哈希”，应当把 `tags` 改用 **`tuple[str, ...]`**（例如 `tags: tuple[str, ...] = ()`）！

</details>

---

### 6.4 本节自测验收清单（DoD）

完成以下全部 5 项打勾，即可正式进入下一节 `M02-L06`（异常治理、文件 I/O 与模块化包管理）：

- [ ] 已在 Windows 11 PowerShell 下完整跑通 `oop_basics_and_class_attr_trap.py`、`dataclass_magic.py`、`composition_over_inheritance.py` 并全部看到 `[OK]`。
- [ ] 能用自己的话解释 `self` 的本质、可变类属性为什么会跨实例串改，以及 `@property` 如何做只读保护。
- [ ] 能解释为什么重写 `__eq__` 后默认不可哈希，并熟练使用 `@dataclass(frozen=True, slots=True)` 与 `field(default_factory=...)`。
- [ ] 能向他人讲清为什么“组合优于继承”，并能用 `Protocol` 写出无需显式继承即可热插拔 Mock 的服务类。
- [ ] 已独立完成至少 2 道基础题 + 1 道进阶实战题（强烈建议亲手写一遍题 4 的组合告警服务）。
