# M03-L01｜迭代器、生成器与惰性流式计算（+ 升级项目 1 为恒定内存流式引擎）

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 1 / 6 单元｜**迈入语言底层机制的起点**）  
> **前置依赖**：`M02-L01 ~ M02-L07`（已掌握容器、函数、类与 `@dataclass`、异常处理、类型注解、`pytest` 与项目 1 基础版）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L01/iterable_vs_iterator_lab.py`（L2 Demo 1：`for` 循环底层拆解、自定义 `Iterator` vs `Iterable` 与“二次遍历静默归零”事故复现）
> - `demos/M03/L01/yield_state_and_itertools.py`（L2 Demo 2：`yield` 状态机可视化、列表推导 vs 生成器表达式内存对比、`itertools` 四大工程武器）
> - `demos/M03/L01/memory_pipeline_battle.py`（L2 核心 Demo 3：超大日志文件内存对决——`readlines()` 全量加载 vs `yield` 流式管道，`tracemalloc` 实测峰值内存狂降 **2,000+ 倍**！）
> - **`projects/p1_log_inspector/`**（**项目 1 流式升级版 v0.2.0**：`parser.py` 惰性解析 + `analyzer.py` $O(1)$ 累加器与蓄水池抽样 + `cli.py` + `tests/test_streaming.py`）

---

## 0. 本节学习导航与知识点难度分析

欢迎来到 **M03 阶段（Python 进阶特性与运行时底层原理）**！

在 `M02-L07` 结尾的思考题里，我们留下了一个直击后端生产环境的悬念：

> 如果明天运维同事扔给你一个 **1 GB（约 1,500 万行）** 的真实线上 Nginx 访问日志文件，用 M02 基础版的 `p1_log_inspector` 直接去跑，会发生什么？

答案很残酷：**程序会在几秒钟内吃光数 GB 内存，最终被操作系统直接强杀——这就是后端工程师闻风丧胆的 OOM（Out Of Memory，内存溢出崩溃）**！原因很简单：基础版先把 1,500 万条日志全部塞进一个大 `list` 囤在内存里，再把 1,500 万个耗时浮点数也全部囤进 `list`。

有没有办法像工厂的**流水线传送带**一样：**一次只从磁盘拿 1 行日志 → 解析完立刻汇总进计数器 → 处理完马上丢弃，让内存占用无论面对 10 MB、500 MB 还是 100 GB 的文件，都稳如泰山地锁死在几 MB 以内？**

这就是本节的核心主题——**迭代器（Iterator）**、**生成器（Generator）**与**惰性流式计算（Lazy Streaming）**。掌握它，是你从“会写玩具脚本”迈向“驾驭工业级数据处理引擎”的第一道关键分水岭！

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 生成器表达式与 `itertools` 常用工具 | `L1` | 看到 `(x * x for x in range(10))` 误以为这是“元组推导式”（Python 里**没有**元组推导式！圆括号包起来的推导式就是**生成器表达式**）；使用 `itertools.groupby` 时忘记**必须先按分组键排序**，导致相同 Key 被拆得支离破碎。 |
| **L2 难点 1：可迭代对象（Iterable）vs 迭代器（Iterator）** | `L2` | ① 两个词长得太像，死记硬背很快混淆；② 误以为 `list` 是迭代器（错！`list` 是**可迭代对象**，不是迭代器）；③ 最容易踩的线上暗坑：把一个一次性消耗的迭代器放进两个连续的 `for` 循环（或先算个数再求和），第二次遍历**不报错却静默变成空的**，导致报表金额/均值直接归零！ |
| **L2 难点 2：`yield` 生成器原理与状态挂起** | `L2` | ① 习惯了普通函数“一调用就从头跑到尾、`return` 后局部变量立刻销毁”，一时难以理解为什么调用含 `yield` 的函数**一行函数体都没执行**；② 不理解 `yield` 返回一个值后，函数并没有结束，而是像按下视频暂停键一样**原地冻结所有局部变量**，等下次 `next()` 再从下一行接着跑；③ 容易掉进“生成器延迟报错陷阱”（把参数校验写在 `yield` 函数里导致调用当时不报错）。 |
| **L2 难点 3：流式管道处理超大数据集与防“假流式”** | `L2` | ① 理解不了把三四个生成器串在一起时，数据到底是谁推给谁（其实是下游拉着上游走的**拉取模型 Pull-based**）；② 犯下最典型的工程错误——**“假流式”**：辛辛苦苦把读文件改成了 `yield` 逐行产出，结果下游统计代码顺手写了一句 `all_items = list(stream)` 或把每个值都 `append` 进列表，内存瞬间又炸回解放前！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（L2）：Iterable vs Iterator 底层协议** | **整本书（Iterable）vs 书签（Iterator）**：一本书可以反复从第 1 页翻到尾，甚至同时夹 3 个互不干扰的书签；但**单个书签**每翻一页就往前挪一格，翻到最后一页就用完了，不会自己倒回封面。 | `demos/M03/L01/iterable_vs_iterator_lab.py` | 看到 `isinstance(list, Iterator) == False`；手写 `CountdownIterator` 第 2 次遍历变空 `[]`，而 `PageRange` 可反复遍历；复现把迭代器传给双趟统计函数导致平均耗时静默变 `0.00 ms` 的事故。 | Python `for` 循环的本质是 `iter()` + `next()` + `StopIteration` 协议；“单趟遍历（Single-Pass）”是流式代码的铁律。 |
| **Demo 2（L2）：`yield` 状态机与 `itertools`** | **银行叫号机（Generator）**：你买回一台叫号机（调用函数），它通电待命但还没吐一张纸（`GEN_CREATED`）；每按一次按钮（`next()`），它吐出一个号并记住当前编号原地暂停（`GEN_SUSPENDED`），绝不会一次性打印 100 万张纸塞满大厅！ | `demos/M03/L01/yield_state_and_itertools.py` | 亲眼看到调用 `ticket_dispenser()` 毫无输出，随每次 `next()` 精准观察 `GEN_CREATED → GEN_SUSPENDED → GEN_CLOSED`；100 万元素列表占 **8.06 MB**，生成器仅占 **208 字节（差 4 万倍）**；演示 `islice`/`chain`/`batched`/`groupby`。 | `yield` 挂起并保留函数**执行帧（Execution Frame）**；惰性求值实现 $O(1)$ 空间与短路计算。 |
| **Demo 3（核心 L2）：超大日志内存占用对决** | **搬砖囤满客厅 vs 传送带随来随砌**：全量 `readlines()` 是把整卡车 140 万块砖全卸进客厅（撑爆地板）；`yield` 流式管道是传送带一次送 1 块砖到泥瓦匠手里，砌完墙客厅地板依然干干净净！ | `demos/M03/L01/memory_pipeline_battle.py` | 自动生成 ~81 MB（142 万行）访问日志（支持 `--size-mb 500`）：全量方案峰值内存飙至 **~336 MB**，流式管道峰值内存仅 **~0.15 MB**（狂降 **2,000+ 倍**），且统计结果 100% 一致、速度反而略快！ | 为什么 80 MB 文本在 Python `readlines()` 下会膨胀到 330+ MB（对象头开销）；多阶段生成器拉取管道如何达成恒定内存。 |
| **项目 1 流式升级（v0.2.0）：消灭两大内存黑洞** | **改造工厂整条产线（防中间仓库积压）**：不仅进货口改成传送带（`iter_log_entries`），质检打包车间（`analyzer.py`）也拆掉囤货仓库，改用**增量计数器 + 蓄水池抽样**。 | `projects/p1_log_inspector/`（升级 `parser.py` / `analyzer.py` / `cli.py` + `test_streaming.py`） | 原有 21 条测试全部绿灯无破坏；新增 5 条流式与蓄水池测试全绿；50,000 条模拟日志峰值内存 < **0.1 MB**！ | 彻底避免“假流式”；利用**蓄水池抽样（Algorithm R）**在 $O(K)$ 恒定内存下高精度估算海量数据的 P95/P99 尾延迟。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **分清协议与手写实现**：能不用搜索引擎手写一个自定义迭代器类（`__iter__` + `__next__`）和一个可重复遍历容器类，并说清 `for` 循环底层如何工作。
2. **驾驭 `yield` 与流式管道**：能把多步数据处理拆成可组合的 `yield` 生成器管道，避开“二次遍历耗尽”与“生成器延迟报错”两大经典暗坑。
3. **用实测数据说话**：会用标准库 `tracemalloc` 定位峰值内存，独立验证 `projects/p1_log_inspector/` 流式升级版的恒定内存特性。

---

## 1. 环境准备：进入工作区并激活环境

打开 Windows 11 PowerShell，进入工作区根目录并激活 `pyexpert` 环境：

```powershell
cd E:\workspace\pythonExpert
conda activate pyexpert
python --version
```

**预期终端输出**（Python 3.12 及以上版本均可顺利运行本节全部代码，包括 Python 3.12 新增的 `itertools.batched`）：

```text
(pyexpert) PS E:\workspace\pythonExpert> python --version
Python 3.12.x
```

---

## 2. 彻底搞懂：可迭代对象（Iterable）vs 迭代器（Iterator）（L2）

### 2.1 一张表看懂核心术语（零黑盒）

在日常写 `for x in data:` 时，其实背后站着两个分工截然不同的角色：

- **可迭代对象（Iterable）**：**能被 `for` 循环遍历的东西**（比如 `list`、`tuple`、`dict`、`set`、`str`、`range`）。从底层看，只要一个对象实现了魔术方法 `__iter__()`，能通过内置函数 `iter(obj)` 吐出一个“迭代器”，它就是 `Iterable`。**类比：书架上的一本实体书**——你可以翻完一遍，明天再从头翻第二遍。
- **迭代器（Iterator）**：**负责“记住当前读到哪一页、每次往后吐一个元素”的一次性游标对象**。从底层看，它必须同时实现**迭代器协议（Iterator Protocol）**的两个魔术方法：
  1. `__iter__(self)`：返回它自己（`return self`），所以**所有迭代器本身也是可迭代对象**；
  2. `__next__(self)`：返回下一个元素；如果已经走到尽头，没有下一个元素了，就主动抛出内置异常 **`StopIteration`（停止迭代信号）**。
  **类比：夹在书里的一枚单向书签**——每次调用 `next()` 它就往后翻一页，翻到封底就彻底用完了，不能自动倒带重来！

```mermaid
flowchart LR
    A["可迭代对象 Iterable\n(如 list / PageRange)\n只需实现 __iter__()"] -->|"调用 iter(obj)\n每次发一枚全新书签"| B["迭代器 Iterator\n(如 list_iterator / 生成器)\n实现 __iter__() + __next__()"]
    B -->|"调用 next(it)"| C{"还有下一个元素吗？"}
    C -->|"有"| D["返回当前元素\n内部指针前进 1 格"]
    D --> B
    C -->|"没有了"| E["抛出 StopIteration\nfor 循环自动捕获并优雅结束"]
```

> **一句口诀记住两者关系**：  
> **迭代器一定是可迭代对象（`Iterator ⊂ Iterable`），但可迭代对象不一定是迭代器！**（`list` 是 `Iterable`，但不是 `Iterator`，所以你不能直接对列表执行 `next([1, 2, 3])`，必须先 `iter([1, 2, 3])` 拿到它的书签才行。）

### 2.2 Demo 1 实战：拆解 `for` 循环、手写协议与“二次遍历归零”事故

先完整阅读配套脚本 `demos/M03/L01/iterable_vs_iterator_lab.py`：

```python
# 文件路径：demos/M03/L01/iterable_vs_iterator_lab.py
"""
M03-L01 Demo 1：可迭代对象（Iterable）vs 迭代器（Iterator）底层协议拆解

演示内容：
  1. 揭秘 for 循环底层真相：iter() + while True + next() + StopIteration
  2. Iterable（书架：可反复翻阅）vs Iterator（书签：一次性往前翻）的本质差异
  3. 手写自定义一次性迭代器类（CountdownIterator）与可重复遍历容器类（PageRange）
  4. 复现高频线上事故：迭代器“一次性耗尽”导致第二次统计凭空归零

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\iterable_vs_iterator_lab.py
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 揭秘 for 循环底层到底做了什么
# ==============================================================================
def demo_for_loop_under_the_hood() -> None:
    section("1. for 循环底层拆解：iter() + next() + StopIteration")

    endpoints = ["/api/login", "/api/orders", "/api/pay"]

    # Python 遇到 `for item in endpoints:` 时，底层等价于以下 7 行逻辑：
    iterator = iter(endpoints)  # ① 调用 endpoints.__iter__()，拿到一个全新迭代器（书签）
    print(f"原始列表类型: {type(endpoints).__name__} -> 是否 Iterable? {isinstance(endpoints, Iterable)}")
    print(f"原始列表是否 Iterator? {isinstance(endpoints, Iterator)}")
    print(f"iter() 返回类型: {type(iterator).__name__} -> 是否 Iterator? {isinstance(iterator, Iterator)}")
    print(f"iter(iterator) is iterator? {iter(iterator) is iterator}  # 迭代器的 __iter__ 返回自己")

    print("\n手动模拟 for 循环一步步推进：")
    while True:
        try:
            current = next(iterator)  # ② 反复调用 iterator.__next__()
            print(f"  next() 吐出 -> {current}")
        except StopIteration:  # ③ 没有下一项时抛出 StopIteration，循环优雅结束
            print("  捕获到 StopIteration -> 循环正常终止！")
            break


# ==============================================================================
# 2. 手写自定义迭代器（Iterator）与可重复遍历容器（Iterable）
# ==============================================================================
class CountdownIterator:
    """
    手写标准迭代器协议（同时实现 __iter__ 和 __next__）。
    注意：它是“一次性消耗品”，走到 0 后再次遍历不会吐出任何元素。
    """

    def __init__(self, start: int) -> None:
        self._current = start

    def __iter__(self) -> CountdownIterator:
        return self

    def __next__(self) -> int:
        if self._current <= 0:
            raise StopIteration
        value = self._current
        self._current -= 1
        return value


class PageRange:
    """
    手写标准可迭代容器（只实现 __iter__，每次被遍历都创建一个全新迭代器）。
    类似于内置的 range()：对象本身轻量不存全量数据，但可以反复被 for 循环遍历。
    """

    def __init__(self, start_page: int, end_page: int) -> None:
        self.start_page = start_page
        self.end_page = end_page

    def __iter__(self) -> _PageRangeIterator:
        return _PageRangeIterator(self.start_page, self.end_page)


class _PageRangeIterator:
    def __init__(self, current: int, end: int) -> None:
        self._current = current
        self._end = end

    def __iter__(self) -> _PageRangeIterator:
        return self

    def __next__(self) -> int:
        if self._current > self._end:
            raise StopIteration
        page = self._current
        self._current += 1
        return page


def demo_custom_protocols() -> None:
    section("2. 手写 Iterator（一次性）vs Iterable（可重复遍历）")

    cd = CountdownIterator(3)
    print(f"CountdownIterator 是 Iterator 吗? {isinstance(cd, Iterator)}")
    print(f"第 1 次遍历 CountdownIterator: {list(cd)}")
    print(f"第 2 次遍历 CountdownIterator: {list(cd)}  <-- 已经耗尽，变成空列表！")

    pages = PageRange(1, 4)
    print(f"\nPageRange 是 Iterable 吗? {isinstance(pages, Iterable)}")
    print(f"PageRange 是 Iterator 吗? {isinstance(pages, Iterator)}")
    print(f"第 1 次遍历 PageRange: {list(pages)}")
    print(f"第 2 次遍历 PageRange: {list(pages)}  <-- 每次 __iter__ 返回新书签，完好如初！")


# ==============================================================================
# 3. 真实业务踩坑复现：迭代器二次遍历静默归零
# ==============================================================================
def bad_summarize_latencies(latencies: Iterable[float]) -> tuple[int, float]:
    """
    【错误示范】对传入的 Iterable 遍历了两次！
    如果调用方传入 list 看似正常，一旦上游改成生成器/迭代器，第二次 sum() 直接变 0！
    """
    count = sum(1 for _ in latencies)  # 第 1 次遍历：若 latencies 是迭代器，这里已被彻底抽干！
    total = sum(latencies)  # 第 2 次遍历：拿到 0.0，平均耗时直接算错成 0.0！
    avg = total / count if count else 0.0
    return count, avg


def good_summarize_latencies(latencies: Iterable[float]) -> tuple[int, float]:
    """
    【工业级正确写法】单趟遍历（Single-Pass）完成所有统计，兼容 list、生成器与任何迭代器！
    """
    count = 0
    total = 0.0
    for ms in latencies:
        count += 1
        total += ms
    avg = total / count if count else 0.0
    return count, avg


def demo_exhaustion_trap() -> None:
    section("3. 线上经典暗坑：迭代器耗尽导致二次统计静默算错")

    raw_list = [12.0, 28.0, 50.0]

    # 传 list 时，bad 函数居然能蒙混过关（最隐蔽的定时炸弹！）
    cnt_list, avg_list = bad_summarize_latencies(raw_list)
    print(f"[传 list 给错误函数]     count={cnt_list}, avg={avg_list:.2f} ms (看似正常)")

    # 一旦换成迭代器（如 iter(raw_list) 或生成器），立刻静默出错且不报错！
    cnt_bad, avg_bad = bad_summarize_latencies(iter(raw_list))
    print(f"[传 Iterator 给错误函数] count={cnt_bad}, avg={avg_bad:.2f} ms <-- 灾难！均值被算成 0.00！")

    # 单趟遍历函数同时兼容 list 和 Iterator
    cnt_good, avg_good = good_summarize_latencies(iter(raw_list))
    print(f"[传 Iterator 给正确函数] count={cnt_good}, avg={avg_good:.2f} ms <-- 单趟遍历精准无误！")

    assert avg_bad == 0.0
    assert cnt_good == 3 and avg_good == 30.0


def main() -> None:
    demo_for_loop_under_the_hood()
    demo_custom_protocols()
    demo_exhaustion_trap()
    print("\n[OK] Demo 1 全部演示与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L01\iterable_vs_iterator_lab.py
```

**预期终端输出**：

```text
====================================================================
 1. for 循环底层拆解：iter() + next() + StopIteration
====================================================================
原始列表类型: list -> 是否 Iterable? True
原始列表是否 Iterator? False
iter() 返回类型: list_iterator -> 是否 Iterator? True
iter(iterator) is iterator? True  # 迭代器的 __iter__ 返回自己

手动模拟 for 循环一步步推进：
  next() 吐出 -> /api/login
  next() 吐出 -> /api/orders
  next() 吐出 -> /api/pay
  捕获到 StopIteration -> 循环正常终止！

====================================================================
 2. 手写 Iterator（一次性）vs Iterable（可重复遍历）
====================================================================
CountdownIterator 是 Iterator 吗? True
第 1 次遍历 CountdownIterator: [3, 2, 1]
第 2 次遍历 CountdownIterator: []  <-- 已经耗尽，变成空列表！

PageRange 是 Iterable 吗? True
PageRange 是 Iterator 吗? False
第 1 次遍历 PageRange: [1, 2, 3, 4]
第 2 次遍历 PageRange: [1, 2, 3, 4]  <-- 每次 __iter__ 返回新书签，完好如初！

====================================================================
 3. 线上经典暗坑：迭代器耗尽导致二次统计静默算错
====================================================================
[传 list 给错误函数]     count=3, avg=30.00 ms (看似正常)
[传 Iterator 给错误函数] count=3, avg=0.00 ms <-- 灾难！均值被算成 0.00！
[传 Iterator 给正确函数] count=3, avg=30.00 ms <-- 单趟遍历精准无误！

[OK] Demo 1 全部演示与断言通过！
```

### 2.3 资深后端工程启示：为什么 `bad_summarize_latencies` 是线上“隐形杀手”？

请注意第 3 段输出里最可怕的一件事：**把迭代器传给 `bad_summarize_latencies` 时，Python 没有抛出任何异常，程序正常返回了 `0.00 ms`！**

在真实后端项目中，这类 Bug 往往潜伏数月：
- 初期数据量小，上游返回 `list[float]`，测试全绿；
- 半年后大促流量暴涨，同事把上游改成 `yield` 流式读取，接口类型依然满足 `Iterable[float]`，连 `mypy` 都不会报错；
- 上线后监控大盘里所有接口平均延迟瞬间归零，排查半天才发现是对同一个流遍历了两次！

**防坑铁律**：只要你的函数参数类型声明为 `Iterable[T]`，内部就必须坚持**单趟遍历（Single-Pass，只用一次 `for` 循环把所有需要的计数、累加、极值一次性算完）**；如果确实需要多次随机访问或多次扫描，参数类型就应该明确收紧为 `Sequence[T]`（如 `list` / `tuple`），让 `mypy` 在运行前直接拦住生成器！

---

## 3. `yield` 生成器原理、状态挂起与 `itertools` 武器库（L2 / L1）

看完了 Demo 1，你可能会吐槽：“每次为了省内存都要手写一个带 `__init__`、`__iter__`、`__next__`、手动维护 `self._current` 和 `raise StopIteration` 的类，这也太啰嗦了吧！”

Python 之父 Guido 早就替我们想好了终极优雅解法——**生成器（Generator）**！

### 3.1 `yield` 到底施了什么魔法？

只要一个 `def` 函数体内出现了关键字 **`yield`（让出 / 产出）**，它就不再是普通函数，而变成了**生成器函数（Generator Function，调用它不会立刻执行函数体，而是返回一个自动实现了 `__iter__` 和 `__next__` 的生成器对象）**。

与普通函数 `return` 的根本区别在于：
- **普通函数 `return`**：交出结果后，函数的**执行帧（Execution Frame，存放本次函数调用所有局部变量和“执行到第几行”的指令指针的内存块）**会被立即销毁；下次调用从第一行重新开始。
- **生成器函数 `yield`**：交出一个结果后，Python 把这个函数的**执行帧完整冻结（Suspend，挂起）在内存中**——当前执行到哪一行、局部变量 `seq` 是几，全都原封不动保存着！等外部下一次调用 `next(gen)` 时，再从 `yield` 的**下一行**无缝继续往下跑！当函数体走到尽头（或遇到 `return`），Python 自动替你抛出 `StopIteration`！

```mermaid
stateDiagram-v2
    [*] --> GEN_CREATED: 调用 gen = ticket_dispenser()（函数体尚未执行！）
    GEN_CREATED --> GEN_RUNNING: 首次调用 next(gen)
    GEN_RUNNING --> GEN_SUSPENDED: 执行到 yield 吐出值并原地冻结局部变量
    GEN_SUSPENDED --> GEN_RUNNING: 再次调用 next(gen) 从下一行恢复
    GEN_RUNNING --> GEN_CLOSED: 函数体结束 / 遇到 return（自动抛出 StopIteration）
    GEN_CLOSED --> [*]
```

这就是**惰性求值（Lazy Evaluation，按需计算：不向我要下一个结果，我就一动不动不花一分 CPU 和内存）**的核心机制；与之相对，一次性算完塞进列表的做法叫**及早求值（Eager Evaluation）**。

### 3.2 生成器表达式与 `itertools` 工业四件套

1. **生成器表达式（Generator Expression）**：把列表推导式 `[x * x for x in range(n)]` 的方括号 `[]` 换成圆括号 `()`，即 `(x * x for x in range(n))`。它不会立刻分配几百万个元素的内存，而是只创建一个约 200 字节的生成器对象！特别适合配合**短路求值（Short-circuiting，找到目标就立刻停止扫描，绝不做多余计算）**，如 `any(...)`、`all(...)`、`next(x for x in stream if ...)`。
2. **标准库 `itertools`（C 语言编写的超高速惰性迭代器工具箱）**：后端开发最高频的 4 把瑞士军刀：
   - `itertools.islice(stream, start, stop)`：对**不能用 `[2:6]` 下标切片的迭代器/无限流**进行惰性切片；
   - `itertools.chain(stream_a, stream_b, ...)`：零拷贝把多个分片日志流/分页结果无缝首尾相接；
   - `itertools.batched(stream, n)`（**Python 3.12 原生新增！**）：把百万条数据流每 `n` 条自动打成一个小批次（Tuple），完美对接数据库的批量写入（Bulk Insert）或消息队列批量发送；
   - `itertools.groupby(iterable, key=...)`：把**连续相邻**的相同 Key 元素懒惰归成一组——**切记：如果数据未按 Key 排序，不相邻的相同 Key 会被拆成多组！**

### 3.3 Demo 2 实战：透视 `yield` 状态流转与 `itertools` 四件套

完整阅读 `demos/M03/L01/yield_state_and_itertools.py`：

```python
# 文件路径：demos/M03/L01/yield_state_and_itertools.py
"""
M03-L01 Demo 2：yield 生成器状态机、生成器表达式与 itertools 工程四件套

演示内容：
  1. 透视 yield 的“按需暂停/恢复”机制（使用 inspect.getgeneratorstate 观测状态流转）
  2. 列表推导式 [...] vs 生成器表达式 (...) 的内存体积实测（sys.getsizeof）
  3. itertools 四大后端高频武器：islice、chain、batched（Python 3.12+）、groupby（含未排序踩坑）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\yield_state_and_itertools.py
"""

from __future__ import annotations

import inspect
import itertools
import sys
from collections.abc import Iterator


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. yield 执行帧挂起与恢复（状态机可视化）
# ==============================================================================
def ticket_dispenser(prefix: str, limit: int) -> Iterator[str]:
    """一个极简的取号机生成器：每次调用 next() 才往前算一个号，其余时间完全冻结。"""
    print(f"  [生成器内部] >>> 首次唤醒！初始化 prefix={prefix!r}, limit={limit}")
    seq = 1
    while seq <= limit:
        ticket = f"{prefix}-{seq:03d}"
        print(f"  [生成器内部] 准备 yield {ticket!r}（马上冻结当前所有局部变量）")
        yield ticket
        print(f"  [生成器内部] 从上次 yield 下一行恢复！seq 依然记住是 {seq}")
        seq += 1
    print("  [生成器内部] <<< 循环结束，即将自动抛出 StopIteration")


def demo_yield_state_machine() -> None:
    section("1. 透视 yield：调用函数并不会执行函数体，而是返回“挂起的生成器”")

    gen = ticket_dispenser("VIP", 2)
    print(f"刚调用 ticket_dispenser() 后状态: {inspect.getgeneratorstate(gen)}")
    print("（注意：上面还没有打印任何 '[生成器内部]' 字样！）")

    first = next(gen)
    print(f"主程序收到第 1 个值: {first} | 生成器当前状态: {inspect.getgeneratorstate(gen)}")

    second = next(gen)
    print(f"主程序收到第 2 个值: {second} | 生成器当前状态: {inspect.getgeneratorstate(gen)}")

    try:
        next(gen)
    except StopIteration:
        print(f"主程序捕获 StopIteration | 生成器最终状态: {inspect.getgeneratorstate(gen)}")

    assert inspect.getgeneratorstate(gen) == inspect.GEN_CLOSED


# ==============================================================================
# 2. 列表推导式 vs 生成器表达式：内存占用悬殊对比
# ==============================================================================
def demo_list_comp_vs_gen_expr() -> None:
    section("2. 列表推导式 [...] vs 生成器表达式 (...)：100 万元素内存对比")

    n = 1_000_000
    eager_list = [i * i for i in range(n)]  # 立刻算完 100 万个平方数并全部塞进内存
    lazy_gen = (i * i for i in range(n))  # 只保存“如何算下一个”的公式与进度

    list_bytes = sys.getsizeof(eager_list)
    gen_bytes = sys.getsizeof(lazy_gen)

    print(f"列表推导式对象本身占用: {list_bytes:>10,} 字节（约 {list_bytes / (1024 * 1024):.2f} MB，尚未计入内部 100 万个 int 对象）")
    print(f"生成器表达式对象占用:   {gen_bytes:>10,} 字节（约 {gen_bytes / 1024:.2f} KB，恒定不变！）")
    print(f"仅容器壳子体积相差:     {list_bytes / gen_bytes:,.0f} 倍！")

    # 当你只需要找“第一个满足条件的元素”时，生成器还能短路秒返回：
    first_over_million = next(x for x in lazy_gen if x > 1_000_000)
    print(f"流式短路查找第一个 > 1,000,000 的平方数: {first_over_million}（无需算完剩余 99.9%！）")
    assert first_over_million == 1_002_001  # 1001 ** 2


# ==============================================================================
# 3. itertools 工程四件套：islice / chain / batched / groupby
# ==============================================================================
def infinite_request_ids() -> Iterator[str]:
    """模拟无限增长的请求流水号流（绝不能对它调用 list()！）。"""
    num = 1
    while True:
        yield f"REQ-{num:05d}"
        num += 1


def demo_itertools_toolkit() -> None:
    section("3. itertools 工业级四件套：islice / chain / batched / groupby")

    # (1) islice：像切片一样安全截取无限流或超大流的第 3~6 条（0-based: [2:6]）
    preview = list(itertools.islice(infinite_request_ids(), 2, 6))
    print(f"[islice]  安全截取无限流第 3~6 条: {preview}")
    assert preview == ["REQ-00003", "REQ-00004", "REQ-00005", "REQ-00006"]

    # (2) chain：零拷贝无缝拼接多个分片日志流（无需 log1 + log2 + log3 复制大列表）
    shard_a = ("200 /health", "500 /pay")
    shard_b = ("200 /items", "404 /ghost")
    merged = list(itertools.chain(shard_a, shard_b))
    print(f"[chain]   零拷贝串联两段日志流:    {merged}")
    assert len(merged) == 4

    # (3) batched（Python 3.12 新增！）：流式分批，批量写库/批量发 MQ 神器
    pending_order_ids = (f"ORD-{i}" for i in range(1, 8))
    batches = list(itertools.batched(pending_order_ids, 3))
    print(f"[batched] 每 3 条打包一批写数据库:  {batches}")
    assert batches == [
        ("ORD-1", "ORD-2", "ORD-3"),
        ("ORD-4", "ORD-5", "ORD-6"),
        ("ORD-7",),
    ]

    # (4) groupby：按相邻相同 Key 懒惰分组 —— 经典踩坑警告！
    logs = [
        ("ERROR", "timeout"),
        ("INFO", "ok"),
        ("ERROR", "db_down"),
    ]
    naive_groups = [(k, [msg for _, msg in g]) for k, g in itertools.groupby(logs, key=lambda x: x[0])]
    print(f"[groupby 踩坑] 未排序直接分组 -> {naive_groups}  <-- ERROR 被拆成了两组！")

    sorted_logs = sorted(logs, key=lambda x: x[0])
    proper_groups = [
        (k, [msg for _, msg in g]) for k, g in itertools.groupby(sorted_logs, key=lambda x: x[0])
    ]
    print(f"[groupby 正确] 先按 Key 排序再分组 -> {proper_groups}")
    assert len(naive_groups) == 3
    assert proper_groups == [("ERROR", ["timeout", "db_down"]), ("INFO", ["ok"])]


def main() -> None:
    demo_yield_state_machine()
    demo_list_comp_vs_gen_expr()
    demo_itertools_toolkit()
    print("\n[OK] Demo 2 全部演示与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L01\yield_state_and_itertools.py
```

**预期终端输出**（`sys.getsizeof` 字节数在 Python 3.12/3.14 之间可能有几十字节微差，量级完全一致）：

```text
====================================================================
 1. 透视 yield：调用函数并不会执行函数体，而是返回“挂起的生成器”
====================================================================
刚调用 ticket_dispenser() 后状态: GEN_CREATED
（注意：上面还没有打印任何 '[生成器内部]' 字样！）
  [生成器内部] >>> 首次唤醒！初始化 prefix='VIP', limit=2
  [生成器内部] 准备 yield 'VIP-001'（马上冻结当前所有局部变量）
主程序收到第 1 个值: VIP-001 | 生成器当前状态: GEN_SUSPENDED
  [生成器内部] 从上次 yield 下一行恢复！seq 依然记住是 1
  [生成器内部] 准备 yield 'VIP-002'（马上冻结当前所有局部变量）
主程序收到第 2 个值: VIP-002 | 生成器当前状态: GEN_SUSPENDED
  [生成器内部] 从上次 yield 下一行恢复！seq 依然记住是 2
  [生成器内部] <<< 循环结束，即将自动抛出 StopIteration
主程序捕获 StopIteration | 生成器最终状态: GEN_CLOSED

====================================================================
 2. 列表推导式 [...] vs 生成器表达式 (...)：100 万元素内存对比
====================================================================
列表推导式对象本身占用:  8,448,728 字节（约 8.06 MB，尚未计入内部 100 万个 int 对象）
生成器表达式对象占用:          208 字节（约 0.20 KB，恒定不变！）
仅容器壳子体积相差:     40,619 倍！
流式短路查找第一个 > 1,000,000 的平方数: 1002001（无需算完剩余 99.9%！）

====================================================================
 3. itertools 工业级四件套：islice / chain / batched / groupby
====================================================================
[islice]  安全截取无限流第 3~6 条: ['REQ-00003', 'REQ-00004', 'REQ-00005', 'REQ-00006']
[chain]   零拷贝串联两段日志流:    ['200 /health', '500 /pay', '200 /items', '404 /ghost']
[batched] 每 3 条打包一批写数据库:  [('ORD-1', 'ORD-2', 'ORD-3'), ('ORD-4', 'ORD-5', 'ORD-6'), ('ORD-7',)]
[groupby 踩坑] 未排序直接分组 -> [('ERROR', ['timeout']), ('INFO', ['ok']), ('ERROR', ['db_down'])]  <-- ERROR 被拆成了两组！
[groupby 正确] 先按 Key 排序再分组 -> [('ERROR', ['timeout', 'db_down']), ('INFO', ['ok'])]

[OK] Demo 2 全部演示与断言通过！
```

> **代码细节顺手科普**：
> - `inspect.getgeneratorstate(gen)` 来自标准库 `inspect`（运行时自省工具），专门用于探查生成器正处于 `GEN_CREATED`（已创建未启动）、`GEN_RUNNING`（运行中）、`GEN_SUSPENDED`（挂起等待）还是 `GEN_CLOSED`（已关闭）。
> - `sys.getsizeof(obj)` 返回对象**本身**占用的字节数（不含它所指向的子对象体积）。所以 100 万个整数的列表实际总内存还要加上 100 万个 `int` 对象（每个约 28 字节），总计约 **36 MB**，而生成器无论 `n` 是 100 万还是 100 亿，永远只有 **~200 字节**！

---

## 4. 流式管道实战：超大日志文件内存占用对决（核心 L2 Demo）

### 4.1 什么是流式数据管道（Streaming Data Pipeline）？

真实后端做日志清洗、**ETL（Extract-Transform-Load，数据抽取-清洗转换-加载入库）**、CSV 报表导出时，通常包含多个串联环节：**读文件 → 解析 → 过滤 → 聚合**。

如果每个环节都返回 `list`，内存里就会同时躺着好几份几百 MB 的巨无霸副本；而如果每个环节都是一个**只接收 `Iterable`、用 `yield` 逐条吐出结果**的生成器函数，把它们首尾串起来，就构成了一条**流式数据管道（Streaming Data Pipeline，拉取式 Pull-based 数据流水线）**：

```mermaid
flowchart RL
    Sink["第 4 站：for rec in errors:\n聚合计数器（消费者）"] -->|"① 要 1 条错误日志"| S3["第 3 站：stage_filter_errors\n只放行 status >= 400"]
    S3 -->|"② 向上游拉 1 条对象"| S2["第 2 站：stage_parse_records\n把原始文本解析成 ParsedRecord"]
    S2 -->|"③ 向上游拉 1 行文本"| S1["第 1 站：stage_read_lines\nyield from 文件句柄"]
    S1 -->|"④ 从磁盘缓冲区读 1 行"| Disk[("磁盘大日志文件\n80 MB / 500 MB / 10 GB")]
```

请仔细品味图里**从右往左（由下游向上游拉取）**的箭头方向！
- 在 `for rec in errors:` 启动之前，前面 3 行组装管道的代码**连 1 字节磁盘都没读**；
- `for` 循环每转一圈，整条管道只流动 **1 条日志**，用完就释放，内存曲线是一条贴近地面的水平直线！

### 4.2 顺手掌握两个高频语法糖：`yield from` 与海象运算符 `:=`

在下面的 Demo 3 中，你会见到两个现代 Python 常用写法，这里提前拆解清楚：
1. **`yield from iterable`（委托产出语法）**：等价于 `for item in iterable: yield item`，但更简洁且底层由 C 优化。因为 Python 打开的文件句柄 `handle` 本身就是一个逐行读取的惰性迭代器，所以 `yield from handle` 会一行一行地把文件流透传出去。
2. **海象运算符 `:=`（Walrus Operator，赋值表达式）**：出现在方案 A 的 `[rec for line in raw_lines if (rec := parse_line_fast(line)) is not None]` 中，意思是“**先调用 `parse_line_fast(line)` 把结果顺手存进变量 `rec`，再立刻判断 `rec is not None`**”，避免把同一个解析函数傻傻地调用两遍。
3. **`tracemalloc`（Python 内置内存追踪器）**：标准库自带的轻量内存剖析模块，调用 `tracemalloc.start()` 后，可用 `tracemalloc.get_traced_memory()` 精准读取 `(当前内存字节数, 历史峰值内存 Peak Memory 字节数)`——**排查后端内存飙升的必备工具**（我们将在 `M06-L07` 再次深度使用它做内存泄漏快照对比）。

### 4.3 Demo 3 实战：80 MB ~ 500 MB 日志内存对决

完整阅读 `demos/M03/L01/memory_pipeline_battle.py`：

```python
# 文件路径：demos/M03/L01/memory_pipeline_battle.py
"""
M03-L01 核心 Demo 3：超大日志文件内存占用对决（readlines() 全量加载 vs yield 流式管道）

实验设计：
  1. 在系统临时目录中自动生成一份真实格式的模拟访问日志文件（默认 80 MB，可用 --size-mb 500
     进行 500 MB 极限对比；实验结束后自动删除临时文件，不残留垃圾）。
  2. 方案 A（天真全量加载 — Eager）：
     readlines() 一次把整个文件读成大列表 -> 解析为 list[ParsedRecord] -> 再过滤出错误请求列表 -> 聚合。
  3. 方案 B（工业级流式管道 — Lazy Generator Pipeline）：
     read_lines(path) -> parse_entries(lines) -> filter_errors(entries) -> aggregate(errors)
     全程逐行拉取（Pull），内存中任何时刻只驻留 1 条日志记录！
  4. 使用标准库 tracemalloc 精确测量两种方案的“峰值内存（Peak Memory）”与耗时，并断言统计结果完全一致。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py --size-mb 200
    python .\\demos\\M03\\L01\\memory_pipeline_battle.py --size-mb 500
"""

from __future__ import annotations

import argparse
import gc
import tempfile
import time
import tracemalloc
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

BYTES_PER_MB = 1024 * 1024

# 一组 10 行循环模板（每行约 60 字节，含正常 200、慢接口 504、异常 401/429 与 1 行畸形日志）
_SAMPLE_BLOCK = (
    "2026-12-26T10:00:01Z 10.0.0.11 GET /api/v1/products 200 18.5ms\n"
    "2026-12-26T10:00:02Z 10.0.0.12 GET /api/v1/products 200 22.1ms\n"
    "2026-12-26T10:00:03Z 10.0.0.13 POST /api/v1/orders 201 45.0ms\n"
    "2026-12-26T10:00:04Z 192.168.1.9 POST /api/v1/login 401 12.4ms\n"
    "2026-12-26T10:00:05Z 10.0.0.14 GET /api/v1/health 200 3.2ms\n"
    "2026-12-26T10:00:06Z 10.0.0.15 GET /api/v1/export 504 1280.5ms\n"
    "2026-12-26T10:00:07Z 192.168.1.9 POST /api/v1/login 429 8.7ms\n"
    "2026-12-26T10:00:08Z 10.0.0.16 GET /api/v1/cart 200 15.9ms\n"
    "2026-12-26T10:00:09Z 10.0.0.17 POST /api/v1/pay 500 340.0ms\n"
    "CORRUPTED_LINE_WITHOUT_VALID_FIELDS\n"
)


@dataclass(frozen=True, slots=True)
class ParsedRecord:
    client_ip: str
    status_code: int
    latency_ms: float


@dataclass(frozen=True, slots=True)
class BattleResult:
    error_count: int
    max_error_latency_ms: float
    status_counts: dict[int, int]
    peak_memory_mb: float
    elapsed_seconds: float


def generate_synthetic_log(target_path: Path, size_mb: int) -> tuple[int, float]:
    """按块快速生成指定体积（MB）的模拟访问日志，返回 (总行数, 实际 MB)。"""
    target_bytes = size_mb * BYTES_PER_MB
    # 每次写入约 60 KB（1000 个 block = 10,000 行），几百 MB 也只需不到 1 秒
    chunk = _SAMPLE_BLOCK * 1000
    chunk_bytes = len(chunk.encode("utf-8"))
    lines_per_chunk = 10_000

    written_bytes = 0
    total_lines = 0
    with target_path.open("w", encoding="utf-8", buffering=BYTES_PER_MB) as handle:
        while written_bytes < target_bytes:
            handle.write(chunk)
            written_bytes += chunk_bytes
            total_lines += lines_per_chunk

    actual_mb = target_path.stat().st_size / BYTES_PER_MB
    return total_lines, actual_mb


def parse_line_fast(raw_line: str) -> ParsedRecord | None:
    """轻量解析单行日志：合法返回 ParsedRecord，畸形返回 None。"""
    parts = raw_line.split()
    if len(parts) != 6 or not parts[5].endswith("ms"):
        return None
    try:
        status_code = int(parts[4])
        latency_ms = float(parts[5][:-2])
    except ValueError:
        return None
    return ParsedRecord(client_ip=parts[1], status_code=status_code, latency_ms=latency_ms)


# ==============================================================================
# 方案 A：天真全量加载（Eager）—— 一次性 readlines() + 多份中间大列表
# ==============================================================================
def run_eager_pipeline(log_path: Path) -> BattleResult:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()

    # 致命点 1：把整个文件的每一行一次性塞进一个超大 list[str]
    with log_path.open("r", encoding="utf-8") as handle:
        raw_lines = handle.readlines()

    # 致命点 2：把解析后的全部对象再囤进第二个超大 list[ParsedRecord]
    parsed_records = [rec for line in raw_lines if (rec := parse_line_fast(line)) is not None]

    # 致命点 3：再建第三个列表存错误记录
    error_records = [rec for rec in parsed_records if rec.status_code >= 400]

    status_counter: Counter[int] = Counter()
    max_error_latency = 0.0
    for rec in error_records:
        status_counter[rec.status_code] += 1
        if rec.latency_ms > max_error_latency:
            max_error_latency = rec.latency_ms

    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return BattleResult(
        error_count=len(error_records),
        max_error_latency_ms=max_error_latency,
        status_counts=dict(sorted(status_counter.items())),
        peak_memory_mb=peak_bytes / BYTES_PER_MB,
        elapsed_seconds=elapsed,
    )


# ==============================================================================
# 方案 B：工业级惰性流式管道（Lazy Generator Pipeline）—— 恒定 O(1) 内存
# ==============================================================================
def stage_read_lines(log_path: Path) -> Iterator[str]:
    """管道第 1 站：逐行从磁盘流式读取（文件对象本身就是惰性迭代器）。"""
    with log_path.open("r", encoding="utf-8") as handle:
        yield from handle


def stage_parse_records(lines: Iterable[str]) -> Iterator[ParsedRecord]:
    """管道第 2 站：来一行、解析一行、立刻吐给下一站，绝不囤货。"""
    for line in lines:
        rec = parse_line_fast(line)
        if rec is not None:
            yield rec


def stage_filter_errors(records: Iterable[ParsedRecord]) -> Iterator[ParsedRecord]:
    """管道第 3 站：只放行 4xx/5xx 异常请求，其余对象即刻被引用计数回收。"""
    for rec in records:
        if rec.status_code >= 400:
            yield rec


def run_lazy_pipeline(log_path: Path) -> BattleResult:
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()

    # 像搭乐高一样拼装 3 层生成器管道：下面这 3 行几乎瞬间完成，0 磁盘读取！
    lines = stage_read_lines(log_path)
    records = stage_parse_records(lines)
    errors = stage_filter_errors(records)

    # 只有当 for 循环开始“拉取”时，数据才像流水一样逐条穿过整条管道
    status_counter: Counter[int] = Counter()
    error_count = 0
    max_error_latency = 0.0
    for rec in errors:
        error_count += 1
        status_counter[rec.status_code] += 1
        if rec.latency_ms > max_error_latency:
            max_error_latency = rec.latency_ms

    elapsed = time.perf_counter() - t0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return BattleResult(
        error_count=error_count,
        max_error_latency_ms=max_error_latency,
        status_counts=dict(sorted(status_counter.items())),
        peak_memory_mb=peak_bytes / BYTES_PER_MB,
        elapsed_seconds=elapsed,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="M03-L01 内存对决：readlines() vs yield 流式管道")
    parser.add_argument(
        "--size-mb",
        type=int,
        default=80,
        help="生成的测试日志文件体积（MB），默认 80 MB；可传 500 体验 500 MB 极限压测",
    )
    args = parser.parse_args()
    if args.size_mb <= 0:
        raise SystemExit("--size-mb 必须为正整数")

    with tempfile.TemporaryDirectory(prefix="m03_l01_battle_") as tmp_dir:
        log_path = Path(tmp_dir) / f"synthetic_{args.size_mb}mb.log"
        print(f"[准备中] 正在生成约 {args.size_mb} MB 的模拟访问日志文件...")
        gen_t0 = time.perf_counter()
        total_lines, actual_mb = generate_synthetic_log(log_path, args.size_mb)
        print(
            f"[就绪]   已生成 {actual_mb:.1f} MB（共 {total_lines:,} 行），"
            f"耗时 {time.perf_counter() - gen_t0:.2f} s\n"
        )

        print(">>> 第 1 轮：运行方案 A（天真全量 readlines + list 列表囤货）...")
        eager_res = run_eager_pipeline(log_path)

        print(">>> 第 2 轮：运行方案 B（工业级 yield 惰性流式管道）...")
        lazy_res = run_lazy_pipeline(log_path)

    # 校验两种方案的计算结果必须 100% 字节级一致
    assert eager_res.error_count == lazy_res.error_count
    assert eager_res.max_error_latency_ms == lazy_res.max_error_latency_ms
    assert eager_res.status_counts == lazy_res.status_counts

    ratio = eager_res.peak_memory_mb / max(lazy_res.peak_memory_mb, 1e-6)

    print("\n" + "=" * 72)
    print(f" 性能与内存对决报告（测试日志体积：{actual_mb:.1f} MB / {total_lines:,} 行）")
    print("=" * 72)
    print(f"{'指标':<24} | {'方案 A (全量 readlines)':>20} | {'方案 B (yield 流式)':>20}")
    print("-" * 72)
    print(f"{'峰值内存 (Peak RAM)':<22} | {eager_res.peak_memory_mb:>17.2f} MB | {lazy_res.peak_memory_mb:>17.4f} MB")
    print(f"{'处理耗时 (Elapsed)':<22} | {eager_res.elapsed_seconds:>18.2f} s | {lazy_res.elapsed_seconds:>18.2f} s")
    print(f"{'统计异常请求数':<21} | {eager_res.error_count:>20,} | {lazy_res.error_count:>20,}")
    print(f"{'最大异常耗时 (ms)':<21} | {eager_res.max_error_latency_ms:>20.2f} | {lazy_res.max_error_latency_ms:>20.2f}")
    print("-" * 72)
    print(f"结论：流式管道结果 100% 一致，峰值内存狂降 {ratio:,.0f} 倍！（临时文件已自动清理）")


if __name__ == "__main__":
    main()
```

在 PowerShell 中先跑默认的 **80 MB 对决**（约 15~20 秒出结果；如果你的电脑内存 ≥ 16 GB，强烈建议随后再加 `--size-mb 500` 亲眼见证 500 MB 文本如何把方案 A 推爆到 **~2 GB 内存**，而方案 B 纹丝不动维持在 **0.15 MB**！）：

```powershell
python .\demos\M03\L01\memory_pipeline_battle.py --size-mb 80
```

**实测预期终端输出**（耗时随 CPU 性能略有差异，峰值内存比例完全一致）：

```text
[准备中] 正在生成约 80 MB 的模拟访问日志文件...
[就绪]   已生成 81.4 MB（共 1,420,000 行），耗时 0.11 s

>>> 第 1 轮：运行方案 A（天真全量 readlines + list 列表囤货）...
>>> 第 2 轮：运行方案 B（工业级 yield 惰性流式管道）...

========================================================================
 性能与内存对决报告（测试日志体积：81.4 MB / 1,420,000 行）
========================================================================
指标                       |  方案 A (全量 readlines) |      方案 B (yield 流式)
------------------------------------------------------------------------
峰值内存 (Peak RAM)        |            335.85 MB |            0.1528 MB
处理耗时 (Elapsed)         |               8.90 s |               8.28 s
统计异常请求数               |              568,000 |              568,000
最大异常耗时 (ms)           |              1280.50 |              1280.50
------------------------------------------------------------------------
结论：流式管道结果 100% 一致，峰值内存狂降 2,198 倍！（临时文件已自动清理）
```

> **代码细节顺手科普**：
> - `gc.collect()`：在每一轮开始测内存前主动触发一次内存清场，避免第 1 轮残留的临时对象干扰第 2 轮 `tracemalloc` 的精准读数；
> - `tempfile.TemporaryDirectory()`：在操作系统临时目录下自动创建沙盒目录，一旦离开 `with` 代码块（哪怕中途报错），80 MB / 500 MB 的测试大文件都会被自动彻底删除，绝不污染工作区！

### 4.4 深度剖析 Why：为什么 81 MB 文件在方案 A 里吃掉了 335 MB 内存？

很多新手误以为“一个 80 MB 的文件读进内存最多占 80 MB”。大错特错！在 Python（CPython）里：
1. 每一行 `str` 对象除了字符内容外，还有约 **49 字节的 Python 对象头**，加上 `list` 指针数组（每元素 8 字节），142 万行原始字符串本身就要吃掉 **~160 MB**；
2. 紧接着 `parsed_records` 在 `raw_lines` **还没释放时**又创建了 128 万个 `ParsedRecord` 对象 + IP 字符串 + 浮点数对象，瞬间把堆内存叠加到 **335 MB+**（足足膨胀了 **4.1 倍**！）；
3. 当文件变成 **500 MB** 时，方案 A 峰值内存会直接膨胀到 **~2.0 GB**——在一个只配了 512 MB 内存限制的 Docker 容器里，进程还没来得及打印第一行报告就会被 Linux 内核 **`OOM Killer`（内存耗尽时强制终止占内存最大进程的保护机制）**瞬间秒杀！
4. 反观方案 B 的 `yield` 流式管道：**峰值内存只有 0.15 MB（156 KB），狂降 2,198 倍**！不仅省内存，因为省去了巨型列表反复扩容和海量**垃圾回收（GC，Garbage Collection，Python 自动清理废弃对象的机制，将在 `M03-L04` 深入剖析）**，**运行速度反而还比方案 A 快了 ~7%**！

---

## 5. 项目 1 流式升级（v0.2.0）：彻底消灭“假流式”与两大内存黑洞！

现在，让我们把刚才学到的内功直接落到实战工程 `projects/p1_log_inspector/` 中！

还记得 `M02-L07` 结尾我们埋下的伏笔吗？如果只是把 `parser.py` 改成 `yield`，**项目 1 依然会在 1 GB 日志下 OOM**——这就是工业界最常见的**“假流式（Fake Streaming，上游辛辛苦苦逐行产出，下游却默默把所有元素存进列表导致内存照样随数据量线性爆炸）”**！

让我们逐一拆除项目 1 里的**两颗内存定时炸弹**：

### 5.1 拆除炸弹 1：`parser.py` 惰性解析 + 防“延迟报错陷阱”

在把 `parse_log_file()` 升级为流式函数 `iter_log_entries()` 时，新手 99% 会写出下面这个**带暗坑的写法**：

```python
# ❌ 常见暗坑：把路径存在性校验直接写在含 yield 的函数体内部！
def bad_iter_log_entries(log_path: Path) -> Iterator[LogEntry]:
    if not log_path.exists():          # 调用 bad_iter_log_entries("不存在.log") 时，这行根本不会执行！
        raise FileNotFoundError(...)   # 直到很久以后某个地方调用 next() 才突然爆炸！
    with log_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            ...
            yield entry
```

**工业级正确拆法（“薄入口校验 + 内部生成器”）**：外层函数 `iter_log_entries()` **不含 `yield`**，一被调用就立刻校验 `if not log_path.exists(): raise FileNotFoundError(...)`，校验通过后再把真正的惰性生成器 `_stream_entries()` 返回出去！同时引入轻量可变计数器 `ParseStats`（用 `slots=True` 压缩内存），随着下游拉取流，实时记录总行数、有效行数与畸形行数。

查看升级后的完整源码 `projects/p1_log_inspector/src/log_inspector/parser.py`：

```python
# 文件路径：projects/p1_log_inspector/src/log_inspector/parser.py
"""访问日志解析器（M03-L01 流式升级版）：支持恒定内存的生成器逐行解析。"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from log_inspector.models import LogEntry

# 匹配格式：2026-12-25T10:00:01Z 10.0.0.11 GET /api/v1/products 200 24.5ms
_LINE_PATTERN = re.compile(
    r"^(?P<ts>\S+)\s+"
    r"(?P<ip>\S+)\s+"
    r"(?P<method>[A-Z]+)\s+"
    r"(?P<path>\S+)\s+"
    r"(?P<status>\d{3})\s+"
    r"(?P<latency>\d+(?:\.\d+)?)ms$"
)


@dataclass(slots=True)
class ParseStats:
    """流式解析过程中实时累加的元数据统计（随生成器推进而动态更新）。"""

    total_non_empty: int = 0
    valid_entries: int = 0
    malformed_lines: int = 0


def parse_log_line(raw_line: str) -> LogEntry | None:
    """
    解析单行日志：
    - 空行或畸形行返回 None；
    - 合法行返回不可变的 LogEntry 对象。
    """
    stripped = raw_line.strip()
    if not stripped:
        return None

    match = _LINE_PATTERN.match(stripped)
    if match is None:
        return None

    status_code = int(match.group("status"))
    if not (100 <= status_code <= 599):
        return None

    return LogEntry(
        timestamp=match.group("ts"),
        client_ip=match.group("ip"),
        method=match.group("method"),
        path=match.group("path"),
        status_code=status_code,
        latency_ms=float(match.group("latency")),
    )


def _stream_entries(log_path: Path, stats: ParseStats) -> Iterator[LogEntry]:
    """内部生成器函数：真正执行逐行读取与解析的惰性流水线。"""
    with log_path.open(mode="r", encoding="utf-8") as handle:
        for raw_line in handle:
            if not raw_line.strip():
                continue
            stats.total_non_empty += 1
            entry = parse_log_line(raw_line)
            if entry is None:
                stats.malformed_lines += 1
            else:
                stats.valid_entries += 1
                yield entry


def iter_log_entries(
    log_path: Path,
    stats: ParseStats | None = None,
) -> Iterator[LogEntry]:
    """
    流式逐行解析日志文件，返回按需产出 LogEntry 的惰性迭代器（O(1) 内存）。

    设计细节：
    - 在返回生成器前立刻校验文件存在性，避免生成器“延迟报错”陷阱；
    - 若传入 stats 对象，随着调用方迭代消耗，stats 会实时记录总行数、有效行数与畸形行数。
    """
    if not log_path.exists():
        raise FileNotFoundError(f"日志文件不存在: {log_path}")

    resolved_stats = stats if stats is not None else ParseStats()
    return _stream_entries(log_path, resolved_stats)


def parse_log_file(log_path: Path) -> tuple[list[LogEntry], int, int]:
    """
    兼容 M02 基础版接口：一次性将所有合法日志条目收集为列表返回。
    注意：仅适合中小型文件或单元测试；处理数百 MB / GB 级大文件请使用 iter_log_entries。
    """
    stats = ParseStats()
    entries = list(iter_log_entries(log_path, stats=stats))
    return entries, stats.total_non_empty, stats.malformed_lines
```

### 5.2 拆除炸弹 2：`analyzer.py` 增量累加器 + 蓄水池抽样（Reservoir Sampling）

再看 `analyzer.py` 原来的两处内存黑洞，以及我们的资深工程解法：

1. **接口耗时黑洞**：原先用 `endpoint_latencies: dict[str, list[float]]` 把每次请求的耗时都存成大列表，其实算均值和最大值根本不需要历史明细！改用极轻量的 `_EndpointAccumulator(count, total_latency_ms, max_latency_ms)`，每个接口只占 3 个数字（**空间复杂度从 $O(N)$ 降至 $O(1)$**）！
2. **P95 / P99 尾延迟黑洞**：算平均值和最大值只需维护 `total_latency_ms` 和 `max_latency_ms` 两个变量（永远 100% 精确）；但要算 P95 / P99 百分位，传统做法必须把全部 1,500 万个延迟存进大列表再排序（吃掉 400+ MB 内存）！
   怎么在**恒定内存**下精准算大流量的 P95 / P99？工业界流式计算经典算法——**蓄水池抽样（Reservoir Sampling，Algorithm R，一种在不知道总数据量有多大的情况下，仅用固定容量 $K$ 的数组，就能保证流里每一条数据被抽中的概率严格相等的流式算法）**：
   - 我们设定蓄水池最大容量 `K = 100_000`（10 万个浮点数仅占约 **3 MB** 内存！）；
   - **当请求总数 $\le 100{,}000$ 条时**（包括所有单元测试和中小型日志）：全部装进池子，**P95 / P99 100% 精确，与全量排序零误差**；
   - **当请求总数 $> 100{,}000$ 条时**（例如 1 GB 日志的 1,500 万条请求）：第 $i$ 条新数据到来时，随机生成一个 $[0, i-1]$ 之间的整数 `replace_idx`，如果它落在 $[0, K-1]$ 范围内（概率为 $K/i$），就替换池子里对应位置的旧样本！
     - **3 秒钟直觉验算**：假设水池容量 $K=2$，前 2 条直接入池；第 3 条到来时以 $2/3$ 概率等可能替换池中某 1 条——于是第 3 条入选的概率是 $2/3$，而第 1 条被替换掉的概率是 $\frac{2}{3} \times \frac{1}{2} = \frac{1}{3}$、最终留下的概率恰好也是 $1 - \frac{1}{3} = \frac{2}{3}$！以此类推，无论流长到 1 千万还是 100 亿条，池里留下的永远是全量数据的**完美均匀随机抽样**，P95/P99 误差通常在 **0.2% 以内**，而内存死死锁在几 MB 不涨一分！
   - **为什么默认传 `sample_seed: int | None = 42`？** `sample_seed` 是**随机数种子（Random Seed，决定伪随机数序列起点的固定整数）**。给工具默认配一个固定种子（工程界常戏称宇宙终极答案 `42`），能保证对同一份日志多次运行以及自动化单元测试时结果**100% 可复现**，绝不会出现“这次测试绿了、下次抽样手气差突然挂掉”的玄学闪烁测试！

查看升级后的完整源码 `projects/p1_log_inspector/src/log_inspector/analyzer.py`：

```python
# 文件路径：projects/p1_log_inspector/src/log_inspector/analyzer.py
"""核心统计与诊断引擎（M03-L01 恒定内存流式升级版）。

升级要点（彻底消灭 M02 基础版的两个内存黑洞）：
  1. 接口统计改用 O(1) 增量累加器 _EndpointAccumulator，不再存储每接口全量耗时列表；
  2. P95/P99 尾延迟改用有界蓄水池抽样（Reservoir Sampling, Algorithm R）：
     - 有效请求数 <= percentile_sample_size（默认 10 万条）时保留 100% 全量样本，结果完全精确；
     - 超出 10 万条（如 1GB+ 日志的千万级请求）时以严格恒定内存维持均匀随机样本，峰值内存 < 5 MB！
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat, LogEntry
from log_inspector.parser import ParseStats, iter_log_entries

DEFAULT_PERCENTILE_SAMPLE_SIZE = 100_000


@dataclass(slots=True)
class _EndpointAccumulator:
    """单个接口的 O(1) 空间增量统计器（仅保存 3 个数字，绝不囤列表）。"""

    count: int = 0
    total_latency_ms: float = 0.0
    max_latency_ms: float = 0.0

    def add(self, latency_ms: float) -> None:
        self.count += 1
        self.total_latency_ms += latency_ms
        if latency_ms > self.max_latency_ms:
            self.max_latency_ms = latency_ms


def calculate_percentile(sorted_values: Sequence[float], percentile: float) -> float:
    """
    基于最近秩法（Nearest-Rank Method）计算已升序排列数据的百分位数（如 P95 / P99）。
    - sorted_values 必须已按升序排列；
    - percentile 范围必须在 (0, 100] 内。
    """
    if not (0.0 < percentile <= 100.0):
        raise ValueError(f"百分位必须在 (0, 100] 区间内，收到: {percentile}")
    if not sorted_values:
        return 0.0

    rank = math.ceil((percentile / 100.0) * len(sorted_values))
    index = max(0, min(rank - 1, len(sorted_values) - 1))
    return sorted_values[index]


def analyze_entries(
    entries: Iterable[LogEntry],
    *,
    total_lines: int | None = None,
    malformed_lines: int = 0,
    top_n: int = 5,
    parse_stats: ParseStats | None = None,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """
    单趟流式聚合所有指标并产出不可变的 AnalysisReport。

    - 支持任意 Iterable[LogEntry]（包括一次性消耗的 yield 生成器）；
    - 当传入 parse_stats 时，在流彻底消费完毕后再读取其中的总行数与畸形行数；
    - 通过蓄水池抽样将延迟样本上界锁死在 percentile_sample_size 条以内，实现真正恒定内存。
    """
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    rng = random.Random(sample_seed)
    latency_reservoir: list[float] = []
    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    endpoint_accumulators: dict[str, _EndpointAccumulator] = {}

    valid_count = 0
    error_count = 0
    total_latency_ms = 0.0
    max_latency_ms = 0.0

    for entry in entries:
        valid_count += 1
        latency = entry.latency_ms
        total_latency_ms += latency
        if latency > max_latency_ms:
            max_latency_ms = latency

        # 蓄水池抽样（Algorithm R）：前 K 条直接入池，之后以 K / valid_count 概率等可能替换
        if valid_count <= percentile_sample_size:
            latency_reservoir.append(latency)
        else:
            replace_idx = rng.randrange(valid_count)
            if replace_idx < percentile_sample_size:
                latency_reservoir[replace_idx] = latency

        status_counter[entry.status_code] += 1

        endpoint_key = f"{entry.method} {entry.path}"
        acc = endpoint_accumulators.get(endpoint_key)
        if acc is None:
            acc = _EndpointAccumulator()
            endpoint_accumulators[endpoint_key] = acc
        acc.add(latency)

        if entry.is_error:
            error_count += 1
            error_ip_counter[entry.client_ip] += 1

    resolved_malformed = parse_stats.malformed_lines if parse_stats is not None else malformed_lines
    if parse_stats is not None:
        resolved_total = parse_stats.total_non_empty
    elif total_lines is not None:
        resolved_total = total_lines
    else:
        resolved_total = valid_count + resolved_malformed

    if valid_count == 0:
        return AnalysisReport(
            total_lines=resolved_total,
            valid_requests=0,
            malformed_lines=resolved_malformed,
            error_requests=0,
            error_rate_pct=0.0,
            avg_latency_ms=0.0,
            max_latency_ms=0.0,
            p95_latency_ms=0.0,
            p99_latency_ms=0.0,
            status_distribution={},
            top_slow_endpoints=(),
            top_error_ips=(),
        )

    latency_reservoir.sort()
    avg_latency = round(total_latency_ms / valid_count, 2)
    max_latency = round(max_latency_ms, 2)
    p95 = round(calculate_percentile(latency_reservoir, 95.0), 2)
    p99 = round(calculate_percentile(latency_reservoir, 99.0), 2)
    error_rate = round((error_count / valid_count) * 100.0, 2)

    endpoint_stats = [
        EndpointStat(
            endpoint=ep,
            count=acc.count,
            avg_latency_ms=round(acc.total_latency_ms / acc.count, 2),
            max_latency_ms=round(acc.max_latency_ms, 2),
        )
        for ep, acc in endpoint_accumulators.items()
    ]
    endpoint_stats.sort(key=lambda item: (-item.avg_latency_ms, item.endpoint))

    top_error_ips = tuple(
        IpErrorStat(client_ip=ip, error_count=cnt)
        for ip, cnt in sorted(error_ip_counter.items(), key=lambda pair: (-pair[1], pair[0]))[
            :top_n
        ]
    )

    return AnalysisReport(
        total_lines=resolved_total,
        valid_requests=valid_count,
        malformed_lines=resolved_malformed,
        error_requests=error_count,
        error_rate_pct=error_rate,
        avg_latency_ms=avg_latency,
        max_latency_ms=max_latency,
        p95_latency_ms=p95,
        p99_latency_ms=p99,
        status_distribution=dict(sorted(status_counter.items())),
        top_slow_endpoints=tuple(endpoint_stats[:top_n]),
        top_error_ips=top_error_ips,
    )


def analyze_log_file(
    log_path: Path,
    *,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """
    端到端流式分析日志文件：磁盘逐行读取 -> 生成器解析 -> 恒定内存聚合。
    处理 1 GB+ 大日志时，内存占用恒定控制在几十 MB 以内。
    """
    stats = ParseStats()
    entry_stream = iter_log_entries(log_path, stats=stats)
    return analyze_entries(
        entry_stream,
        top_n=top_n,
        parse_stats=stats,
        percentile_sample_size=percentile_sample_size,
        sample_seed=sample_seed,
    )
```

> **优雅之处一览**：请注意 `cli.py` 现在直接调用 `analyze_log_file(args.log_file, top_n=args.top, percentile_sample_size=args.sample_size)`，全程零大列表落地！同时我们保留了旧版 `parse_log_file()` 与 `analyze_entries()` 的全部签名兼容，所以 `M02-L07` 写下的 21 条老单元测试**一行不用改就能全部绿灯通过**——这就是自动化测试作为“重构安全网”的真正威力！

### 5.3 新增流式与内存回归测试并实测验收

查看新增的 `projects/p1_log_inspector/tests/test_streaming.py`：

```python
# 文件路径：projects/p1_log_inspector/tests/test_streaming.py
"""M03-L01 流式读取与恒定内存回归测试。"""

from __future__ import annotations

import tracemalloc
from collections.abc import Iterator
from pathlib import Path

import pytest

from log_inspector.analyzer import analyze_entries, analyze_log_file
from log_inspector.models import LogEntry
from log_inspector.parser import ParseStats, iter_log_entries, parse_log_file


def test_iter_log_entries_is_lazy_and_updates_stats(sample_log_file: Path) -> None:
    stats = ParseStats()
    stream = iter_log_entries(sample_log_file, stats=stats)

    assert isinstance(stream, Iterator)
    # 生成器尚未被拉取，此时还没读盘，计数必须全为 0
    assert stats.total_non_empty == 0
    assert stats.valid_entries == 0
    assert stats.malformed_lines == 0

    first = next(stream)
    assert first.path == "/api/items"
    assert stats.total_non_empty == 1
    assert stats.valid_entries == 1

    # 消耗剩余流
    rest = list(stream)
    assert len(rest) == 2
    assert stats.total_non_empty == 4
    assert stats.valid_entries == 3
    assert stats.malformed_lines == 1


def test_iter_log_entries_missing_file_raises_eagerly(tmp_path: Path) -> None:
    """即使不调用 next()，传错路径也必须立即抛出 FileNotFoundError。"""
    missing = tmp_path / "missing.log"
    with pytest.raises(FileNotFoundError, match="日志文件不存在"):
        iter_log_entries(missing)


def test_analyze_log_file_matches_eager_result(sample_log_file: Path) -> None:
    entries, total_lines, malformed = parse_log_file(sample_log_file)
    eager_report = analyze_entries(
        entries,
        total_lines=total_lines,
        malformed_lines=malformed,
        top_n=3,
    )
    stream_report = analyze_log_file(sample_log_file, top_n=3)
    assert stream_report == eager_report


def test_reservoir_sampling_keeps_bounded_memory_and_accuracy() -> None:
    """
    模拟 50,000 条流式日志（延迟在 1.0ms ~ 100.0ms 均匀分布），
    将蓄水池容量锁死在 2,000 条：
    1. avg / max 必须 100% 精确；
    2. P95 / P99 估算值与理论值误差极小；
    3. 整个分析过程峰值内存必须远低于 5 MB。
    """

    def synthetic_stream() -> Iterator[LogEntry]:
        for i in range(50_000):
            latency = float((i % 100) + 1)  # 1.0 .. 100.0 严格均匀分布
            yield LogEntry(
                timestamp="2026-12-26T10:00:00Z",
                client_ip="10.0.0.1",
                method="GET",
                path="/api/items",
                status_code=200,
                latency_ms=latency,
            )

    tracemalloc.start()
    report = analyze_entries(
        synthetic_stream(),
        percentile_sample_size=2_000,
        sample_seed=42,
    )
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert report.valid_requests == 50_000
    assert report.avg_latency_ms == 50.5
    assert report.max_latency_ms == 100.0
    assert 93.0 <= report.p95_latency_ms <= 97.0
    assert 97.0 <= report.p99_latency_ms <= 100.0
    assert peak_bytes < 5 * 1024 * 1024  # 远小于 5 MB


def test_analyze_entries_rejects_non_positive_sample_size() -> None:
    with pytest.raises(ValueError, match="percentile_sample_size"):
        analyze_entries([], percentile_sample_size=0)
```

在 PowerShell 中进入项目 1 目录，先确认已完成可编辑安装（同步版本号 `0.2.0`），再验证 CLI 与全套质量三板斧：

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
pip install -e .
python -m log_inspector .\sample_logs\sample_access.log --top 3
ruff check .
mypy src tests
pytest -v
```

**预期终端输出**（CLI 报告与 M02 基础版分毫不差，26 条单元测试全绿）：

```text
# 访问日志诊断报告（P1-log-inspector）

## 1. 核心概览

| 指标 | 数值 |
| :--- | ---: |
| 非空日志总行数 | 20 |
| 有效请求数 | 19 |
| 畸形日志行数 | 1 |
| 异常请求数 (4xx/5xx) | 8 |
| 异常率 | 42.11% |
| 平均耗时 | 328.53 ms |
| P95 耗时 | 1520.50 ms |
| P99 耗时 | 1520.50 ms |
| 最大耗时 | 1520.50 ms |
...
All checks passed!
Success: no issues found in 12 source files
========================= 26 passed in 0.45s =========================
```

---

## 6. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **对生成器 `for` 第二次，结果不报错却莫名其妙为空 / 归零** | 迭代器与生成器是**一次性游标**，第一次遍历已经到达 `StopIteration` 终点。 | 坚持**单趟遍历（Single-Pass）**；如果下游确实需要反复扫描小数据集，在入口处明确转为 `tuple` 或将参数类型标为 `Sequence[T]`。 |
| **坑 2** | **调用流式函数传了不存在的路径，调用那一行竟然没报错！** | 把 `if not path.exists(): raise ...` 直接写在了含 `yield` 的函数体里，导致函数处于 `GEN_CREATED` 挂起态，没跑校验代码。 | 采用本节 5.1 节的**两层拆分**：外层普通函数做参数与路径校验，通过后再 `return _inner_generator(...)`。 |
| **坑 3** | **Windows 下流式读大日志读到第 50 万行突然报 `UnicodeDecodeError: 'gbk' codec can't decode byte...`** | Windows 11 中文版下 `open()` 默认编码是 `gbk`（CP936），遇到 UTF-8 日志里的中文路径或特殊符号就会中途炸掉。 | 打开任何文本文件永远显式传 `encoding="utf-8"`（生产日志若可能夹杂损坏字节，可加 `errors="replace"` 防止单行乱码拖垮整条流）。 |
| **坑 4** | **`TypeError: 'generator' object is not subscriptable`** | 习惯性对生成器写了 `gen[0]` 或 `gen[:10]` 切片——生成器不会把元素存进数组，因此不支持下标索引。 | 取第 1 个元素用 `next(gen)`（带默认值 `next(gen, None)` 防空流报错）；取前 N 条用 `itertools.islice(gen, 10)`。 |
| **坑 5** | **`itertools.groupby` 把相同的分类拆成了好几段** | `groupby` 是纯流式 $O(1)$ 内存算法，它**只合并连续相邻的相同 Key**，不会全局扫描归类。 | 要么先按分组键 `sorted(data, key=...)` 排序后再 `groupby`，要么改用 `collections.defaultdict(list)` 或 `Counter` 做哈希聚合。 |
| **坑 6** | **在 `memory_pipeline_battle.py` 中传了 `--size-mb 500`，老旧 8 GB 内存笔记本短暂卡顿** | 方案 A 的全量加载会把 500 MB 日志膨胀到 ~2 GB 内存，可能触发 Windows **虚拟内存交换（Swap，物理内存不足时操作系统被迫把部分内存暂存到硬盘，导致读写瞬间变慢上百倍）**。 | 8 GB 内存电脑建议先测 `--size-mb 80` 或 `--size-mb 150`；16 GB 及以上内存可放心测试 `--size-mb 500` 亲身感受震撼对比！ |

---

## 7. 分层练习与自测验收闭环

### 7.1 基础巩固题（3 题）

**题 1（手写迭代器协议）**：  
不借助 `yield`，仅用类与魔术方法 `__iter__`、`__next__`，手写一个 `EvenNumberIterator(limit: int)`，每次调用 `next()` 按顺序吐出 `0, 2, 4, ...` 直到不超过 `limit` 为止。思考：如果希望它能被 `for` 循环**重复遍历多次**，应该怎么拆分？

**题 2（一眼识破“假流式”）**：  
下面这段代码号称“流式读取 10 GB 订单 CSV 并统计总金额”，请找出其中**隐藏的致命“假流式”Bug** 并修复为真正的 $O(1)$ 内存版本：

```python
def iter_amounts(path: Path) -> Iterator[float]:
    with path.open("r", encoding="utf-8") as f:
        lines = f.readlines()
    for line in lines:
        yield float(line.strip())
```

**题 3（`itertools.batched` 工程应用）**：  
假设你有一个含 10,000 个用户 ID 的生成器 `user_ids = (f"U-{i}" for i in range(1, 10_001))`，下游数据库接口 `bulk_insert(batch: tuple[str, ...])` 要求每次最多批量插入 **500 条**。请用 Python 3.12 的 `itertools.batched` 写出仅 3 行的流式分批调用代码，并说出总共会调用 `bulk_insert` 多少次。

---

### 7.2 进阶实战题（2 题｜直通工业级后端思维）

**题 4（手写无限流生成器：指数退避重试间隔序列）**：  
在后端调用外部支付/短信接口失败重试时，通常使用**指数退避（Exponential Backoff）**等待策略：第 1 次等 `0.5s`，第 2 次 `1.0s`，第 3 次 `2.0s`，第 4 次 `4.0s`……但最多封顶在 `max_delay = 16.0s`（之后永远保持 `16.0s`）。  
请写一个**无限生成器** `backoff_delays(base: float = 0.5, factor: float = 2.0, max_delay: float = 16.0) -> Iterator[float]`，并用 `itertools.islice` 取出前 7 次等待时长验证输出为 `[0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 16.0]`。（提示：下一节 `M03-L02` 写 `@retry` 装饰器时你会直接用到它！）

**题 5（实测升级后的项目 1 内存上限）**：  
结合本节 `memory_pipeline_battle.py` 里的 `generate_synthetic_log` 与项目 1 的 `analyze_log_file`，写一段不超过 20 行的测试代码，用 `tracemalloc` 实测升级后的 `p1_log_inspector` 分析一份 **80 MB（142 万行）** 真实格式日志时的峰值内存（要求观察到峰值内存远低于 `MASTER_PLAN.md` 规定的 **50 MB** 阶段红线，实际仅在 **~4 MB** 左右！）。

---

### 7.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
```python
from __future__ import annotations


class EvenNumberIterator:
    """一次性偶数迭代器。"""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._current = 0

    def __iter__(self) -> EvenNumberIterator:
        return self

    def __next__(self) -> int:
        if self._current > self._limit:
            raise StopIteration
        value = self._current
        self._current += 2
        return value
```
**如何支持重复遍历**：将它拆成外层容器类 `EvenRange(limit)`（只实现 `__iter__`，每次被 `for` 遍历时 `return EvenNumberIterator(self._limit)` 返回一枚全新书签）。

#### 题 2 参考答案
**致命 Bug**：`lines = f.readlines()` 已经一次性把 10 GB 文件全部读进内存列表了，后面的 `yield` 形同虚设，这是最典型的“假流式”！  
**修复方案**（直接迭代文件句柄 `f`，外层再补路径存在校验更佳）：
```python
from collections.abc import Iterator
from pathlib import Path


def iter_amounts(path: Path) -> Iterator[float]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped:
                yield float(stripped)
```

#### 题 3 参考答案
```python
import itertools

user_ids = (f"U-{i}" for i in range(1, 10_001))
for batch in itertools.batched(user_ids, 500):
    bulk_insert(batch)
```
总共调用 `bulk_insert` **20 次**（$10{,}000 / 500 = 20$），任何时刻内存中最多只驻留 500 个 ID，绝不囤积 10,000 条！

#### 题 4 参考答案
```python
import itertools
from collections.abc import Iterator


def backoff_delays(
    base: float = 0.5,
    factor: float = 2.0,
    max_delay: float = 16.0,
) -> Iterator[float]:
    delay = base
    while True:
        yield delay
        delay = min(delay * factor, max_delay)


first_seven = list(itertools.islice(backoff_delays(), 7))
assert first_seven == [0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 16.0]
```

#### 题 5 参考答案
将下面完全自包含的脚本在已执行 `pip install -e .` 的环境中直接运行（任意目录皆可，零外部导入依赖）：
```python
import tempfile
import tracemalloc
from pathlib import Path

from log_inspector.analyzer import analyze_log_file

SAMPLE_LINE = "2026-12-26T10:00:01Z 10.0.0.11 GET /api/v1/products 200 18.5ms\n"

with tempfile.TemporaryDirectory() as td:
    big_log = Path(td) / "big_80mb.log"
    chunk = SAMPLE_LINE * 10_000  # 每次写 1 万行（约 600 KB）
    target_bytes = 80 * 1024 * 1024
    written = 0
    with big_log.open("w", encoding="utf-8") as handle:
        while written < target_bytes:
            handle.write(chunk)
            written += len(chunk.encode("utf-8"))

    tracemalloc.start()
    report = analyze_log_file(big_log, top_n=3)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print(
        f"文件 {big_log.stat().st_size / (1024 * 1024):.1f} MB -> "
        f"有效请求 {report.valid_requests:,}，P99={report.p99_latency_ms}ms，"
        f"峰值内存仅 {peak_bytes / (1024 * 1024):.2f} MB！"
    )
```
> 注：因为默认 `percentile_sample_size = 100_000`，10 万个浮点数蓄水池约占 **3~4 MB** 内存，远低于 50 MB 红线；即便把文件扩大到 **1 GB**，峰值内存依然恒定在 **~4 MB** 左右！

</details>

---

### 7.4 本节自测验收清单（DoD）

- [ ] 已运行 `demos/M03/L01/iterable_vs_iterator_lab.py`，能用“书 vs 书签”讲清 `Iterable` 与 `Iterator` 的区别，并能解释为何对迭代器遍历两次会静默归零。
- [ ] 已运行 `demos/M03/L01/yield_state_and_itertools.py`，清楚 `GEN_CREATED → GEN_SUSPENDED → GEN_CLOSED` 状态流转与 `itertools.groupby` 的排序前提。
- [ ] 已运行 `demos/M03/L01/memory_pipeline_battle.py`，亲眼观测到 `yield` 流式管道相比 `readlines()` 带来上千倍的峰值内存下降。
- [ ] 已阅读并运行升级版 `projects/p1_log_inspector/`，理解如何用 `iter_log_entries` + `_EndpointAccumulator` + 蓄水池抽样避开“假流式”与“生成器延迟报错”陷阱，且全部 26 条测试绿灯通过。

> **下节预告（`M03-L02`）**：我们将攻克 Python 最具魔法色彩的两大特性——**闭包（Closure）与装饰器（Decorator）**，亲手打造工业级计时器、缓存与指数退避 `@retry` 装饰器！
