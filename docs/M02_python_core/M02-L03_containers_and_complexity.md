# M02-L03｜四大容器数据结构与时间复杂度直觉

> **所属阶段**：M02 Python 核心语法与工程化编程思维（第 3 / 7 单元）  
> **前置依赖**：`M02-L02`（已掌握 `if/elif/else`、`for/while`、卫语句与 `enumerate`/`zip`）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12）+ VS Code  
> **配套文件**：
> - `demos/M02/L03/containers_and_comprehensions.py`（L1/L2 Demo 1：四大容器字面量边界、字典安全计数、集合运算、三大推导式与“边遍历边删”避坑）
> - `demos/M02/L03/lookup_benchmark.py`（L2 核心 Demo 2：10 万元素 `list` vs `set`/`dict` 查找速度实测、可哈希性揭秘与头部插入性能对比）
> - `demos/M02/L03/shallow_vs_deep_copy.py`（L2 核心 Demo 3：嵌套结构浅拷贝串改事故复现、深拷贝修复与 `[[0] * 3] * 3` 陷阱）

---

## 0. 本节学习导航与知识点难度分析

前两节我们掌握了单个数据对象（整数、字符串、`Decimal`）以及控制程序流向的骨架（条件与循环）。但真实的后端服务几乎从不“一次只处理一条数据”——你会面对 10 万个黑名单用户 ID、几千条待聚合的订单记录、一层套一层的 JSON 响应结构。用来批量装载、组织、快速检索这些数据的工具，就是**容器（Container，能够把多个数据对象打包收纳在一起的数据结构）**。

Python 语言自带四个最核心的内置容器：**列表（`list`）**、**元组（`tuple`）**、**字典（`dict`）**、**集合（`set`）**。
初学者学这一节，很容易停留在“会增删改查”的语法层，结果一写线上代码就踩中两个致命深坑：
1. **性能灾难**：把 10 万个黑名单 ID 放进 `list`，每次请求用 `if uid in blacklist:` 查一次——本地 10 条测试飞快，上线后接口直接慢出 **上千倍**，把服务器 CPU 打满；
2. **幽灵串改**：知道直接赋值 `b = a` 会互相影响，于是改用 `b = a.copy()`，结果遇到嵌套字典/列表时，改新订单竟然把原始模板改坏了！

今天我们不仅把四大容器的用法和推导式一次吃透，更要帮 0 基础的你建立资深后端工程师的两大核心直觉：**时间复杂度直觉（$O(1)$ vs $O(n)$）**与**内存引用拷贝直觉（浅拷贝 vs 深拷贝）**。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| `list` / `tuple` / `dict` / `set` 核心操作与推导式 | `L1` | ① 分不清字面量边界：以为 `(42)` 是元组（其实缺了逗号，只是数学括号）、以为 `{}` 是空集合（其实是空字典，空集合必须写 `set()`）；② 误以为 `tuple` 绝对不可变（其实若元组里装了 `list`，外层不能换绑但内层 `list` 仍可修改）；③ 访问字典不存在的键直接写 `d[k]` 触发 `KeyError` 崩溃；④ 在 `for` 循环遍历列表时直接调用 `.remove()` 导致漏删元素。 |
| **L2 难点 1：哈希表直觉、可哈希性与 $O(1)$ vs $O(n)$ 性能差距** | `L2` | ① 听到“时间复杂度 $O(1)$ / $O(n)$”就产生高等数学恐惧，不理解它本质上只是“数据规模涨 10 倍，耗时涨几倍”；② 习惯把所有数据都无脑塞进 `list`，忽略了 `in` 查找和 `insert(0)` 隐藏的线性扫描成本；③ 遇到 `TypeError: unhashable type: 'list'` 时一头雾水，不理解为什么字典的 Key 必须是不可变（可哈希）对象。 |
| **L2 难点 2：浅拷贝（Shallow Copy）vs 深拷贝（Deep Copy）** | `L2` | 在 `M02-L01` 刚建立“便利贴”模型后，误以为 `.copy()` 或切片 `[:]` 就是彻底克隆；一旦容器里嵌套了子列表或子字典（例如订单模板、二维棋盘 `[[0] * 3] * 3`），修改新副本的内层数据却污染了原数据，百思不得其解。 |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1：四大容器边界、集合运算与推导式** | **超市四种收纳工具**：购物篮（`list` 可增删可重复）、塑封价签（`tuple` 有序不可篡改）、商品价目表（`dict` 按名秒查）、去重签到簿（`set` 自动去重且能比对交差集）。 | `demos/M02/L03/containers_and_comprehensions.py` | 直观打印 `(42)` vs `(42,)`、`{}` vs `set()`；演示边遍历边 `remove()` 漏删 `-5` 的事故与推导式正解。 | 四大容器的语义边界；列表删除导致后续元素左移引发迭代器跳项的原理。 |
| **Demo 2（核心 L2）：10 万元素查找速度实测** | **无目录流水账本（`list`）vs 编号抽屉档案柜（`set`/`dict`）**：在 10 万页账本里找一个名字要逐页翻看；在编号档案柜里算一下抽屉号，一步直接拉开。 | `demos/M02/L03/lookup_benchmark.py` | 10 万条数据查 1,000 次：`list` 约 **800 ms**，`set`/`dict` 仅 **0.14 ms**（相差数千倍）；数据量放大 10 倍，`list` 耗时涨 ~10 倍，`set` 几乎不变。 | 线性扫描 $O(n)$ 与**哈希表（Hash Table）**直接寻址 $O(1)$ 的本质区别；可哈希性对哈希定位的决定性作用。 |
| **Demo 3（核心 L2）：浅拷贝串改事故 vs 深拷贝** | **复印钥匙清单（浅拷贝）vs 按图纸再盖一栋新房（深拷贝）**：复印一份钥匙清单，纸是新的，但上面配的“客厅钥匙”打开的还是原来的客厅！ | `demos/M02/L03/shallow_vs_deep_copy.py` | `order_b = template_b.copy()` 后外层 `is` 为 `False`，但 `order_b['items'] is template_b['items']` 竟为 `True`，改新订单直接污染原模板；`deepcopy` 后全层独立。 | Python 容器存储的是**对象引用（便利贴）**；浅拷贝只复制外层引用，深拷贝才递归克隆所有嵌套可变对象。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **精准选型**：面对真实业务需求（有序排队、防篡改坐标、键值快速映射、去重与交差集比对），能立刻选出最合适的容器并写出地道推导式。
2. **讲透哈希原理**：能用自己的大白话解释 $O(1)$ 与 $O(n)$ 的工程意义，并讲清**为什么字典的 Key 和集合的元素必须是不可变（可哈希）对象**。
3. **免疫拷贝暗坑**：能画出直接赋值、浅拷贝、深拷贝三者的内存引用图，识别并避开嵌套结构 `.copy()` 污染和 `[[0] * 3] * 3` 陷阱。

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

## 2. 四大内置容器全景与核心操作（L1）

在深入细节之前，先用一张对比表建立四大容器的“上帝视角”：

| 容器 | 写法示例 | 是否有序 | 是否可变（可增删改） | 是否允许重复元素 | 查找 `x in c` 平均复杂度 | 典型后端业务场景 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **列表 `list`** | `[1, 2, 2]` | 是（按插入顺序） | **可变** | 允许 | $O(n)$（慢） | 订单商品列表、分页结果集、待处理任务队列 |
| **元组 `tuple`** | `(39.9, 116.4)` | 是（按插入顺序） | **不可变** | 允许 | $O(n)$（慢） | 数据库查询单行记录、经纬度坐标、函数返回多值、字典复合 Key |
| **字典 `dict`** | `{"id": 1, "name": "Tom"}` | 是（Python 3.7+ 保持插入顺序） | **可变** | **Key 唯一**，Value 可重复 | **$O(1)$（极快）** | JSON 数据承载、配置表、按 ID 映射用户信息、频次统计 |
| **集合 `set`** | `{"u1", "u2"}` | 否（无顺序概念） | **可变** | **自动去重** | **$O(1)$（极快）** | 黑名单/白名单秒查、数据去重、活跃用户留存/流失集合运算 |

下面我们逐个拆解它们的核心用法与新手最容易栽跟头的细节。

### 2.1 列表（`list`）：最通用的有序动态数组

**列表（`list`）**是一种**动态数组（Dynamic Array，内存里连续排列且能按需自动扩容的格子序列）**，也属于**序列（Sequence，元素按从左到右的严格位置编号排列，支持按编号下标访问的数据类型）**。

- **下标索引（Indexing）**：从 `0` 开始数；支持**负数索引**，`-1` 表示倒数第一个，`-2` 表示倒数第二个。
- **切片（Slicing）**：格式为 `lst[start:stop:step]`，同样遵循我们在 `M02-L02` 学过的**左闭右开**规则（包含 `start`，不包含 `stop`）：
  - `nums[:3]`：取前 3 个元素（下标 `0, 1, 2`）；
  - `nums[-2:]`：取最后 2 个元素；
  - `nums[::-1]`：步长为 `-1`，生成一个**反转后的新列表**；
  - `nums[:]`：复制整个外层列表（注意：这是**浅拷贝**，第 5 节细讲！）。
- **高频修改方法**：
  - `lst.append(x)`：在**末尾**追加 1 个元素（极快，$O(1)$）；
  - `lst.extend([x, y])`：把另一个可迭代对象的元素逐个追加到末尾（区别于 `append([x, y])` 会把整个列表当成一个嵌套子元素塞进去！）；
  - `lst.pop()`：弹出并返回**末尾**元素（$O(1)$）；`lst.pop(0)` 弹出头部元素（慢，$O(n)$）；
  - `lst.sort()` vs `sorted(lst)`：**极其重要**——`lst.sort()` 是**原地排序**（直接修改原列表，返回 `None`）；`sorted(lst)` 不改原列表，而是返回一个**排好序的新列表**。

### 2.2 元组（`tuple`）：防篡改的轻量级序列

你可以把**元组（`tuple`）**理解成“**打了塑封膜的列表**”——一旦创建，就不能对它做 `append`、`pop` 或 `t[0] = ...` 重新赋值。

为什么已经有了 `list` 还要有 `tuple`？三大工程理由：
1. **防误改契约**：把配置常量、经纬度 `(lat, lon)`、数据库只读行存成元组，等于告诉同事“这组数据是固定结构，别乱改”；
2. **可以作为字典的 Key / 集合的元素**：`list` 不能当字典键，但内部全为不可变对象的 `tuple` 可以（详见第 4 节）；
3. **更省内存且支持优雅解包**：**元组解包（Tuple Unpacking，把元组里的多个元素一次性按位置拆给多个变量）**是 Python 最常用的惯用法：
   ```python
   # 函数返回多个值时，本质上就是返回一个元组，调用方直接解包
   point = (39.9, 116.4)
   lat, lon = point

   # 甚至无需临时变量即可交换两个变量的值！
   a, b = 10, 20
   a, b = b, a  # 现在 a 是 20，b 是 10
   ```

> **新手两大必踩坑**：
> 1. **单元素元组必须加逗号**：`(42)` 在 Python 里只是数学运算里的圆括号，结果是整数 `int`；只有写成 `(42,)` 才是单元素元组 `tuple`！
> 2. **“不可变”指的是外层槽位不能换绑**：如果一个元组里装了个可变列表，例如 `t = (1, [2, 3])`，你不能执行 `t[1] = [9, 9]`（会报 `TypeError`），但你**可以**执行 `t[1].append(4)`（因为槽位 1 贴的还是同一个列表，只是列表内部长胖了）。回想 `M02-L01` 的“便利贴”模型，瞬间就通透了！

### 2.3 字典（`dict`）：后端开发使用率第一的键值映射

**字典（`dict`）**存储的是一组**键值对（Key-Value Pair，用唯一的“键”去快速查找到对应的“值”的配对关系）**。在现代后端开发中，HTTP 请求体里的 JSON、Redis 里的配置、接口返回的响应体，落地到 Python 里几乎清一色都是 `dict`。

- **安全读取（拒绝 `KeyError` 崩溃）**：
  - 危险写法：`user["nickname"]` —— 如果这个键不存在，程序立刻抛出 `KeyError` 崩溃！
  - 安全写法：`user.get("nickname", "匿名用户")` —— 键存在就返回值，不存在就返回你指定的默认值（不填默认返回 `None`）。
- **高频操作与遍历**：
  - `if "role" in user:`：检查 `"role"` 是否在字典的 **Key** 中（注意：`in` 查的是 Key，不是 Value！）；
  - `for k, v in user.items():`：同时遍历键和值（最常用）；
  - `user.keys()` / `user.values()`：分别获取所有键或所有值的动态视图；
  - `merged = defaults | overrides`（Python 3.9+ 新语法）：合并两个字典生成新字典，遇到重复 Key 时**右侧覆盖左侧**。例如 `{"timeout": 5} | {"timeout": 30, "retry": 3}` 的结果是 `{'timeout': 30, 'retry': 3}`（写配置合并时极其优雅）。

### 2.4 集合（`set`）：自带去重与数学集合运算的神器

**集合（`set`）**就像一个**只保留 Key、不要 Value 的字典**。它有两大超能力：
1. **自动去重 + $O(1)$ 秒查成员**：把一个有重复项的列表丢进 `set(items)`，瞬间完成去重；用 `x in my_set` 判断存在性只需常数时间。
2. **原生数学集合运算**（后端做用户留存分析、权限校验、标签对比的利器）：
   - **交集 `A & B`**：同时在 A 和 B 里的元素（例如：昨天和今天都登录的“次日留存用户”）；
   - **并集 `A | B`**：A 和 B 合并去重后的所有元素（例如：两天总活跃用户）；
   - **差集 `A - B`**：在 A 里但不在 B 里的元素（例如：今天新增用户 = `today - yesterday`）；
   - **对称差集 `A ^ B`**：只在其中一边出现、不同时在两边出现的元素。

> **字面量铁律**：空字典写 `{}`，**空集合必须写 `set()`**，绝不能写 `{}`！

---

## 3. 推导式（Comprehension）与“边遍历边删除”陷阱（L1）

### 3.1 什么是推导式？

**推导式（Comprehension，用一行简洁表达式从已有可迭代对象筛选、变换并直接生成新列表/字典/集合的语法糖）**，是写出地道 Python 代码的标志。

假设你想从一个分数列表里过滤掉负数，并把剩下的每个数都加上 5 分：
- **传统 `for` 循环写法（4 行）**：
  ```python
  adjusted = []
  for s in raw_scores:
      if s >= 0:
          adjusted.append(s + 5)
  ```
- **列表推导式写法（1 行，且底层 C 循环执行更快）**：
  ```python
  adjusted = [s + 5 for s in raw_scores if s >= 0]
  ```

同理，把外层括号换一下，就得到了**字典推导式**与**集合推导式**：
- 字典推导式：`{k: v * 0.9 for k, v in prices.items() if v >= 200}`
- 集合推导式：`{m.lower() for m in raw_modules}`

> **工程可读性红线**：推导式虽然爽，但**最多只写 1~2 层条件/循环**。一旦超过两层嵌套，或者一行长到需要横向滚动屏幕，立刻退回普通的 `for` 循环——代码是写给人读的，不是用来炫技的！
> *(补充预告：如果你把列表推导式的方括号 `[]` 换成圆括号 `()`，得到的**不是**元组推导式，而是**生成器表达式**，我们在 `M03-L01` 处理几百 MB 大文件时会重点用它省内存。)*

### 3.2 动手跑通 Demo 1：四大容器边界、集合运算与避坑

完整代码已落地在 `demos/M02/L03/containers_and_comprehensions.py`：

```python
"""
M02-L03 L1/L2 Demo 1: 四大容器核心操作、集合运算、推导式与经典避坑

运行方式（在工作区根目录执行）:
    python demos/M02/L03/containers_and_comprehensions.py

学习目标:
1. 熟练区分 list / tuple / dict / set 的创建语法边界（如 (42,) 与 set()）。
2. 掌握字典安全读写 (.get / items) 与集合的去重、交/并/差集运算。
3. 掌握列表/字典/集合推导式，以及规避“边遍历边删除列表元素”的跳项 Bug。
"""

from __future__ import annotations


def demo_syntax_traps() -> None:
    """实验 1：新手最容易写错的容器字面量边界。"""
    print("=" * 68)
    print("【实验 1】四大容器字面量边界：单元素元组与空集合")
    print("=" * 68)

    not_a_tuple = (42)
    real_tuple = (42,)
    empty_dict = {}
    empty_set: set[str] = set()

    print(f"  (42)  的类型是：{type(not_a_tuple).__name__}  <-- 没逗号只是数学括号！")
    print(f"  (42,) 的类型是：{type(real_tuple).__name__}  <-- 必须带逗号才是单元素元组")
    print(f"  {{}}    的类型是：{type(empty_dict).__name__}  <-- 空花括号永远是 dict")
    print(f"  set() 的类型是：{type(empty_set).__name__}  <-- 空集合必须用 set()")

    assert isinstance(not_a_tuple, int)
    assert isinstance(real_tuple, tuple)
    assert isinstance(empty_dict, dict)
    assert isinstance(empty_set, set)


def demo_dict_and_set_patterns() -> None:
    """实验 2：后端高频实战——字典安全计数与集合交并差运算。"""
    print("\n" + "=" * 68)
    print("【实验 2】字典安全读取/统计 与 集合交/并/差集运算")
    print("=" * 68)

    # 1. 字典安全读取 .get() 与状态码频次统计
    status_codes = [200, 200, 404, 200, 500, 404, 200]
    counts: dict[int, int] = {}
    for code in status_codes:
        # 用 .get(code, 0) 避免首次出现时触发 KeyError
        counts[code] = counts.get(code, 0) + 1

    print(f"  HTTP 状态码统计：{counts}")
    print(f"  查询不存在的状态码 502（用 .get 兜底）：{counts.get(502, 0)}")
    assert counts == {200: 4, 404: 2, 500: 1}

    # 2. 集合运算：分析昨天和今天活跃用户的留存与新增
    yesterday_users = {"u101", "u102", "u103", "u104"}
    today_users = {"u103", "u104", "u105", "u106"}

    retained = yesterday_users & today_users   # 交集：两天都活跃（次日留存）
    new_users = today_users - yesterday_users  # 差集：今天新增活跃
    churned = yesterday_users - today_users    # 差集：昨天来今天没来（流失）
    all_active = yesterday_users | today_users # 并集：两天总去重活跃用户

    print(f"\n  次日留存用户 (交集 &)：{sorted(retained)}")
    print(f"  今日新增用户 (差集 -)：{sorted(new_users)}")
    print(f"  今日流失用户 (差集 -)：{sorted(churned)}")
    print(f"  两日总活跃数 (并集 |)：{len(all_active)} 人 -> {sorted(all_active)}")
    assert retained == {"u103", "u104"}
    assert new_users == {"u105", "u106"}


def demo_comprehensions_and_safe_filter() -> None:
    """实验 3：三大推导式与规避“边遍历边删除”跳项 Bug。"""
    print("\n" + "=" * 68)
    print("【实验 3】三大推导式 & 为什么绝不能边遍历边 remove()")
    print("=" * 68)

    # 1. 反面教材：边遍历边删除列表元素，会漏删相邻的无效数据！
    raw_scores = [85, -1, -5, 92, -3, 78]
    buggy = raw_scores.copy()
    for score in buggy:
        if score < 0:
            buggy.remove(score)  # 删除 -1 后，后面的 -5 左移占了原位置，循环指针直接跳过它！
    print(f"  [反面教材] 边遍历边 remove 负数结果：{buggy}  <-- -5 漏删了！")
    assert -5 in buggy

    # 2. 正解：列表推导式生成新列表（简洁、安全、性能好）
    valid_scores = [score for score in raw_scores if score >= 0]
    print(f"  [正确写法] 列表推导式过滤负数结果：{valid_scores}")
    assert valid_scores == [85, 92, 78]

    # 3. 字典推导式：批量构建商品折扣价映射
    prices = {"keyboard": 299, "mouse": 129, "monitor": 1599}
    discounted = {name: round(price * 0.9, 2) for name, price in prices.items() if price >= 200}
    print(f"  [字典推导式] 满 200 打 9 折商品：{discounted}")
    assert discounted == {"keyboard": 269.1, "monitor": 1439.1}

    # 4. 集合推导式：提取日志中所有出现过的去重错误模块名（统一转小写）
    raw_modules = ["Auth", "payment", "AUTH", "Order", "Payment"]
    unique_modules = {m.lower() for m in raw_modules}
    print(f"  [集合推导式] 去重归一化模块名：{sorted(unique_modules)}")
    assert unique_modules == {"auth", "order", "payment"}


def main() -> None:
    demo_syntax_traps()
    demo_dict_and_set_patterns()
    demo_comprehensions_and_safe_filter()


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行：

```powershell
python .\demos\M02\L03\containers_and_comprehensions.py
```

**预期终端输出**：

```text
====================================================================
【实验 1】四大容器字面量边界：单元素元组与空集合
====================================================================
  (42)  的类型是：int  <-- 没逗号只是数学括号！
  (42,) 的类型是：tuple  <-- 必须带逗号才是单元素元组
  {}    的类型是：dict  <-- 空花括号永远是 dict
  set() 的类型是：set  <-- 空集合必须用 set()

====================================================================
【实验 2】字典安全读取/统计 与 集合交/并/差集运算
====================================================================
  HTTP 状态码统计：{200: 4, 404: 2, 500: 1}
  查询不存在的状态码 502（用 .get 兜底）：0

  次日留存用户 (交集 &)：['u103', 'u104']
  今日新增用户 (差集 -)：['u105', 'u106']
  今日流失用户 (差集 -)：['u101', 'u102']
  两日总活跃数 (并集 |)：6 人 -> ['u101', 'u102', 'u103', 'u104', 'u105', 'u106']

====================================================================
【实验 3】三大推导式 & 为什么绝不能边遍历边 remove()
====================================================================
  [反面教材] 边遍历边 remove 负数结果：[85, -5, 92, 78]  <-- -5 漏删了！
  [正确写法] 列表推导式过滤负数结果：[85, 92, 78]
  [字典推导式] 满 200 打 9 折商品：{'keyboard': 269.1, 'monitor': 1439.1}
  [集合推导式] 去重归一化模块名：['auth', 'order', 'payment']
```

> **为什么实验 3 里 `-5` 会漏删？**
> 当循环走到下标 `1`（数值 `-1`）并把它删掉后，列表立刻把后面所有元素整体向左挪了一格——此时 `-5` 挪到了下标 `1`，`92` 挪到了下标 `2`。但下一轮 `for` 循环的内部计数器照常推进到下标 `2`（直接看到了 `92`），于是 `-5` 完美躲过了检查！
> **铁律**：永远不要在 `for` 循环中直接增删正在遍历的 `list` 或 `dict`（遍历 `dict` 时改大小甚至会直接触发 `RuntimeError`）；请改用**推导式生成新容器**！

---

## 4. 核心难点一：哈希表直觉与时间复杂度 $O(1)$ vs $O(n)$（L2）

### 4.1 别怕大 O 表示法：它只是“规模涨 10 倍，耗时涨几倍”的直觉

在计算机科学中，我们用**时间复杂度（Time Complexity，衡量算法或操作所需计算步数随着数据规模 $n$ 增长的变化趋势）**与**大 O 表示法（Big-O Notation，忽略系数和微小波动、只抓住最核心增长规律的记号）**来评估性能。

你现在完全不需要啃算法导论，只要记住后端最核心的三个量级：
- **$O(1)$（常数时间）**：不管数据是 100 条还是 1 亿条，找一次永远只需要“算 1 步”。例如：`dict[key]`、`x in my_set`、`list[5]`、`list.append(x)`（严格说是**均摊时间复杂度（Amortized Time Complexity）** $O(1)$，偶尔扩容一次分摊到每次仍接近常数）。
- **$O(n)$（线性时间）**：数据量涨 10 倍，耗时就跟着老老实实涨 10 倍。例如：`x in my_list`（从头扫到尾）、`list.insert(0, x)`（插入头部后，后面 $n$ 个元素全部要右移一格）。
- **$O(n^2)$（平方时间）**：数据量涨 10 倍，耗时暴涨 **100 倍**！例如：在一个 $n$ 次循环里，每次又执行一次 $O(n)$ 的 `insert(0)` 或 `in my_list`。上线碰到 10 万条数据，接口直接假死！

**后端高频容器操作复杂度速查表**：

| 常见操作 | `list` | `dict` / `set` | 工程选型提示 |
| :--- | :---: | :---: | :--- |
| `len(c)` 获取长度 | **$O(1)$** | **$O(1)$** | Python 在对象头部缓存了长度，不是每次从头数！ |
| `x in c` 判断存在 | $O(n)$ | **$O(1)$** | 大量查找务必转成 `set` 或 `dict` |
| `c[i]` 按下标 / `d[k]` 按键 | **$O(1)$** | **$O(1)$** | 随机访问两者都极快 |
| `lst.append(x)` / `lst.pop()` | 均摊 **$O(1)$** | — | 列表尾部进出非常快 |
| `lst.insert(0, x)` / `lst.pop(0)` | $O(n)$ | — | 头部进出很慢，改用 `collections.deque` |

### 4.2 哈希表（Hash Table）凭什么做到 $O(1)$ 秒查？

为什么 `list` 查一个元素要翻遍整个列表，而 `set` 和 `dict` 却能一步到位？答案是它们底层都用了计算机界最伟大的数据结构之一——**哈希表（Hash Table，也叫散列表，通过一个数学函数把“键”直接换算成内存数组下标的数据结构）**。

```mermaid
flowchart LR
    Key["查询键 'user_099999'"] --> HashFn["哈希函数 hash()\n算出数字指纹"]
    HashFn --> Mod["取余映射到桶编号\nindex = hash % 桶总数"]
    Mod --> Bucket["直接跳到第 index 号内存槽位\n(无需遍历其他 99,999 条!)"]
    Bucket --> Hit["比对键是否相等 -> 瞬间命中 O(1)"]
```

用生活类比秒懂：
- **`list` 像一本没目录的 10 万页流水账本**：要查 `"user_099999"` 在不在黑名单里，你只能从第 1 页翻到第 10 万页；
- **`set` / `dict` 像一座有 10 万个编号抽屉的档案柜**：每存入一个用户 ID，Python 先用内置函数 `hash(key)` 算出它的**哈希值（Hash Value，根据对象内容计算出的整数“数字指纹”）**，再换算成抽屉编号放进去。下次查询时，重新算一下抽屉编号，**直接一步拉开对应抽屉**，管它柜子里一共存了 100 条还是 100 万条，耗时永远是 1 步！
- *(进阶补充：如果两个不同的键碰巧算出了同一个抽屉编号，叫做**哈希冲突（Hash Collision）**。Python 底层会自动按既定探测规则顺延找下一个空槽位，并在装满约 2/3 时自动扩容，所以在绝大多数场景下仍保持平均 $O(1)$。)*

### 4.3 灵魂拷问：为什么 `dict` 的 Key 必须是不可变（可哈希）对象？

现在你可以自己推导出这道大厂高频面试题的答案了！
假设 Python 允许你把一个可变列表 `k = [1, 2]` 当成字典的 Key：
1. 存入时，Python 根据 `[1, 2]` 算出抽屉号是 **5 号抽屉**，把值放进了 5 号抽屉；
2. 随后你在外面执行了 `k.append(3)`，列表变成了 `[1, 2, 3]`；
3. 下次你拿着 `k` 去查字典，Python 根据新内容 `[1, 2, 3]` 算出抽屉号变成了 **88 号抽屉**——打开一看是空的！刚才存进 5 号抽屉的数据永远失联了！

为了彻底杜绝这种灾难，Python 规定：只有**可哈希（Hashable，对象在其整个生命周期内哈希值绝不会改变，且支持相等性比较）**的对象，才能充当 `dict` 的 Key 或 `set` 的元素。
- **可哈希（允许当 Key）**：`int`、`float`、`str`、`bytes`、`bool`、`None`、`Decimal`，以及**内部所有元素也都可哈希的 `tuple`**（例如 `(39.9, 116.4)`）。
- **不可哈希（禁止当 Key）**：`list`、`dict`、`set`，以及**内部夹带了可变对象的 `tuple`**（例如 `(1, [2, 3])` 同样不可哈希！）。

### 4.4 动手跑通 Demo 2：10 万元素查找速度百倍~千倍实测

完整代码已落地在 `demos/M02/L03/lookup_benchmark.py`：

```python
"""
M02-L03 L2 Demo 2: 10 万元素查找速度实测与哈希表直觉（O(n) vs O(1)）

运行方式（在工作区根目录执行）:
    python demos/M02/L03/lookup_benchmark.py

学习目标:
1. 用真实耗时数据感受 list 的 O(n) 线性扫描与 set/dict 的 O(1) 哈希查找之间的百倍~千倍差距。
2. 观察数据规模放大 10 倍（10,000 -> 100,000）时，O(n) 与 O(1) 耗时的截然不同走势。
3. 亲眼验证为什么 list 不能作为 dict 的 Key 或 set 的元素（可哈希性原则）。
"""

from __future__ import annotations

import time


def benchmark_membership(data_size: int, query_count: int = 1_000) -> tuple[float, float, float]:
    """在指定数据规模下，对比 list / set / dict 执行成员查找的总耗时（毫秒）。"""
    # 1. 构造模拟黑名单用户 ID（例如 "user_000000" ~ "user_099999"）
    blacklist_list: list[str] = [f"user_{i:06d}" for i in range(data_size)]
    blacklist_set: set[str] = set(blacklist_list)
    blacklist_dict: dict[str, str] = {uid: "blocked" for uid in blacklist_list}

    # 2. 构造查询样本：一半命中（分布在靠后位置），一半未命中（最坏情况：list 必须扫完整个列表）
    half = query_count // 2
    hit_queries = [f"user_{data_size - 1 - i:06d}" for i in range(half)]
    miss_queries = [f"ghost_{i:06d}" for i in range(query_count - half)]
    queries = hit_queries + miss_queries

    # 3. 测量 list 查找耗时（O(n) 逐个比对）
    start = time.perf_counter()
    list_hits = sum(1 for uid in queries if uid in blacklist_list)
    list_ms = (time.perf_counter() - start) * 1_000

    # 4. 测量 set 查找耗时（O(1) 哈希直接寻址）
    start = time.perf_counter()
    set_hits = sum(1 for uid in queries if uid in blacklist_set)
    set_ms = (time.perf_counter() - start) * 1_000

    # 5. 测量 dict 键查找耗时（O(1) 哈希直接寻址）
    start = time.perf_counter()
    dict_hits = sum(1 for uid in queries if uid in blacklist_dict)
    dict_ms = (time.perf_counter() - start) * 1_000

    # 确保三种容器查出的命中数量完全一致
    assert list_hits == set_hits == dict_hits == half
    return list_ms, set_ms, dict_ms


def demo_complexity_scaling() -> None:
    """实验 1：对比 1 万条与 10 万条数据下，list vs set/dict 的查找耗时与增长倍率。"""
    print("=" * 68)
    print("【实验 1】黑名单查找性能实测：list (O(n)) vs set / dict (O(1))")
    print("=" * 68)

    query_count = 1_000
    sizes = [10_000, 100_000]
    results: dict[int, tuple[float, float, float]] = {}

    for size in sizes:
        list_ms, set_ms, dict_ms = benchmark_membership(size, query_count)
        results[size] = (list_ms, set_ms, dict_ms)
        speedup = list_ms / set_ms if set_ms > 0 else float("inf")

        print(f"\n数据规模 N = {size:>7,} 条 | 连续查找 {query_count:,} 次：")
        print(f"  - list 查找耗时：{list_ms:>9.3f} ms  (平均每次 {list_ms / query_count * 1000:>7.2f} us)")
        print(f"  - set  查找耗时：{set_ms:>9.3f} ms  (平均每次 {set_ms / query_count * 1000:>7.2f} us)")
        print(f"  - dict 查找耗时：{dict_ms:>9.3f} ms  (平均每次 {dict_ms / query_count * 1000:>7.2f} us)")
        print(f"  >>> set 相对 list 提速约：{speedup:,.1f} 倍！")

    # 观察数据规模放大 10 倍后，两种复杂度的耗时增长倍数
    list_10k, set_10k, _ = results[10_000]
    list_100k, set_100k, _ = results[100_000]
    print("\n【规模放大 10 倍（1 万 -> 10 万）的耗时变化趋势】")
    print(f"  - list 耗时增长倍数：{list_100k / list_10k:.1f} 倍  <-- 近似 10 倍，典型的 O(n) 线性增长！")
    print(f"  - set  耗时增长倍数：{set_100k / set_10k:.1f} 倍  <-- 几乎不变，典型的 O(1) 常数级查找！")


def demo_hashability() -> None:
    """实验 2：为什么 dict 的 Key 和 set 的元素必须是不可变（可哈希）对象？"""
    print("\n" + "=" * 68)
    print("【实验 2】可哈希性（Hashable）揭秘：哪些对象能当 dict 的 Key？")
    print("=" * 68)

    # 不可变对象拥有稳定的哈希值（就像对象的“数字指纹”）
    for obj in (42, "order_1001", (39.9, 116.4)):
        print(f"  hash({obj!r:<16}) = {hash(obj)}")

    # 用 tuple（不可变坐标）作为字典的键：完全合法
    warehouse_map: dict[tuple[float, float], str] = {
        (39.9, 116.4): "北京一号仓",
        (31.2, 121.5): "上海二号仓",
    }
    print(f"\n  用 tuple 当 Key 查询结果：{warehouse_map[(39.9, 116.4)]}")

    # 尝试用 list（可变对象）作为字典的键：必然抛出 TypeError
    bad_key = [39.9, 116.4]
    try:
        _ = {bad_key: "北京一号仓"}  # type: ignore[unhashable-type]
    except TypeError as exc:
        print(f"  用 list  当 Key 报错：{type(exc).__name__}: {exc}")
        print("  原理：list 放进字典后若被 append 修改，其指纹会变化，哈希表将永远找不到它！")


def demo_list_head_vs_tail() -> None:
    """实验 3：顺手验证 list 尾部追加 O(1) vs 头部插入 O(n) 的耗时差距。"""
    print("\n" + "=" * 68)
    print("【实验 3】list 尾部 append (O(1)) vs 头部 insert(0) (O(n)) 对比")
    print("=" * 68)

    count = 30_000

    # 尾部追加：直接在末尾放，不用挪动前面的元素
    tail_list: list[int] = []
    start = time.perf_counter()
    for i in range(count):
        tail_list.append(i)
    tail_ms = (time.perf_counter() - start) * 1_000

    # 头部插入：每插一次，后面所有元素都要整体右移一格
    head_list: list[int] = []
    start = time.perf_counter()
    for i in range(count):
        head_list.insert(0, i)
    head_ms = (time.perf_counter() - start) * 1_000

    print(f"  连续插入 {count:,} 次：")
    print(f"  - 尾部 append()    耗时：{tail_ms:>8.3f} ms  (均摊 O(1))")
    print(f"  - 头部 insert(0)   耗时：{head_ms:>8.3f} ms  (每次 O(n)，总计 O(n^2))")
    print(f"  >>> 头部插入慢了约：{head_ms / tail_ms:,.1f} 倍！（需要两端高效进出请用 collections.deque）")


def main() -> None:
    demo_complexity_scaling()
    demo_hashability()
    demo_list_head_vs_tail()


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行：

```powershell
python .\demos\M02\L03\lookup_benchmark.py
```

**预期终端输出**（不同电脑的绝对毫秒数会有波动，但**倍率与趋势**高度一致）：

```text
====================================================================
【实验 1】黑名单查找性能实测：list (O(n)) vs set / dict (O(1))
====================================================================

数据规模 N =  10,000 条 | 连续查找 1,000 次：
  - list 查找耗时：   75.968 ms  (平均每次   75.97 us)
  - set  查找耗时：    0.154 ms  (平均每次    0.15 us)
  - dict 查找耗时：    0.107 ms  (平均每次    0.11 us)
  >>> set 相对 list 提速约：493.9 倍！

数据规模 N = 100,000 条 | 连续查找 1,000 次：
  - list 查找耗时：  808.157 ms  (平均每次  808.16 us)
  - set  查找耗时：    0.136 ms  (平均每次    0.14 us)
  - dict 查找耗时：    0.154 ms  (平均每次    0.15 us)
  >>> set 相对 list 提速约：5,959.9 倍！

【规模放大 10 倍（1 万 -> 10 万）的耗时变化趋势】
  - list 耗时增长倍数：10.6 倍  <-- 近似 10 倍，典型的 O(n) 线性增长！
  - set  耗时增长倍数：0.9 倍  <-- 几乎不变，典型的 O(1) 常数级查找！

====================================================================
【实验 2】可哈希性（Hashable）揭秘：哪些对象能当 dict 的 Key？
====================================================================
  hash(42              ) = 42
  hash('order_1001'    ) = -5326247993024514212
  hash((39.9, 116.4)   ) = -9068259272965909414

  用 tuple 当 Key 查询结果：北京一号仓
  用 list  当 Key 报错：TypeError: unhashable type: 'list'
  原理：list 放进字典后若被 append 修改，其指纹会变化，哈希表将永远找不到它！

====================================================================
【实验 3】list 尾部 append (O(1)) vs 头部 insert(0) (O(n)) 对比
====================================================================
  连续插入 30,000 次：
  - 尾部 append()    耗时：   0.997 ms  (均摊 O(1))
  - 头部 insert(0)   耗时：  68.457 ms  (每次 O(n)，总计 O(n^2))
  >>> 头部插入慢了约：68.6 倍！（需要两端高效进出请用 collections.deque）
```

> **代码细节顺手科普**：
> 1. **`time.perf_counter()`**：Python 标准库里精度最高的单调计时器，专门用于做代码耗时基准测试（不要用 `time.time()` 测微秒级耗时，因为它可能受系统校时影响）。
> 2. **f-string 格式化与统计小技巧**：`f"user_{i:06d}"` 表示把整数 `i` 格式化为 **6 位宽、不足前补零**（如 `user_000042`）；`{obj!r}` 表示按对象的程序员可读形式打印（字符串会带引号）；`sum(1 for uid in queries if uid in blacklist_list)` 是把生成器表达式直接交给 `sum()`，每命中一次就累加 `1`，省内存且写法精炼。
> 3. **为什么注释里出现了 `# type: ignore[...]`？** 这是写给后续 `M02-L07` 会用到的静态类型检查工具（`mypy`）看的标记，意思是“这一行我是**故意**写错用来演示异常的，请不要报红线”；Python 解释器运行时会直接忽略所有 `#` 注释，删掉它不影响脚本执行。
> 4. **为什么每次运行 `hash('order_1001')` 算出的数字都不一样？** 这是 Python 内置的**哈希随机化（Hash Randomization）**安全特性——每次启动 Python 进程都会随机加一把“盐”，防止黑客发起 **HashDoS 攻击（恶意构造大量哈希冲突键，把服务器字典查找拖慢成线性扫描的拒绝服务攻击）**。但在**同一个进程生命周期内**，同一字符串的哈希值永远恒定！
> 5. **不同 Python 版本的报错措辞小差异**：Python 3.12 下用列表当 Key 会报 `TypeError: unhashable type: 'list'`；如果你本机装的是 Python 3.13/3.14+，会看到更友好的提示 `TypeError: cannot use 'list' as a dict key (unhashable type: 'list')`，本质完全一致。
> 6. **`collections.deque`（双端队列，Double-Ended Queue）**：如果你的业务需要频繁在队列头部弹出（`popleft()`）或头部插入（`appendleft()`），不要用 `list.pop(0)` / `list.insert(0)`，请用标准库的 `from collections import deque`，两端操作都是 $O(1)$。

---

## 5. 核心难点二：浅拷贝（Shallow Copy）vs 深拷贝（Deep Copy）（L2）

### 5.1 为什么 `.copy()` 还是会把原数据改坏？

还记得 `M02-L01` 的核心心法吗？**Python 的容器里装的不是对象本体，而是指向对象的“引用（便利贴）”！**

看下面这张内存结构对比图，一秒就能彻底理解“直接赋值”“浅拷贝”“深拷贝”三种操作的本质区别：

```mermaid
flowchart TD
    subgraph A["1. 直接赋值：order_a = template"]
        TA["template"] --> D1["外层 dict 对象"]
        OA["order_a"] --> D1
        D1 --> L1["内层 items 列表"]
    end

    subgraph B["2. 浅拷贝：order_b = template.copy()"]
        TB["template"] --> D2["原外层 dict"]
        OB["order_b"] --> D3["新外层 dict"]
        D2 --> L2["同一个内层 items 列表!"]
        D3 --> L2
    end

    subgraph C["3. 深拷贝：order_c = copy.deepcopy(template)"]
        TC["template"] --> D4["原外层 dict"]
        OC["order_c"] --> D5["新外层 dict"]
        D4 --> L3["原内层 items 列表"]
        D5 --> L4["全新克隆的 items 列表"]
    end
```

- **直接赋值（`b = a`）**：零拷贝。只是在同一个对象上多贴了一张便利贴。
- **浅拷贝（Shallow Copy，`a.copy()`、`a[:]`、`list(a)`、`dict(a)`、`copy.copy(a)`）**：**只克隆最外层容器**，但里面每个槽位装的“内层引用”原封不动地照抄过来！
  - 如果容器里装的都是**不可变对象**（如 `["a", "b", "c"]`、`{"port": 8000}`），浅拷贝完全够用且性能最高；
  - 一旦容器里**嵌套了可变对象**（如字典里套列表、列表里套字典），浅拷贝就会“外层断联、内层藕断丝连”——改新对象的内层列表，原对象跟着惨遭污染！
- **深拷贝（Deep Copy，`copy.deepcopy(a)`）**：递归钻进每一层，把外层和所有嵌套的可变对象**全部重新克隆一份**，彻底断绝血缘关系（注意：哪怕外层是不可变的 `tuple`，只要它内部嵌套了可变 `list`，`copy.deepcopy()` 也会贴心地连同里面的 `list` 一起克隆）。
  - **为什么 Python 不把 `.copy()` 默认做成深拷贝？** 因为递归克隆非常消耗 CPU 和内存（如果对象图很大甚至有循环引用，开销极大），所以工程上默认给轻量的浅拷贝，只有当你**确实需要修改嵌套副本**时，才显式调用 `copy.deepcopy()`。

### 5.2 动手跑通 Demo 3：浅拷贝事故复现与 `[[0] * 3] * 3` 陷阱

完整代码已落地在 `demos/M02/L03/shallow_vs_deep_copy.py`：

```python
"""
M02-L03 L2 Demo 3: 浅拷贝（Shallow Copy）串改事故复现 vs 深拷贝（Deep Copy）

运行方式（在工作区根目录执行）:
    python demos/M02/L03/shallow_vs_deep_copy.py

学习目标:
1. 通过 id() 内存地址铁证，区分“直接赋值”“浅拷贝”“深拷贝”三者的本质区别。
2. 亲眼看到嵌套结构中 .copy() 引发的“隐蔽串改”线上事故。
3. 认清 [[0] * 3] * 3 这一经典二维列表初始化陷阱及其正确写法。
"""

from __future__ import annotations

import copy


def create_default_order_template() -> dict[str, object]:
    """构造一个嵌套结构的默认订单模板（外层 dict，内层包含 list）。"""
    return {
        "currency": "CNY",
        "items": ["标准包装盒"],
        "meta": {"channel": "web"},
    }


def demo_assignment_vs_shallow_vs_deep() -> None:
    """实验 1：对比直接赋值、浅拷贝、深拷贝在嵌套容器下的表现。"""
    print("=" * 68)
    print("【实验 1】订单模板复制事故：直接赋值 vs 浅拷贝 vs 深拷贝")
    print("=" * 68)

    # --- 场景 A：直接赋值（只是多贴了一张便利贴） ---
    template_a = create_default_order_template()
    order_a = template_a
    order_a["currency"] = "USD"
    print("\n[场景 A] 直接赋值 (order_a = template_a)")
    print(f"  外层对象是否同一个？ {order_a is template_a}  (id: {id(order_a)} == {id(template_a)})")
    print(f"  改 order_a['currency'] 后，原模板也被改了：{template_a['currency']}")

    # --- 场景 B：浅拷贝（外层新建，但内层 list/dict 仍共享同一份引用！） ---
    template_b = create_default_order_template()
    order_b = template_b.copy()  # 等价于 copy.copy(template_b)

    # 改外层不可变字段：互不影响
    order_b["currency"] = "USD"
    # 改内层可变 list：灾难发生！
    order_b["items"].append("iPhone 16")  # type: ignore[attr-defined]
    order_b["meta"]["channel"] = "mobile"  # type: ignore[index]

    print("\n[场景 B] 浅拷贝 (order_b = template_b.copy())")
    print(f"  外层 dict 是否同一个？ {order_b is template_b}  (外层已独立)")
    print(f"  内层 items 是否同一个？{order_b['items'] is template_b['items']}  <-- 警告：内层仍共享！")
    print(f"  内层 meta  是否同一个？{order_b['meta'] is template_b['meta']}  <-- 警告：内层仍共享！")
    print(f"  原模板 currency（未受影响）：{template_b['currency']}")
    print(f"  原模板 items   （惨遭污染）：{template_b['items']}")
    print(f"  原模板 meta    （惨遭污染）：{template_b['meta']}")
    assert "iPhone 16" in template_b["items"]  # type: ignore[operator]

    # --- 场景 C：深拷贝（外层 + 所有嵌套内层递归彻底克隆） ---
    template_c = create_default_order_template()
    order_c = copy.deepcopy(template_c)

    order_c["currency"] = "USD"
    order_c["items"].append("iPhone 16")  # type: ignore[attr-defined]
    order_c["meta"]["channel"] = "mobile"  # type: ignore[index]

    print("\n[场景 C] 深拷贝 (order_c = copy.deepcopy(template_c))")
    print(f"  外层 dict 是否同一个？ {order_c is template_c}")
    print(f"  内层 items 是否同一个？{order_c['items'] is template_c['items']}")
    print(f"  内层 meta  是否同一个？{order_c['meta'] is template_c['meta']}")
    print(f"  原模板完好无损：{template_c}")
    print(f"  新订单独立变更：{order_c}")
    assert template_c["items"] == ["标准包装盒"]
    assert template_c["meta"] == {"channel": "web"}


def demo_nested_list_multiply_trap() -> None:
    """实验 2：经典踩坑 [[0] * 3] * 3 —— 乘号复制的是内层列表的引用！"""
    print("\n" + "=" * 68)
    print("【实验 2】二维列表乘法陷阱：[[0] * 3] * 3 vs 列表推导式")
    print("=" * 68)

    # 错误写法：把同一个 [0, 0, 0] 的引用复制了 3 次
    bad_board = [[0] * 3] * 3
    bad_board[0][0] = 1
    print("\n[错误写法] bad_board = [[0] * 3] * 3，仅修改 bad_board[0][0] = 1：")
    for idx, row in enumerate(bad_board):
        print(f"  第 {idx} 行：{row}  (id={id(row)})")
    print("  >>> 3 行全变了！因为 3 个槽位指向内存里的同一个列表！")
    assert bad_board[0] is bad_board[1] is bad_board[2]

    # 正确写法：用列表推导式每次循环都新建一个独立列表
    good_board = [[0] * 3 for _ in range(3)]
    good_board[0][0] = 1
    print("\n[正确写法] good_board = [[0] * 3 for _ in range(3)]，修改 good_board[0][0] = 1：")
    for idx, row in enumerate(good_board):
        print(f"  第 {idx} 行：{row}  (id={id(row)})")
    print("  >>> 3 行内存地址各不相同，只有第 0 行第 0 列被修改！")
    assert good_board == [[1, 0, 0], [0, 0, 0], [0, 0, 0]]


def main() -> None:
    demo_assignment_vs_shallow_vs_deep()
    demo_nested_list_multiply_trap()


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行：

```powershell
python .\demos\M02\L03\shallow_vs_deep_copy.py
```

**预期终端输出**（`id` 内存地址每次运行都会不同，重点观察是否相等）：

```text
====================================================================
【实验 1】订单模板复制事故：直接赋值 vs 浅拷贝 vs 深拷贝
====================================================================

[场景 A] 直接赋值 (order_a = template_a)
  外层对象是否同一个？ True  (id: 2305135394048 == 2305135394048)
  改 order_a['currency'] 后，原模板也被改了：USD

[场景 B] 浅拷贝 (order_b = template_b.copy())
  外层 dict 是否同一个？ False  (外层已独立)
  内层 items 是否同一个？True  <-- 警告：内层仍共享！
  内层 meta  是否同一个？True  <-- 警告：内层仍共享！
  原模板 currency（未受影响）：CNY
  原模板 items   （惨遭污染）：['标准包装盒', 'iPhone 16']
  原模板 meta    （惨遭污染）：{'channel': 'mobile'}

[场景 C] 深拷贝 (order_c = copy.deepcopy(template_c))
  外层 dict 是否同一个？ False
  内层 items 是否同一个？False
  内层 meta  是否同一个？False
  原模板完好无损：{'currency': 'CNY', 'items': ['标准包装盒'], 'meta': {'channel': 'web'}}
  新订单独立变更：{'currency': 'USD', 'items': ['标准包装盒', 'iPhone 16'], 'meta': {'channel': 'mobile'}}

====================================================================
【实验 2】二维列表乘法陷阱：[[0] * 3] * 3 vs 列表推导式
====================================================================

[错误写法] bad_board = [[0] * 3] * 3，仅修改 bad_board[0][0] = 1：
  第 0 行：[1, 0, 0]  (id=2305135383808)
  第 1 行：[1, 0, 0]  (id=2305135383808)
  第 2 行：[1, 0, 0]  (id=2305135383808)
  >>> 3 行全变了！因为 3 个槽位指向内存里的同一个列表！

[正确写法] good_board = [[0] * 3 for _ in range(3)]，修改 good_board[0][0] = 1：
  第 0 行：[1, 0, 0]  (id=2305135366016)
  第 1 行：[0, 0, 0]  (id=2305135315520)
  第 2 行：[0, 0, 0]  (id=2305135364736)
  >>> 3 行内存地址各不相同，只有第 0 行第 0 列被修改！
```

---

## 6. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型报错 / 异常现象 | 根本原因 | 正确排查与修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | `KeyError: 'email'` | 直接用 `d['email']` 读取了字典里不存在的键。 | 改用 `d.get('email')` 或 `d.get('email', '未填写')`；如果业务上必须存在，先用 `if 'email' not in d:` 卫语句拦截。 |
| **坑 2** | `TypeError: unhashable type: 'list'`（或 `dict` / `set`） | 试图把可变对象（或内部含可变对象的元组）当作 `dict` 的 Key 或塞进 `set`。 | 若想把一组数据当成 Key（例如坐标或复合键），先转换成不可变元组 `tuple(coords)`；若想把集合放进集合，改用**不可变集合 `frozenset`（创建后不能增删元素的只读集合）**。 |
| **坑 3** | `RuntimeError: dictionary changed size during iteration` | 在 `for k in my_dict:` 循环体内直接 `del my_dict[k]` 或新增了键，导致哈希表结构变化。 | 改用字典推导式 `{k: v for k, v in my_dict.items() if ...}` 生成新字典，或者遍历键快照 `for k in list(my_dict):`。 |
| **坑 4** | `list.sort()` 后变量变成了 `None`（例如 `res = nums.sort()`） | `list.sort()` 是**原地排序**，返回值永远是 `None`！ | 要原地排就直接写 `nums.sort()`（不赋值）；要保留原列表并拿新列表，用内置函数 `res = sorted(nums)`。 |
| **坑 5** | 每次运行 `print(my_set)` 打印顺序都不一样 | `set` 本质无序，且 Python 启用了哈希随机化，不同进程间元素在哈希桶里的排布顺序不同。 | 切勿依赖 `set` 的遍历顺序写业务逻辑或写测试断言！展示给用户或需要稳定顺序时，用 `sorted(my_set)` 转为有序列表。 |
| **坑 6** | Windows PowerShell 中运行 `python -c "d = {'a': 1}; print(d['a'])"` 报错 | PowerShell 对双引号内的 `$` 或复杂引号嵌套有自己的解析规则，容易吃掉引号。 | 在 PowerShell 里执行单行 `python -c` 时，**外层用双引号、内层字符串尽量用单引号**；如果表达式较复杂，直接写成 `.py` 文件运行最稳妥。 |

---

## 7. 分层练习与自测验收（DoD）

### 7.1 基础巩固题（检验核心概念与动手能力）

#### 题 1：容器选型速答（在脑海或草稿本上先选出唯一最佳容器，再核对答案）
请为以下 4 个后端业务场景，分别从 `list` / `tuple` / `dict` / `set` 中选出最合适的一个，并说明 1 句理由：
1. 存放一次 HTTP 请求中，用户上传的 5 张商品图片 URL（必须保持用户拖拽排好的展示顺序，且允许用户后续调整或追加）；
2. 存放 50 万个恶意刷单 IP，网关收到每个请求都要在 1 毫秒内判断该 IP 是否被封禁；
3. 存放商品 **SKU（最小存货单位/商品唯一编码）**到库存数量的映射关系（例如 `"SKU-001" -> 42`），频繁按 SKU 查库存；
4. 存放中国各省会城市的 `(纬度, 经度)` 坐标，并打算把这个坐标作为字典的 Key 来缓存天气数据。

#### 题 2：PowerShell 单行验证——预测输出再实测
先不要运行，**用大脑推演**下面这行命令会打印什么，再在 Windows PowerShell 中运行验证：
```powershell
python -c "a = (1, [2, 3]); a[1].append(4); print(a, type((1)), type((1,)), type({}))"
```

#### 题 3：用字典 + 推导式统计日志接口 Top 错误
给定一段模拟后端接口日志（每条为 `(接口路径, HTTP状态码)` 元组）：
```python
logs = [
    ("/api/orders", 200),
    ("/api/login", 401),
    ("/api/orders", 500),
    ("/api/pay", 500),
    ("/api/orders", 500),
    ("/api/login", 200),
    ("/api/pay", 400),
]
```
请编写一小段代码完成两件事：
1. 用**集合推导式**提取出所有出现过 `>= 400` 异常状态码的接口路径（自动去重）；
2. 用**字典**统计每个异常接口各自报错的总次数（期望结果：`{'/api/login': 1, '/api/orders': 2, '/api/pay': 2}`）。

---

### 7.2 进阶思考 / 实战题（贴近真实后端工程）

#### 题 4：找出隐藏的 $O(n^2)$ 性能炸弹并优化为 $O(n)$
某位新人写了下面这段“找出两个 5 万条订单列表中的重复订单号”的代码，本地 10 条测试通过，上线后把接口拖垮到 20 秒超时：
```python
def find_duplicate_orders_slow(orders_a: list[str], orders_b: list[str]) -> list[str]:
    duplicates = []
    for order_id in orders_a:
        if order_id in orders_b and order_id not in duplicates:
            duplicates.append(order_id)
    return duplicates
```
1. 请分析这段代码的时间复杂度为什么是 $O(n^2)$？
2. 请用本节学到的容器知识将其改写为 $O(n)$ 级别（提示：几行代码即可解决，且支持按需保持结果有序或去重）。

#### 题 5：浅拷贝排雷实战
假设后端有一个全局默认用户权限配置：
```python
DEFAULT_PERMS = {
    "role": "member",
    "scopes": ["read:profile", "read:orders"],
}
```
某同事为了给新注册用户初始化权限，写了 `user_perms = DEFAULT_PERMS.copy()`，随后在管理员审批逻辑中执行了 `user_perms["scopes"].append("write:orders")`。
1. 这段代码会引发什么严重的安全越权事故？
2. 除了使用 `copy.deepcopy(DEFAULT_PERMS)`，你还能想到另一种**连 `copy` 模块都不需要导入**的更干净的工程写法吗？（提示：把默认模板改成工厂函数，或者把不变列表改成 `tuple`！）

---

### 7.3 参考答案（先动手思考，再展开核对）

<details>
<summary>点击展开：基础巩固题与进阶实战题参考答案</summary>

#### 题 1 参考答案
1. **`list`**：需要保持顺序、且支持后续增删与调整顺序。
2. **`set`**：50 万条数据的成员存在性检查必须用哈希表 $O(1)$，绝不能用 `list` 的 $O(n)$。
3. **`dict`**：典型的键值映射场景，按 SKU 查询和更新库存均为 $O(1)$。
4. **`tuple`**：经纬度是固定成对结构，且只有不可变（可哈希）的 `tuple` 才能充当字典的 Key。

#### 题 2 参考答案
预期输出：
```text
(1, [2, 3, 4]) <class 'int'> <class 'tuple'> <class 'dict'>
```
解析：元组 `a` 的槽位 1 绑定的是列表引用，不能重新赋值 `a[1] = ...`，但列表对象本身是可变的，所以 `.append(4)` 成功修改了内层列表；`(1)` 没逗号是 `int`，`(1,)` 是 `tuple`，`{}` 是 `dict`。

#### 题 3 参考答案
```python
logs = [
    ("/api/orders", 200),
    ("/api/login", 401),
    ("/api/orders", 500),
    ("/api/pay", 500),
    ("/api/orders", 500),
    ("/api/login", 200),
    ("/api/pay", 400),
]

# 1. 集合推导式提取所有报过错的去重接口
error_endpoints = {path for path, code in logs if code >= 400}

# 2. 字典安全计数
error_counts: dict[str, int] = {}
for path, code in logs:
    if code >= 400:
        error_counts[path] = error_counts.get(path, 0) + 1

print("异常接口集合：", sorted(error_endpoints))
print("异常次数统计：", error_counts)
```

#### 题 4 参考答案
1. **原因分析**：外层 `for` 循环遍历 `orders_a`（$n$ 次），每次循环内部执行 `order_id in orders_b`（在 `list` 里线性查找，$O(n)$），外加 `order_id not in duplicates`（又是一次列表查找）。总体计算量高达 $n \times n = O(n^2)$，5 万条数据最坏需要比对 25 亿次！
2. **$O(n)$ 优雅解法**（利用集合交集）：
```python
def find_duplicate_orders_fast(orders_a: list[str], orders_b: list[str]) -> list[str]:
    # 转为 set 耗时 O(n)，求交集耗时 O(min(len(a), len(b)))，总计 O(n)！
    return sorted(set(orders_a) & set(orders_b))
```
> 如果需要**保留在 `orders_a` 中首次出现的原始顺序**，可以把 `orders_b` 转成 `set_b = set(orders_b)`，再配合一个 `seen: set[str] = set()` 边遍历边 $O(1)$ 去重。

#### 题 5 参考答案
1. **严重越权事故**：`DEFAULT_PERMS.copy()` 是浅拷贝，`user_perms["scopes"]` 与全局 `DEFAULT_PERMS["scopes"]` 指向内存里的同一个列表！给这一个用户追加 `"write:orders"` 后，**全局默认模板被永久污染**，此后所有新注册的普通用户全都会自动获得 `"write:orders"` 写权限！
2. **更干净的工程写法（推荐）**：
   - **写法 A（工厂函数）**：不要把可变字典写成全局常量，而是写一个 `def make_default_perms() -> dict[str, object]: return {"role": "member", "scopes": ["read:profile", "read:orders"]}`，每次调用都返回全新对象（类似本节 Demo 3 的做法）；
   - **写法 B（不可变模板）**：把 `"scopes"` 存成不可变元组 `("read:profile", "read:orders")`，需要修改时显式创建新列表 `list(DEFAULT_PERMS["scopes"])`。

</details>

---

### 7.4 本节自测验收清单（DoD）

完成以下全部勾选，即可自信进入下一单元 `M02-L04（函数与作用域：模块化思维的起点）`：

- [ ] 在本地 Windows 11 PowerShell 中亲手跑通了 `containers_and_comprehensions.py`、`lookup_benchmark.py`、`shallow_vs_deep_copy.py` 三个脚本，亲眼看到了 10 万条数据下 `set` 相对 `list` 上千倍的速度差距。
- [ ] 能不查资料说出 `(42,)` 与 `set()` 的写法原因，以及 `list.sort()` 和 `sorted()` 的核心区别。
- [ ] 能用大白话向他人解释：**为什么字典的 Key 必须是不可变（可哈希）对象？**
- [ ] 能画出 `b = a`、`b = a.copy()`、`b = copy.deepcopy(a)` 在嵌套字典下的内存指向区别，并避开 `[[0] * 3] * 3` 陷阱。
- [ ] 独立完成了第 7 节的全部基础题与进阶题，并能敏锐嗅出代码里隐藏的 `for` 套 `in my_list`（$O(n^2)$）性能炸弹。
