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
