"""
M02-L06 Demo 3（核心 L2）：模块、包、sys.path 搜索顺序与 ModuleNotFoundError 排错实战

本脚本位于 `demos/M02/L06/pkg_import_lab/`，故意采用工业标准 `src/` 布局：
    pkg_import_lab/
    ├── run_import_lab.py
    └── src/
        └── mini_shop/
            ├── __init__.py
            ├── __main__.py
            ├── pricing.py
            └── service.py

运行方式（在工作区根目录 e:\\workspace\\pythonExpert 下执行）：
    python .\\demos\\M02\\L06\\pkg_import_lab\\run_import_lab.py
"""

from __future__ import annotations

import importlib
import sys
from decimal import Decimal
from pathlib import Path


def section(title: str) -> None:
    print(f"\n{'=' * 66}")
    print(f"  {title}")
    print(f"{'=' * 66}")


def demo_sys_path_and_src_layout() -> None:
    section("实验 1：查看 Python 的模块搜索地图（sys.path）")

    lab_root = Path(__file__).resolve().parent
    src_dir = lab_root / "src"

    print("当前脚本目录 (sys.path[0]) :", sys.path[0])
    print("src/ 包目录路径            :", src_dir)
    print("当前 sys.path 前 3 项      :", sys.path[:3])

    section("实验 2：复现经典 ModuleNotFoundError（src/ 尚未加入搜索路径）")

    # 如果环境中刚好没把 src/ 加进 PYTHONPATH，直接 import mini_shop 必然失败
    if str(src_dir) not in sys.path:
        try:
            importlib.import_module("mini_shop")
        except ModuleNotFoundError as err:
            print("成功复现经典报错:", repr(err))
            print("原因：Python 按 sys.path 从头找到尾，没在里面看到 src/ 目录！")

    section("实验 3：将 src/ 加入搜索路径，优雅导入 mini_shop 包")

    # 注意：生产/开发工程中，我们通常通过设置 PYTHONPATH=src 或 `pip install -e .`
    # 来注册 src/ 目录，而不是在业务代码里到处硬写 sys.path.insert！
    # 这里为了单文件自包含演示，临时将 src_dir 插入 sys.path[0]。
    sys.path.insert(0, str(src_dir))
    mini_shop = importlib.import_module("mini_shop")

    print("成功导入模块对象 :", mini_shop)
    print("包的实际文件路径 :", mini_shop.__file__)
    print("包对外公开 API   :", mini_shop.__all__)

    quote = mini_shop.quote_order("SKU-KB-01", Decimal("299.00"), 2, is_vip=True)
    print("调用 quote_order :", quote)
    assert quote == {"sku": "SKU-KB-01", "quantity": "2", "total": "508.30 CNY"}


if __name__ == "__main__":
    demo_sys_path_and_src_layout()
    print("\n[OK] Demo 3 全部实验与断言通过！")
