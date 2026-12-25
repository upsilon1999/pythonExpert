"""
M02-L07 Demo 1：现代 Python 3.12 类型注解（Type Hints）全景

演示内容：
  1. 内置泛型容器：list[str]、dict[str, int]、tuple[str, ...]
  2. 联合类型与可空类型：str | None（PEP 604）
  3. 字面量限定：Literal["INFO", "WARN", "ERROR"]
  4. 字典结构契约：TypedDict（给字典加上字段名与类型约束）
  5. 类型收窄（Type Narrowing）：先判 `is None` 再调用字符串方法，避免线上 AttributeError

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L07\\pytest_patterns\\typing_and_lint_lab.py

静态类型检查（需在已安装 mypy 的 pyexpert 环境中运行）：
    mypy .\\demos\\M02\\L07\\pytest_patterns\\typing_and_lint_lab.py
"""

from __future__ import annotations

from typing import Literal, TypedDict

LogLevel = Literal["INFO", "WARN", "ERROR"]


class ServiceHealth(TypedDict):
    """TypedDict：声明一个字典必须包含哪些键、每个键对应什么类型。"""

    service: str
    level: LogLevel
    latency_ms: float
    tags: list[str]


def normalize_user_label(raw_name: str | None) -> str:
    """
    类型收窄（Type Narrowing）标准写法：
    因为参数可能是 None，如果直接写 raw_name.strip().upper()，
    mypy 会在运行前直接报红拦截；先用 `if raw_name is None:` 守卫即可安全收窄为 str。
    """
    if raw_name is None:
        return "ANONYMOUS"
    cleaned = raw_name.strip()
    return cleaned.upper() if cleaned else "ANONYMOUS"


def build_health_payload(
    service: str,
    *,
    latency_ms: float,
    tags: list[str] | None = None,
) -> ServiceHealth:
    if latency_ms >= 1000.0:
        level: LogLevel = "ERROR"
    elif latency_ms >= 300.0:
        level = "WARN"
    else:
        level = "INFO"
    return {
        "service": service,
        "level": level,
        "latency_ms": latency_ms,
        "tags": [] if tags is None else list(tags),
    }


def main() -> None:
    print("=== 1. 类型收窄（str | None）实测 ===")
    print("None       ->", normalize_user_label(None))
    print("'  alice ' ->", normalize_user_label("  alice "))
    assert normalize_user_label(None) == "ANONYMOUS"
    assert normalize_user_label("  alice ") == "ALICE"

    print("\n=== 2. TypedDict + Literal 结构化字典实测 ===")
    ok_health = build_health_payload("order-api", latency_ms=42.5, tags=["cn-east"])
    slow_health = build_health_payload("pay-api", latency_ms=1280.0)
    print("正常服务:", ok_health)
    print("超时服务:", slow_health)
    assert ok_health["level"] == "INFO"
    assert slow_health["level"] == "ERROR"
    print("\n[OK] Demo 1 全部类型注解实验通过！")


if __name__ == "__main__":
    main()
