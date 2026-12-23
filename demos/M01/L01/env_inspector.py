"""
M01-L01 难点 Demo：环境变量（os.environ）与 PATH 寻址透视器

运行方式（在项目根目录 e:\\workspace\\pythonExpert 下）：
    python demos/M01/L01/env_inspector.py

演示目标：
1. 查看当前 Python 进程继承自操作系统（与父进程 PowerShell）的关键环境变量。
2. 将 PATH 环境变量按操作系统分隔符（Windows 为 ';'）拆成有序列表，直观看到寻址顺序。
3. 使用 shutil.which() 模拟终端查找命令（python / git / docker / 不存在的命令）的真实过程。
4. 演示在进程内临时修改环境变量，理解“环境变量只向下传递给子进程，不会反向修改系统”。
"""

from __future__ import annotations

import os
import shutil
import sys


def print_section(title: str) -> None:
    """打印醒目的分节标题。"""
    print("\n" + "=" * 64)
    print(f"  {title}")
    print("=" * 64)


def inspect_key_env_vars() -> None:
    """1. 打印后端开发最常打交道的核心环境变量。"""
    print_section("1. 当前进程的核心环境变量快照")
    print(f"当前进程 PID        : {os.getpid()}")
    print(f"父进程 PID (PPID)   : {os.getppid()}")
    print(f"Python 解释器路径   : {sys.executable}")
    print(f"环境变量总数        : {len(os.environ)} 个\n")

    interesting_keys = [
        "USERNAME",          # Windows 当前用户名
        "USERPROFILE",       # Windows 用户主目录（如 C:\Users\你的名字）
        "TEMP",              # 临时文件目录
        "PYTHONUTF8",        # 是否开启 Python 全局 UTF-8 模式
        "CONDA_DEFAULT_ENV", # 当前激活的 Conda 环境名（未激活时为空）
        "APP_ENV",           # 后端常见自定义环境变量（演示读取自定义配置）
    ]

    for key in interesting_keys:
        value = os.environ.get(key, "<未设置>")
        print(f"  {key:<20} = {value}")


def inspect_path_entries(max_display: int = 12) -> None:
    """2. 拆解 PATH 环境变量，展示操作系统的“通讯录”顺序。"""
    print_section("2. PATH 寻址目录列表（按搜索优先级从上到下排列）")
    raw_path = os.environ.get("PATH", "")
    # os.pathsep 在 Windows 上是 ';'，在 Linux/macOS 上是 ':'
    entries = [p for p in raw_path.split(os.pathsep) if p.strip()]

    print(f"操作系统 PATH 分隔符: {os.pathsep!r}")
    print(f"PATH 共包含目录数   : {len(entries)} 个（以下展示前 {min(len(entries), max_display)} 个）\n")

    for idx, folder in enumerate(entries[:max_display], start=1):
        status = "OK  " if os.path.isdir(folder) else "MISS"
        print(f"  {idx:>2}. [{status}] {folder}")

    if len(entries) > max_display:
        print(f"  ...（其余 {len(entries) - max_display} 个目录已折叠，可用 showpath 查看全部）")


def simulate_command_lookup() -> None:
    """3. 模拟你在终端敲命令时，操作系统按 PATH 查找可执行文件的过程。"""
    print_section("3. 模拟终端命令寻址（shutil.which）")
    commands = ["python", "powershell", "git", "docker", "not_a_real_tool_xyz"]

    for cmd in commands:
        found_path = shutil.which(cmd)
        if found_path:
            print(f"  命令 '{cmd:<20}' -> 找到！位于: {found_path}")
        else:
            print(f"  命令 '{cmd:<20}' -> 未找到！（终端将报 CommandNotFound）")


def demo_process_env_isolation() -> None:
    """4. 演示进程级环境变量隔离：在 Python 里修改 os.environ 不会污染父终端。"""
    print_section("4. 进程级环境变量隔离实验")
    key = "PYEXPERT_TEMP_FLAG"
    print(f"  修改前 os.environ.get({key!r}) = {os.environ.get(key)!r}")
    os.environ[key] = "only_visible_inside_this_process"
    print(f"  修改后 os.environ.get({key!r}) = {os.environ.get(key)!r}")
    print("  提示：脚本退出回到 PowerShell 后，执行 `echo $env:PYEXPERT_TEMP_FLAG` 会发现它是空的。")
    print("        因为子进程无法反向修改父进程（终端）的环境变量！")


def main() -> None:
    inspect_key_env_vars()
    inspect_path_entries()
    simulate_command_lookup()
    demo_process_env_isolation()


if __name__ == "__main__":
    main()
