# M03-L05｜并发模型实战：多线程 vs 多进程与竞态条件（+ 交付项目 1 最终版）

> **所属阶段**：M03 Python 进阶特性与运行时底层原理（第 5 / 6 单元｜**`L3 困难` + 项目 1 最终版收官**）  
> **前置依赖**：`M03-L01`（流式管道）、`M03-L03`（`with` 锁自动释放）、`M03-L04`（CPython 内存模型与 GIL 真相）  
> **适用环境**：Windows 11 + PowerShell + Conda（Python 3.12+）+ VS Code  
> **配套文件**：
> - `demos/M03/L05/race_condition_bank.py`（L3 Demo 1：10 线程无锁存款 50,000 元蒸发 **44,997 元**事故复现 + `threading.Lock` 零误差修复 + 多进程内存隔离对比）
> - `demos/M03/L05/thread_vs_process_bench.py`（L3 Demo 2：CPU 密集 vs I/O 密集三维选型基准测试——串行 vs `ThreadPoolExecutor` vs `ProcessPoolExecutor`）
> - **`projects/p1_log_inspector/`**（**项目 1 最终版 v1.0.0**：新增 `parallel.py` 字节分片并行引擎 + `cli.py --workers` + `benchmark.py` 单核 vs 多核基准测试 + `tests/test_parallel.py`）

---

## 0. 本节学习导航与知识点难度分析

上一节（`M03-L04`）我们亲手用实测数据揭穿了 GIL 的真相：多线程无法加速纯 Python 的 CPU 计算，但对 I/O 阻塞任务依然能近 4 倍提速。

今天我们将把底层原理转化为**直接能写进生产代码的并发工程实战能力**，并完成你在本课程里的第一个**工业级毕业项目——`P1-log-inspector` 最终版 v1.0.0**（102 MB / 178 万行访问日志：单核流式峰值内存仅 **3.39 MB**，开启 `--workers 4` 多进程字节分片耗时从 **7.06 s** 暴降至 **2.09 s**，实测多核加速 **3.38x**！）。

在敲第一行代码前，先用两句大白话区分最容易混用的 4 个核心词：
- **进程（Process）**：操作系统分配**独立内存空间与资源**的基本单位（类比：**一栋独立办公楼**——A 大楼停电或改内部文件，绝不影响 B 大楼，而且每栋 Python 大楼拥有自己专属的 GIL！）。
- **线程（Thread）**：寄生在同一个进程内部、**共享同一份堆内存**的执行流（类比：**同一栋大楼里一起干活的多个员工**——启动极轻量、沟通共享文件极快，但两个人同时改同一张 Excel 表格就会互相覆盖打架！）。
- **并发（Concurrency）vs 并行（Parallelism）**：**并发**是“1 个厨师轮流照看 4 口锅（微观交替推进，宏观同时处理）”；**并行**是“4 个厨师同时炒 4 口锅（同一物理微秒真正在多个 CPU 核心上同时运算）”。

### 0.1 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 进程 vs 线程的 OS 级开销与内存隔离 | `L2` | 以为在多进程里改了全局变量 `COUNT += 1`，主进程就能看到（错！进程内存完全隔离，必须通过返回值或队列做**进程间通信 IPC**）。 |
| `concurrent.futures` 线程池 / 进程池 | `L2` | 习惯手动 `for` 循环创建几百个裸 `Thread` 对象，不知道开太多线程会把内存和 CPU 上下文切换拖垮；工业界标准是用**线程池/进程池（Pool，复用固定数量的工作线程/进程，配合 `with` 自动回收）**。 |
| Windows 下多进程 `spawn` 模式与 `if __name__ == "__main__":` 铁律 | `L2` | 在 Linux 教程里抄了一段没写 `if __name__ == "__main__":` 的多进程代码，拿到 Windows 11 一运行直接报 `RuntimeError: An attempt has been made to start a new process before the current process has finished its bootstrapping phase` 或无限弹窗死机；或者往进程池里传 `lambda` 报错 `Can't pickle local object`！ |
| **L3 难点 1：竞态条件（Race Condition）与线程锁（Lock）** | `L3` | 错以为“Python 有 GIL 所以多线程不会错账”；不理解看似一行的 `balance += 1` 其实是“读 → 算 → 写”三步非原子操作，中途切换就会丢数据；也不理解加锁粒度过大（把整段无关代码全锁住）会让并发退化成单线程排队。 |
| **L3 难点 2：多进程大文件并行分片（Map-Reduce）** | `L3` | 想到“多进程加速日志分析”时，天真地先在主进程 `readlines()` 把 1 GB 文件切 4 份大列表传给 4 个子进程——结果主进程瞬间 OOM，而且跨进程序列化（`pickle`）4 份大列表比单核直接算还慢 5 倍！正确解法是**只传 `(文件路径, 起始字节, 结束字节)` 三个轻量参数 + 换行符对齐**！ |

### 0.2 本节难点“四段式”Demo 设计卡

| 难点 Demo | 生活类比引入 | 最小可运行脚本 | 预期核心观测现象 | 揭示的底层原理 |
| :--- | :--- | :--- | :--- | :--- |
| **Demo 1（核心 L3）：多线程竞态错账复现与 `Lock` 修复** | **没有挂锁的公共黑板账本**：会计 A 和会计 B 同时瞄了一眼黑板上写着 `100`，各自在草稿纸上加 `1` 算出 `101`，然后 A 写上 `101`，B 也擦掉写上 `101`——明明存了两笔钱，黑板上只多了 `1` 块！挂一把**互斥锁**，谁先拿到钥匙改完擦好再交钥匙，一分钱都不会丢！ | `demos/M03/L05/race_condition_bank.py` | 10 线程无锁各存 5,000 次（应为 `50,000 元`），实际只剩 **`~5,000 元`（蒸发 4 万多元！）**；加 `with self._lock:` 后精准等于 **`50,000 元`**；实验 3 验证子进程改全局变量父进程纹丝不动。 | GIL 保护解释器内部结构，但**不保证业务“读-改-写”的原子性**；临界区必须用 `with lock:` 护航；进程间内存天然隔离。 |
| **Demo 2（核心 L3）：CPU 密集 vs I/O 密集三维选型基准** | **搬砖（体力活）vs 等快递（等待活）**：搬 8 堆砖靠雇 4 个独立壮汉（多进程）才能真正快起来；等 16 个外卖只需 1 个屋子里 4 个轻便客服（线程池）轮流盯电话，专门建 4 栋新大楼（Windows `spawn` 多进程）光盖楼的冷启动时间就亏了！ | `demos/M03/L05/thread_vs_process_bench.py` | CPU 密集素数统计：串行 `1.67s` vs 线程池 `1.76s (0.95x)` vs **进程池 `0.66s (2.53x)`**；I/O 密集等待：串行 `2.41s` vs **线程池 `0.61s (3.97x)`** vs 进程池 `0.74s (3.25x)`。 | `concurrent.futures` 统一池化抽象；量化实证“CPU 密集选多进程，I/O 密集选多线程/协程”的工程铁律。 |
| **项目 1 最终版（v1.0.0）：多进程字节分片加速引擎** | **4 个质检员各领一卷书的页码区间**：总管绝不把 10 万页书复印 4 份搬给大家，而是拿铅笔按页码切出 4 段（微调到自然段末尾绝不撕破一句话），4 个人各自就地统计完只交回一张 1 页纸的汇总表，总管 1 秒合卷！ | `projects/p1_log_inspector/`（`parallel.py` + `benchmark.py` + `test_parallel.py`） | 102 MB（178 万行）日志：单核流式 **`7.06 s`（峰值内存仅 `3.39 MB < 50 MB`）** vs 4 进程分片 **`2.09 s`（真实加速 `3.38x`）**，单核与多核统计结果 **100% 精确一致**！ | 字节偏移分片 + `\n` 换行符对齐；Map-Reduce 架构极小化 IPC 通信量；自动小文件单核回退策略。 |

### 0.3 本节学完后你能做到什么（DoD 验收目标）
1. **看穿并消灭竞态条件**：能用实测复现多线程错账，熟练使用 `with threading.Lock():` 保护临界区，并知道交叉加锁为何会导致死锁及如何预防。
2. **牢记 Windows 多进程 `spawn` 铁律**：清楚解释为何 Windows 必须写 `if __name__ == "__main__":` 且子进程任务函数必须位于模块顶层可 `pickle`。
3. **独立验收项目 1（P1）最终版 v1.0.0**：成功运行 `projects/p1_log_inspector/benchmark.py` 并输出本机单核 vs 多核基准数据，全部 30 条测试绿灯通过！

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

## 2. 竞态条件（Race Condition）、线程锁与进程隔离（L3）

### 2.1 为什么有 GIL 还是会发生多线程错账？（零黑盒拆解）

先记住 4 个并发编程必背术语：
1. **竞态条件（Race Condition）**：多个线程同时读写同一份共享数据，最终结果居然取决于操作系统“碰巧先调度谁、在哪个微秒打断谁”的随机运气——这就是线上最难复现、最致命的并发 Bug！
2. **原子操作（Atomic Operation）**：不可被中途打断的一步到底操作（要么全做成，要么全没做）。而 `current = self.balance; self.balance = current + 1`（甚至 `self.balance += 1`）是**非原子的“读-改-写”三步曲**！
3. **临界区（Critical Section）**：代码中访问并修改共享可变数据的那几行危险区域。
4. **互斥锁（Mutex / `threading.Lock`）**：挂在临界区门口的一把独享钥匙——配合上一节的 **`with self._lock:`**，进门自动上锁 `acquire()`、出门（哪怕中途报错！）100% 自动解锁 `release()`！

```mermaid
sequenceDiagram
    participant T1 as 线程 1（存 1 元）
    participant Mem as 共享内存 balance
    participant T2 as 线程 2（存 1 元）

    Note over Mem: 初始 balance = 100
    T1->>Mem: ① 读取 balance -> 拿到 100
    Note over T1: 发生线程切换！（尚未写回）
    T2->>Mem: ② 读取 balance -> 也拿到 100！
    T2->>Mem: ③ 写入 100 + 1 = 101
    T1->>Mem: ④ 写入 100 + 1 = 101（覆盖了线程 2 的存款！）
    Note over Mem: 惨案：存了 2 次，余额只变成 101，凭空蒸发 1 元！
```

### 2.2 Demo 1 实战：50,000 元存款蒸发复现、Lock 修复与进程隔离

完整阅读 `demos/M03/L05/race_condition_bank.py`：

```python
# 文件路径：demos/M03/L05/race_condition_bank.py
"""
M03-L05 核心 L3 Demo 1：多线程竞态条件（Race Condition）存款错账复现、Lock 修复与进程内存隔离

实验设计：
  1. 实验 1（无锁错账灾难）：10 个线程同时起跑（Barrier 对齐发令枪），每个线程向同一个银行账户
     循环存入 1 元，共 5,000 次（理论总余额必为 50,000 元）。
     尽管 Python 有 GIL，但“读余额 -> 加 1 -> 写回余额”不是原子操作，中途发生线程切换就会覆盖彼此的更新，
     导致成千上万元凭空蒸发！
  2. 实验 2（threading.Lock 修复）：用 `with self._lock:` 把临界区锁死，同一时刻只允许 1 个线程读写余额，
     10 个线程并发 50,000 次存款后，余额分毫不差严格等于 50,000 元！
  3. 实验 3（进程内存隔离对比）：对比“线程共享同一份堆内存”与“多进程各自拥有独立内存空间”。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L05\\race_condition_bank.py
"""

from __future__ import annotations

import multiprocessing
import threading
import time


def section(title: str) -> None:
    print(f"\n{'=' * 70}")
    print(f" {title}")
    print("=" * 70)


class UnsafeBankAccount:
    """❌ 无锁账户：多线程并发读-改-写必然触发竞态条件（Race Condition）。"""

    def __init__(self, initial_balance: int = 0) -> None:
        self.balance = initial_balance

    def deposit_many(self, times: int, start_barrier: threading.Barrier) -> None:
        start_barrier.wait()  # 所有线程在起跑线齐声出发，最大化制造真实高并发冲突
        for _ in range(times):
            # 经典的“读-改-写（Read-Modify-Write）”非原子三步曲：
            current = self.balance
            # 极短让出 CPU 时间片，把线上高并发偶发的线程切换在本地 100% 稳定复现出来
            time.sleep(0)
            self.balance = current + 1


class SafeBankAccount:
    """✅ 线程安全账户：使用 threading.Lock + with 上下文管理器保护临界区。"""

    def __init__(self, initial_balance: int = 0) -> None:
        self.balance = initial_balance
        self._lock = threading.Lock()

    def deposit_many(self, times: int, start_barrier: threading.Barrier) -> None:
        start_barrier.wait()
        for _ in range(times):
            with self._lock:
                current = self.balance
                time.sleep(0)
                self.balance = current + 1


def demo_race_condition_vs_lock() -> None:
    thread_count = 10
    deposits_per_thread = 5_000
    expected_balance = thread_count * deposits_per_thread  # 50,000 元

    section("实验 1（事故复现）：10 线程无锁并发存款 —— 尽管有 GIL，资金依然大量蒸发！")
    unsafe_acc = UnsafeBankAccount(0)
    barrier_1 = threading.Barrier(thread_count)
    t0 = time.perf_counter()
    threads = [
        threading.Thread(target=unsafe_acc.deposit_many, args=(deposits_per_thread, barrier_1))
        for _ in range(thread_count)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    unsafe_sec = time.perf_counter() - t0
    lost = expected_balance - unsafe_acc.balance
    print(f"  理论应有余额: {expected_balance:,} 元（10 线程 × 5,000 次存 1 元）")
    print(f"  无锁实际余额: {unsafe_acc.balance:,} 元（凭空蒸发: {lost:,} 元！耗时 {unsafe_sec:.3f}s）")
    print("  破案结论：GIL 不等于线程安全！非原子的“读-改-写”中途一旦切换线程就会丢失更新！")
    assert unsafe_acc.balance < expected_balance

    section("实验 2（工业修复）：加 threading.Lock 保护临界区 —— 账目分毫不差！")
    safe_acc = SafeBankAccount(0)
    barrier_2 = threading.Barrier(thread_count)
    t0 = time.perf_counter()
    safe_threads = [
        threading.Thread(target=safe_acc.deposit_many, args=(deposits_per_thread, barrier_2))
        for _ in range(thread_count)
    ]
    for t in safe_threads:
        t.start()
    for t in safe_threads:
        t.join()
    safe_sec = time.perf_counter() - t0
    print(f"  理论应有余额: {expected_balance:,} 元")
    print(f"  加锁实际余额: {safe_acc.balance:,} 元（资金偏差: 0 元！耗时 {safe_sec:.3f}s）")
    assert safe_acc.balance == expected_balance


# ==============================================================================
# 实验 3：进程内存隔离演示（必须定义为模块顶层函数，才能被 Windows spawn 子进程导入！）
# ==============================================================================
SHARED_GLOBAL_BALANCE = 10_000


def _child_process_mutate(result_queue: multiprocessing.Queue[int]) -> None:
    """在独立子进程中修改“全局变量”，验证不会影响父进程的内存空间。"""
    global SHARED_GLOBAL_BALANCE
    SHARED_GLOBAL_BALANCE += 99_999
    result_queue.put(SHARED_GLOBAL_BALANCE)


def demo_process_memory_isolation() -> None:
    section("实验 3：进程 vs 线程核心区别 —— 多进程天然内存隔离，互不串改")

    q: multiprocessing.Queue[int] = multiprocessing.Queue()
    proc = multiprocessing.Process(target=_child_process_mutate, args=(q,))
    proc.start()
    proc.join()

    child_seen_balance = q.get()
    print(f"  子进程里修改后的全局余额: {child_seen_balance:,} 元")
    print(f"  父进程里看到的全局余额:   {SHARED_GLOBAL_BALANCE:,} 元 <-- 纹丝未动！进程间内存完全隔离！")
    assert child_seen_balance == 109_999
    assert SHARED_GLOBAL_BALANCE == 10_000


def main() -> None:
    demo_race_condition_vs_lock()
    demo_process_memory_isolation()
    print("\n[OK] Demo 1 全部竞态条件复现、Lock 修复与进程隔离实验通过！")


# Windows 下多进程默认采用 spawn 模式，子进程会重新导入本脚本；
# 必须用 `if __name__ == "__main__":` 护住入口，否则会无限递归创建子进程炸机！
if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 1：

```powershell
python .\demos\M03\L05\race_condition_bank.py
```

**实测预期终端输出**（实验 1 蒸发的具体金额每次运行随机波动，但必定严重短少；实验 2 每次都 100% 精确等于 `50,000 元`！）：

```text
======================================================================
 实验 1（事故复现）：10 线程无锁并发存款 —— 尽管有 GIL，资金依然大量蒸发！
======================================================================
  理论应有余额: 50,000 元（10 线程 × 5,000 次存 1 元）
  无锁实际余额: 5,003 元（凭空蒸发: 44,997 元！耗时 0.057s）
  破案结论：GIL 不等于线程安全！非原子的“读-改-写”中途一旦切换线程就会丢失更新！

======================================================================
 实验 2（工业修复）：加 threading.Lock 保护临界区 —— 账目分毫不差！
======================================================================
  理论应有余额: 50,000 元
  加锁实际余额: 50,000 元（资金偏差: 0 元！耗时 0.185s）

======================================================================
 实验 3：进程 vs 线程核心区别 —— 多进程天然内存隔离，互不串改
======================================================================
  子进程里修改后的全局余额: 109,999 元
  父进程里看到的全局余额:   10,000 元 <-- 纹丝未动！进程间内存完全隔离！

[OK] Demo 1 全部竞态条件复现、Lock 修复与进程隔离实验通过！
```

> **代码细节顺手科普**：
> - **`threading.Barrier(10)`（线程屏障/起跑发令枪）**：让先到的线程在 `wait()` 处原地等候，直到 10 个线程全部就位再同一微秒放行，是并发测试中制造高强度冲突的常用工具。
> - **`multiprocessing.Queue`（进程间通信队列，IPC）**：因为父子进程内存完全隔离，子进程把结果放进操作系统提供的共享管道队列里，父进程再 `q.get()` 取回（传输时 Python 会自动使用 **`pickle`（二进制对象序列化协议）**把对象打包成字节流再拆包还原）。

---

## 3. `concurrent.futures` 池化并发与 Windows `spawn` 铁律（L3 / L2）

### 3.1 为什么 Windows 写多进程必须记住 3 条 `spawn` 铁律？

在 Linux 上，传统多进程常用 `fork` 模式（操作系统瞬间把父进程内存“克隆”一份给子进程）；但在 **Windows 11（以及现代 macOS / Python 3.14 默认趋势）** 上，系统不支持 `fork`，而是采用 **`spawn`（全新孵化）模式**：每起 1 个子进程，操作系统都会启动一个全新的 `python.exe` 解释器，然后**把你的 `.py` 脚本从头到尾重新 `import` 执行一遍**！

这直接衍生出 Windows 11 写多进程必须刻进骨子里的 **3 条铁律**：
1. **铁律 1（入口保护）**：启动进程池的代码**必须**包在 `if __name__ == "__main__":` 里面！否则子进程重新导入脚本时，又会去启动新子进程，触发无限递归弹窗炸机（或直接抛出 `RuntimeError`）！
2. **铁律 2（顶层可序列化）**：传给进程池的任务函数与参数/返回值必须能被 **`pickle` 序列化**——不能传 `lambda`、不能传函数内部嵌套定义的 `def inner()`、不能传打开的文件句柄或数据库连接！
3. **铁律 3（冷启动阈值）**：Windows `spawn` 拉起 4 个 Python 进程大约需要 **150 ~ 400 ms 冷启动时间**——因此几毫秒就能算完的小任务或纯 I/O 等待任务，用多进程反而得不偿失！

### 3.2 Demo 2 实战：CPU 密集 vs I/O 密集三维选型基准测试

完整阅读 `demos/M03/L05/thread_vs_process_bench.py`：

```python
# 文件路径：demos/M03/L05/thread_vs_process_bench.py
"""
M03-L05 核心 L3 Demo 2：CPU 密集 vs I/O 密集 —— 串行 / 线程池 / 进程池 三维选型基准测试

实验设计：
  使用标准库 concurrent.futures（ThreadPoolExecutor 与 ProcessPoolExecutor）：
  1. 场景 A（CPU 密集型：纯 Python 素数区间统计）：
     - 串行（单核）
     - 线程池 ThreadPoolExecutor(4) -> 受 GIL 限制，加速比 ~1.0x
     - 进程池 ProcessPoolExecutor(4) -> 4 个独立 OS 进程绕过 GIL，实现真正多核并行（实测明显提速 ~2.5x+！）
  2. 场景 B（I/O 密集型：16 次模拟网络等待 0.15s）：
     - 串行 -> ~2.40s
     - 线程池 ThreadPoolExecutor(4) -> 等待释放 GIL + 线程启动极轻量 -> ~0.60s（~4x 提速，最优！）
     - 进程池 ProcessPoolExecutor(4) -> Windows spawn 启动 4 个 Python 解释器有冷启动开销，反而略慢于线程池！

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L05\\thread_vs_process_bench.py
"""

from __future__ import annotations

import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor


def section(title: str) -> None:
    print(f"\n{'=' * 72}")
    print(f" {title}")
    print("=" * 72)


# ==============================================================================
# 任务函数必须定义在模块顶层（不能是 lambda 或嵌套函数），否则 Windows spawn 无法 pickle 序列化！
# ==============================================================================
def count_primes_in_range(bounds: tuple[int, int]) -> int:
    """纯 Python CPU 密集任务：统计 [start, end) 区间内的素数个数。"""
    start, end = bounds
    count = 0
    for n in range(max(2, start), end):
        limit = math.isqrt(n)  # 整数平方根（试除法只需查到 sqrt(n) 即可）
        is_prime = True
        for d in range(2, limit + 1):
            if n % d == 0:
                is_prime = False
                break
        if is_prime:
            count += 1
    return count


def simulated_io_request(task_id: int) -> int:
    """模拟阻塞型网络/数据库 I/O 请求（耗时 150 ms）。"""
    time.sleep(0.15)
    return task_id


def benchmark_cpu_bound(workers: int) -> tuple[float, float, float]:
    # 拆成 8 份区间任务（总计统计 2 ~ 640,000 内的所有素数）
    total_upper = 640_000
    chunk_size = total_upper // 8
    tasks = [(i * chunk_size, (i + 1) * chunk_size) for i in range(8)]

    t0 = time.perf_counter()
    serial_total = sum(count_primes_in_range(bounds) for bounds in tasks)
    serial_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        thread_total = sum(pool.map(count_primes_in_range, tasks))
    thread_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        process_total = sum(pool.map(count_primes_in_range, tasks))
    process_sec = time.perf_counter() - t0

    assert serial_total == thread_total == process_total
    print(f"  校验一致：2 ~ {total_upper:,} 区间内共有素数 {serial_total:,} 个")
    return serial_sec, thread_sec, process_sec


def benchmark_io_bound(workers: int) -> tuple[float, float, float]:
    tasks = list(range(16))  # 16 次 0.15s I/O 等待，串行约 2.40s

    t0 = time.perf_counter()
    serial_res = [simulated_io_request(x) for x in tasks]
    serial_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        thread_res = list(pool.map(simulated_io_request, tasks))
    thread_sec = time.perf_counter() - t0

    t0 = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        process_res = list(pool.map(simulated_io_request, tasks))
    process_sec = time.perf_counter() - t0

    assert serial_res == thread_res == process_res
    return serial_sec, thread_sec, process_sec


def print_row(label: str, serial_s: float, thread_s: float, process_s: float) -> None:
    print(
        f"{label:<16} | {serial_s:>8.3f} s (1.00x) | "
        f"{thread_s:>8.3f} s ({serial_s / thread_s:>4.2f}x) | "
        f"{process_s:>8.3f} s ({serial_s / process_s:>4.2f}x)"
    )


def main() -> None:
    workers = min(4, os.cpu_count() or 2)
    print(f"本机逻辑 CPU 核心数: {os.cpu_count()} | 本次并发池大小: {workers} workers")

    section("基准测试 A：CPU 密集型任务（纯 Python 素数计算）")
    cpu_s, cpu_t, cpu_p = benchmark_cpu_bound(workers)

    section("基准测试 B：I/O 密集型任务（16 次 150ms 网络等待）")
    io_s, io_t, io_p = benchmark_io_bound(workers)

    section("并发模型选型实测总览（越快越好）")
    print(f"{'任务类型':<16} | {'串行 (Serial)':^17} | {'线程池 (Thread)':^17} | {'进程池 (Process)':^17}")
    print("-" * 76)
    print_row("CPU 密集计算", cpu_s, cpu_t, cpu_p)
    print_row("I/O 密集等待", io_s, io_t, io_p)
    print("-" * 76)
    print("选型结论：")
    print("  1. CPU 密集计算 -> 首选 ProcessPoolExecutor（多进程绕过 GIL，真正吃满多核！）")
    print("  2. I/O 密集等待 -> 首选 ThreadPoolExecutor 或 asyncio（免去 Windows spawn 进程冷启动开销！）")

    assert cpu_p < cpu_s * 0.75, "预期多进程在 CPU 密集任务上明显快于单核串行"
    assert io_t < io_s * 0.40, "预期多线程在 I/O 密集任务上大幅快于串行"
    print("\n[OK] Demo 2 全部基准测试与断言通过！")


if __name__ == "__main__":
    main()
```

在 PowerShell 中运行 Demo 2：

```powershell
python .\demos\M03\L05\thread_vs_process_bench.py
```

**实测预期终端输出**：

```text
本机逻辑 CPU 核心数: 32 | 本次并发池大小: 4 workers

========================================================================
 基准测试 A：CPU 密集型任务（纯 Python 素数计算）
========================================================================
  校验一致：2 ~ 640,000 区间内共有素数 52,074 个

========================================================================
 基准测试 B：I/O 密集型任务（16 次 150ms 网络等待）
========================================================================

========================================================================
 并发模型选型实测总览（越快越好）
========================================================================
任务类型             |    串行 (Serial)    |   线程池 (Thread)    |   进程池 (Process)  
----------------------------------------------------------------------------
CPU 密集计算         |    1.668 s (1.00x) |    1.759 s (0.95x) |    0.660 s (2.53x)
I/O 密集等待         |    2.406 s (1.00x) |    0.606 s (3.97x) |    0.740 s (3.25x)
----------------------------------------------------------------------------
选型结论：
  1. CPU 密集计算 -> 首选 ProcessPoolExecutor（多进程绕过 GIL，真正吃满多核！）
  2. I/O 密集等待 -> 首选 ThreadPoolExecutor 或 asyncio（免去 Windows spawn 进程冷启动开销！）

[OK] Demo 2 全部基准测试与断言通过！
```

---

## 4. 项目 1 最终版（v1.0.0）：多进程字节分片 Map-Reduce 日志引擎

恭喜你即将完成 **项目 1：`P1-log-inspector`** 的终极形态！让我们看看资深后端如何把“**恒定内存流式**”与“**多进程多核加速**”完美融合：

### 4.1 架构设计：字节偏移分片 + 换行符对齐（Map-Reduce）

我们先拆解这个听起来很高大上的工程名词：**Map-Reduce（映射-归约并行范式：Map 阶段把海量数据拆成互不重叠的独立小块，分给多个 CPU 核心并行计算局部摘要；Reduce 阶段把各核心交回的小摘要合并成最终全局报告）**。

```mermaid
flowchart LR
    File[("100 MB ~ 1 GB 大日志文件")] --> Split["主进程：compute_file_chunks\n二进制 seek + readline 对齐 \\n\n零内存读取，毫秒级切出 4 个字节区间"]
    Split -->|"(path, 0, b1)"| W1["子进程 1（流式 O(1) 内存）\n解析 + 局部聚合 -> 几 KB 摘要"]
    Split -->|"(path, b1, b2)"| W2["子进程 2（流式 O(1) 内存）\n解析 + 局部聚合 -> 几 KB 摘要"]
    Split -->|"(path, b2, b3)"| W3["子进程 3（流式 O(1) 内存）\n解析 + 局部聚合 -> 几 KB 摘要"]
    Split -->|"(path, b3, EOF)"| W4["子进程 4（流式 O(1) 内存）\n解析 + 局部聚合 -> 几 KB 摘要"]
    W1 & W2 & W3 & W4 -->|"仅传回轻量 ChunkPartialResult"| Merge["主进程：merge_partial_results\n无损合并统计 + 等权蓄水池合并"]
    Merge --> Report["输出最终 AnalysisReport\n(Markdown / JSON)"]
```

**为什么要这么设计？**
1. **绝不在主进程把日志行切好塞进进程池**：那样主进程直接爆内存，且 `pickle` 传输百万条对象比单核直接算还慢；
2. **用二进制 `"rb"` + `seek()` + `readline()` 对齐换行符**：`handle.seek(字节偏移)` 可以把文件游标**瞬间跳转到指定字节位置**（完全不用从头读取前面几百 MB！），`handle.tell()` 则返回游标当前的精确字节位置。在文本模式下 `for line in f:` 与 `f.tell()` 混用会报错，且 UTF-8 中文多字节字符会让字节偏移错位；改用二进制模式逐字节推进，保证每一行都归属且仅归属 1 个子进程，**绝不腰斩一行、绝不漏算重算**；
3. **小文件（`< 64 KB`）自动回退单核**：避免处理小日志时白交 Windows `spawn` 冷启动税！

### 4.2 核心新增模块：`projects/p1_log_inspector/src/log_inspector/parallel.py`

完整阅读核心源码 `projects/p1_log_inspector/src/log_inspector/parallel.py`：

```python
# 文件路径：projects/p1_log_inspector/src/log_inspector/parallel.py
"""多进程字节分片并行分析引擎（M03-L05 P1 最终版核心模块）。

架构亮点：
  1. 字节偏移分片 + 换行符对齐（compute_file_chunks）：
     将大日志文件按字节近似均分后，把每个切割点向后微调至最近换行符 '\\n' 之后，
     从数学上保证“每行日志归属且仅归属 1 个分片”，绝不腰斩任何一行、绝不重复统计！
  2. 零对象 IPC 通信：
     每个子进程独立以流式 O(1) 内存扫描自己负责的字节区间，只把几 KB 的聚合摘要
     （ChunkPartialResult）传回主进程合并，绝不通过 pickle 传输海量 LogEntry 对象！
  3. Windows spawn 友好：
     所有子进程入口函数（_analyze_chunk_worker）与返回数据结构均位于模块顶层且可 pickle 序列化。
"""

from __future__ import annotations

import os
import random
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from log_inspector.analyzer import (
    DEFAULT_PERCENTILE_SAMPLE_SIZE,
    _EndpointAccumulator,
    analyze_log_file,
    calculate_percentile,
)
from log_inspector.models import AnalysisReport, EndpointStat, IpErrorStat
from log_inspector.parser import parse_log_line

DEFAULT_MIN_CHUNK_BYTES = 64 * 1024  # 小于 64 KB 的文件走单进程更快（避免 Windows spawn 冷启动开销）


@dataclass(frozen=True, slots=True)
class ChunkPartialResult:
    """单个文件分片在子进程内流式聚合后的轻量摘要（可安全跨进程 pickle 传输）。"""

    total_non_empty: int
    valid_count: int
    malformed_lines: int
    error_count: int
    total_latency_ms: float
    max_latency_ms: float
    status_counts: dict[int, int]
    error_ip_counts: dict[str, int]
    endpoint_stats: dict[str, tuple[int, float, float]]  # endpoint -> (count, total_ms, max_ms)
    latency_sample: list[float]


def compute_file_chunks(
    log_path: Path,
    num_chunks: int,
    *,
    min_chunk_bytes: int = DEFAULT_MIN_CHUNK_BYTES,
) -> list[tuple[int, int]]:
    """
    将文件切分为至多 num_chunks 个按换行符对齐的 [start_byte, end_byte) 字节区间。
    """
    if not log_path.exists():
        raise FileNotFoundError(f"日志文件不存在: {log_path}")
    if num_chunks < 1:
        raise ValueError("workers / num_chunks 必须 >= 1")

    file_size = log_path.stat().st_size
    if file_size == 0:
        return []
    if num_chunks == 1 or file_size < min_chunk_bytes:
        return [(0, file_size)]

    # 以二进制只读模式定位换行符，避免文本模式 seek/tell 冲突与编码偏移误差
    approx_step = max(1, file_size // num_chunks)
    boundaries: list[int] = [0]

    with log_path.open("rb") as handle:
        for idx in range(1, num_chunks):
            target = idx * approx_step
            if target <= boundaries[-1] or target >= file_size:
                continue
            handle.seek(target)
            # 读到当前所在行的行尾 '\n'，把切割点稳稳落在下一行第 1 个字节上
            handle.readline()
            aligned = handle.tell()
            if boundaries[-1] < aligned < file_size:
                boundaries.append(aligned)

    boundaries.append(file_size)
    return [(boundaries[i], boundaries[i + 1]) for i in range(len(boundaries) - 1)]


def _analyze_chunk_worker(
    task: tuple[Path, int, int, int, int | None],
) -> ChunkPartialResult:
    """
    子进程顶层工作函数（Windows spawn 可安全序列化导入）：
    只流式读取 [start_byte, end_byte) 范围内的字节，恒定内存产出局部统计摘要。
    """
    log_path, start_byte, end_byte, chunk_sample_limit, seed = task
    rng = random.Random(seed)

    total_non_empty = 0
    valid_count = 0
    malformed_lines = 0
    error_count = 0
    total_latency_ms = 0.0
    max_latency_ms = 0.0

    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    endpoint_accumulators: dict[str, _EndpointAccumulator] = {}
    latency_reservoir: list[float] = []

    with log_path.open("rb") as handle:
        handle.seek(start_byte)
        pos = start_byte
        while pos < end_byte:
            raw_bytes = handle.readline()
            if not raw_bytes:
                break
            pos += len(raw_bytes)
            raw_line = raw_bytes.decode("utf-8", errors="replace")
            if not raw_line.strip():
                continue

            total_non_empty += 1
            entry = parse_log_line(raw_line)
            if entry is None:
                malformed_lines += 1
                continue

            valid_count += 1
            latency = entry.latency_ms
            total_latency_ms += latency
            if latency > max_latency_ms:
                max_latency_ms = latency

            if valid_count <= chunk_sample_limit:
                latency_reservoir.append(latency)
            else:
                replace_idx = rng.randrange(valid_count)
                if replace_idx < chunk_sample_limit:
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

    return ChunkPartialResult(
        total_non_empty=total_non_empty,
        valid_count=valid_count,
        malformed_lines=malformed_lines,
        error_count=error_count,
        total_latency_ms=total_latency_ms,
        max_latency_ms=max_latency_ms,
        status_counts=dict(status_counter),
        error_ip_counts=dict(error_ip_counter),
        endpoint_stats={
            ep: (acc.count, acc.total_latency_ms, acc.max_latency_ms)
            for ep, acc in endpoint_accumulators.items()
        },
        latency_sample=latency_reservoir,
    )


def merge_partial_results(
    partials: Sequence[ChunkPartialResult],
    *,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
) -> AnalysisReport:
    """将多个子进程的局部统计摘要无损归并（Reduce）为最终的全局 AnalysisReport。"""
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    total_non_empty = sum(p.total_non_empty for p in partials)
    valid_count = sum(p.valid_count for p in partials)
    malformed_lines = sum(p.malformed_lines for p in partials)
    error_count = sum(p.error_count for p in partials)
    total_latency_ms = sum(p.total_latency_ms for p in partials)
    max_latency_ms = max((p.max_latency_ms for p in partials), default=0.0)

    if valid_count == 0:
        return AnalysisReport(
            total_lines=total_non_empty,
            valid_requests=0,
            malformed_lines=malformed_lines,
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

    status_counter: Counter[int] = Counter()
    error_ip_counter: Counter[str] = Counter()
    merged_endpoints: dict[str, _EndpointAccumulator] = {}

    for part in partials:
        status_counter.update(part.status_counts)
        error_ip_counter.update(part.error_ip_counts)
        for ep, (cnt, ep_total, ep_max) in part.endpoint_stats.items():
            acc = merged_endpoints.get(ep)
            if acc is None:
                acc = _EndpointAccumulator()
                merged_endpoints[ep] = acc
            acc.count += cnt
            acc.total_latency_ms += ep_total
            if ep_max > acc.max_latency_ms:
                acc.max_latency_ms = ep_max

    # 合并各分片的延迟蓄水池样本：
    # - 总有效量 <= 上限时保留 100% 精确样本；
    # - 超过上限时按各分片有效请求占比等权抽样合并，保证全局均匀且内存受控。
    rng = random.Random(sample_seed)
    combined_latencies: list[float] = []
    if valid_count <= percentile_sample_size:
        for part in partials:
            combined_latencies.extend(part.latency_sample)
    else:
        for part in partials:
            if not part.latency_sample:
                continue
            quota = max(1, round(percentile_sample_size * (part.valid_count / valid_count)))
            if len(part.latency_sample) <= quota:
                combined_latencies.extend(part.latency_sample)
            else:
                combined_latencies.extend(rng.sample(part.latency_sample, quota))

    combined_latencies.sort()

    avg_latency = round(total_latency_ms / valid_count, 2)
    max_latency = round(max_latency_ms, 2)
    p95 = round(calculate_percentile(combined_latencies, 95.0), 2)
    p99 = round(calculate_percentile(combined_latencies, 99.0), 2)
    error_rate = round((error_count / valid_count) * 100.0, 2)

    endpoint_stats = [
        EndpointStat(
            endpoint=ep,
            count=acc.count,
            avg_latency_ms=round(acc.total_latency_ms / acc.count, 2),
            max_latency_ms=round(acc.max_latency_ms, 2),
        )
        for ep, acc in merged_endpoints.items()
    ]
    endpoint_stats.sort(key=lambda item: (-item.avg_latency_ms, item.endpoint))

    top_error_ips = tuple(
        IpErrorStat(client_ip=ip, error_count=cnt)
        for ip, cnt in sorted(error_ip_counter.items(), key=lambda pair: (-pair[1], pair[0]))[
            :top_n
        ]
    )

    return AnalysisReport(
        total_lines=total_non_empty,
        valid_requests=valid_count,
        malformed_lines=malformed_lines,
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


def analyze_log_file_parallel(
    log_path: Path,
    *,
    workers: int | None = None,
    top_n: int = 5,
    percentile_sample_size: int = DEFAULT_PERCENTILE_SAMPLE_SIZE,
    sample_seed: int | None = 42,
    min_chunk_bytes: int = DEFAULT_MIN_CHUNK_BYTES,
) -> AnalysisReport:
    """
    多进程分片并行分析日志文件（Map-Reduce 架构）：
    - 当 workers == 1 或文件过小（< min_chunk_bytes）时自动回退单进程流式引擎，避免冷启动损耗；
    - 否则按换行符对齐分片，用 ProcessPoolExecutor 打满多核加速解析与聚合。
    """
    resolved_workers = workers if workers is not None else min(4, os.cpu_count() or 2)
    if resolved_workers < 1:
        raise ValueError("workers 必须为正整数")
    if top_n <= 0:
        raise ValueError("top_n 必须为正整数")
    if percentile_sample_size <= 0:
        raise ValueError("percentile_sample_size 必须为正整数")

    chunks = compute_file_chunks(log_path, resolved_workers, min_chunk_bytes=min_chunk_bytes)
    if len(chunks) <= 1:
        return analyze_log_file(
            log_path,
            top_n=top_n,
            percentile_sample_size=percentile_sample_size,
            sample_seed=sample_seed,
        )

    # 给每个分片预留充足且受控的蓄水池容量（小文件 100% 精确，大文件内存仍远低于 50 MB）
    per_chunk_limit = max(1, (percentile_sample_size // len(chunks)) * 2)
    if len(chunks) * per_chunk_limit < percentile_sample_size:
        per_chunk_limit = percentile_sample_size

    tasks = [
        (
            log_path,
            start,
            end,
            per_chunk_limit,
            None if sample_seed is None else sample_seed + idx,
        )
        for idx, (start, end) in enumerate(chunks)
    ]

    with ProcessPoolExecutor(max_workers=len(chunks)) as executor:
        partials = list(executor.map(_analyze_chunk_worker, tasks))

    return merge_partial_results(
        partials,
        top_n=top_n,
        percentile_sample_size=percentile_sample_size,
        sample_seed=sample_seed,
    )
```

### 4.3 运行 P1 最终版基准测试与全套工程质量三板斧

在 PowerShell 中进入项目 1 目录，运行单核 vs 多核 100 MB 基准测试与全量测试：

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
pip install -e .
python .\benchmark.py --size-mb 100 --workers 4
ruff check .
mypy src tests
pytest -v
```

**实测预期终端输出**：

```text
[准备中] 正在生成约 100 MB 模拟访问日志...
[就绪]   文件体积: 102.0 MB（共 1,780,000 行）| 本机 CPU: 32 核

========================================================================
 P1-log-inspector v1.0.0 基准报告（102.0 MB / 1,780,000 行）
========================================================================
  单核流式耗时 (workers=1):         7.06 s  | 主进程峰值内存: 3.39 MB (< 50 MB 达标！)
  多进程分片耗时 (workers=4):       2.09 s  | 多核加速比:     3.38x
  有效请求数 / 畸形行数:         1,602,000 / 178,000 (单核/多核 100% 一致)
  平均耗时 / P99 耗时:           194.26 ms / 1280.50 ms
========================================================================
[OK] P1 最终版单核 vs 多核基准测试与一致性校验全部通过！
...
All checks passed!
Success: no issues found in 14 source files
========================= 30 passed in 1.25s =========================
```

> **基准测试反踩坑提醒**：在 `benchmark.py` 中，我们特意把 `tracemalloc` 内存测量与耗时基准拆开单独跑——因为 `tracemalloc` 会拦截每一次内存分配，开启时拖慢运行速度约 2~3 倍！如果一边开着 `tracemalloc` 测单核、一边关着测多核，就会得出失真的虚假加速比。永远保持**同等无探针条件下的公平对比**！

---

## 5. 常见报错与排错指南（Windows 11 专属踩坑清单）

| 序号 | 典型现象 / 报错信息 | 根因剖析 | 正确解法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | **`RuntimeError: An attempt has been made to start a new process before the current process has finished its bootstrapping phase`** | Windows 11 经典第一大坑！多进程默认 `spawn` 模式会重新导入主脚本，没有 `if __name__ == "__main__":` 守卫导致子进程试图递归拉起新子进程。 | 只要文件里用到了 `multiprocessing` 或 `ProcessPoolExecutor`，启动入口必须 100% 放进 **`if __name__ == "__main__":`** 中！ |
| **坑 2** | **`AttributeError: Can't pickle local object '...'`** 或 **`PicklingError`** | 往 `ProcessPoolExecutor` 传入了 `lambda`、嵌套函数、打开的文件句柄或数据库连接，无法被 `pickle` 序列化传给子进程。 | 任务函数必须定义为**模块顶层 `def`**；传参只传基本类型、`Path`、`@dataclass` 等纯数据，在子进程内部再自行打开文件/连接。 |
| **坑 3** | **同一线程对同一把 `threading.Lock()` 连续加锁两次，程序瞬间永久卡死（死锁 Deadlock）** | 普通 `Lock` 是**不可重入锁**，哪怕是同一个线程已经拿着锁，再次 `with lock:` 也会傻等自己释放，酿成永久死锁！ | 尽量不要在持锁函数里嵌套调用另一个抢同一把锁的函数；若确有递归重入需求，改用 **`threading.RLock()`（可重入锁）**。 |
| **坑 4** | **两个线程分别按不同顺序抢两把锁（线程 A 先锁账号 1 再锁账号 2；线程 B 先锁账号 2 再锁账号 1）引发交叉死锁** | 典型的转账交叉加锁死锁（双方各持对方想要的锁，谁都不放手）。 | 工业界黄金法则——**全局统一加锁顺序**：转账前永远先按账号 ID 从小到大排序（`first, second = sorted([acc_a, acc_b], key=lambda x: x.id)`），先锁小 ID 再锁大 ID，从数学上彻底消灭死锁！ |
| **坑 5** | **用 `ProcessPoolExecutor` 跑一个小任务，结果比单核慢了 5 倍** | 忽略了 Windows `spawn` 进程池约 0.2~0.4 秒的冷启动开销与跨进程 `pickle` 传输成本。 | 像本项目 `parallel.py` 那样设置阈值（如 `< 64 KB` 自动走单核），并尽量合并任务粒度（大块分片，减少 IPC 次数）。 |

---

## 6. 分层练习与自测验收闭环

### 6.1 基础巩固题（3 题）

**题 1（选型决策快问快答）**：  
给以下 3 个真实后端任务分别选出最合适的工具（`ThreadPoolExecutor` / `ProcessPoolExecutor` / 单核串行）并一句话说明理由：
1. 批量把 500 张 4K 商品原图缩放裁剪成缩略图（纯 CPU 像素计算）；
2. 同时调用 30 个第三方物流公司的 HTTP 查询接口（每个接口等待响应 300ms）；
3. 计算一个包含 100 个数字的小列表总和。

**题 2（一眼揪出 Windows `spawn` 炸机代码）**：  
下面这段代码在 Windows 11 上直接运行会立刻报错，请找出其中隐藏的 **2 个致命错误** 并修正：
```python
from concurrent.futures import ProcessPoolExecutor

with ProcessPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(lambda x: x * x, [1, 2, 3, 4]))
print(results)
```

**题 3（死锁排查）**：  
账户 A 向账户 B 转账 100 元的同时，账户 B 向账户 A 转账 50 元。如果 `transfer(from_acc, to_acc, amount)` 写成 `with from_acc.lock: with to_acc.lock: ...`，为什么在高并发下会彻底卡死？用 3 行代码写出防死锁的标准改法。

---

### 6.2 进阶实战题（2 题｜巩固多进程架构与 P1 实战）

**题 4（用 `as_completed` 收集结果并优雅捕获单个子任务异常）**：  
与 `pool.map()` 按提交顺序阻塞等待不同，`concurrent.futures.as_completed(futures)` 能在**任意一个子任务刚跑完的那一毫秒**就立刻拿到结果，并且允许对单个失败任务单独 `try / except` 而不拖垮整批任务！  
请写一段 20 行代码：用 `ThreadPoolExecutor(max_workers=3)` 并发提交 5 个任务（其中第 3 个故意抛出 `ValueError("timeout")`），用 `as_completed` 实时打印每个已完成任务的结果，并把失败任务的异常记录下来，保证其余 4 个任务结果正常收集！

**题 5（极限压测你的 P1 最终版）**：  
在 PowerShell 中运行 `python .\projects\p1_log_inspector\benchmark.py --size-mb 200 --workers 4`（或根据你电脑核心数尝试 `--workers 8`），记录你本机的单核耗时、4 核耗时、8 核耗时与主进程峰值内存，并思考：**为什么把 `--workers` 从 4 加到 8 时，加速比不再翻倍（甚至可能趋于平缓）？**（提示：从磁盘 I/O 带宽、Windows `spawn` 启动成本与阿姆达尔定律思考！）

---

### 6.3 参考答案（点击展开自查）

<details>
<summary>点击展开 5 道练习题的完整参考答案</summary>

#### 题 1 参考答案
1. **`ProcessPoolExecutor`**：图片缩放属于重度 CPU 密集计算，多进程才能绕过 GIL 吃满多核；
2. **`ThreadPoolExecutor`**（或下一节 `asyncio`）：等待 HTTP 响应属于典型 I/O 密集，等待期释放 GIL 且无进程冷启动开销；
3. **单核串行**：100 个数字求和仅需几微秒，任何线程池/进程池调度开销都比任务本身慢上千倍！

#### 题 2 参考答案
- **错误 1**：缺少 `if __name__ == "__main__":` 保护（Windows `spawn` 递归炸机）；
- **错误 2**：向 `ProcessPoolExecutor` 传递了匿名 `lambda`（无法被 `pickle` 序列化）。
**正确写法**：
```python
from concurrent.futures import ProcessPoolExecutor


def square(x: int) -> int:
    return x * x


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(square, [1, 2, 3, 4]))
    print(results)
```

#### 题 3 参考答案
**死锁原因**：线程 1 锁住 A 等待 B，同一时刻线程 2 锁住 B 等待 A，双方形成循环等待永久僵持！  
**防死锁标准改法（按账号唯一 ID 全局升序加锁）**：
```python
first, second = (from_acc, to_acc) if from_acc.account_id < to_acc.account_id else (to_acc, from_acc)
with first.lock, second.lock:
    from_acc.balance -= amount
    to_acc.balance += amount
```

#### 题 4 参考答案
```python
from concurrent.futures import ThreadPoolExecutor, as_completed
import time


def fetch_order(order_id: int) -> str:
    time.sleep(0.05 * (6 - order_id))  # 故意让编号大的反而先完成
    if order_id == 3:
        raise ValueError(f"订单 {order_id} 查询超时")
    return f"ORDER-{order_id}:OK"


with ThreadPoolExecutor(max_workers=3) as pool:
    future_to_id = {pool.submit(fetch_order, oid): oid for oid in range(1, 6)}
    succeeded, failed = [], []
    for future in as_completed(future_to_id):
        oid = future_to_id[future]
        try:
            res = future.result()
            succeeded.append(res)
            print(f"[成功] {res}")
        except Exception as err:
            failed.append((oid, str(err)))
            print(f"[失败已隔离] 订单 {oid}: {err}")

assert len(succeeded) == 4 and len(failed) == 1
```

#### 题 5 参考答案（架构思考要点）
当 `workers` 从 4 增至 8 时加速比递减，受三大物理瓶颈制约：
1. **Windows `spawn` 固定冷启动开销上升**：拉起 8 个全新 Python 进程比拉起 4 个耗时翻倍；
2. **磁盘顺序读 I/O 带宽上限**：多个进程同时抢读同一块 SSD/硬盘时，很快触及磁盘吞吐上限，CPU 开始等磁盘；
3. **阿姆达尔定律（Amdahl's Law）**：程序中无法并行的串行部分（计算分片边界、启动进程池、合并汇总摘要）决定了理论加速比天花板。因此工程调参中，盲目把 `workers` 设成 32 往往不如 `4 ~ 8` 快！

</details>

---

### 6.4 本节自测验收清单（DoD｜含 P1 最终版毕业验收）

- [ ] 已运行 `demos/M03/L05/race_condition_bank.py`，亲眼观测到无锁并发存款资金严重蒸发、加 `Lock` 恢复零误差，以及进程内存隔离。
- [ ] 已运行 `demos/M03/L05/thread_vs_process_bench.py`，用实测数据说清 CPU 密集与 I/O 密集任务为何选不同并发池。
- [ ] 牢记 Windows 多进程 `spawn` 三铁律（`if __name__ == "__main__":`、顶层可 `pickle`、小任务不做多进程）。
- [ ] **项目 1（`P1-log-inspector` v1.0.0）终极验收全绿**：
  - [ ] 运行 `python .\projects\p1_log_inspector\benchmark.py --size-mb 100 --workers 4`，验证单核峰值内存 `< 50 MB`、多核明显提速且统计结果 100% 一致；
  - [ ] `ruff check .` 零警告、`mypy src tests` 零报错、`pytest -v` 全部 30 条测试通过！

> **下节预告（`M03-L06`｜M03 阶段收官）**：多线程受限于操作系统线程切换开销、多进程受限于高内存开销，面对**同时扛住 10,000 个高并发网络连接**的现代 Web 后端（FastAPI 核心底座），Python 的终极杀手锏是什么？下一节全面揭秘 **`asyncio` 事件循环与协程**！
