"""支持使用 `python -m log_inspector` 直接运行命令行工具。"""

from __future__ import annotations

import sys

from log_inspector.cli import main

if __name__ == "__main__":
    sys.exit(main())
