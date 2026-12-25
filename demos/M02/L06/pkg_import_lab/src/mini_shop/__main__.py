"""
mini_shop 包的命令行入口文件（__main__.py）。

当执行 `python -m mini_shop` 时，Python 会自动执行本文件（与 `python -m pytest` 原理相同）。
"""

from __future__ import annotations

from decimal import Decimal

from mini_shop import quote_order


def main() -> None:
    result = quote_order("SKU-DEMO", Decimal("100.00"), 2, is_vip=True)
    print("[python -m mini_shop] 报价示例:", result)


if __name__ == "__main__":
    main()
