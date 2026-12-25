# M03-L02｜闭包与装饰器：面向切面编程（AOP）思维

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 2 / 6 单元）  
> **前置依赖**：`M02-L04`（一等函数、LEGB 作用域与 `nonlocal`）、`M03-L01`（生成器与指数退避思路）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L02/closure_late_binding.py`（L2 Demo 1：闭包 `__closure__` 细胞对象透视、循环“晚绑定”陷阱复现与 3 种修复方案）
> - `demos/M03/L02/decorator_timing_and_aop.py`（L2 Demo 2：`@dec` 定义期执行真相、`@functools.wraps`、多层装饰器洋葱模型、耗时 `@timed` 与 `@lru_cache` 缓存实测）
> - `demos/M03/L02/retry_decorator.py`（L2 核心 Demo 3：从零手写工业级带参指数退避重试装饰器 `@retry`，含异常白名单与 3 大后端场景实测）

---

## 0. 本节学习导航与知识点难度分析

回顾前面学过的课程，其实你已经不知不觉见过好几次长着 `@` 符号的神秘“小帽子”了：
- `@dataclass`（`M02-L05` 自动生成数据类方法）
- `@property`（把方法变成只读属性）
- `@pytest.mark.parametrize`（`M02-L07` 批量参数化测试用例）
- 未来在 `M05` FastAPI 里，你几乎每一行接口都会写 `@app.get("/api/v1/orders")`、`@require_roles("admin")`！

它们全都有一个共同的名字——**装饰器（Decorator，在不改动原函数内部代码的前提下，给函数外层“套上一件功能马甲”来增强行为的机制）**。而装饰器之所以能“记住”原函数和外部配置参数，靠的正是它的底层基石——**闭包（Closure）**。

在资深后端工程中，装饰器承载着一种极具威力的架构思想——**面向切面编程（AOP，Aspect-Oriented Programming）**：把散落在几十个业务函数里的**横切关注点（Cross-Cutting Concerns，横跨多个不相关业务模块、每个地方都要重复写一遍的通用非业务需求，如打日志、算耗时、查权限、失败重试、缓存加速）**抽离出来，像“切面贴片”一样按需贴到目标函数上，让业务代码永远保持干净纯粹。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| `functools.wraps` 保留函数元信息 | `L1` | 不理解为什么写了装饰器还要多加一行 `@wraps(func)`；不知道不写它会导致日志里所有函数名全变成 `wrapper`，甚至让依赖函数签名和文档字符串的 FastAPI / 调试器错乱。 |
| **L2 难点 1：闭包（Closure）与自由变量捕获** | `L2` | ① 以为外层函数 `return` 之后，里面所有局部变量就全销毁了，想不通内层函数为什么还能记住并修改外层变量；② **循环闭包“晚绑定（Late Binding）”陷阱**：在 `for` 循环里创建一堆 `lambda` 回调，运行时居然全部算成循环最后一个值，百思不得其解！ |
| **L2 难点 2：无参/带参装饰器执行时机与三层嵌套** | `L2` | ① 误以为 `@dec` 是在调用 `foo()` 时才去装饰 `foo`（错！它是在**模块导入/函数定义的那一瞬间**就立刻装配完了）；② 写无参装饰器（两层 `def`）还行，一写带参装饰器 `@retry(max_attempts=3)` 就绕晕在**三层嵌套 `def`** 里，分不清哪一层收参数、哪一层收 `func`、哪一层收 `*args, **kwargs`；③ 多层装饰器叠加时，分不清谁先装配、谁先执行。 |
| **L2 难点 3：工程实战（耗时 / 缓存 / 指数退避重试）** | `L2` | 写重试装饰器时图省事写 `except Exception:` 一把梭，结果把“参数填错/余额不足”也疯狂重试，引发**重试风暴**拖垮下游；或者忘记在耗尽次数后 `raise` 导致静默吞异常返回 `None`。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：闭包底层与循环晚绑定陷阱** | **随身背包（Cell）vs 共享储物柜**：正常闭包像给每个出发的员工发一个独立背包；而在 `for` 循环里直接写 `lambda` 捕获循环变量，就像让 3 个员工共用**同一个储物柜钥匙**——等他们干活打开柜子时，里面只剩下最后放进去的那件东西！ | `demos/M03/L02/closure_late_binding.py` | 打印 `__code__.co_freevars` 与 `cell.cell_contents` 亲眼看到自由变量存活；循环 `lambda` 实测全部返回 `[12, 12, 12]` 且 3 个 `cell` 的内存 `id` **完全相同**；对比默认参数、工厂函数与 `functools.partial` 三种修复方案。 | 闭包按**变量引用（cell 对象）**捕获而非按当下数值拷贝；晚绑定发生在调用期而非定义期。 |
| **Demo 2（L2）：执行时机、`@wraps`、洋葱模型与 AOP** | **穿外套与进安检门**：`@route` 是在“建大楼（导入模块）”时把门牌挂到总台；多层装饰器像穿了两层外套，穿衣（装配）先穿里层再穿外层，出门查证件（调用）先过外层鉴权再过内层日志！ | `demos/M03/L02/decorator_timing_and_aop.py` | 一次都没调用 `health_check()`，路由表里却已自动注册；没写 `@wraps` 时函数名惨变 `'wrapper'`；打印完整洋葱轨迹；`@timed + @lru_cache` 让查询耗时从 **60.67 ms** 暴降至 **0.006 ms**！ | `@dec` 等价于 `func = dec(func)` 的定义期赋值；AOP 将横切关注点与核心业务解耦。 |
| **Demo 3（核心 L2）：工业级指数退避 `@retry` 装饰器** | **打电话占线重拨策略**：对方信号不好（瞬态故障），第 1 次等 0.05 秒、第 2 次等 0.1 秒指数拉长再打；但如果语音提示“您拨打的是空号”（业务参数错），绝不傻傻重拨 3 次，立刻挂断报错！ | `demos/M03/L02/retry_decorator.py` | 场景 1 经历 `0.050s → 0.100s` 退避第 3 次自愈成功；场景 2 遇到 `InvalidOrderError` 第 1 次立刻失败（0 多余重试）；场景 3 耗尽 3 次后原样抛出 `503` 异常。 | 带参装饰器的三层嵌套职责分离；异常白名单（防重试风暴）与指数退避（防雪崩）。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **看穿闭包与晚绑定**：能解释 `cell` 对象如何让自由变量在函数返回后继续存活，一眼识破并修复循环闭包晚绑定 Bug。
2. **不查资料手写通用带参装饰器**：牢记“外层收配置 → 中层收 `func` → 内层 `@wraps(func)` 包装执行”的三层结构，能写出带类型注解的工业级装饰器。
3. **精准回答执行时机**：能清楚向他人解释 `@dec` 语法糖在**模块导入/定义期**执行什么、在**函数调用期**执行什么，以及多层装饰器的洋葱顺序。

---

## 1. 环境准备：进入工作区并激活环境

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

## 2. 深入闭包（Closure）：自由变量与循环“晚绑定”陷阱（L2）

### 2.1 到底什么才叫“闭包”？（零黑盒定义）

在 `M02-L04` 我们学过 LEGB 作用域和 `nonlocal`。现在把拼图合上——同时满足以下 **3 个条件**，就构成了一个**闭包（Closure，携带着外层函数局部变量的“有记忆的函数”）**：

1. 有一个嵌套函数（内层函数定义在外层函数里面）；
2. 内层函数引用了外层函数的局部变量——这个被跨层引用的变量，在编译原理中叫做**自由变量（Free Variable，既不是自己内部定义、也不是模块全局的变量）**；
3. 外层函数把内层函数**作为对象 `return` 出去**。

你一定会问：“外层函数明明已经 `return` 结束了，为什么它的局部变量没有被回收？”

真相非常直观：Python 编译器在编译代码时，一旦发现内层函数用到了外层变量，就不会把这个变量随便扔在用完即毁的栈帧里，而是专门给它造一个堆内存小盒子——**细胞对象（Cell Object）**，并挂在内层函数的 `__closure__` 属性上！这样外层函数虽然功成身退了，内层函数依然背着这个“装满自由变量的随身背包”到处跑！

### 2.2 经典爆雷：循环创建闭包时的“晚绑定（Late Binding）”

理解了 `cell` 盒子，你就立刻能看穿 Python 面试和实战中最臭名昭著的暗坑——**晚绑定（Late Binding，闭包不是在定义那一刻把外层变量的数值拍照片存下来，而是直到闭包真正被调用时，才打开 `cell` 盒子读取里面当时的最新值）**！

如果在 `for offset in range(3):` 循环里连续创建 3 个 `lambda x: x + offset`，整个循环作用域里**只有一个名叫 `offset` 的变量**，所以 3 个 `lambda` 绑定的全都是**同一个 `cell` 盒子**！等循环结束时，盒子里的 `offset` 已经变成了 `2`，以后无论调用这 3 个函数里的哪一个，打开盒子看到的都是 `2`！

### 2.3 Demo 1 实战：透视 `cell` 铁证与 3 种工业级修复

完整阅读 `demos/M03/L02/closure_late_binding.py`：

```python
# 文件路径：demos/M03/L02/closure_late_binding.py
"""
M03-L02 Demo 1：闭包（Closure）底层透视、循环“晚绑定”陷阱与工业级修复

演示内容：
  1. 透视闭包的底层细胞对象（__closure__ 与 co_freevars）：外层函数退出后，自由变量为何还活着？
  2. 复现高频经典大坑：循环创建 lambda/函数时的“晚绑定（Late Binding）”全部打印最后一个值！
  3. 三种工业级修复方案：默认参数冻结值 / 工厂函数 / functools.partial（最推荐）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L02\\closure_late_binding.py
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 透视闭包本质：外层函数早已 return，自由变量却装在 cell 盒子里继续存活
# ==============================================================================
def make_rate_quota(service_name: str, initial_quota: int) -> Callable[[], str]:
    """
    外层函数创建一个带独立私有状态的“配额发放器”。
    - service_name 和 remaining 属于外层函数作用域（Enclosing）；
    - 内层函数 consume 引用了它们，成为它们的“自由变量（Free Variables）”；
    - 当 make_rate_quota 返回 consume 时，Python 会把这两个变量打包进 cell 对象随身携带！
    """
    remaining = initial_quota

    def consume() -> str:
        nonlocal remaining  # 修改外层自由变量必须声明 nonlocal
        if remaining <= 0:
            return f"[{service_name}] 配额已耗尽 (剩余 0)"
        remaining -= 1
        return f"[{service_name}] 放行成功 (剩余 {remaining})"

    return consume


def demo_closure_internals() -> None:
    section("1. 透视闭包底层：__code__.co_freevars 与 __closure__ 细胞对象")

    sms_quota = make_rate_quota("SMS-Gateway", 2)
    pay_quota = make_rate_quota("Pay-Gateway", 1)

    print("sms_quota 捕获的自由变量名 (co_freevars):", sms_quota.__code__.co_freevars)
    assert sms_quota.__closure__ is not None
    print(
        "调用前 cell 盒子里的内容:                ",
        [cell.cell_contents for cell in sms_quota.__closure__],
    )

    print("调用第 1 次:", sms_quota())
    print("调用第 2 次:", sms_quota())
    print("调用第 3 次:", sms_quota())
    print(
        "调用后 cell 盒子里的内容:                ",
        [cell.cell_contents for cell in sms_quota.__closure__],
    )
    # 两个闭包各自拥有完全独立的 cell 盒子，互不串扰！
    print("独立的 pay_quota 第 1 次:", pay_quota())
    assert pay_quota() == "[Pay-Gateway] 配额已耗尽 (剩余 0)"


# ==============================================================================
# 2. 经典爆雷：循环创建闭包时的“晚绑定（Late Binding）”陷阱
# ==============================================================================
def demo_late_binding_trap() -> None:
    section("2. 经典爆雷：循环创建闭包为何全部算成了最后一个值？")

    buggy_adders: list[Callable[[int], int]] = []
    for offset in range(3):  # offset 依次是 0, 1, 2
        # ❌ 陷阱：lambda 里并没有在循环当下记住 offset 的“值”，
        # 而是记住了“去外层作用域找名叫 offset 的那个 cell 盒子”！
        buggy_adders.append(lambda x: x + offset)

    # 循环结束时，那个唯一的 offset 盒子里最终躺着的是 2！
    buggy_results = [fn(10) for fn in buggy_adders]
    print("期望结果 (10+0, 10+1, 10+2): [10, 11, 12]")
    print(f"实际结果 (晚绑定全中招！):    {buggy_results}")

    # 拿出铁证：查看 3 个函数各自 __closure__ 里 cell 对象的内存地址 id()
    cell_ids = [id(fn.__closure__[0]) for fn in buggy_adders if fn.__closure__ is not None]
    cell_values = [fn.__closure__[0].cell_contents for fn in buggy_adders if fn.__closure__ is not None]
    print(f"铁证：3 个函数的 cell 对象 id 完全相同 -> {cell_ids}")
    print(f"铁证：这个共享 cell 里的当前值全都是 -> {cell_values}")
    assert buggy_results == [12, 12, 12]
    assert len(set(cell_ids)) == 1


# ==============================================================================
# 3. 三种工业级修复方案：默认参数冻结 / 工厂函数 / functools.partial
# ==============================================================================
def make_adder(fixed_offset: int) -> Callable[[int], int]:
    """工厂函数：每次调用都会创建一个全新的局部作用域与独立的 cell 盒子。"""

    def add(x: int) -> int:
        return x + fixed_offset

    return add


def add_two_numbers(base: int, offset: int) -> int:
    return base + offset


def demo_late_binding_fixes() -> None:
    section("3. 工业级修复方案：默认参数冻结 / 工厂函数 / functools.partial")

    # 解法 A：利用“函数默认参数在定义瞬间立刻求值”的特性冻结当前值
    fixed_by_default = [lambda x, fixed_offset=i: x + fixed_offset for i in range(3)]
    res_a = [fn(10) for fn in fixed_by_default]
    print(f"[解法 A - 默认参数冻结]    {res_a}")

    # 解法 B：通过外层工厂函数为每次迭代制造独立作用域（最易读，推荐用于复杂逻辑）
    fixed_by_factory = [make_adder(i) for i in range(3)]
    res_b = [fn(10) for fn in fixed_by_factory]
    factory_cell_ids = [
        id(fn.__closure__[0]) for fn in fixed_by_factory if fn.__closure__ is not None
    ]
    print(f"[解法 B - 工厂函数隔离]    {res_b} | 3 个 cell 的 id 互不相同: {len(set(factory_cell_ids)) == 3}")

    # 解法 C：使用标准库 functools.partial 提前固定部分参数（零闭包陷阱，最简洁！）
    fixed_by_partial = [partial(add_two_numbers, offset=i) for i in range(3)]
    res_c = [fn(10) for fn in fixed_by_partial]
    print(f"[解法 C - functools.partial] {res_c}")

    assert res_a == res_b == res_c == [10, 11, 12]


def main() -> None:
    demo_closure_internals()
    demo_late_binding_trap()
    demo_late_binding_fixes()
    print("\n[OK] Demo 1 全部演示与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L02\closure_late_binding.py
```

**实测预期终端输出**（`cell` 内存地址每次运行不同，但 3 个数字必定完全一致）：

```text
====================================================================
 1. 透视闭包底层：__code__.co_freevars 与 __closure__ 细胞对象
====================================================================
sms_quota 捕获的自由变量名 (co_freevars): ('remaining', 'service_name')
调用前 cell 盒子里的内容:                 [2, 'SMS-Gateway']
调用第 1 次: [SMS-Gateway] 放行成功 (剩余 1)
调用第 2 次: [SMS-Gateway] 放行成功 (剩余 0)
调用第 3 次: [SMS-Gateway] 配额已耗尽 (剩余 0)
调用后 cell 盒子里的内容:                 [0, 'SMS-Gateway']
独立的 pay_quota 第 1 次: [Pay-Gateway] 放行成功 (剩余 0)

====================================================================
 2. 经典爆雷：循环创建闭包为何全部算成了最后一个值？
====================================================================
期望结果 (10+0, 10+1, 10+2): [10, 11, 12]
实际结果 (晚绑定全中招！):    [12, 12, 12]
铁证：3 个函数的 cell 对象 id 完全相同 -> [1838713593168, 1838713593168, 1838713593168]
铁证：这个共享 cell 里的当前值全都是 -> [2, 2, 2]

====================================================================
 3. 工业级修复方案：默认参数冻结 / 工厂函数 / functools.partial
====================================================================
[解法 A - 默认参数冻结]    [10, 11, 12]
[解法 B - 工厂函数隔离]    [10, 11, 12] | 3 个 cell 的 id 互不相同: True
[解法 C - functools.partial] [10, 11, 12]

[OK] Demo 1 全部演示与断言通过！
```

> **代码细节顺手科普**：
> - **`functools.partial`（偏函数）**：标准库提供的参数“提前锁定器”。`partial(add_two_numbers, offset=2)` 会生成一个新可调用对象，把 `offset` 焊死为 `2`，以后只要传剩下的 `base` 即可，既不需要写 `lambda` 又天然免疫晚绑定陷阱，是工程代码里最清爽的写法！

---

## 3. 装饰器本质：执行时机、`@functools.wraps` 与洋葱模型（L2 / L1）

### 3.1 破除神秘感：`@decorator` 只是两行代码的“语法糖”

**语法糖（Syntactic Sugar，让代码更简洁优雅、但底层逻辑 100% 等价于普通写法的快捷语法）**。在 Python 解释器眼里，下面左右两段代码是**绝对完全等价**的：

| 优雅的 `@` 装饰器写法 | Python 底层实际执行的代码 |
| :--- | :--- |
| ```python<br>@timed<br>def fetch_data():<br>    ...<br>``` | ```python<br>def fetch_data():<br>    ...<br>fetch_data = timed(fetch_data)<br>``` |
| ```python<br>@route("/api/users")<br>def list_users():<br>    ...<br>``` | ```python<br>def list_users():<br>    ...<br>list_users = route("/api/users")(list_users)<br>``` |

看懂右边那行 `fetch_data = timed(fetch_data)`，所有装饰器面试题瞬间迎刃而解：
1. **装饰器什么时候执行？** 只要 Python 执行到 `def fetch_data():` 定义结束的那一刻（通常就是**模块被 `import` 导入或脚本启动加载时**），`timed(fetch_data)` 就会**立刻运行**！哪怕你一整天一次都没调用过 `fetch_data()`，装饰器外层的装配代码也早就跑完了；而内部的 `wrapper()` 函数体，则是等到真正调用 `fetch_data()` 时才执行！
2. **为什么 FastAPI 写 `@app.get("/users")` 不用手动调函数就能自动生成整个网站路由表？** 正是利用了“模块导入期装饰器立刻执行”的特性——导入路由文件那一瞬间，`@app.get` 就把你的路径和函数登记进全局路由字典了！
3. **为什么必须写 `@functools.wraps(func)`？** 因为 `fetch_data = timed(fetch_data)` 把原来的变量名重新指向了内层的 `wrapper` 函数！如果不给 `wrapper` 贴上 `@functools.wraps(func)`，原函数的**元信息（Metadata，描述函数身份的 `__name__` 名字、`__doc__` 文档字符串与参数签名）**就会全部被 `wrapper` 覆写抹掉！日志里会满屏打印 `[TIMED] wrapper 耗时`，FastAPI 自动文档也会直接崩坏。加上 `@wraps(func)` 后，它会自动把原函数身份完整拷贝过来，还附赠一个 `func.__wrapped__` 逃生舱属性让你随时拿到未装饰的原始函数！

### 3.2 多层装饰器叠加：“洋葱模型”一眼看穿

当一个函数头上叠了两顶帽子时：

```python
@outer_auth   # 外层（上面）
@inner_log    # 内层（下面）
def create_order():
    ...
```

它底层等价于：`create_order = outer_auth(inner_log(create_order))`。请记住这个黄金画面——**洋葱模型（Onion Model）**：

```mermaid
flowchart LR
    subgraph 装配期["1. 定义/导入期：由下往上穿衣服（内 -> 外）"]
        direction BT
        Core0["原始 create_order"] -->|"第 1 步套上"| L1["inner_log 包装"]
        L1 -->|"第 2 步套上"| L2["outer_auth 包装"]
    end
    subgraph 调用期["2. 运行调用期：洋葱进出（外 -> 内 -> 核心 -> 内 -> 外）"]
        direction LR
        E1["进入 outer_auth"] --> E2["进入 inner_log"] --> Core["执行 create_order"] --> X2["离开 inner_log"] --> X1["离开 outer_auth"]
    end
```

### 3.3 现代 Python 类型注解小贴士：`ParamSpec` 与 `TypeVar`

在下面的 Demo 2 和 Demo 3 顶部，你会看到这两行现代类型注解工具：
```python
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")
```
- **`TypeVar("R")`（类型变量）**：代表原函数的**返回值类型**（原函数返回 `str`，装饰后依然精确返回 `str`）；
- **`ParamSpec("P")`（参数规格变量）**：代表原函数的**整套参数列表（位置参数 `P.args` + 关键字参数 `P.kwargs`）**。写 `def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:` 后，VS Code 和 `mypy` 依然能完美提示被装饰函数的原始参数名和类型，不会退化成失去检查的 `Any`！
- **3 秒拆解 `Callable[[Callable[P, R]], Callable[P, R]]`**：别被多层方括号吓到，从里往外读就行——`Callable[P, R]` 是“原函数”，所以外层意思就是**“吃进一个原函数，吐出一个参数和返回值完全相同的新函数”**（即装饰器本尊）！

### 3.4 Demo 2 实战：执行时机、`@wraps`、洋葱模型与 AOP 耗时/缓存

完整阅读 `demos/M03/L02/decorator_timing_and_aop.py`：

```python
# 文件路径：demos/M03/L02/decorator_timing_and_aop.py
"""
M03-L02 Demo 2：装饰器执行时机、functools.wraps、洋葱叠加与 AOP 耗时/缓存实战

演示内容：
  1. @decorator 语法糖的本质：它是在“函数定义/模块导入期”立刻执行，而不是等函数被调用时才执行！
  2. 不写 @functools.wraps(func) 的惨痛后果 vs 正确保留原函数元信息（__name__/__doc__/__wrapped__）
  3. 多层装饰器叠加时的“洋葱模型”执行顺序
  4. 面向切面编程（AOP）实战：零侵入耗时监控 @timed + @functools.lru_cache 缓存提速实测

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L02\\decorator_timing_and_aop.py
"""

from __future__ import annotations

import time
from collections.abc import Callable
from functools import lru_cache, wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 铁证：@decorator 在“定义期（导入期）”就立刻运行！
# ==============================================================================
ROUTE_REGISTRY: dict[str, Callable[..., str]] = {}


def route(path: str) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """
    迷你版 FastAPI @app.get("/...") 路由注册器！
    注意：注册动作发生在“装配装饰器”的那一瞬间，此时路由处理函数一次都还没被调用！
    """

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        print(f"  [定义期触发] 正在把函数 {func.__name__!r} 注册到路由表: {path}")
        ROUTE_REGISTRY[path] = func  # type: ignore[assignment]
        return func

    return decorator


def demo_execution_timing() -> None:
    section("1. 装饰器执行时机：定义期（导入期）立刻装配，调用期才跑 wrapper")

    print(">>> 即将定义带 @route 装饰器的两个函数（注意：我们接下来完全不调用它们！）")

    @route("/api/v1/health")
    def health_check() -> str:
        return "ok"

    @route("/api/v1/users")
    def list_users() -> str:
        return "['alice', 'bob']"

    print(">>> 函数定义完毕，尚未调用任何业务函数！此时路由表内容：")
    print("   ", {k: v.__name__ for k, v in ROUTE_REGISTRY.items()})
    assert set(ROUTE_REGISTRY.keys()) == {"/api/v1/health", "/api/v1/users"}
    # 真正调用时才执行业务函数体
    assert ROUTE_REGISTRY["/api/v1/health"]() == "ok"
    assert list_users() == "['alice', 'bob']"


# ==============================================================================
# 2. 为什么必须写 @functools.wraps(func)？
# ==============================================================================
def bad_decorator(func: Callable[P, R]) -> Callable[P, R]:
    """❌ 忘记写 @wraps(func)：原函数的名字和文档会被 wrapper 彻底覆盖！"""

    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return func(*args, **kwargs)

    return wrapper


def good_decorator(func: Callable[P, R]) -> Callable[P, R]:
    """✅ 正确使用 @wraps(func)：完整保留 __name__、__doc__、类型签名与 __wrapped__。"""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return func(*args, **kwargs)

    return wrapper


def demo_functools_wraps() -> None:
    section("2. @functools.wraps(func) 对比：不写它会把原函数“冒名顶替”")

    @bad_decorator
    def charge_card(amount: float) -> str:
        """执行信用卡扣款业务。"""
        return f"charged {amount}"

    @good_decorator
    def refund_card(amount: float) -> str:
        """执行信用卡退款业务。"""
        return f"refunded {amount}"

    print(f"[没写 @wraps] __name__={charge_card.__name__!r}, __doc__={charge_card.__doc__!r}")
    print(f"[写了 @wraps] __name__={refund_card.__name__!r}, __doc__={refund_card.__doc__!r}")
    print(f"[写了 @wraps] 还能通过 __wrapped__ 拿到原始未装饰函数: {hasattr(refund_card, '__wrapped__')}")

    assert charge_card.__name__ == "wrapper"
    assert charge_card.__doc__ is None
    assert refund_card.__name__ == "refund_card"
    assert refund_card.__doc__ == "执行信用卡退款业务。"
    assert hasattr(refund_card, "__wrapped__")


# ==============================================================================
# 3. 多层装饰器叠加：洋葱模型（装配由下往上，执行由上往下进、由下往上出）
# ==============================================================================
def make_trace_layer(layer_name: str, events: list[str]) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        events.append(f"装配:{layer_name}")

        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            events.append(f"进入:{layer_name}")
            result = func(*args, **kwargs)
            events.append(f"离开:{layer_name}")
            return result

        return wrapper

    return decorator


def demo_stacking_onion_model() -> None:
    section("3. 多层装饰器叠加：洋葱模型执行顺序可视化")

    events: list[str] = []

    @make_trace_layer("外层-鉴权", events)
    @make_trace_layer("内层-日志", events)
    def create_order() -> str:
        events.append("执行:核心下单逻辑")
        return "ORDER-9527"

    print("定义完成后的装配顺序（从下往上）:", events)
    events.clear()

    order_id = create_order()
    print(f"调用返回: {order_id}")
    print("调用时的洋葱轨迹（先外后内进，先内后外出）:")
    print("  " + " -> ".join(events))

    assert events == [
        "进入:外层-鉴权",
        "进入:内层-日志",
        "执行:核心下单逻辑",
        "离开:内层-日志",
        "离开:外层-鉴权",
    ]


# ==============================================================================
# 4. AOP 工程实战：耗时监控 @timed + 标准库 @lru_cache 缓存提速
# ==============================================================================
def timed(func: Callable[P, R]) -> Callable[P, R]:
    """面向切面（AOP）耗时监控装饰器：不改业务函数一行代码即可自动记录执行耗时。"""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        t0 = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            elapsed_ms = (time.perf_counter() - t0) * 1000
            print(f"  [TIMED] {func.__name__} 耗时: {elapsed_ms:.3f} ms")

    return wrapper


@timed
@lru_cache(maxsize=128)
def fetch_product_price(sku_id: str) -> float:
    """模拟慢速数据库查询（首次查库耗 60ms，命中缓存后 < 0.01ms）。"""
    time.sleep(0.06)
    return 199.0 if sku_id == "SKU-100" else 99.0


def demo_aop_timed_and_cache() -> None:
    section("4. AOP 实战：@timed 耗时监控 + @lru_cache 缓存命中实测")

    print("第 1 次查询 SKU-100（冷启动，必须查库）：")
    p1 = fetch_product_price("SKU-100")

    print("第 2 次查询 SKU-100（命中内存缓存，毫秒归零！）：")
    p2 = fetch_product_price("SKU-100")

    print("第 3 次查询 SKU-100（继续命中缓存）：")
    p3 = fetch_product_price("SKU-100")

    # 注意：因为外层是 @timed，被包装的 lru_cache 对象可通过 __wrapped__ 查看命中统计
    cache_stats = fetch_product_price.__wrapped__.cache_info()  # type: ignore[attr-defined]
    print(f"缓存统计 cache_info(): {cache_stats}")
    assert p1 == p2 == p3 == 199.0
    assert cache_stats.hits == 2 and cache_stats.misses == 1


def main() -> None:
    demo_execution_timing()
    demo_functools_wraps()
    demo_stacking_onion_model()
    demo_aop_timed_and_cache()
    print("\n[OK] Demo 2 全部演示与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L02\decorator_timing_and_aop.py
```

**实测预期终端输出**：

```text
====================================================================
 1. 装饰器执行时机：定义期（导入期）立刻装配，调用期才跑 wrapper
====================================================================
>>> 即将定义带 @route 装饰器的两个函数（注意：我们接下来完全不调用它们！）
  [定义期触发] 正在把函数 'health_check' 注册到路由表: /api/v1/health
  [定义期触发] 正在把函数 'list_users' 注册到路由表: /api/v1/users
>>> 函数定义完毕，尚未调用任何业务函数！此时路由表内容：
    {'/api/v1/health': 'health_check', '/api/v1/users': 'list_users'}

====================================================================
 2. @functools.wraps(func) 对比：不写它会把原函数“冒名顶替”
====================================================================
[没写 @wraps] __name__='wrapper', __doc__=None
[写了 @wraps] __name__='refund_card', __doc__='执行信用卡退款业务。'
[写了 @wraps] 还能通过 __wrapped__ 拿到原始未装饰函数: True

====================================================================
 3. 多层装饰器叠加：洋葱模型执行顺序可视化
====================================================================
定义完成后的装配顺序（从下往上）: ['装配:内层-日志', '装配:外层-鉴权']
调用返回: ORDER-9527
调用时的洋葱轨迹（先外后内进，先内后外出）:
  进入:外层-鉴权 -> 进入:内层-日志 -> 执行:核心下单逻辑 -> 离开:内层-日志 -> 离开:外层-鉴权

====================================================================
 4. AOP 实战：@timed 耗时监控 + @lru_cache 缓存命中实测
====================================================================
第 1 次查询 SKU-100（冷启动，必须查库）：
  [TIMED] fetch_product_price 耗时: 60.669 ms
第 2 次查询 SKU-100（命中内存缓存，毫秒归零！）：
  [TIMED] fetch_product_price 耗时: 0.006 ms
第 3 次查询 SKU-100（继续命中缓存）：
  [TIMED] fetch_product_price 耗时: 0.000 ms
缓存统计 cache_info(): CacheInfo(hits=2, misses=1, maxsize=128, currsize=1)

[OK] Demo 2 全部演示与断言通过！
```

> **代码细节与 `@functools.lru_cache` 顺手科普**：
> - **`try ... finally:` 记录耗时**：注意 `@timed` 把计时打印放在了 `finally:` 块里——这样**即便业务函数跑到一半抛异常崩溃，依然能精准记录崩溃前到底耗了多少毫秒**，排查线上超时事故极其管用！
> - **注释里的 `# type: ignore[...]`**：告诉静态类型检查器 `mypy` 放行这一行明确已知安全的动态属性/类型赋值检查（如访问 `@wraps` 动态挂载的 `__wrapped__` 属性）。
> - **LRU（Least Recently Used，最近最少使用淘汰算法）**：当缓存满 `maxsize=128` 条时，自动踢掉最久没被查过的旧记录，防止内存无限膨胀！
> - **两个生产使用红线**：① 被缓存函数的参数必须**可哈希（不可变）**，传 `list`/`dict` 会直接报 `TypeError: unhashable type`；② `lru_cache` **不支持过期时间（TTL，Time To Live，数据在缓存里的生存时长）**，而且是单进程本地内存（多副本部署数据不共享）——所以只适合静态字典/纯计算缓存，商品价格/库存等实时数据在生产中必须用 `M04-L05` 要学的 **Redis**！

---

## 4. 核心工程实战：从零手写工业级指数退避 `@retry` 装饰器（L2）

### 4.1 为什么带参装饰器必须是“三层嵌套”？

很多学员写带参装饰器时总是卡壳。只要盯住 `@retry(max_attempts=3)` 的等价展开式，三层分工一眼就记牢：

```python
# @retry(max_attempts=3)
# def call_pay(): ...
# 等价于：
call_pay = retry(max_attempts=3)(call_pay)
#          ^^^^^^^^^^^^^^^^^^^^^ ^^^^^^^^^^
#          第 1 层返回 decorator    第 2 层返回 wrapper
```

- **第 1 层 `retry(*, max_attempts=3, ...)`（配置工厂层）**：只在定义期运行一次，负责校验参数合法性（比如 `max_attempts >= 1`），然后把配置关进闭包，返回第 2 层 `decorator`。注意形参最前面的 `*`（复习 `M02-L04` **仅关键字参数**）：它强制调用方显式写清参数名 `@retry(max_attempts=3)`，杜绝以后读到 `@retry(3, 0.5, 2, 10)` 一头雾水的坏习惯！
- **第 2 层 `decorator(func)`（装饰装配层）**：同样在定义期运行一次，接住原始业务函数 `func`，返回第 3 层 `wrapper`；
- **第 3 层 `wrapper(*args, **kwargs)`（运行拦截层）**：**每次调用业务函数时**真正运行，负责 `try/except` 捕获瞬态异常、计算退避延时并循环重试！

### 4.2 资深后端的 4 条重试黄金铁律（不懂这些线上必出大事故！）

如果面试官问你“写一个重试装饰器要注意什么？”，新手只会说“套个 `for` 循环加 `try/except`”，而资深后端会直接亮出这 4 条生产级铁律：

1. **只重试“瞬态故障（Transient Failure）”，绝不重试业务错误**：网络抖动、连接超时、`503 Service Unavailable` 等一下可能会好，值得重试；但“参数校验失败（400）”、“密码错误（401）”、“余额不足”重试 1 万次也不可能变成功，必须通过 **`retry_on=(TransientNetworkError,)` 白名单**快速失败！
2. **必须用指数退避（Exponential Backoff），绝不固定 0 秒死循环重试**：如果下游数据库已经快扛不住了，你的服务还每隔 0.001 秒疯狂重试，只会制造**重试风暴（Retry Storm）**直接把下游彻底打死（雪崩）！等待时间应按 `base_delay * (backoff_factor ** (attempt - 1))` 指数拉长，并加上 `max_delay` 封顶保护（高并发生产还会额外叠加一点**随机抖动 Jitter，在等待时间上叠加微小随机数，把成千上万台客户端错开，防止同一毫秒齐刷刷重击刚重启的下游**）。
3. **只对“幂等（Idempotent，同一请求执行 1 次和执行 N 次结果完全相同）”操作开启自动重试**：查商品详情、查订单状态可以放心重试；但如果没有**幂等键（Idempotency-Key，详见 `M06-L02`）**保护，对“直接扣款”接口盲目超时重试会导致用户被扣两次钱！
4. **耗尽重试次数后必须原样 `raise`**：绝不能把异常吞掉默默返回 `None`，否则上游以为调用成功，酿成更隐蔽的脏数据事故。

### 4.3 Demo 3 实战：工业级 `@retry` 装饰器完整实现

完整阅读 `demos/M03/L02/retry_decorator.py`：

```python
# 文件路径：demos/M03/L02/retry_decorator.py
"""
M03-L02 核心 Demo 3：从零手写工业级指数退避重试装饰器 @retry

设计亮点（直达资深后端标准）：
  1. 标准三层嵌套架构（参数工厂层 -> 装饰器层 -> 包装执行层）+ @functools.wraps 保留元信息；
  2. 精准异常白名单（retry_on）：只对网络超时/503 等“瞬态故障”重试，遇到参数错误/余额不足立刻失败，
     防止盲目重试把下游打雪崩！
  3. 指数退避（Exponential Backoff）：等待时长按 base_delay * (backoff_factor ** (attempt - 1)) 递增，
     并受 max_delay 封顶保护，给故障服务喘息恢复窗口；
  4. 绝不吞异常：耗尽全部重试次数后，原样向上抛出最后一次真实异常。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L02\\retry_decorator.py
"""

from __future__ import annotations

import time
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


class TransientNetworkError(RuntimeError):
    """可重试的瞬态网络抖动/超时异常。"""


class InvalidOrderError(ValueError):
    """不可重试的业务参数错误（重试 100 次也不可能变正确）。"""


def retry(
    *,
    max_attempts: int = 3,
    base_delay: float = 0.05,
    backoff_factor: float = 2.0,
    max_delay: float = 2.0,
    retry_on: tuple[type[Exception], ...] = (Exception,),
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """
    带指数退避策略的通用重试装饰器（工厂函数层）。

    参数：
      max_attempts:   最大尝试总次数（含首次执行，必须 >= 1）
      base_delay:     第 1 次失败后的基础等待秒数
      backoff_factor: 指数退避倍率（如 2.0 表示每次等待时间翻倍）
      max_delay:      单次等待上限秒数（防止等待过久拖死调用方）
      retry_on:       允许触发重试的异常类型元组（白名单）
    """
    if max_attempts < 1:
        raise ValueError("max_attempts 必须 >= 1")
    if base_delay < 0:
        raise ValueError("base_delay 不能为负数")
    if backoff_factor < 1.0:
        raise ValueError("backoff_factor 必须 >= 1.0")
    if max_delay < base_delay:
        raise ValueError("max_delay 不能小于 base_delay")

    # 第 2 层：接收被装饰的原始业务函数 func
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        # 第 3 层：每次实际调用业务函数时真正运行的包装器
        @wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retry_on as err:
                    if attempt == max_attempts:
                        print(
                            f"  [RETRY-EXHAUSTED] {func.__name__} 第 {attempt}/{max_attempts} 次"
                            f"仍失败 ({err})，已耗尽重试次数，原样抛出异常！"
                        )
                        raise

                    delay = min(base_delay * (backoff_factor ** (attempt - 1)), max_delay)
                    print(
                        f"  [RETRY] {func.__name__} 第 {attempt}/{max_attempts} 次失败 ({err}) -> "
                        f"等待 {delay:.3f}s 后重试..."
                    )
                    time.sleep(delay)

            # 理论上循环内必 return 或 raise，此处仅满足静态类型检查器
            raise AssertionError("unreachable")  # pragma: no cover

        return wrapper

    return decorator


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


def demo_transient_recovery() -> None:
    section("场景 1：模拟支付网关前 2 次网络抖动，第 3 次指数退避自愈成功")

    call_count = 0

    @retry(
        max_attempts=4,
        base_delay=0.05,
        backoff_factor=2.0,
        retry_on=(TransientNetworkError,),
    )
    def call_payment_gateway(order_id: str) -> dict[str, str]:
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise TransientNetworkError(f"gateway timeout on try #{call_count}")
        return {"order_id": order_id, "status": "PAID"}

    t0 = time.perf_counter()
    result = call_payment_gateway("ORD-2026-001")
    elapsed = time.perf_counter() - t0
    print(f"最终返回: {result} | 总尝试次数: {call_count} | 总耗时: {elapsed:.3f}s")
    assert result == {"order_id": "ORD-2026-001", "status": "PAID"}
    assert call_count == 3


def demo_non_retryable_fail_fast() -> None:
    section("场景 2：精准异常白名单 —— 业务参数错误绝不重试，立刻快速失败")

    call_count = 0

    @retry(
        max_attempts=3,
        base_delay=0.05,
        retry_on=(TransientNetworkError,),  # 只重试网络抖动，不重试业务校验错误！
    )
    def submit_order(amount: float) -> str:
        nonlocal call_count
        call_count += 1
        if amount <= 0:
            raise InvalidOrderError(f"非法订单金额: {amount}")
        return "OK"

    try:
        submit_order(-50.0)
    except InvalidOrderError as err:
        print(f"成功立刻拦截不可重试异常: {err} | 实际执行次数: {call_count}（零多余重试！）")
        assert call_count == 1
    else:
        raise AssertionError("预期应抛出 InvalidOrderError")


def demo_retry_exhausted() -> None:
    section("场景 3：下游彻底宕机 —— 耗尽 3 次机会后原样抛出真实异常")

    call_count = 0

    @retry(
        max_attempts=3,
        base_delay=0.03,
        backoff_factor=2.0,
        retry_on=(TransientNetworkError,),
    )
    def query_down_service() -> str:
        nonlocal call_count
        call_count += 1
        raise TransientNetworkError("503 Service Unavailable")

    try:
        query_down_service()
    except TransientNetworkError as err:
        print(f"调用方捕获最终异常: {err} | 实际执行次数: {call_count}")
        assert call_count == 3
    else:
        raise AssertionError("预期应抛出 TransientNetworkError")


def main() -> None:
    demo_transient_recovery()
    demo_non_retryable_fail_fast()
    demo_retry_exhausted()
    print("\n[OK] Demo 3 全部重试场景与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 3：

```powershell
python .\demos\M03\L02\retry_decorator.py
```

**实测预期终端输出**：

```text
====================================================================
 场景 1：模拟支付网关前 2 次网络抖动，第 3 次指数退避自愈成功
====================================================================
  [RETRY] call_payment_gateway 第 1/4 次失败 (gateway timeout on try #1) -> 等待 0.050s 后重试...
  [RETRY] call_payment_gateway 第 2/4 次失败 (gateway timeout on try #2) -> 等待 0.100s 后重试...
最终返回: {'order_id': 'ORD-2026-001', 'status': 'PAID'} | 总尝试次数: 3 | 总耗时: 0.151s

====================================================================
 场景 2：精准异常白名单 —— 业务参数错误绝不重试，立刻快速失败
====================================================================
成功立刻拦截不可重试异常: 非法订单金额: -50.0 | 实际执行次数: 1（零多余重试！）

====================================================================
 场景 3：下游彻底宕机 —— 耗尽 3 次机会后原样抛出真实异常
====================================================================
  [RETRY] query_down_service 第 1/3 次失败 (503 Service Unavailable) -> 等待 0.030s 后重试...
  [RETRY] query_down_service 第 2/3 次失败 (503 Service Unavailable) -> 等待 0.060s 后重试...
  [RETRY-EXHAUSTED] query_down_service 第 3/3 次仍失败 (503 Service Unavailable)，已耗尽重试次数，原样抛出异常！
调用方捕获最终异常: 503 Service Unavailable | 实际执行次数: 3

[OK] Demo 3 全部重试场景与断言通过！
```

> **工业界生态与代码细节提示**：
> - 代码末尾防御分支上的 `# pragma: no cover` 是给测试覆盖率工具 `pytest-cov` 看的标记，告诉它跳过逻辑上永远走不到的兜底行，避免虚低覆盖率；
> - 理解底层手写原理后，在大型生产项目中如果你想用带复杂随机抖动、异步 `asyncio` 支持的重试库，Python 生态最成熟的第三方库是 **`tenacity`**（它底层正是本节讲的这套装饰器 + 策略模式！）。

---

## 5. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **`TypeError: retry() takes 0 positional arguments but 1 was given`**（忘加括号或误传位置参数） | 两种常见原因：① 对带参装饰器误写成了 `@retry`（没加括号），Python 把被装饰函数 `func` 当第 1 个位置参数传了进去；② 传了位置参数 `@retry(3)`，但 `retry(*, ...)` 要求仅关键字传参。 | 必须加括号并写明关键字参数：**`@retry()`** 或 **`@retry(max_attempts=3)`**。 |
| **坑 2** | **装饰完函数后调用它总是返回 `None`** | 最常见低级错误：在 `wrapper` 里写了 `func(*args, **kwargs)` 却**忘了写 `return`**！ | 永远牢记 `result = func(*args, **kwargs); ...; return result`（或直接 `return func(...)`）。 |
| **坑 3** | **闭包里写 `count += 1` 报 `UnboundLocalError: cannot access local variable 'count'`** | Python 在编译内层函数时看到赋值语句，误把 `count` 当成新的局部变量而非外层自由变量。 | 在内层函数顶部显式声明 **`nonlocal count`**（复习 `M02-L04`）。 |
| **坑 4** | **`@lru_cache` 报 `TypeError: unhashable type: 'list'` 或 `'dict'`** | `lru_cache` 内部用字典哈希表存“参数 → 结果”的映射，所以所有入参都必须不可变（可哈希）。 | 把 `list` 改成 `tuple` 传入，或者把 `dict` 转为排序后的 `tuple[tuple[str, Any], ...]`，或自己手写基于特定业务 ID（如 `user_id`）提取 Key 的缓存装饰器。 |
| **坑 5** | **装饰器里在定义期就开启了数据库连接/发 HTTP 请求，导致 `pytest` 收集测试时直接卡死或报错** | 忘记了装饰器外层代码在 **`import` 导入期就会立刻执行**！ | 任何 I/O 操作（连数据库、读大文件、发请求）绝对不能写在 `decorator(func)` 定义期，必须放进 `wrapper(*args, **kwargs)` 调用期里！ |
| **坑 6** | **Windows PowerShell 中直接敲 `python .\demos\M03\L02\retry_decorator.py` 报 `ModuleNotFoundError` 或中文乱码** | 未激活 `pyexpert` Conda 环境或 PowerShell 5.1 控制台编码非 UTF-8。 | 先执行 `conda activate pyexpert`，并确认已按 `M01-L01` 配置 `$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()`。 |

---

## 6. 分层练习与自测验收闭环

### 6.1 基础巩固题（3 题）

**题 1（手写无参装饰器：调用次数统计）**：  
编写一个无参装饰器 `@count_calls`，要求：
1. 必须使用 `@functools.wraps(func)` 保留原函数名与文档；
2. 每次调用被装饰函数时，在内部闭包计数器上加 1，并在被装饰函数对象上暴露一个 `get_calls() -> int`（或属性 `calls`）方法/属性，方便外部随时查询该函数总共被调用了多少次。

**题 2（预测洋葱模型输出）**：  
不运行代码，先在草稿纸上写出下面代码的精确输出顺序，再运行验证你的直觉：

```python
def deco_a(fn):
    print("A-装配")
    def wrapper(*args, **kwargs):
        print("A-进")
        res = fn(*args, **kwargs)
        print("A-出")
        return res
    return wrapper

def deco_b(fn):
    print("B-装配")
    def wrapper(*args, **kwargs):
        print("B-进")
        res = fn(*args, **kwargs)
        print("B-出")
        return res
    return wrapper

@deco_a
@deco_b
def work():
    print("核心干活")

print("--- 准备调用 ---")
work()
```

**题 3（排错：修复下面两个经典暗坑）**：  
指出下面这段代码里的 **2 个致命 Bug** 并修复：

```python
def make_multipliers(n: int):
    return [lambda x: x * k for k in range(1, n + 1)]

def log_call(func):
    def wrapper(*args, **kwargs):
        print(f"calling {func.__name__}")
        func(*args, **kwargs)
    return wrapper
```

---

### 6.2 进阶实战题（2 题｜直通工业级后端思维）

**题 4（手写带参权限校验装饰器 `@require_roles`）**：  
模拟未来 `M05-L04` 的后端 RBAC（基于角色的访问控制）场景：假设每个业务函数的第一个位置参数固定是 `user: dict[str, str]`（例如 `{"name": "alice", "role": "user"}`）。  
请从零手写一个带参装饰器 `@require_roles("admin", "operator")`，要求：
- 如果 `user.get("role")` 在允许的角色集合里，正常执行并返回原函数结果；
- 否则直接抛出 `PermissionError(f"角色 {role!r} 无权访问 {func.__name__}")`，绝不执行原函数体；
- 完整保留原函数的 `__name__` 与 `__doc__`。

**题 5（架构思考 + 扩展编码：给 `@retry` 加上 TTL 缓存或随机抖动 Jitter）**：  
请二选一完成动手改造（推荐全做！）：
- **方向 A（防重试惊群）**：给 Demo 3 的 `@retry` 增加一个可选参数 `jitter: float = 0.0`（例如 `jitter=0.02` 表示在每次指数退避延时上额外叠加 `random.uniform(0, jitter)` 秒随机扰动），并解释为什么高并发微服务系统里必须加随机抖动。
- **方向 B（手写带过期时间的 `@ttl_cache(seconds=5.0)` 装饰器）**：标准库 `@lru_cache` 不支持按时间过期；请用闭包字典 `{args: (expire_at, value)}` 与 `time.monotonic()` 手写一个支持自动过期的 `@ttl_cache(seconds=...)` 装饰器！

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
```python
from collections.abc import Callable
from functools import wraps
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")


def count_calls(func: Callable[P, R]) -> Callable[P, R]:
    count = 0

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal count
        count += 1
        return func(*args, **kwargs)

    # 动态挂载查询函数到包装器对象上
    wrapper.get_calls = lambda: count  # type: ignore[attr-defined]
    return wrapper


@count_calls
def ping() -> str:
    """健康探测。"""
    return "pong"


ping()
ping()
assert ping.__name__ == "ping"
assert ping.get_calls() == 2  # type: ignore[attr-defined]
```

#### 题 2 参考答案
```text
B-装配
A-装配
--- 准备调用 ---
A-进
B-进
核心干活
B-出
A-出
```
**原理解析**：定义期装配从离 `def work()` 最近的下方开始（`B-装配 → A-装配`），且都在 `--- 准备调用 ---` 之前完成！调用期则按洋葱顺序从外向内进（`A-进 → B-进`），干完活再从内向外退（`B-出 → A-出`）。

#### 题 3 参考答案
1. **Bug 1（循环晚绑定）**：`make_multipliers` 中列表推导式的 `lambda` 共享同一个循环变量 `k`，全部乘以 `n`。修复：`[lambda x, factor=k: x * factor for k in range(1, n + 1)]`。
2. **Bug 2（忘记 `return` 且缺 `@wraps`）**：`log_call` 的 `wrapper` 没写 `return func(*args, **kwargs)` 导致所有被装饰函数永远返回 `None`，且缺少 `@wraps(func)` 破坏了函数元信息。修复：
   ```python
   from functools import wraps

   def log_call(func):
       @wraps(func)
       def wrapper(*args, **kwargs):
           print(f"calling {func.__name__}")
           return func(*args, **kwargs)
       return wrapper
   ```

#### 题 4 参考答案
```python
from collections.abc import Callable
from functools import wraps
from typing import Any


def require_roles(*allowed_roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    allowed = set(allowed_roles)

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(user: dict[str, str], *args: Any, **kwargs: Any) -> Any:
            role = user.get("role")
            if role not in allowed:
                raise PermissionError(f"角色 {role!r} 无权访问 {func.__name__}")
            return func(user, *args, **kwargs)

        return wrapper

    return decorator


@require_roles("admin", "operator")
def delete_product(user: dict[str, str], sku: str) -> str:
    """删除商品接口。"""
    return f"{user['name']} deleted {sku}"


assert delete_product({"name": "root", "role": "admin"}, "SKU-1") == "root deleted SKU-1"
assert delete_product.__name__ == "delete_product"

try:
    delete_product({"name": "alice", "role": "user"}, "SKU-1")
except PermissionError as err:
    assert "无权访问" in str(err)
else:
    raise AssertionError("普通用户理应被拦截！")
```

#### 题 5 参考答案（方向 A + 方向 B）
**方向 A（为何必须加 Jitter）**：如果某台下游服务宕机 1 秒，导致 1,000 个上游请求同时失败，若大家全都严格按 `0.5s → 1.0s → 2.0s` 重试，0.5 秒后这 1,000 个请求会像齐步走一样**在同一毫秒再次砸向刚刚重启的下游**（即**惊群效应 Thundering Herd**）！加上 `random.uniform(0, jitter)` 后，重试流量被均匀打散在时间窗口内，下游才能平稳恢复。

**方向 B（手写 `@ttl_cache`）**：
```python
import time
from collections.abc import Callable
from functools import wraps
from typing import Any


def ttl_cache(seconds: float) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    if seconds <= 0:
        raise ValueError("seconds 必须为正数")

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        cache: dict[tuple[Any, ...], tuple[float, Any]] = {}

        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # 将位置参数与排序后的关键字参数组合成可哈希 Key
            key = (args, tuple(sorted(kwargs.items())))
            now = time.monotonic()
            cached = cache.get(key)
            if cached is not None:
                expire_at, value = cached
                if now < expire_at:
                    return value
            value = func(*args, **kwargs)
            cache[key] = (now + seconds, value)
            return value

        return wrapper

    return decorator
```
> 注意这里特意使用 `time.monotonic()`（单调递增时钟）而非 `time.time()`，避免系统联网自动对时（NTP 时钟同步回调）导致墙上时间往回跳，进而使缓存永不过期或提前失效！

</details>

---

### 6.4 本节自测验收清单（DoD）

- [ ] 已运行 `demos/M03/L02/closure_late_binding.py`，亲眼观测到循环晚绑定 3 个函数共享同一 `cell` 内存地址，并掌握 3 种修复方式。
- [ ] 已运行 `demos/M03/L02/decorator_timing_and_aop.py`，能不看笔记画出多层装饰器“装配由下往上、执行由外向内再由内向外”的洋葱轨迹，并说清 `@dec` 在导入/定义期执行。
- [ ] 已运行 `demos/M03/L02/retry_decorator.py`，能不查资料默写出带参数装饰器的三层嵌套骨架（`factory -> decorator -> @wraps wrapper`）。
- [ ] 牢记重试装饰器的 4 条后端红线（只重试瞬态异常、指数退避防雪崩、非幂等接口慎用重试、耗尽必原样抛出）。

> **下节预告（`M03-L03`）**：我们将学习 **上下文管理器（`with` 语句协议与 `@contextmanager`）**，用“连接池泄漏死锁 vs 自动兜底归还”实验彻底掌握资源生命周期安全！
