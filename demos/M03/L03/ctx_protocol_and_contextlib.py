"""
M03-L03 Demo 1：with 协议底层拆解、__exit__ 返回值机制、@contextmanager 必踩暗坑与 ExitStack

演示内容：
  1. 完整拆解 __enter__ / __exit__(exc_type, exc_val, exc_tb) 的触发时机与参数含义；
  2. 对比 __exit__ 返回 False（默认，原样传播异常）vs 返回 True（抑制/吞掉异常）；
  3. 复现 @contextlib.contextmanager 头号大坑：忘记用 try...finally 包裹 yield 导致异常时漏清理！
  4. 标准库神器：contextlib.suppress（显式安全忽略特定异常）与 contextlib.ExitStack（动态多资源管理）。

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M03\\L03\\ctx_protocol_and_contextlib.py
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from types import TracebackType


def section(title: str) -> None:
    print(f"\n{'=' * 68}")
    print(f" {title}")
    print("=" * 68)


# ==============================================================================
# 1. 类实现上下文管理器：透视 __enter__ / __exit__ 与 True/False 异常传播
# ==============================================================================
class AuditGuard:
    """
    演示标准上下文管理器协议。
    - suppress_errors=False（默认，强烈推荐）：发生异常时先清理，再让异常正常向外抛出；
    - suppress_errors=True（仅特殊场景慎用）：__exit__ 返回 True，直接吞掉异常不再外抛！
    """

    def __init__(self, task_name: str, *, suppress_errors: bool = False) -> None:
        self.task_name = task_name
        self.suppress_errors = suppress_errors
        self.exited = False

    def __enter__(self) -> str:
        print(f"  [__enter__] 进入任务上下文: {self.task_name}")
        # __enter__ 的返回值会被绑定到 `with ... as target:` 的 target 变量上
        return f"TOKEN<{self.task_name}>"

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> bool:
        self.exited = True
        if exc_type is None:
            print(f"  [__exit__]  任务 {self.task_name} 正常完成，无异常。")
            return False

        print(
            f"  [__exit__]  捕获到异常信息: type={exc_type.__name__}, "
            f"msg={exc_val!r}, has_tb={exc_tb is not None}"
        )
        if self.suppress_errors:
            print("  [__exit__]  返回 True -> 主动抑制（吞掉）该异常，with 之外代码继续正常执行！")
            return True

        print("  [__exit__]  返回 False -> 执行完清理后，将异常原样继续向外抛出！")
        return False


def demo_protocol_and_exit_return() -> None:
    section("1. __enter__ / __exit__ 协议与返回值 True vs False 对比")

    # (a) 正常执行，无异常
    with AuditGuard("正常对账") as token:
        print(f"  [with体内]  拿到 __enter__ 返回值: {token}")

    # (b) 发生异常且 __exit__ 返回 False（默认安全行为）
    print("\n--- 实验 B：with 块报错，__exit__ 返回 False ---")
    guard_propagate = AuditGuard("扣款记账", suppress_errors=False)
    try:
        with guard_propagate:
            raise ValueError("余额不足")
    except ValueError as err:
        print(f"  [with外部]  成功接收到原样传播出来的异常: {err}")
        assert guard_propagate.exited is True

    # (c) 发生异常且 __exit__ 返回 True（异常被抑制/吞掉）
    print("\n--- 实验 C：with 块报错，__exit__ 返回 True ---")
    guard_suppress = AuditGuard("非核心埋点", suppress_errors=True)
    with guard_suppress:
        raise RuntimeError("埋点服务器离线")
    print("  [with外部]  没有崩溃！程序继续平稳往下运行（异常已被 __exit__ 返回 True 抑制）。")
    assert guard_suppress.exited is True


# ==============================================================================
# 2. @contextlib.contextmanager 简写与“忘记 try...finally”致命陷阱
# ==============================================================================
@contextmanager
def buggy_temp_lock(lock_name: str, state: list[str]) -> Iterator[str]:
    """❌ 反面教材：yield 没包在 try...finally 里！with 块一旦抛异常，yield 后面的释放代码根本不跑！"""
    state.append(f"ACQUIRE:{lock_name}")
    yield lock_name
    # 如果 with 代码块里抛了异常，异常会在 yield 处重新抛出，下面这行永远不会执行！
    state.append(f"RELEASE:{lock_name}")


@contextmanager
def safe_temp_lock(lock_name: str, state: list[str]) -> Iterator[str]:
    """✅ 工业标准写法：必须用 try ... finally 把 yield 牢牢包住！"""
    state.append(f"ACQUIRE:{lock_name}")
    try:
        yield lock_name
    finally:
        state.append(f"RELEASE:{lock_name}")


def demo_contextmanager_try_finally_trap() -> None:
    section("2. @contextmanager 头号大坑：不写 try...finally 导致异常时锁泄漏")

    bad_trace: list[str] = []
    try:
        with buggy_temp_lock("ORDER-LOCK", bad_trace):
            raise RuntimeError("处理订单中途崩溃")
    except RuntimeError:
        pass
    print(f"[没写 try...finally] 轨迹: {bad_trace}  <-- 灾难！RELEASE 根本没执行，锁永久泄漏！")
    assert bad_trace == ["ACQUIRE:ORDER-LOCK"]

    good_trace: list[str] = []
    try:
        with safe_temp_lock("ORDER-LOCK", good_trace):
            raise RuntimeError("处理订单中途崩溃")
    except RuntimeError:
        pass
    print(f"[写了 try...finally] 轨迹: {good_trace}  <-- 报错后依然精准释放锁！")
    assert good_trace == ["ACQUIRE:ORDER-LOCK", "RELEASE:ORDER-LOCK"]


# ==============================================================================
# 3. 标准库 contextlib 实用双绝：suppress 与 ExitStack
# ==============================================================================
def demo_suppress_and_exit_stack() -> None:
    section("3. 标准库实用工具：contextlib.suppress 与 ExitStack 动态多文件管理")

    # (1) suppress：替代冗长丑陋的 `try: path.unlink() except FileNotFoundError: pass`
    with tempfile.TemporaryDirectory() as tmp_dir:
        base = Path(tmp_dir)
        ghost_file = base / "already_deleted.tmp"
        with suppress(FileNotFoundError):
            ghost_file.unlink()
        print("[suppress]  安全忽略了预期内的 FileNotFoundError，代码意图清晰零噪音！")

        # (2) ExitStack：当运行期才知道要同时打开多少个文件/连接时，动态入栈并按后进先出(LIFO)全部关闭
        shard_paths = [base / f"shard_{i}.log" for i in range(3)]
        for idx, p in enumerate(shard_paths):
            p.write_text(f"shard-{idx}-ok\n", encoding="utf-8")

        opened_handles = []
        with ExitStack() as stack:
            for p in shard_paths:
                fh = stack.enter_context(p.open("r", encoding="utf-8"))
                opened_handles.append(fh)
            contents = [fh.read().strip() for fh in opened_handles]
            print(f"[ExitStack] 动态同时打开 {len(opened_handles)} 个分片文件，读取结果: {contents}")
            assert all(not fh.closed for fh in opened_handles)

        # 离开 ExitStack 后，所有动态打开的句柄保证全部自动关闭！
        all_closed = all(fh.closed for fh in opened_handles)
        print(f"[ExitStack] 离开 with 后，全部 {len(opened_handles)} 个文件句柄均已关闭? {all_closed}")
        assert all_closed


def main() -> None:
    demo_protocol_and_exit_return()
    demo_contextmanager_try_finally_trap()
    demo_suppress_and_exit_stack()
    print("\n[OK] Demo 1 全部协议演示与断言通过！")


if __name__ == "__main__":
    main()
