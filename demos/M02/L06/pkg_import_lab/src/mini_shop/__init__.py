"""
mini_shop 包的对外入口文件（__init__.py）。

工业惯例：
1. 标识当前目录是一个正式的 Python 包（Regular Package）；
2. 通过 __all__ 显式声明“对外公开的 API”，隐藏内部实现细节。
"""

from __future__ import annotations

from mini_shop.service import quote_order

__all__ = ["quote_order"]
