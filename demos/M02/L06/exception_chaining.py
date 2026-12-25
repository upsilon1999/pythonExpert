"""
M02-L06 Demo 2（核心 L2）：异常体系、绝不吞异常与异常链（raise ... from e）

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\exception_chaining.py
"""

from __future__ import annotations

import json
import traceback


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


# ---------------------------------------------------------------------------
# 1. 工业级自定义业务异常体系（浅层继承 Exception + 携带业务错误码）
# ---------------------------------------------------------------------------
class AppError(Exception):
    """项目统一业务异常基类：所有可预期的业务错误都继承自它。"""

    def __init__(self, message: str, *, error_code: str = "APP_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code


class ConfigLoadError(AppError):
    """配置文件读取或解析失败。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="CONFIG_LOAD_FAILED")


class InvalidOrderAmountError(AppError):
    """订单金额不合法（业务校验失败）。"""

    def __init__(self, message: str) -> None:
        super().__init__(message, error_code="INVALID_ORDER_AMOUNT")


# ---------------------------------------------------------------------------
# 实验 1：try / except / else / finally 四段式完整执行流
# ---------------------------------------------------------------------------
def parse_positive_int(raw: str) -> int:
    print(f"  -> 尝试解析输入: {raw!r}")
    try:
        value = int(raw)
    except ValueError as err:
        print(f"     [except ] 转换失败: {err}")
        raise InvalidOrderAmountError(f"输入 {raw!r} 不是合法整数") from err
    else:
        # 只有 try 块“完全没有抛异常”时才执行 else！
        print(f"     [else   ] 解析成功，进入业务校验: value={value}")
        if value <= 0:
            raise InvalidOrderAmountError(f"金额必须大于 0，收到: {value}")
        return value
    finally:
        # 无论成功还是抛异常，finally 永远执行（常用于释放锁、关闭连接等兜底清理）
        print("     [finally] 清理阶段必定执行")


def demo_try_except_else_finally() -> None:
    section("实验 1：try / except / else / finally 四段式执行轨迹")

    ok = parse_positive_int("42")
    print("  正常返回值:", ok)
    assert ok == 42

    for bad_input in ("abc", "-5"):
        try:
            parse_positive_int(bad_input)
        except InvalidOrderAmountError as err:
            print(f"  调用方捕获业务异常 -> code={err.error_code}, msg={err.message}")


# ---------------------------------------------------------------------------
# 实验 2（反面教材）：吞异常（except Exception: pass）的线上灾难
# ---------------------------------------------------------------------------
def load_timeout_swallow_buggy(raw_json: str) -> int:
    """
    极其危险的写法：
    把所有异常默默吞掉并返回默认值，导致配置 JSON 写坏了整整一个月没人知道！
    """
    try:
        data = json.loads(raw_json)
        return int(data["timeout_seconds"])
    except Exception:  # noqa: BLE001
        pass  # 致命恶习：既不打日志也不上报，把真实事故藏得严严实实！
    return 30


def demo_swallowing_exception_disaster() -> None:
    section("实验 2（反面教材）：吞异常如何把严重配置故障伪装成“一切正常”")

    broken_json = '{"timeout_seconds": 5'  # 故意少写一个右大括号，JSON 语法已损坏！
    timeout = load_timeout_swallow_buggy(broken_json)
    print("配置 JSON 已彻底损坏，但吞异常代码竟静默返回:", timeout)
    print("后果：服务带着错误的 30 秒超时跑上生产，直到雪崩才发现配置文件早就坏了！")
    assert timeout == 30


# ---------------------------------------------------------------------------
# 实验 3（工业正解）：异常转译 + raise ... from err 保留根因链路
# ---------------------------------------------------------------------------
def load_timeout_clean(raw_json: str) -> int:
    """
    正确做法：
    将底层技术异常（JSONDecodeError / KeyError / ValueError）转译为语义清晰的业务异常，
    同时用 `from err` 把底层根因原封不动地挂在 __cause__ 上，方便排查线上堆栈！
    """
    try:
        data = json.loads(raw_json)
        return int(data["timeout_seconds"])
    except (json.JSONDecodeError, KeyError, ValueError) as err:
        raise ConfigLoadError("加载服务超时配置失败，请检查配置文件格式与字段") from err


def demo_exception_chaining() -> None:
    section("实验 3（工业正解）：raise CustomError(...) from err 保留完整根因链")

    broken_json = '{"timeout_seconds": 5'
    try:
        load_timeout_clean(broken_json)
    except ConfigLoadError as err:
        print(f"业务层收到明确异常 : [{err.error_code}] {err.message}")
        print(f"底层根因 (__cause__): {type(err.__cause__).__name__} -> {err.__cause__}")
        assert isinstance(err.__cause__, json.JSONDecodeError)

        # 打印完整双层堆栈片段，直观看到 "The above exception was the direct cause..."
        formatted = "".join(traceback.format_exception(err))
        print("\n--- 真实异常链堆栈节选 ---")
        for line in formatted.splitlines():
            if (
                "JSONDecodeError" in line
                or "direct cause" in line
                or "ConfigLoadError" in line
            ):
                print(" ", line)


if __name__ == "__main__":
    demo_try_except_else_finally()
    demo_swallowing_exception_disaster()
    demo_exception_chaining()
    print("\n[OK] Demo 2 全部实验与断言通过！")
