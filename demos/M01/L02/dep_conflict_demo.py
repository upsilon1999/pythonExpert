"""M01-L02 L2 Demo 1: 依赖冲突复现与 Conda 环境隔离透视器.

运行方式（在任意已激活的 Conda 环境中执行）：
    python .\demos\M01\L02\dep_conflict_demo.py --mode legacy
    python .\demos\M01\L02\dep_conflict_demo.py --mode modern

演示目标：
1. 直观展示当前运行的 python.exe 物理路径（sys.executable）与环境根目录（sys.prefix）。
2. 展示第三方包（以轻量纯 Python 包 packaging 为例）的实际安装路径与版本号。
3. 模拟两个项目对同一个包的不同版本要求：
   - legacy 项目要求 packaging < 24.0
   - modern 项目要求 packaging >= 24.0
   直观验证：在单个共享环境中两者必然冲突，而在两个独立 Conda 环境中可和平共存。
"""

from __future__ import annotations

import argparse
import sys
from importlib import metadata
from pathlib import Path


def parse_major_version(version_str: str) -> int:
    """提取版本号的主版本号（例如 '24.2' -> 24）。"""
    major_part = version_str.split(".", maxsplit=1)[0]
    return int(major_part)


def inspect_environment() -> tuple[str, str]:
    """打印当前 Python 解释器与 packaging 包的真实磁盘位置。"""
    print("=" * 68)
    print("  [1] 当前 Python 运行环境透视")
    print("=" * 68)
    print(f"Python 版本     : {sys.version.split()[0]}")
    print(f"解释器路径      : {sys.executable}")
    print(f"环境根目录      : {sys.prefix}")

    try:
        pkg_version = metadata.version("packaging")
        import packaging  # noqa: PLC0415

        pkg_file = str(Path(packaging.__file__).resolve())
    except metadata.PackageNotFoundError:
        print("packaging 状态  : 未安装！请先运行 pip install packaging")
        sys.exit(2)

    print(f"packaging 版本  : {pkg_version}")
    print(f"packaging 位置  : {pkg_file}")
    return pkg_version, pkg_file


def check_project_requirement(mode: str, pkg_version: str) -> int:
    """根据项目模式检查依赖版本是否满足要求，返回退出码（0=成功，1=冲突）。"""
    major = parse_major_version(pkg_version)

    print("\n" + "=" * 68)
    print(f"  [2] 模拟运行项目：{mode.upper()} 模式")
    print("=" * 68)

    if mode == "legacy":
        print("项目 A（legacy）依赖约束 : packaging < 24.0（例如 23.2）")
        if major < 24:
            print(f"[PASS] 校验通过！当前 packaging {pkg_version} 满足 legacy 项目要求。")
            return 0
        print(
            f"[FAIL] 依赖冲突！当前环境装的是 packaging {pkg_version}，"
            "legacy 项目要求主版本 < 24，程序拒绝启动！"
        )
        return 1

    print("项目 B（modern）依赖约束 : packaging >= 24.0（例如 24.2）")
    if major >= 24:
        print(f"[PASS] 校验通过！当前 packaging {pkg_version} 满足 modern 项目要求。")
        return 0
    print(
        f"[FAIL] 依赖冲突！当前环境装的是 packaging {pkg_version}，"
        "modern 项目要求主版本 >= 24，程序拒绝启动！"
    )
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="演示依赖版本冲突与 Conda 虚拟环境隔离原理"
    )
    parser.add_argument(
        "--mode",
        choices=("legacy", "modern"),
        required=True,
        help="选择模拟运行的项目：legacy（需要 packaging < 24）或 modern（需要 packaging >= 24）",
    )
    args = parser.parse_args()

    pkg_version, _ = inspect_environment()
    exit_code = check_project_requirement(args.mode, pkg_version)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
