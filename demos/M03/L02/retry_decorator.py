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
