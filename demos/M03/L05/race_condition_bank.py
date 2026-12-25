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
