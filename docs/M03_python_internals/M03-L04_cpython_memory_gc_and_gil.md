# M03-L04｜深入 CPython：内存管理、垃圾回收与 GIL 真相

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 4 / 6 单元｜**本课程首个 `L3 困难` 底层深水区**）  
> **前置依赖**：`M02-L01`（变量便利贴引用模型）、`M03-L01`（`tracemalloc` 内存追踪）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L04/refcount_and_interning.py`（L2 Demo 1：`sys.getrefcount()` 实时追踪引用计数归零销毁、小整数池、Python 3.12+ 永生对象 PEP 683 与字符串驻留）
> - `demos/M03/L04/gc_cycle_leak.py`（L3 核心 Demo 2：60 MB 循环引用孤岛内存泄漏实测、分代 GC 瞬间连根拔起与 `weakref` 弱引用治本方案）
> - `demos/M03/L04/gil_cpu_proof.py`（L3 核心 Demo 3：GIL 真相实证——纯 Python CPU 密集 4 线程加速比 **0.96x** 不升反降 vs I/O 密集 4 线程加速比 **3.99x**！）

---

## 0. 本节学习导航与知识点难度分析

欢迎来到整个课程的第一个 **`L3 困难`** 深度硬核单元！

写业务脚本时，你几乎不需要关心“内存是什么时候释放的”、“为什么开了 4 个线程 CPU 还是只跑满 1 个核”。但一旦你成长为后端工程师，迟早会撞上两类足以让初级开发者通宵崩溃的生产级难题：
1. **服务跑了三天内存一路飙升直到被 OOM 强杀**，明明函数都执行完返回了，内存为什么没还回来？（答案往往藏在**循环引用**或意外持有全局引用里！）
2. **老板买了 32 核顶级服务器，你兴奋地开了 8 个线程跑日志解析，结果耗时比单线程还慢！**（答案正是 Python 界最著名的底层机制——**GIL 全局解释器锁**！）

在进入正题前，先解释一个贯穿全篇的词：**CPython**——它是 Python 官方默认、用 C 语言编写的**解释器（Interpreter，把你写的 `.py` 代码编译成中间指令并逐条执行的发动机）**，我们在 Windows Conda 里敲 `python` 启动的就是 CPython（生态里还有 PyPy、Jython 等其他实现）。本节我们将打开 CPython 的引擎盖，用 3 个铁证如山的实测实验，把内存管理、垃圾回收与 GIL 彻底看透！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 引用计数（Reference Counting）实时回收 | `L2` | ① 误以为 `del x` 是“立刻销毁对象”（错！`del x` 只是**撕掉一张名叫 `x` 的便利贴**，让对象的引用计数减 1；只有当最后一张便利贴也被撕掉、计数跌到 0 时，对象才会被销毁）；② 用 `sys.getrefcount(x)` 调试时，疑惑为什么明明只有 1 个变量，Python 3.12 打印出来却是 `2`（传参临时多占 1 个引用），而 Python 3.14 却打印 `1`！ |
| 对象池、小整数缓存与字符串驻留 | `L2` | ① 听说 Python 会缓存 `[-5, 256]` 的小整数，于是误以为可以用 `is` 比较数字或字符串（大忌！`is` 只用于比较 `None`，比值永远用 `==`）；② 不了解 Python 3.12+ 引入的**永生对象（PEP 683）**，看到 `sys.getrefcount(None)` 打印出 30 多亿以为电脑中病毒了。 |
| **L3 难点 1：循环引用与分代垃圾回收（GC）** | `L3` | ① 觉得既然引用计数能实时回收，为什么 CPython 还要额外搞一套复杂的分代 GC？（没想过 `A.partner = B; B.partner = A` 会让引用计数永远卡在 `1` 归不了零！）；② 分不清“引用计数（主力，实时回收）”与“分代 GC（兜底，专门抓循环引用孤岛）”的协作关系。 |
| **L3 难点 2：GIL（全局解释器锁）的本质与边界** | `L3` | ① **最大误区**：听网上以讹传讹说“因为有 GIL，Python 多线程彻底没用！”（**大错特错！**GIL 只限制同一时刻只能有 1 个线程执行 **Python 字节码**；当线程在做网络请求、查数据库、读磁盘或 `time.sleep` 等 **I/O 阻塞**时，CPython 会**主动释放 GIL**，多线程照样能把吞吐量提速数倍！）；② 不理解历史成因——CPython 当年设计 GIL 是为了保护非线程安全的引用计数 `ob_refcnt` 不被多线程并发改乱导致程序崩溃！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：引用计数实时销毁与对象池** | **教室里的电灯（引用计数）**：每进来 1 个学生计数器 +1，每走 1 个学生计数器 -1，只要最后 1 个学生一出门（计数归 0），灯立刻“啪”地关掉！而墙上的时钟、黑板（`None`/`True`/小整数）是**永生公物**，永远不拆！ | `demos/M03/L04/refcount_and_interning.py` | 看到 `del obj` 刚执行完，不等任何 GC 扫描立刻打印 `[销毁]`；实测 `int("42") is int("42")` 为 `True` 而 `100000` 为 `False`；观察 Python 3.12+ `None` 和 `42` 的超大永生引用计数与 `sys.intern()` 共享内存。 | 引用计数实现确定性的零延迟释放；对象池与 PEP 683 永生对象减少高频分配与多核 CPU 缓存反复同步开销（缓存抖动）。 |
| **Demo 2（核心 L3）：循环引用泄漏与分代 GC 救援** | **孤岛上互相拉着手的两个人**：即使通往大陆的桥（外部变量）已经炸断，A 抓着 B、B 抓着 A，按“没人拉着我才算没人要”的局部规则（引用计数），两人都以为自己还被需要！必须派巡逻直升机（**分代 GC 标记-清除算法**）从高空俯瞰全图，把这片与大陆失联的孤岛一锅端掉！ | `demos/M03/L04/gc_cycle_leak.py` | 实验 1 关闭 GC，30 MB 无循环对象照样归零；实验 2 关闭 GC，60 对循环对象返回后**死死泄漏 60.02 MB**，调用 `gc.collect()` 回收 120 个对象后瞬间跌回 **0.00 MB**；实验 3 用 `weakref` 打破循环，不靠 GC 直接 0 泄漏！ | 引用计数无法处理循环引用；分代 GC（标记-清除 + 三代分治）专攻循环引用兜底；`weakref` 从根源规避环。 |
| **Demo 3（核心 L3）：GIL 实证（CPU 密集 vs I/O 密集）** | **只有一支传声筒的会议室**：4 个辩手同时算复杂数学题（CPU 密集），但规定谁拿到唯一那支传声筒（GIL）才能开口算，结果 4 个人轮流抢麦（上下文切换），反而不如 1 个人一口气算完快！但如果 4 个人都是打越洋电话等对方回复（I/O 等待），打完拨号就可以立刻把麦放下（释放 GIL）让下一个人拨号，4 个人同时等回复，总时间狂降 4 倍！ | `demos/M03/L04/gil_cpu_proof.py` | 即使在 32 核 CPU 上，4 线程跑纯 Python CPU 循环耗时 `1.860 s` vs 单线程 `1.791 s`（加速比 **0.96x**，不升反降！）；而 4 线程跑 0.25s 模拟 I/O 等待耗时 `0.251 s` vs 单线程 `1.002 s`（加速比 **3.99x**！）。 | GIL 锁住的是 CPython 字节码解释器本身；CPU 密集需用多进程绕过 GIL（下节 `M03-L05`），I/O 密集用多线程或 `asyncio`（`M03-L06`）依然极快！ |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **面试级讲透内存回收体系**：能清晰画出并口述 CPython“**引用计数为主（实时回收）+ 标记清除/分代回收为辅（专治循环引用）**”的双引擎协作机制。
2. **精准界定 GIL 能力边界**：能用实测数据说清 GIL **限制了什么**（单进程内多线程纯 Python CPU 并行计算）、**没限制什么**（I/O 阻塞释放 GIL、NumPy/C 扩展计算释放 GIL、多进程各自独立 GIL），彻底告别网传谣言。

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

## 2. CPython 内存管理主力：引用计数、对象池与永生对象（L2）

### 2.1 每个 Python 对象头顶都挂着一块“计数器牌子”

在 CPython 底层 C 代码里，一切对象（数字、字符串、列表、函数、类实例）在**堆内存（Heap Memory，程序运行期动态申请和释放对象的大仓库）**里都共用同一个标准头部结构 `PyObject`，最核心的两个字段就是：
1. **`ob_type`**：指向该对象的类型（比如 `int` 还是 `list`）；
2. **`ob_refcnt`（引用计数，Reference Count）**：一个整数，精确记录**当前世界上有多少张“便利贴”（变量名、列表元素、字典键/值、函数参数）正指向这个对象**！

- **何时 +1**：赋值别名（`b = a`）、放进容器（`items.append(a)`）、作为参数传给函数；
- **何时 -1**：变量离开函数作用域自动销毁、显式 `del a`、变量改贴到别的对象（`a = 999`）、从容器移除（`items.clear()`）；
- **何时彻底释放内存**：只要 `ob_refcnt` 一跌到 **`0`**，CPython **当场、立刻、零延迟**调用对象的**析构函数（`__del__`，对象临终前执行的清理钩子）**并把这块内存归还给内存池！

### 2.2 为什么还要搞“对象池”与 Python 3.12+ 的“永生对象”？

后端程序每秒钟可能要用到成千上万次 `0`、`1`、`None`、`True`、`False` 或常用标识符字符串。如果每次都向操作系统申请再销毁，CPU 就全浪费在拆房子盖房子上了！因此 CPython 做了三项精妙优化：
1. **小整数对象池（Small Integer Cache）**：启动时提前把 **`[-5, 256]`** 这 262 个最常用整数造好放在全局池里直接复用；
2. **字符串驻留（String Interning，把内容相同的只读字符串在全局字典里只存一份，大家共享同一份内存地址）**：像变量名、属性名这类仅含字母/数字/下划线的短标识符字面量通常会自动驻留；对动态拼接的百万级重复枚举字符串，也可以手动调用 `sys.intern(s)` 强制去重省内存；
3. **永生对象（Immortal Objects，PEP 683，Python 3.12 起引入）**：以前每次用到 `None` 或整数 `1` 都要疯狂修改它的 `ob_refcnt`，在多核 CPU 缓存里会引发严重性能损耗。从 Python 3.12 开始，CPython 把 `None`、`True`、`False` 及小整数的引用计数设为一个特殊的**超大常量哨兵值**（约 32 亿 / 42 亿），运行时看到它就跳过加减计数，让这些高频公共对象彻底“永生不灭”！

### 2.3 Demo 1 实战：追踪引用计数实时归零与对象池/永生对象

完整阅读 `demos/M03/L04/refcount_and_interning.py`：

```python
# 文件路径：demos/M03/L04/refcount_and_interning.py
"""
M03-L04 Demo 1：CPython 引用计数实时回收、永生对象（PEP 683）与对象池/字符串驻留

演示内容：
  1. 用 sys.getrefcount() 实时观察“每多一张便利贴引用 +1，撕掉最后一张瞬间触发 __del__ 回收”；
  2. 探秘 CPython 小整数缓存池（[-5, 256]）与 Python 3.12+ 永生对象（Immortal Objects）现象；
  3. 探秘字符串驻留（String Interning）与 sys.intern() 的工作原理及比较红线（永远用 == 而不是 is）。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\refcount_and_interning.py
"""

from __future__ import annotations

import sys


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


class TrackedPayload:
    """带析构打印的追踪对象：当引用计数跌至 0 的那一微秒，__del__ 会立刻被 CPython 触发。"""

    def __init__(self, name: str) -> None:
        self.name = name
        print(f"  [创建] TrackedPayload({self.name!r}) 已分配堆内存")

    def __del__(self) -> None:
        print(f"  [销毁] TrackedPayload({self.name!r}) 引用计数归零 -> 瞬间释放内存！")


def demo_reference_counting() -> None:
    section("1. 引用计数（Reference Counting）：归零瞬间零延迟回收")

    obj = TrackedPayload("order_cache")
    # 注意：不同 Python 版本的 sys.getrefcount(obj) 基准值略有差异：
    # - Python 3.12 / 3.13：传参本身临时 +1，单变量持有时通常显示 2；
    # - Python 3.14+：解释器栈借用引用优化不再临时 +1，单变量持有时显示 1。
    # 因此我们以初始基准 base_rc 为参照，观察每次“贴/撕便利贴”带来的精确增量（+1 / -1）！
    base_rc = sys.getrefcount(obj)
    print(f"刚创建 obj -> sys.getrefcount(obj) = {base_rc}（基准值，外部持有 1 份引用）")

    alias = obj
    container = [obj]
    rc_three = sys.getrefcount(obj)
    print(f"新增 alias 和 list 引用后 -> getrefcount = {rc_three}（较基准 +{rc_three - base_rc}）")
    assert rc_three - base_rc == 2

    del alias
    rc_two = sys.getrefcount(obj)
    print(f"执行 del alias 后         -> getrefcount = {rc_two}（较基准 +{rc_two - base_rc}）")
    assert rc_two - base_rc == 1

    container.clear()
    rc_one = sys.getrefcount(obj)
    print(f"执行 container.clear() 后 -> getrefcount = {rc_one}（回到基准，仅剩 obj 自己）")
    assert rc_one == base_rc

    print("即将执行 del obj（撕掉最后一张便利贴）...")
    del obj
    print("（注意看上一行：del obj 刚执行完，[销毁] 日志就立刻触发，不等任何 GC 扫描！）")


def demo_object_pool_and_immortals() -> None:
    section("2. 小整数缓存池 [-5, 256] 与 Python 3.12+ 永生对象（PEP 683）")

    # 动态构造避免编译器常量折叠干扰
    small_a = int("42")
    small_b = int("42")
    big_a = int("100000")
    big_b = int("100000")

    print(f"小整数 42:     small_a is small_b -> {small_a is small_b} (命中 [-5, 256] 全局对象池)")
    print(f"大整数 100000: big_a is big_b     -> {big_a is big_b} (动态新建两个独立对象)")
    print(f"大整数值比较:  big_a == big_b     -> {big_a == big_b} (业务比值请永远用 ==)")
    assert small_a is small_b
    assert big_a is not big_b
    assert big_a == big_b

    # Python 3.12+ 引入 PEP 683 永生对象：None / True / False / 小整数的引用计数是一个极大哨兵值
    none_rc = sys.getrefcount(None)
    small_rc = sys.getrefcount(small_a)
    print(f"\nPython {sys.version_info.major}.{sys.version_info.minor} 永生对象观测：")
    print(f"  sys.getrefcount(None) = {none_rc:,}（超大固定值，运行时不再频繁加减引用计数，减少缓存抖动）")
    print(f"  sys.getrefcount(42)   = {small_rc:,}")


def demo_string_interning() -> None:
    section("3. 字符串驻留（String Interning）与 sys.intern()")

    # 仅含字母/数字/下划线的字面量标识符通常会被自动驻留
    s1 = "user_profile"
    s2 = "user_profile"
    print(f"标识符字面量 'user_profile': s1 is s2 -> {s1 is s2}")

    # 运行期动态拼接的长字符串默认不会自动驻留
    dyn1 = "".join(["order", "-", "2026", "-", "9527"])
    dyn2 = "".join(["order", "-", "2026", "-", "9527"])
    print(f"动态拼接字符串 'order-2026-9527': dyn1 is dyn2 -> {dyn1 is dyn2}, dyn1 == dyn2 -> {dyn1 == dyn2}")
    assert dyn1 is not dyn2 and dyn1 == dyn2

    # 使用 sys.intern() 手动驻留：适合需要存百万条重复枚举字符串（如海量 URL/城市名）省内存的场景
    interned1 = sys.intern(dyn1)
    interned2 = sys.intern(dyn2)
    print(f"手动 sys.intern() 之后: interned1 is interned2 -> {interned1 is interned2} (共享同一份内存！)")
    assert interned1 is interned2


def main() -> None:
    demo_reference_counting()
    demo_object_pool_and_immortals()
    demo_string_interning()
    print("\n[OK] Demo 1 全部引用计数与对象池实验通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L04\refcount_and_interning.py
```

**实测预期终端输出**（在 Python 3.12 下 `base_rc` 为 `2`、`getrefcount(None)` 为 `4,294,967,295` 级别；在 Python 3.14 下 `base_rc` 为 `1`、`getrefcount(None)` 为 `3,221,225,472`，变化规律完全一致）：

```text
====================================================================
 1. 引用计数（Reference Counting）：归零瞬间零延迟回收
====================================================================
  [创建] TrackedPayload('order_cache') 已分配堆内存
刚创建 obj -> sys.getrefcount(obj) = 1（基准值，外部持有 1 份引用）
新增 alias 和 list 引用后 -> getrefcount = 3（较基准 +2）
执行 del alias 后         -> getrefcount = 2（较基准 +1）
执行 container.clear() 后 -> getrefcount = 1（回到基准，仅剩 obj 自己）
即将执行 del obj（撕掉最后一张便利贴）...
  [销毁] TrackedPayload('order_cache') 引用计数归零 -> 瞬间释放内存！
（注意看上一行：del obj 刚执行完，[销毁] 日志就立刻触发，不等任何 GC 扫描！）

====================================================================
 2. 小整数缓存池 [-5, 256] 与 Python 3.12+ 永生对象（PEP 683）
====================================================================
小整数 42:     small_a is small_b -> True (命中 [-5, 256] 全局对象池)
大整数 100000: big_a is big_b     -> False (动态新建两个独立对象)
大整数值比较:  big_a == big_b     -> True (业务比值请永远用 ==)

Python 3.14 永生对象观测：
  sys.getrefcount(None) = 3,221,225,472（超大固定值，运行时不再频繁加减引用计数，减少缓存抖动）
  sys.getrefcount(42)   = 3,221,225,472

====================================================================
 3. 字符串驻留（String Interning）与 sys.intern()
====================================================================
标识符字面量 'user_profile': s1 is s2 -> True
动态拼接字符串 'order-2026-9527': dyn1 is dyn2 -> False, dyn1 == dyn2 -> True
手动 sys.intern() 之后: interned1 is interned2 -> True (共享同一份内存！)

[OK] Demo 1 全部引用计数与对象池实验通过！
```

---

## 3. 循环引用死穴与分代垃圾回收（GC）机制（L3）

### 3.1 引用计数唯一的致命死穴：循环引用（Reference Cycle）

引用计数实时高效，但它天生有一个**逻辑盲区**——**循环引用（Circular Reference，两个或多个容器/对象彼此直接或间接互相引用，形成闭环）**。例如下面这幅图：

```mermaid
flowchart LR
    subgraph 外部世界["函数内部（外部变量）"]
        VarA["局部变量 node_a\n(离开函数后销毁)"] -.->|"撕掉便利贴"| NodeA
        VarB["局部变量 node_b\n(离开函数后销毁)"] -.->|"撕掉便利贴"| NodeB
    end
    subgraph 孤岛环["内存泄漏孤岛（引用计数永远 = 1）"]
        NodeA["HeavyNode A (0.5 MB)\nrefcount = 1"] -->|"A.partner = B"| NodeB["HeavyNode B (0.5 MB)\nrefcount = 1"]
        NodeB -->|"B.partner = A"| NodeA
    end
```

哪怕函数已经返回、外部已经没有任何途径能访问到 `A` 和 `B`，由于 `A` 指着 `B`、`B` 指着 `A`，两者的 `ob_refcnt` 永远停留在 **`1`**，永远降不到 `0`！

### 3.2 CPython 的兜底救星：标记-清除 + 分代回收（Generational GC）

为了专门清剿这些**只可能发生在容器对象（`list`/`dict`/`set`/自定义类实例等）**身上的循环引用孤岛，CPython 在引用计数之上配备了第二道防线——**分代垃圾回收器（Generational GC，`gc` 模块）**：

1. **怎么找出孤岛？——标记-清除算法（Mark-and-Sweep）**：
   - 把所有被追踪的容器对象复制出一份临时引用计数 `gc_refs`；
   - 顺着每个容器内部指向其他容器的边，把目标的 `gc_refs` 减 1（**抵消掉孤岛内部的互相拉扯**）；
   - 抵消完毕后，`gc_refs > 0` 的对象说明外部还有活变量指着它（**可达/存活**），顺藤摸瓜把它们能连到的对象全部救活；
   - 剩下的 `gc_refs == 0` 的闭环节点，全都是与外界失联的**循环孤岛**，一键全部销毁释放！
   - **2 行数字秒懂演练**：以上面孤岛里的 `A` 和 `B` 为例，初始各自 `gc_refs = 1`；顺着 `A.partner → B` 把 `B` 减 1（变 `0`），再顺着 `B.partner → A` 把 `A` 减 1（变 `0`）——两者双双归零，铁证外部已无人拉着它们，立刻判定为孤岛垃圾一并清除！
2. **为什么还要“分代（0 代 / 1 代 / 2 代）”？——弱分代假说（Weak Generational Hypothesis）**：
   - 工程统计发现：**90% 以上的新对象都是“朝生夕死”的短命鬼**，活得越久的对象（如全局配置、模块对象）往往越不容易变成垃圾；
   - 如果每次都把全内存几十万个对象从头扫一遍，程序会频繁卡顿！于是 CPython 把对象按“熬过 GC 的次数”分成 **第 0 代（新生代）→ 第 1 代（中生代）→ 第 2 代（老年代）**：
     - 刚创建的容器进 **0 代**；当 `分配数 - 释放数` 超过阈值（Python 3.12 默认 `gc.get_threshold()` 为 `(700, 10, 10)`，Python 3.14 增量 GC 默认 `(2000, 10, 10)`），只快速扫描 0 代，幸存者晋升到 1 代；
     - 每扫 10 次 0 代才顺带扫 1 次 1 代；每扫 10 次 1 代才扫 1 次全量 2 代——**用极小的扫描成本换取极高的回收效率**！
3. **工程上如何从根源消灭循环引用？——弱引用（`weakref.ref`）**：
   - 像树形结构（父节点指向子节点、子节点又要回指父节点）或缓存映射表，把“回指”那条边改成 **`weakref.ref(parent)`（弱引用：能访问对象，但绝不增加它的引用计数！）**，这样循环环根本不会形成，离开作用域立刻零延迟回收！

### 3.3 Demo 2 实战：亲手制造 60 MB 循环泄漏并看分代 GC 一键清零

完整阅读 `demos/M03/L04/gc_cycle_leak.py`：

```python
# 文件路径：demos/M03/L04/gc_cycle_leak.py
"""
M03-L04 核心 L3 Demo 2：循环引用内存泄漏实测、分代 GC 瞬间回收与 weakref 弱引用破局

实验设计：
  1. 实验 1（无循环引用）：即使彻底关闭 gc.disable()，离开作用域后 30 MB 大对象依然靠引用计数秒回收；
  2. 实验 2（循环引用内存泄漏）：构造 60 对互相指向对方的 NodeA <-> NodeB（共 ~60 MB 内存）：
     - 关闭 GC 时，外部引用早已销毁，但内存依然死死卡在 ~60 MB 完全无法释放！
     - 调用 gc.collect() 唤醒分代垃圾回收器，瞬间打破循环孤岛，内存暴跌回 ~0 MB！
  3. 实验 3（工程治本方案）：用标准库 weakref.ref 打破父子节点循环引用，不靠 GC 也能零延迟回收。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\gc_cycle_leak.py
"""

from __future__ import annotations

import gc
import tracemalloc
import weakref

BYTES_PER_MB = 1024 * 1024
PAYLOAD_BYTES = 512 * 1024  # 每个节点携带 0.5 MB 数据，一对节点合计 1.0 MB


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


class HeavyNode:
    """携带 0.5 MB 内存负载的图节点，可互相强引用制造“循环引用孤岛”。"""

    def __init__(self, label: str) -> None:
        self.label = label
        self.payload = bytearray(PAYLOAD_BYTES)
        self.partner: HeavyNode | None = None


class WeakChildNode:
    """子节点的 parent 使用弱引用（weakref.ref），不增加父节点引用计数，天然消灭循环引用！"""

    def __init__(self, label: str, parent: HeavyNode) -> None:
        self.label = label
        self.payload = bytearray(PAYLOAD_BYTES)
        self.parent_ref = weakref.ref(parent)


def current_traced_mb() -> float:
    current_bytes, _ = tracemalloc.get_traced_memory()
    return current_bytes / BYTES_PER_MB


def demo_non_cyclic_immediate_free() -> None:
    section("实验 1：无循环引用 —— 关闭 GC，引用计数照样 0 延迟秒释放 30 MB")

    gc.collect()
    gc.disable()
    tracemalloc.start()
    try:
        before_mb = current_traced_mb()

        def allocate_linear_nodes() -> float:
            nodes = [HeavyNode(f"linear-{i}") for i in range(60)]  # 60 * 0.5 MB = 30 MB
            mem = current_traced_mb()
            assert len(nodes) == 60
            return mem

        during_mb = allocate_linear_nodes()
        after_mb = current_traced_mb()

        print(f"  分配前内存: {before_mb:>6.2f} MB")
        print(f"  函数内内存: {during_mb:>6.2f} MB (持有 60 个独立节点)")
        print(f"  返回后内存: {after_mb:>6.2f} MB <-- GC 处于关闭态，但引用计数归零已瞬间释放！")
        assert during_mb > 25.0
        assert after_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def demo_cycle_leak_and_gc_rescue() -> None:
    section("实验 2（核心 L3）：循环引用孤岛 —— 关闭 GC 泄漏 60 MB，开启 GC 瞬间回收！")

    gc.collect()
    gc.disable()  # 故意关闭循环垃圾回收器，仅留引用计数工作
    tracemalloc.start()
    try:
        before_mb = current_traced_mb()

        def create_cyclic_islands(pair_count: int) -> None:
            for i in range(pair_count):
                node_a = HeavyNode(f"A-{i}")
                node_b = HeavyNode(f"B-{i}")
                # 制造死循环强引用：A 抓着 B，B 抓着 A！
                node_a.partner = node_b
                node_b.partner = node_a
                # 每次循环结束，局部变量 node_a / node_b 重新绑定新对象，
                # 但旧的 A 和 B 互相指着对方，两者引用计数永远卡在 1，引用计数机制彻底束手无策！

        create_cyclic_islands(60)  # 60 对 * 1 MB = 60 MB
        leaked_mb = current_traced_mb()
        print(f"  创建前内存:              {before_mb:>6.2f} MB")
        print(f"  函数返回后（GC 关闭中）: {leaked_mb:>6.2f} MB <-- 灾难！60 MB 孤岛全泄漏，引用计数收不掉！")
        assert leaked_mb > 50.0

        # 唤醒分代垃圾回收器（标记-清除算法识别孤岛环并释放）
        collected_objects = gc.collect()
        rescued_mb = current_traced_mb()
        print(f"  执行 gc.collect() 回收对象数: {collected_objects}")
        print(f"  执行 gc.collect() 后内存: {rescued_mb:>6.2f} MB <-- 分代 GC 瞬间将 60 MB 孤岛连根拔起！")
        assert rescued_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def demo_weakref_and_gc_generations() -> None:
    section("实验 3：用 weakref 弱引用从根源消灭循环引用 + 观察分代 GC 阈值")

    print(f"  当前 CPython 分代 GC 阈值 gc.get_threshold(): {gc.get_threshold()}")

    gc.collect()
    gc.disable()
    tracemalloc.start()
    try:
        def create_weak_pairs(pair_count: int) -> None:
            for i in range(pair_count):
                parent = HeavyNode(f"P-{i}")
                child = WeakChildNode(f"C-{i}", parent)
                # 父强引用子，子仅弱引用父（不增加 parent 引用计数）
                parent.partner = child  # type: ignore[assignment]

        create_weak_pairs(60)
        after_weak_mb = current_traced_mb()
        print(f"  使用 weakref 创建 60 对父子节点（GC 关闭中），返回后内存: {after_weak_mb:>6.2f} MB <-- 0 泄漏！")
        assert after_weak_mb < 2.0
    finally:
        tracemalloc.stop()
        gc.enable()


def main() -> None:
    demo_non_cyclic_immediate_free()
    demo_cycle_leak_and_gc_rescue()
    demo_weakref_and_gc_generations()
    print("\n[OK] Demo 2 全部内存泄漏复现、分代 GC 回收与弱引用实验通过！")


if __name__ == "__main__":
    main()
```

> **代码细节顺手科普**：代码里用 `bytearray(512 * 1024)` 直接向内存申请一块 512 KB 的连续可变字节数组，用来精准模拟业务大对象负载，让 `tracemalloc` 的 MB 级波动清晰可见。

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L04\gc_cycle_leak.py
```

**实测预期终端输出**：

```text
======================================================================
 实验 1：无循环引用 —— 关闭 GC，引用计数照样 0 延迟秒释放 30 MB
======================================================================
  分配前内存:   0.00 MB
  函数内内存:  30.02 MB (持有 60 个独立节点)
  返回后内存:   0.00 MB <-- GC 处于关闭态，但引用计数归零已瞬间释放！

======================================================================
 实验 2（核心 L3）：循环引用孤岛 —— 关闭 GC 泄漏 60 MB，开启 GC 瞬间回收！
======================================================================
  创建前内存:                0.00 MB
  函数返回后（GC 关闭中）:  60.02 MB <-- 灾难！60 MB 孤岛全泄漏，引用计数收不掉！
  执行 gc.collect() 回收对象数: 120
  执行 gc.collect() 后内存:   0.00 MB <-- 分代 GC 瞬间将 60 MB 孤岛连根拔起！

======================================================================
 实验 3：用 weakref 弱引用从根源消灭循环引用 + 观察分代 GC 阈值
======================================================================
  当前 CPython 分代 GC 阈值 gc.get_threshold(): (2000, 10, 10)
  使用 weakref 创建 60 对父子节点（GC 关闭中），返回后内存:   0.00 MB <-- 0 泄漏！

[OK] Demo 2 全部内存泄漏复现、分代 GC 回收与弱引用实验通过！
```

---

## 4. 揭开神秘面纱：GIL（全局解释器锁）的本质与历史真相（L3）

### 4.1 什么是 GIL？CPython 当年为什么要造这把“大锁”？

**GIL（Global Interpreter Lock，全局解释器锁）**是 CPython 解释器进程内部的一把**全局互斥锁**：**在同一个 Python 进程里，哪怕你的电脑有 32 核 CPU、你开了 8 个线程，同一微秒内也只允许拿到 GIL 的那 1 个线程执行 Python 字节码（Bytecode，源码编译后由解释器逐条执行的中间指令）！**

为什么当年 Python 要设计这样一把听起来“反多核”的大锁？**答案直接和上一节学的引用计数息息相关！**
1. CPython 里每一个最简单的操作（读变量、传参数、循环步进）都在高频修改对象的 `ob_refcnt` 引用计数；
2. 如果两个线程同时给同一个对象做 `ob_refcnt += 1` 或 `ob_refcnt -= 1` 且不加锁，就会发生**竞态错乱**：要么计数漏减造成**内存泄漏**，要么计数多减提前归零释放对象，导致另一个线程读到指向已销毁内存的无效地址（野指针），瞬间引发**程序内存损坏闪退（段错误）**；
3. 如果给每个对象单独配一把小锁（细粒度锁），单线程程序性能会暴跌且极易死锁；于是 1990 年代（当时电脑几乎全是单核 CPU！），CPython 选择了最简单、单线程最快、对 C 语言扩展生态（如后来爆火的 NumPy/PyTorch）最友好的方案——**整个解释器只用一把全局大锁 GIL！**

### 4.2 颠覆谣言：GIL 到底限制了什么、没限制什么？

请把下面这幅对比图刻进脑子里——这是后端面试 100% 必考的核心区分：

```mermaid
flowchart TD
    Task["你的并发任务类型是什么？"] --> CPU["CPU 密集型（CPU-Bound）\n纯 Python 数学计算 / 正则解析 / 加密压缩"]
    Task --> IO["I/O 密集型（I/O-Bound）\n查 PostgreSQL / 查 Redis / 调外部 HTTP / 读磁盘"]
    CPU -->|"多线程 threading"| Bad["❌ 受 GIL 严厉限制！\n每 5ms 轮流抢唯一一把锁\n多核变单核，耗时不降反升！"]
    CPU -->|"正确解法（M03-L05）"| GoodCPU["✅ 多进程 multiprocessing（每进程独立 GIL）\n或调用释放 GIL 的 C/Rust 扩展（NumPy/Ruff）"]
    IO -->|"多线程 / asyncio"| GoodIO["✅ 不受 GIL 阻塞！\n进入网络/磁盘/sleep 等待时 CPython 自动释放 GIL\n多线程近 N 倍提速，asyncio 单线程轻松扛上万并发！"]
```

- **CPython 如何调度多个线程？** 每次线程拿到 GIL 执行纯 Python 代码，默认运行一小段**切换间隔（`sys.getswitchinterval()`，默认 5 毫秒）**后，如果有其他线程在排队，当前线程会被要求交出 GIL 轮流跑——所以多线程跑纯 CPU 任务时，4 个线程只能排排坐轮流用 1 个核，还白白多付了抢锁与**上下文切换（Context Switch，操作系统暂停当前线程、保存运行现场再切另一个线程上 CPU 的额外耗时）**成本！
- **什么时候 CPython 会主动释放 GIL？**
  1. **阻塞型 I/O 操作**（网络 socket 收发、数据库查询等待、文件读写、`time.sleep`）；
  2. **部分 C/C++/Rust 底层扩展的重计算**（如 `NumPy` 矩阵乘法、`hashlib` 大块哈希、`zlib` 压缩），它们在纯 C 代码里不碰 Python 对象，算完再重新拿回 GIL！

> **前沿视野（资深工程师必备认知）**：  
> 从 **Python 3.13 / 3.14** 开始，官方正式推进了 **PEP 703 自由线程构建（Free-Threaded Python，即“无 GIL 实验版”，通常带 `t` 后缀如 `python3.13t` / `python3.14t`）**，通过细粒度对象锁 + 延迟引用计数尝试彻底移除 GIL！但目前（2026 年主流生产环境 Python 3.12 及标准 3.13/3.14 构建）**默认仍启用 GIL**，绝大多数第三方 C 扩展迁移与生产稳定仍需时间——因此掌握 GIL 原理以及下两节的多进程 + `asyncio` 并发架构，依然是资深 Python 后端的绝对核心竞争力！

### 4.3 Demo 3 实战：在多核电脑上亲眼实证 GIL 的两副面孔

完整阅读 `demos/M03/L04/gil_cpu_proof.py`：

```python
# 文件路径：demos/M03/L04/gil_cpu_proof.py
"""
M03-L04 核心 L3 Demo 3：GIL（全局解释器锁）实证 —— CPU 密集多线程不升反降 vs I/O 密集近 4 倍提速

实验设计：
  1. 实验 1（纯 Python CPU 密集任务）：执行 4 份独立的纯字节码计算任务：
     - 单线程顺序跑 4 份任务；
     - 4 个线程并发跑 4 份任务。
     预期现象：受 GIL 限制，同一时刻只有 1 个线程能执行 Python 字节码，4 线程不仅无法利用多核加速，
     反而因抢锁与上下文切换开销，耗时与单线程持平甚至更慢！
  2. 实验 2（I/O 阻塞密集任务）：执行 4 份模拟网络等待任务（time.sleep(0.25)）：
     - 单线程顺序跑 4 份 ≈ 1.00 s；
     - 4 个线程并发跑 4 份 ≈ 0.25 s（提速近 4 倍！）。
     预期原理：线程进入系统级 I/O 等待或 sleep 时，CPython 会主动释放 GIL，让其他线程立刻接棒运行！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L04\\gil_cpu_proof.py
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from typing import Any


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


def cpu_burn(iterations: int) -> int:
    """纯 Python 字节码 CPU 密集循环（全程持有 GIL，不会释放）。"""
    total = 0
    for i in range(iterations):
        # & 0xFF 取低 8 位（结果恒在 0~255），防止 total 变成超大整数干扰纯循环计时
        total += (i * i) & 0xFF
    return total


def simulated_network_io(delay_seconds: float) -> None:
    """模拟阻塞型网络/磁盘 I/O（C 层睡眠等待期间会主动释放 GIL）。"""
    time.sleep(delay_seconds)


def run_in_threads(worker_count: int, target_fn: Callable[[Any], Any], arg: int | float) -> float:
    threads = [threading.Thread(target=target_fn, args=(arg,)) for _ in range(worker_count)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return time.perf_counter() - t0


def demo_gil_cpu_bottleneck() -> None:
    section("实验 1（实证 GIL 存在）：纯 Python CPU 密集任务 —— 单线程 vs 4 线程")

    workers = 4
    iterations_per_task = 6_000_000

    t0 = time.perf_counter()
    for _ in range(workers):
        cpu_burn(iterations_per_task)
    single_sec = time.perf_counter() - t0

    multi_sec = run_in_threads(workers, cpu_burn, iterations_per_task)
    speedup = single_sec / multi_sec

    print(f"  本机逻辑 CPU 核心数: {os.cpu_count()} 核 | 线程数: {workers}")
    print(f"  单线程顺序执行 4 份计算耗时: {single_sec:.3f} s")
    print(f"  4 线程并发执行 4 份计算耗时: {multi_sec:.3f} s")
    print(f"  加速比 (单线程 / 4 线程):    {speedup:.2f}x  <-- 远达不到 4.00x，甚至 <= 1.00x！")


def demo_gil_released_on_io() -> None:
    section("实验 2（实证 GIL 没限制什么）：I/O 密集等待任务 —— 单线程 vs 4 线程")

    workers = 4
    io_delay = 0.25

    t0 = time.perf_counter()
    for _ in range(workers):
        simulated_network_io(io_delay)
    single_sec = time.perf_counter() - t0

    multi_sec = run_in_threads(workers, simulated_network_io, io_delay)
    speedup = single_sec / multi_sec

    print(f"  单线程顺序等待 4 次 (各 {io_delay}s): {single_sec:.3f} s")
    print(f"  4 线程并发等待 4 次 (各 {io_delay}s): {multi_sec:.3f} s")
    print(f"  加速比 (单线程 / 4 线程):        {speedup:.2f}x  <-- 等待期间释放 GIL，近 4 倍提速！")
    assert speedup > 2.5


def main() -> None:
    gil_checker = getattr(sys, "_is_gil_enabled", None)
    gil_status = gil_checker() if callable(gil_checker) else True
    print(
        f"当前 Python 版本: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro} "
        f"| GIL 启用状态: {gil_status}"
    )

    demo_gil_cpu_bottleneck()
    demo_gil_released_on_io()
    print("\n[OK] Demo 3 全部 GIL 对比实验通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 3：

```powershell
python .\demos\M03\L04\gil_cpu_proof.py
```

**实测预期终端输出**（不同 CPU 单核速度略有差异，核心现象必定一致：实验 1 加速比 ≈ `0.85x ~ 1.02x`，实验 2 加速比 ≈ `3.8x ~ 4.0x`）：

```text
当前 Python 版本: 3.14.6 | GIL 启用状态: True

======================================================================
 实验 1（实证 GIL 存在）：纯 Python CPU 密集任务 —— 单线程 vs 4 线程
======================================================================
  本机逻辑 CPU 核心数: 32 核 | 线程数: 4
  单线程顺序执行 4 份计算耗时: 1.791 s
  4 线程并发执行 4 份计算耗时: 1.860 s
  加速比 (单线程 / 4 线程):    0.96x  <-- 远达不到 4.00x，甚至 <= 1.00x！

======================================================================
 实验 2（实证 GIL 没限制什么）：I/O 密集等待任务 —— 单线程 vs 4 线程
======================================================================
  单线程顺序等待 4 次 (各 0.25s): 1.002 s
  4 线程并发等待 4 次 (各 0.25s): 0.251 s
  加速比 (单线程 / 4 线程):        3.99x  <-- 等待期间释放 GIL，近 4 倍提速！

[OK] Demo 3 全部 GIL 对比实验通过！
```

---

## 5. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **以为“有 GIL 就绝对线程安全，多线程改共享变量不用加锁！”** | **极其危险的致命误区！** GIL 只保证单条 Python 字节码不被打断，而像 `balance += 1` 这种看似一行的代码底层对应多条字节码（读值 → 加 1 → 写回），线程可能在半路被 5ms 强制切换走导致账目错乱！ | 只要多线程共享可变状态，必须老老实实用 `threading.Lock` 加锁（下一节 `M03-L05` 我们将亲手复现多线程扣款错账事故！）。 |
| **坑 2** | **在 Windows 任务管理器里看到 `del big_list` + `gc.collect()` 后，Python 进程占用内存（RSS，Resident Set Size，进程实际占用物理内存总量）没立刻掉回 0** | CPython 的底层内存分配器（`pymalloc`）释放对象后，通常会先把空闲内存块保留在进程内部内存池里方便下次极速复用，不一定立刻归还给 Windows 操作系统。 | 排查 Python 对象级内存泄漏请用 **`tracemalloc`**（看 Python 真实活跃对象体积），不要单凭任务管理器数字误判内存泄漏。 |
| **坑 3** | **依赖 `__del__` 关闭文件或数据库连接，结果程序退出时资源没关闭或报错** | `__del__` 的调用时机在存在循环引用或解释器关闭阶段具有不确定性，绝不能拿它当资源释放保障！ | 文件、锁、数据库连接永远使用上一节学的 **`with` 上下文管理器**确定性释放。 |
| **坑 4** | **线上长驻服务用全局 `list` / `dict` 无限囤积日志或缓存，却怪“Python GC 有 Bug 不回收”** | 只要全局容器依然握着对象的强引用，对象就是**可达（存活）状态**，再强的 GC 也绝不敢替你删掉！ | 缓存必须加容量上限（如 `lru_cache(maxsize=...)`）或过期时间（TTL / Redis），绝不用无界全局字典当缓存！ |
| **坑 5** | **用 `if status_code is 200:` 恰好跑通，换成 `if status_code is 404:` 突然变成 `False`！** | `200` 命中了 `[-5, 256]` 小整数池，而 `404` 超出范围每次动态新建对象！ | 牢记铁律：**`is` 只用来和 `None`（以及哨兵对象）比身份；比较数字和字符串永远用 `==`！** |

---

## 6. 分层练习与自测验收闭环

### 6.1 基础巩固题（3 题）

**题 1（理解 `del` 与引用计数）**：  
执行下面代码后，`[10, 20, 30]` 这个列表对象会被立刻销毁吗？为什么？什么时候才会被销毁？
```python
a = [10, 20, 30]
b = a
del a
```

**题 2（判断以下场景谁受 GIL 限制、谁不受限制）**：  
请逐一判断以下 4 个任务使用 Python 多线程（`threading`）能否获得明显多核提速，并说明原因：
1. 同时用 `httpx` / `requests` 向 20 个第三方商品 API 发 HTTP 请求拉取价格；
2. 在纯 Python `for` 循环里对 1,000 万行文本跑复杂正则匹配与数值加密；
3. 同时查询 10 个不同的 PostgreSQL 慢查询语句；
4. 用 `multiprocessing` 启动 4 个独立子进程并行跑上述纯 Python 正则解析。

**题 3（`weakref` 使用细节）**：  
运行下面代码，观察 `ref()` 返回的值在 `del parent` 前后发生了什么变化：
```python
import weakref

class Node:
    pass

parent = Node()
wref = weakref.ref(parent)
print("删除前:", wref() is parent)
del parent
print("删除后:", wref())
```

---

### 6.2 进阶思考与实战题（2 题｜大厂高频面试直通车）

**题 4（面试压轴题：3 分钟结构化复述 CPython 内存回收 + GIL）**：  
假设资深后端面试官问你：
1. “请讲讲 CPython 的垃圾回收机制是怎么配合工作的？”
2. “既然 Python 有 GIL，为什么 FastAPI / 多线程爬虫依然能支撑很高的并发？”
请试着不看正文，用自己的话写出清晰的结构化回答要点，再与下方参考答案逐点核对。

**题 5（动手实验：找出隐藏在闭包/字典里的内存泄漏）**：  
在 `gc_cycle_leak.py` 的启发下，写一段 15 行小脚本模拟“**无界全局缓存泄漏（可达对象导致的逻辑内存泄漏）**”：用一个全局列表 `GLOBAL_CACHE` 循环塞入 40 个 `HeavyNode`，证明即便手动调用 `gc.collect()`，内存依然纹丝不动停在 ~20 MB，直到执行 `GLOBAL_CACHE.clear()` 才瞬间归零！体会“循环引用泄漏”与“逻辑持有引用泄漏”的本质区别。

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
**不会被销毁！** `del a` 只是删掉了变量名 `a` 这张便利贴，列表对象的引用计数从 `2` 降为 `1`（因为 `b` 依然指着它）。只有当 `b` 也被 `del b`、重新赋值或离开作用域，引用计数跌至 `0` 时，该列表才会被立刻销毁。

#### 题 2 参考答案
1. **能提速（不受 GIL 阻碍）**：网络请求绝大部分时间花在等待远程服务器回包（I/O 阻塞），等待期间 CPython 释放 GIL。
2. **不能提速（受 GIL 死锁单核）**：纯 Python 字节码循环全程抢占同一把 GIL，多线程反而更慢。
3. **能提速（不受 GIL 阻碍）**：数据库驱动在等待 PostgreSQL 网络返回结果期间会释放 GIL。
4. **能多核提速（绕过 GIL）**：每个独立操作系统进程拥有自己专属的 Python 解释器和独立的 GIL，互不干扰（下一节 `M03-L05` 实战！）。

#### 题 3 参考答案
- `del parent` 前：`wref() is parent` 打印 `True`（调用弱引用对象会返回真实对象）；
- `del parent` 后：因为弱引用不增加引用计数，`parent` 瞬间被销毁，再次调用 `wref()` 会安全返回 **`None`**！

#### 题 4 参考答案（大厂高分答题结构）
1. **内存回收双引擎**：
   - **主力：引用计数（Reference Counting）**——每个 `PyObject` 维护 `ob_refcnt`，归零瞬间零延迟释放内存，平摊了回收开销，但无法解决循环引用；
   - **兜底：分代垃圾回收（标记-清除 + 0/1/2 三代分治）**——专门追踪容器对象，定期用标记-清除找出并销毁与外界失联的循环引用孤岛，基于“弱分代假说”高频扫 0 代、低频扫老年代，兼顾吞吐与低停顿；
   - **工程优化**：小整数池 `[-5, 256]`、字符串驻留与 Python 3.12+ PEP 683 永生对象减少频繁分配；业务设计中可用 `weakref` 从根源规避循环引用。
2. **为何有 GIL 仍能高并发**：
   - 典型 Web 后端（FastAPI、Django）和爬虫 90%+ 的耗时都花在 **I/O 等待**（查 DB、查 Redis、调第三方 API），而非纯 Python CPU 运算；
   - 在阻塞 I/O 期间线程会释放 GIL，更现代的 `asyncio` 协程甚至在单线程内用事件循环零切换成本并发处理数千个 I/O 连接；
   - 真正需要多核 CPU 计算时，通过多进程（如 `ProcessPoolExecutor` 或 `M05`/`M06` 将学的 Gunicorn/Uvicorn 多进程 Worker 部署）或调用释放 GIL 的 C/Rust 扩展（NumPy/Pydantic v2）即可轻松打满所有 CPU 核心。

#### 题 5 参考答案
```python
import gc
import tracemalloc

GLOBAL_CACHE: list[bytearray] = []

tracemalloc.start()
for _ in range(40):
    GLOBAL_CACHE.append(bytearray(512 * 1024))  # 20 MB

gc.collect()
cur_before = tracemalloc.get_traced_memory()[0] / (1024 * 1024)
print(f"gc.collect() 后仍有全局强引用: {cur_before:.2f} MB（GC 绝不会回收存活对象！）")

GLOBAL_CACHE.clear()
cur_after = tracemalloc.get_traced_memory()[0] / (1024 * 1024)
print(f"清空 GLOBAL_CACHE 后立刻释放:   {cur_after:.2f} MB")
tracemalloc.stop()
```

</details>

---

### 6.4 本节自测验收清单（DoD）

- [ ] 已运行 `demos/M03/L04/refcount_and_interning.py`，理解 `del` 是减计数而非直接销毁，并牢记永远用 `==` 比较数字和字符串。
- [ ] 已运行 `demos/M03/L04/gc_cycle_leak.py`，亲眼观测到关闭 GC 时 60 MB 循环孤岛完全泄漏、`gc.collect()` 瞬间归零，以及 `weakref` 从根源破环的效果。
- [ ] 已运行 `demos/M03/L04/gil_cpu_proof.py`，亲眼观测到纯 Python CPU 密集 4 线程加速比 `<= 1.0x` 与 I/O 密集 4 线程近 `4.0x` 加速的鲜明反差。
- [ ] 能不看笔记完整讲清“引用计数 + 标记清除/分代回收”的配合逻辑，以及 GIL 限制了什么、没限制什么。

> **下节预告（`M03-L05`）**：既然知道了 GIL 限制纯 Python 多线程利用多核，下一节我们就正式进入 **多线程 vs 多进程并发模型实战与竞态条件**——亲手复现多线程扣款错账事故、用 `Lock` 修复、攻克 Windows 多进程 `spawn` 铁律，并把 **项目 1（P1）升级为多进程加速最终版**！
