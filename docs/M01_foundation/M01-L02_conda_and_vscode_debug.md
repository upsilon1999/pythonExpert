# M01-L02｜环境隔离与工程纪律：Conda 与 VS Code 调试入门

> **所属阶段**：M01 计算机通识与现代开发环境基石（第 2 / 4 单元）  
> **前置依赖**：`M01-L01`（已理解终端、路径与 `PATH` 环境变量）  
> **适用环境**：Windows 11 + PowerShell + Miniconda/Anaconda + VS Code  
> **配套文件**：
> - `env/environment.base.yml`（M01 ~ M04 通用基础 Conda 环境清单）
> - `demos/M01/L02/dep_conflict_demo.py`（L2 Demo 1：依赖冲突复现与 Conda 隔离透视器）
> - `demos/M01/L02/debug_playground.py`（L2 Demo 2：含 2 处隐蔽逻辑 Bug 的断点排错实战场）
> - `demos/M01/L02/launch.example.json`（VS Code 调试配置参考模板）

---

## 0. 本节学习导航与知识点难度分析

上一节你已经彻底看穿了“黑框终端”和 `PATH` 环境变量的真相。今天，我们要跨出成为专业 Python 工程师的第二步：**建立严格的环境隔离纪律，并掌握比 `print()` 强大十倍的“程序 X 光机”——VS Code 断点调试器**。

### 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 为什么会出现“依赖地狱（Dependency Hell）” | `L1` | 以为装 Python 就像装微信一样全局装一份就够了，不理解不同项目会要求同一个第三方库的不同不兼容版本。 |
| Conda 核心概念与环境生命周期（创建 / 激活 / 导出 / 复现 / 删除） | `L1` | ① 分不清 `base` 环境和项目专用环境，习惯往 `base` 里乱装包导致环境崩溃；② 不知道 `conda activate` 底层只是动态修改了当前终端的 `PATH`；③ 分不清 `conda` 与 `pip` 的职责边界。 |
| **L2 难点 1：依赖版本冲突复现与 Conda 隔离机制实证** | `L2` | 听说过“虚拟环境隔离”，但没亲眼见过不隔离时的冲突惨案，也没看清每个 Conda 环境在硬盘上其实就是一套独立的 `python.exe` + `site-packages` 目录。 |
| **L2 难点 2：VS Code 解释器绑定与断点单步调试（Debugger）** | `L2` | ① 终端里明明激活了 `pyexpert`，VS Code 里点运行却报找不到包（因为解释器选错）；② 程序没报错但结果不对时，只会疯狂写 `print()`，不知道用断点、单步跳过（F10）、单步进入（F11）、监视（Watch）和调用栈（Call Stack）精准定位根因。 |

### 本节学完后你能做到什么（DoD 验收目标）
1. **一键复现标准环境**：独立使用 `env/environment.base.yml` 创建并激活干净的 `pyexpert` Conda 环境（Python 3.12）。
2. **讲清隔离底层原理**：能结合 `PATH` 与磁盘目录结构，解释 `conda activate` 切换环境时电脑幕后发生了什么。
3. **无 `print` 断点排错**：在 VS Code 中正确绑定 `pyexpert` 解释器，不添加任何 `print()`，仅靠断点单步定位并修复 `debug_playground.py` 中的全部 2 处隐蔽逻辑 Bug。

---

## 1. 为什么专业工程师绝不在全局环境写代码？

### 1.1 三个必懂的核心术语

- **Python 解释器（Python Interpreter）**：把你写的 `.py` 文本代码逐行翻译并执行的引擎程序（在 Windows 上就是 `python.exe`）。
- **第三方库 / 依赖包（Third-Party Package / Dependency）**：全球开发者写好并开源共享的功能模块（例如发 HTTP 请求的 `httpx`、写 Web 后端的 `fastapi`、做测试的 `pytest`）。后端开发不是从零造轮子，而是站在这些依赖包的肩膀上构建系统。
- **语义化版本号（Semantic Versioning, SemVer）**：软件包的“身份证编号”，通常长成 `主版本.次版本.修订号`（例如 `24.2.0`）：
  - **修订号（Patch）** 变化（`24.2.0 → 24.2.1`）：只修 Bug，完全兼容。
  - **次版本（Minor）** 变化（`24.2.0 → 24.3.0`）：加新功能，通常向下兼容。
  - **主版本（Major）** 变化（`23.2.0 → 24.0.0`）：**破坏性更新（Breaking Change）**，老代码调用旧接口可能会直接报错！

### 1.2 什么是“依赖地狱（Dependency Hell）”？

想象这样一个真实场景：
- 你在公司维护一个两年前的老系统 **项目 A**，它依赖某个工具包的 **v23** 版本；
- 今天你又接手一个全新的 **项目 B**，它必须使用该工具包的 **v24** 版本。

如果你的电脑上只有一个全局 Python 环境（相当于只有一间共享厨房、一台烤箱）：
- 装了 v24，项目 A 立刻报错罢工；
- 降级回 v23，项目 B 又直接崩掉。

这种“装东墙拆西墙、多个项目互相踩踏依赖”的灾难，就是软件工程中臭名昭著的 **依赖地狱（Dependency Hell）**。

### 1.3 解决方案：虚拟环境（Virtual Environment）

**虚拟环境（Virtual Environment）** 的本质极其朴素：**给每个项目在硬盘上划出一间独立的“小厨房”**。

每个虚拟环境都是一个独立文件夹，里面放着：
1. 属于它自己的一份 **Python 解释器**（`python.exe`）；
2. 属于它自己的一套 **第三方包仓库**（`Lib\site-packages\`）；
3. 属于它自己的命令行工具目录（`Scripts\`）。

```mermaid
flowchart TB
    OS["Windows 11 操作系统"] --> Conda["Conda 环境大管家"]
    Conda --> EnvBase["base 环境（只放 Conda 自身工具）\n⚠️ 严禁往这里装业务包"]
    Conda --> EnvA["demo_legacy 环境\nPython 3.12 + packaging 23.2"]
    Conda --> EnvB["demo_modern 环境\nPython 3.12 + packaging 24.2"]
    Conda --> EnvMain["pyexpert 主线环境\nPython 3.12 + pytest + ruff + httpx"]
```

### 1.4 为什么本课程选择 Conda（而不是只用内置 `venv`）？

Python 自带轻量级的 `venv`，但它只能管理“同一版本 Python”的纯 Python 包；而 **Conda** 是一个跨平台的 **环境与包管理器（Environment & Package Manager）**：
- 它不仅能隔离第三方包，还能在一台 Windows 11 电脑上同时共存 **Python 3.10、3.11、3.12** 多个不同解释器版本；
- 它能帮你自动处理 Windows 上最让人头疼的 **C/C++ 编译型底层依赖**（有些高性能 Python 库的底层是用 C/C++ 写的，普通 `pip` 安装时有时会要求你本机先装一套庞大的 C++ 编译器），避免新手一上来就遭遇“缺少 Visual C++ Build Tools”的红色报错墙；
- 配合 `environment.yml` 文件，能做到“一键复现一模一样的开发环境”。

> **工业界工程纪律：`conda` 与 `pip` 如何分工？**
> - **Conda**：负责创建隔离环境、锁定 **Python 解释器版本** 以及管理复杂系统级依赖。
> - **pip（Python 官方包安装器）**：负责在已激活的 Conda 环境内安装绝大多数纯 Python 后端库（如 FastAPI、Pydantic、pytest、Ruff），速度更快、生态最新。
> - **软件源 / 频道（Channel）**：Conda 下载软件的“应用商店”。本课程统一使用社区开源频道 **`conda-forge`**，它更新快、包最全，且规避了 Anaconda 官方 `defaults` 频道的企业商用许可限制。

---

## 2. 从零安装与初始化 Conda（Windows 11 规范流程）

> **如果你已经安装过 Miniconda 或 Anaconda**：可以直接跳到 **2.2 节** 验证 `conda --version` 是否可用。

### 2.1 安装 Miniconda（轻量推荐）

相较于体积 3GB+ 的 Anaconda，后端工程师强烈推荐安装轻量版 **Miniconda**（仅约 100MB，干净无冗余软件）：
1. 前往官网下载 Windows 64 位安装包：`https://docs.anaconda.com/miniconda/`（下载 `Miniconda3 Windows 64-bit` `.exe` 安装程序）。
2. 双击安装时，按以下工程最佳实践勾选：
   - **Just Me (recommended)**：安装到当前用户目录（默认如 `C:\Users\<你的用户名>\miniconda3`），**路径中严禁包含中文或空格**！
   - **不要勾选** `Add Miniconda3 to my PATH environment variable`（官方也不推荐粗暴写死全局 PATH，我们将用标准命令 `conda init` 优雅接入 PowerShell）。
   - **勾选** `Register Miniconda3 as my default Python`。

### 2.2 把 Conda 接入 Windows PowerShell

1. 按 `Win` 键，搜索并打开 **Anaconda Prompt (miniconda3)**（注意：第一次初始化需要借用它来执行 `conda init`）。
2. 在 Anaconda Prompt 中输入以下命令，让 Conda 自动为 PowerShell 写入**启动钩子（Hook，即每次打开终端时自动执行的一小段引导脚本，让 PowerShell 认识 `conda` 命令）**：

```powershell
conda init powershell
```

**预期终端输出**（路径中的用户名会替换为你自己的）：

```text
modified      C:\Users\你的用户名\Documents\WindowsPowerShell\profile.ps1

==> For changes to take effect, close and re-open your current shell. <==
```

> **衔接 M01-L01 提示**：不用担心它会覆盖你在 M01-L01 里配置的 `$PROFILE`（`Microsoft.PowerShell_profile.ps1`）——`conda init` 写的是同目录下的 `profile.ps1`，PowerShell 启动时会自动按顺序加载这两个文件，互不冲突。

3. **关闭所有旧终端窗口**，重新打开 Windows Terminal（PowerShell）。此时如果你在 M01-L01 已经放开了脚本执行权限，命令提示符最左侧会出现一个 **`(base)`** 标记：

```powershell
(base) PS E:\workspace\pythonExpert> conda --version
```

**预期终端输出**：

```text
conda 24.9.2
```

> **如果重开 PowerShell 报红字 `无法加载文件 ... profile.ps1，因为在此系统上禁止运行脚本`**：  
> 这是 Windows 默认安全策略拦截了启动脚本（M01-L01 讲过）。在 PowerShell 中执行一次放行命令即可，然后重开终端：
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```

---

## 3. 用 `environment.base.yml` 一键创建主线环境 `pyexpert`

### 3.1 铁律：永远不要污染 `(base)` 环境

**天真做法（新手高频踩坑）**：打开终端看到 `(base)`，直接就开始 `pip install` 各种包。过两个月后，`base` 环境里塞了几十个互相冲突的包，连 `conda` 命令自己都跑不起来，最后只能重装整个 Miniconda。

**工业界标准做法**：把 `(base)` 当作“只读的系统控制台”，**任何学习与项目开发，一律通过配置文件创建独立的命名环境**。

### 3.2 看懂本课程的 `env/environment.base.yml`

**YAML（YAML Ain't Markup Language，扩展名 `.yml` 或 `.yaml`）** 是一种人类极易阅读的**配置文件格式**，用“缩进（空格）”和“冒号 `:`”表达层级关系，广泛用于 Conda、Docker Compose、GitHub Actions 等几乎所有现代后端工具。

请打开并阅读仓库中的配置文件：

**文件路径**：`env/environment.base.yml`

```yaml
# ==============================================================================
# M01 ~ M04 通用基础 Conda 环境配置文件
# 路径：env/environment.base.yml
# 使用方式（Windows 11 PowerShell）：
#   创建环境：conda env create -f .\env\environment.base.yml
#   激活环境：conda activate pyexpert
#   更新环境：conda env update -f .\env\environment.base.yml --prune
# ==============================================================================
name: pyexpert
channels:
  - conda-forge
dependencies:
  # 锁定主线 Python 版本（M01 ~ M06 统一使用 Python 3.12）
  - python=3.12
  - pip>=24.0
  # 以下为 M01 ~ M04 阶段通用的工程化工具与常用基础库（通过 pip 安装，解析更快）
  - pip:
      - packaging>=24.0,<25.0
      - pytest>=8.3,<9.0
      - ruff>=0.8,<1.0
      - mypy>=1.13,<2.0
      - httpx>=0.28,<1.0
      - rich>=13.9,<14.0
```

> **看懂版本号区间写法（如 `packaging>=24.0,<25.0`）**：  
> 为什么不直接写 `packaging`（不限版本），也不写死 `packaging==24.2`？  
> - 不限版本：哪天官方发布了破坏性大版本 `25.0`，重新建环境就会突然报错；  
> - 写成 `>=24.0,<25.0`：既能自动享受 `24.x` 系列的安全补丁与小修复，又能死死拦住可能破坏兼容性的 `25.0` 大版本，这是工业界最稳妥的写法。

### 3.3 一键创建、激活与验证 `pyexpert` 环境

在 PowerShell 中切换到仓库根目录（若你的路径不同，请替换为实际路径）：

```powershell
Set-Location E:\workspace\pythonExpert
conda env create -f .\env\environment.base.yml
```

**预期终端输出**（首次创建需要下载 Python 3.12 与依赖包，耗时约 1~3 分钟）：

```text
Channels:
 - conda-forge
Platform: win-64
Collecting package metadata (repodata.json): done
Solving environment: done
...
Installing pip dependencies: ... ran pip subprocess with arguments: ...
done
#
# To activate this environment, use
#
#     $ conda activate pyexpert
#
# To deactivate an environment, use
#
#     $ conda deactivate
```

接下来，**激活**新环境并验证 Python 版本与解释器路径：

```powershell
conda activate pyexpert
python --version
(Get-Command python).Source
```

**预期终端输出**（注意提示符左侧已经从 `(base)` 变成了 `(pyexpert)`！）：

```text
Python 3.12.8
C:\Users\你的用户名\miniconda3\envs\pyexpert\python.exe
```

> **把 M01-L01 的知识串起来！**  
> 为什么刚才敲 `conda activate pyexpert` 后，`(Get-Command python).Source` 瞬间指向了 `envs\pyexpert\python.exe`？  
> **答案就在 M01-L01 学过的 `PATH` 环境变量里！** 你可以现在运行下面这行命令，亲眼看 `PATH` 的前 3 项：
> ```powershell
> ($env:PATH -split ';')[0..2]
> ```
> **预期输出**：
> ```text
> C:\Users\你的用户名\miniconda3\envs\pyexpert
> C:\Users\你的用户名\miniconda3\envs\pyexpert\Library\mingw-w64\bin
> C:\Users\你的用户名\miniconda3\envs\pyexpert\Scripts
> ```
> 原来 `conda activate` 根本没有任何魔法，它只是**把 `envs\pyexpert` 相关目录临时插到了当前 PowerShell 进程的 `PATH` 最前面**！所以你敲 `python` 时，系统排在第一顺位找到的就是 `pyexpert` 里的解释器。

### 3.4 Conda 高频命令速查表（日常 99% 场景全覆盖）

| 目标操作 | PowerShell 命令 | 说明 |
| :--- | :--- | :--- |
| 查看所有已建环境 | `conda env list` | 带 `*` 号的是当前激活的环境 |
| 激活指定环境 | `conda activate pyexpert` | 切换当前终端的 `PATH` 到该环境 |
| 退出当前环境 | `conda deactivate` | 退回到上一层环境（通常是 `base`） |
| 根据 YAML 创建环境 | `conda env create -f .\env\environment.base.yml` | 团队协作复现环境的标准姿势 |
| 更新已有环境 | `conda env update -f .\env\environment.base.yml --prune` | `--prune` 会自动清理 YAML 里删掉的旧包 |
| 导出当前环境清单 | `conda env export --from-history > environment.yml` | `--from-history` 只导出你手动装的包，跨平台更干净 |
| 查看环境内已装的包 | `conda list` | 同时显示 conda 和 pip 安装的包及版本 |
| 彻底删除某个环境 | `conda env remove -n demo_legacy` | 实验完的临时环境随手清理，释放硬盘空间 |

---

## 4. L2 难点实证 1：依赖冲突复现与 Conda 隔离透视

### 4.1 四段式 Demo 设计

- **生活类比引入**：同一间厨房只有一台烤箱，烤法式马卡龙（项目 A）要求烤箱锁定 150°C，烤意式披萨（项目 B）要求锁定 250°C。在共享厨房里，你把温度调成 250°C，马卡龙必焦；调回 150°C，披萨必夹生。只有建两间独立小厨房，两道菜才能各自完美出炉。
- **0 基础阅读心态提示**：下面这段 Python 代码用到了 `argparse`（解析命令行参数）、`importlib.metadata`（读取已安装包的版本号）和函数定义。在 M01 阶段**不需要背诵或完全写得出这些语法**（M02 会逐行拆解），请把它当成一台“环境显微镜”来运行并观察输出即可。

### 4.2 最小可运行代码

**文件路径**：`demos/M01/L02/dep_conflict_demo.py`

```python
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
```

### 4.3 动手实验：亲眼见证冲突与隔离

#### 实验 A：在同一个 `pyexpert` 环境中运行两个项目（复现冲突）

在已激活 `(pyexpert)` 的 PowerShell 中分别运行 `modern` 和 `legacy` 模式：

```powershell
conda activate pyexpert
python .\demos\M01\L02\dep_conflict_demo.py --mode modern
python .\demos\M01\L02\dep_conflict_demo.py --mode legacy
```

**预期观测现象**（盯住 `packaging 版本`、`packaging 位置` 以及 `[PASS]` / `[FAIL]`）：

```text
====================================================================
  [1] 当前 Python 运行环境透视
====================================================================
Python 版本     : 3.12.8
解释器路径      : C:\Users\你的用户名\miniconda3\envs\pyexpert\python.exe
环境根目录      : C:\Users\你的用户名\miniconda3\envs\pyexpert
packaging 版本  : 24.2
packaging 位置  : C:\Users\你的用户名\miniconda3\envs\pyexpert\Lib\site-packages\packaging\__init__.py

====================================================================
  [2] 模拟运行项目：MODERN 模式
====================================================================
项目 B（modern）依赖约束 : packaging >= 24.0（例如 24.2）
[PASS] 校验通过！当前 packaging 24.2 满足 modern 项目要求。

====================================================================
  [1] 当前 Python 运行环境透视
====================================================================
Python 版本     : 3.12.8
解释器路径      : C:\Users\你的用户名\miniconda3\envs\pyexpert\python.exe
环境根目录      : C:\Users\你的用户名\miniconda3\envs\pyexpert
packaging 版本  : 24.2
packaging 位置  : C:\Users\你的用户名\miniconda3\envs\pyexpert\Lib\site-packages\packaging\__init__.py

====================================================================
  [2] 模拟运行项目：LEGACY 模式
====================================================================
项目 A（legacy）依赖约束 : packaging < 24.0（例如 23.2）
[FAIL] 依赖冲突！当前环境装的是 packaging 24.2，legacy 项目要求主版本 < 24，程序拒绝启动！
```

#### 实验 B：新建隔离环境 `demo_legacy`，让两个项目和平共存

我们为老项目单独建一个极简环境 `demo_legacy`，只安装 `packaging==23.2`（纯 Python 小包，1 秒装完）。其中命令参数含义：`-n` 指定新环境名字，`-c` 指定下载频道，`-y` 表示自动回答 Yes 免去手动确认：

```powershell
conda create -n demo_legacy python=3.12 -c conda-forge -y
conda activate demo_legacy
pip install packaging==23.2
python .\demos\M01\L02\dep_conflict_demo.py --mode legacy
```

**预期观测现象**：

```text
====================================================================
  [1] 当前 Python 运行环境透视
====================================================================
Python 版本     : 3.12.8
解释器路径      : C:\Users\你的用户名\miniconda3\envs\demo_legacy\python.exe
环境根目录      : C:\Users\你的用户名\miniconda3\envs\demo_legacy
packaging 版本  : 23.2
packaging 位置  : C:\Users\你的用户名\miniconda3\envs\demo_legacy\Lib\site-packages\packaging\__init__.py

====================================================================
  [2] 模拟运行项目：LEGACY 模式
====================================================================
项目 A（legacy）依赖约束 : packaging < 24.0（例如 23.2）
[PASS] 校验通过！当前 packaging 23.2 满足 legacy 项目要求。
```

### 4.4 揭示的底层原理

对比两次输出中的 **`解释器路径`** 与 **`packaging 位置`**，你已经亲眼看到了虚拟环境的全部真相：
- `pyexpert` 的包存在 `...\envs\pyexpert\Lib\site-packages\`；
- `demo_legacy` 的包存在 `...\envs\demo_legacy\Lib\site-packages\`；
- 它们只是硬盘上**两个互不重叠的目录**，各自运行着各自的 `python.exe`。哪怕你在 `demo_legacy` 里把包卸载光，也动不到 `pyexpert` 的一根汗毛！

> **实验收尾清理**（养成干净的工程习惯）：测试完后切回 `pyexpert` 并删掉临时实验环境：
> ```powershell
> conda activate pyexpert
> conda env remove -n demo_legacy -y
> ```
> **预期输出**：
> ```text
> Remove all packages in environment C:\Users\你的用户名\miniconda3\envs\demo_legacy:
> Everything found within the environment (...), including any conda environment configurations and any non-conda files, will be deleted. Do you wish to continue?
> ...
> ```
> （加了 `-y` 会自动确认删除。）

---

## 5. L2 难点实证 2：VS Code 解释器绑定与断点单步调试

### 5.1 配置 VS Code 与 Python 扩展

**VS Code（Visual Studio Code）** 是目前全球后端工程师使用率最高的轻量级 **代码编辑器 / 集成开发环境（IDE）**。

1. 用 VS Code 打开整个项目文件夹 `E:\workspace\pythonExpert`（也可以在 PowerShell 中直接敲 `code E:\workspace\pythonExpert` 一键打开）。
2. 点击左侧竖栏的 **扩展图标（Extensions，快捷键 `Ctrl + Shift + X`）**，搜索并安装微软官方的 **`Python`** 扩展（安装它时会自动附带安装 **`Python Debugger`**，底层引擎叫 **`debugpy`**）。
3. **关键一步——绑定 Conda 解释器**：
   - 按快捷键 `Ctrl + Shift + P` 打开 **命令面板（Command Palette）**；
   - 输入并选择 **`Python: Select Interpreter`**；
   - 在下拉列表中，选中路径包含 **`pyexpert`** 的那一项（例如：`Python 3.12.8 ('pyexpert': conda)`）。
   - 选好后，打开任意 `.py` 文件，观察 VS Code **右下角状态栏**，确认显示为 `3.12.8 ('pyexpert': conda)`。

```mermaid
flowchart LR
    Code["你在 VS Code 里写的代码\ndebug_playground.py"] --> Select["右下角绑定解释器\nPython 3.12 ('pyexpert': conda)"]
    Select --> Exec["实际调用的底层引擎\n...\\envs\\pyexpert\\python.exe"]
    Exec --> Debug["debugpy 调试器\n实时暂停/单步/透视内存变量"]
```

### 5.2 为什么资深工程师用 Debugger，而新手只会写 `print()`？

- **生活类比引入**：用 `print()` 找 Bug，就像看一场高速播放的足球比赛时每隔 10 秒拍一张静态照片——你永远不知道两次拍照之间到底发生了什么；而且找完 Bug 后，你还得把满屏的临时 `print()` 一行行删干净（稍不留神提交到线上还会刷爆日志）。  
  而 **调试器（Debugger）** 是一台带 **“时间静止 + 慢动作逐帧回放 + X 光透视”** 的 VAR 视频裁判系统：你可以在任意一行代码前瞬间冻结程序，看清此时内存里**每一个变量**的值，还能决定下一步是“跨过这个函数”还是“钻进函数内部一探究竟”。

先记住 5 个最核心的调试动作与快捷键（在 VS Code 中按 `F5` 启动调试后生效）：

| 调试动作 | 快捷键 | 大白话含义 | 什么时候用 |
| :--- | :---: | :--- | :--- |
| **打断点（Toggle Breakpoint）** | `F9`（或点行号左侧空白处出现小红点） | 告诉调试器：“程序跑到这一行**之前**立刻给我停住！” | 怀疑某段逻辑有问题时，在它入口处打红点 |
| **继续运行（Continue）** | `F5` | 从当前暂停点继续全速跑，直到遇到下一个红点或程序结束 | 看完当前状态，想直接跳到下一个断点 |
| **单步跳过（Step Over）** | `F10` | 把当前这一行执行完，停在下一行（如果这行调用了函数，**不钻进去**，直接把函数跑完拿结果） | 最常用！逐行观察主流程变量变化 |
| **单步进入（Step Into）** | `F11` | 如果当前行调用了一个函数，**钻进这个函数内部的第一行**逐行看 | 怀疑被调用的函数内部算错了 |
| **单步跳出（Step Out）** | `Shift + F11` | 已经看够了当前函数内部，立刻把剩余代码跑完并退回调用它的上一层 | 钻进函数看完原因，想快速退出来 |

调试暂停时，VS Code 左侧会弹出 **运行与调试（Run and Debug）** 侧边栏，重点盯住三个窗口：
1. **变量（VARIABLES）**：自动列出当前函数内所有**局部变量（Locals，即只在当前这个函数内部临时生效的变量）**的实时值。
2. **监视（WATCH）**：点击 `+` 号，输入你最关心的变量名甚至表达式（比如 `running_total_cents` 或 `raw_total_cents >= 20000`），每按一次 `F10`，这里都会实时刷新结果！
3. **调用栈（CALL STACK）**：像面包屑导航一样显示“我是从哪一路调用进来的”（例如 `main()` → `checkout_cart()` → `apply_tier_discount()`），点击任意一层都能瞬间回看那一层当时的变量快照。

### 5.3 最小可运行代码：电商购物车排错挑战

下面这份脚本**没有任何语法错误**，能正常跑完且不抛异常，但算出来的“实付金额”是错的（线上最危险的静默资金 Bug！）。里面藏了 **2 处隐蔽逻辑 Bug**。

> **0 基础代码符号速览**（只需认识这 3 个符号，就能轻松看懂单步执行过程）：  
> - `a += b` 表示把 `b` 加到 `a` 上（`a = a + b`）；`a -= b` 表示从 `a` 里减去 `b`；  
> - `//` 表示**整数除法**（例如 `20000 * 10 // 100` 等于整数 `2000`，去掉小数部分）；  
> - `max(x, 0)` 表示取 `x` 和 `0` 中的较大值，用来保证实付金额最低为 0（不会扣成负数）。

**文件路径**：`demos/M01/L02/debug_playground.py`

```python
"""M01-L02 L2 Demo 2: VS Code 断点单步调试实战场（含 2 处预设隐蔽逻辑 Bug）.

运行方式（在 pyexpert 环境中执行）：
    python .\demos\M01\L02\debug_playground.py

挑战规则：
1. 本脚本语法完全正确，运行不会报错崩溃，但算出的“实付金额”是错的！
2. 禁止使用 print() 瞎猜，请严格使用 VS Code 断点（Breakpoint）、
   单步跳过（F10）、单步进入（F11）、变量面板（Variables）、
   监视面板（Watch）与调用栈（Call Stack）定位并修复全部 2 处逻辑 Bug。

业务规则说明（金额统一以“分”为单位避免小数精度干扰，100 分 = 1.00 元）：
- 规则 1：计算所有商品原价总和（单价 * 数量）。
- 规则 2：阶梯满折——原价总和“满 200.00 元（>= 20000 分）”享受 9 折（优惠 10%）。
- 规则 3：满减优惠券——在整单折后价的基础上，一次性扣除一张 15.00 元（1500 分）优惠券，
          实付金额最低为 0 分。
"""

from __future__ import annotations


def calculate_item_subtotal(unit_price_cents: int, quantity: int) -> int:
    """计算单种商品的小计金额（单位：分）。"""
    return unit_price_cents * quantity


def apply_tier_discount(raw_total_cents: int) -> int:
    """规则 2：原价满 200.00 元（20000 分）打 9 折。"""
    threshold_cents = 20000
    # 提示：在此处用 F11（单步进入）观察 raw_total_cents 与判断条件
    if raw_total_cents > threshold_cents:
        discount_cents = raw_total_cents * 10 // 100
        return raw_total_cents - discount_cents
    return raw_total_cents


def checkout_cart(items: list[dict[str, int | str]], coupon_cents: int) -> int:
    """结算整张购物车，返回最终实付金额（单位：分）。"""
    running_total_cents = 0

    for item in items:
        price = int(item["unit_price_cents"])
        qty = int(item["quantity"])
        subtotal = calculate_item_subtotal(price, qty)
        running_total_cents += subtotal
        # 提示：在 Watch 面板监视 running_total_cents，按 F10 观察每轮循环的变化
        running_total_cents -= coupon_cents

    discounted_total_cents = apply_tier_discount(running_total_cents)
    final_cents = max(discounted_total_cents, 0)
    return final_cents


def format_yuan(cents: int) -> str:
    """将“分”格式化为“元”字符串（例如 16500 -> '165.00 元'）。"""
    return f"{cents / 100:.2f} 元"


def main() -> None:
    # 测试订单：
    # - Python 工程实战书：80.00 元 x 1 = 80.00 元
    # - 机械键盘键帽套装：60.00 元 x 2 = 120.00 元
    # 原价总和 = 80.00 + 120.00 = 200.00 元（恰好达到满 200 打 9 折门槛！）
    # 9 折后   = 200.00 * 0.9 = 180.00 元
    # 减优惠券 = 180.00 - 15.00 = 165.00 元（预期正确实付金额）
    cart_items: list[dict[str, int | str]] = [
        {"name": "Python 工程实战书", "unit_price_cents": 8000, "quantity": 1},
        {"name": "机械键盘键帽套装", "unit_price_cents": 6000, "quantity": 2},
    ]
    coupon_cents = 1500
    expected_cents = 16500

    actual_cents = checkout_cart(cart_items, coupon_cents)

    print("=" * 56)
    print("  购物车结算结果核对")
    print("=" * 56)
    print(f"预期实付金额 : {format_yuan(expected_cents)} ({expected_cents} 分)")
    print(f"实际算出金额 : {format_yuan(actual_cents)} ({actual_cents} 分)")

    if actual_cents == expected_cents:
        print("[PASS] 恭喜！金额完全正确，你已通过断点排错挑战！")
    else:
        diff = actual_cents - expected_cents
        print(
            f"[FAIL] 金额异常！偏差 {format_yuan(diff)}。"
            "请在 VS Code 中打断点单步排查！"
        )


if __name__ == "__main__":
    main()
```

### 5.4 手把手带你用断点“破案”

#### 第 1 步：先直接运行一次，看到异常现象

```powershell
conda activate pyexpert
python .\demos\M01\L02\debug_playground.py
```

**预期终端输出**：

```text
========================================================
  购物车结算结果核对
========================================================
预期实付金额 : 165.00 元 (16500 分)
实际算出金额 : 170.00 元 (17000 分)
[FAIL] 金额异常！偏差 5.00 元。请在 VS Code 中打断点单步排查！
```

#### 第 2 步：在 VS Code 中打断点并启动调试

1. 在 VS Code 中打开 `demos/M01/L02/debug_playground.py`。
2. 找到 `checkout_cart` 函数里的 `for item in items:` 这一行（第 41 行），用鼠标点击行号 `41` 左侧空白处，出现一个**实心红点**（这就是断点）。
3. 按 **`F5`** 启动调试（首次按 F5 时，如果顶部弹出选择调试器菜单，依次选 **`Python Debugger`** → **`Python File`**）。
4. 程序会自动在红点行**瞬间暂停**（该行高亮显示黄色箭头）。

#### 第 3 步：盯紧 Watch 面板，按 `F10` 揪出 Bug 1（循环重复扣券 + 扣券时机错乱）

1. 在左侧 **WATCH（监视）** 面板点击 `+`，添加监视表达式：`running_total_cents`。
2. 连续按 **`F10`（单步跳过）**，一格一格走过第 1 轮循环：
   - 第 1 件商品（8000 分）加完后，`running_total_cents` 变成 `8000`；
   - 再按一次 `F10`，执行到 `running_total_cents -= coupon_cents`，它竟然立刻减了 `1500` 变成 `6500`！
3. 继续按 `F10` 走完第 2 轮循环：
   - 第 2 件商品（12000 分）加完后，`running_total_cents` 变成 `18500`；
   - 再按一次 `F10`，优惠券居然**又被减了一次**，变成 `17000`！
4. **案情大白（Bug 1）**：`running_total_cents -= coupon_cents` 缩进写进了 `for` 循环内部，导致每买一种商品就扣一次券；而且按业务规则 3，优惠券必须在“整单打完 9 折之后”才一次性扣除！

#### 第 4 步：修完 Bug 1 后再次运行，按 `F11` 揪出 Bug 2（隐藏的边界条件坑）

当你把优惠券扣减移到 `apply_tier_discount(...)` 之后，**按 `Ctrl + S` 保存文件**（新手极易忘记保存直接重跑，导致跑的还是旧代码！），再按 `F5` 运行时，你会发现终端输出变成了：

```text
预期实付金额 : 165.00 元 (16500 分)
实际算出金额 : 185.00 元 (18500 分)
[FAIL] 金额异常！偏差 20.00 元。请在 VS Code 中打断点单步排查！
```

金额居然还是多算了 20 元（刚好是 200 元打 9 折应该减掉的那 20 元）！
1. 把断点打在 `discounted_total_cents = apply_tier_discount(running_total_cents)` 这一行，按 `F5` 暂停在这里。
2. 此时**不要按 F10**，而是按 **`F11`（单步进入）** 钻进 `apply_tier_discount` 函数内部！
3. 看左侧 **CALL STACK（调用栈）**，你会看到清晰的两层调用链：`apply_tier_discount` 位于最顶层，下方是 `checkout_cart` 和 `main`。
4. 看左侧 **VARIABLES（变量）**：`raw_total_cents = 20000`，`threshold_cents = 20000`。
5. 按 `F10` 执行 `if raw_total_cents > threshold_cents:`——你亲眼看到黄色高亮直接**跳过**了打折分支！
6. **案情大白（Bug 2）**：需求是“满 200 元（`>=`）打 9 折”，代码写成了严格大于 `>`，恰好卡在 200.00 元边界的订单全都被漏折了！

#### 第 5 步：进阶技巧——用 `launch.json` 调试带命令行参数的脚本

刚才直接按 `F5` 可以调试不需要参数的 `debug_playground.py`。但如果脚本需要传参（比如 `dep_conflict_demo.py --mode modern`），就需要借助 VS Code 的 **调试配置文件（`.vscode/launch.json`）**。

我们在 `demos/M01/L02/launch.example.json` 为你准备好了标准模板（若想在当前工作区启用，可将其复制到工作区根目录的 `.vscode/launch.json`）：

**文件路径**：`demos/M01/L02/launch.example.json`

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "M01-L02: 调试当前打开的 Python 文件",
            "type": "debugpy",
            "request": "launch",
            "program": "${file}",
            "console": "integratedTerminal",
            "justMyCode": true
        },
        {
            "name": "M01-L02: 调试 dep_conflict_demo (modern 模式)",
            "type": "debugpy",
            "request": "launch",
            "program": "${workspaceFolder}/demos/M01/L02/dep_conflict_demo.py",
            "args": [
                "--mode",
                "modern"
            ],
            "console": "integratedTerminal",
            "justMyCode": true
        }
    ]
}
```

> **关键字段解释**：
> - `"type": "debugpy"`：使用微软新版 Python 调试引擎。
> - `"args"`：传给 Python 脚本的命令行参数列表（相当于你在终端里敲的 `--mode modern`）。
> - `"justMyCode": true`：单步进入（F11）时只钻进你自己写的代码，不会不小心钻进几千行的 Python 标准库底层源码里迷路。

---

## 6. Windows 11 专属踩坑与排错指南（踩坑清单）

| 序号 | 报错 / 异常现象 | 底层原因 | 一步到位修复方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 在终端敲 `python`，突然弹出 **Microsoft Store 微软商店**，或报错 `The file cannot be accessed by the system` | Windows 11 预装了 `C:\Users\...\AppData\Local\Microsoft\WindowsApps\python.exe` 这个假快捷方式（应用执行别名），且排在 `PATH` 前面。 | ① 激活 Conda 环境（`conda activate pyexpert`）即可优先覆盖它；② 彻底根治：打开 Windows **设置 → 应用 → 高级应用设置 → 应用执行别名**，把 `python.exe` 和 `python3.exe` 两个开关关闭。 |
| **坑 2** | 在 PowerShell 敲 `conda activate pyexpert` 报错 `CommandNotFoundError: Your shell has not been properly configured` | Miniconda 安装后没有对 PowerShell 执行初始化，PowerShell 里缺少 `conda` 激活函数。 | 打开开始菜单里的 **Anaconda Prompt**，运行 `conda init powershell`，然后**彻底关闭并重开** PowerShell。 |
| **坑 3** | 重开 PowerShell 时弹出大段红字 `无法加载文件 ... profile.ps1，因为在此系统上禁止运行脚本` | Windows PowerShell 默认执行策略（`Restricted`）禁止运行任何 `.ps1` 脚本，包括 Conda 刚生成的启动钩子。 | 在 PowerShell 执行：`Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`，输入 `Y` 确认后重开终端。 |
| **坑 4** | PowerShell 终端里能运行脚本，但在 VS Code 里点右上角 `▶` 运行或 `F5` 调试却报 `ModuleNotFoundError: No module named 'xxx'` | VS Code 右下角选中的 Python 解释器不是 `pyexpert`（可能还是 `base` 或系统其他 Python）。 | 按 `Ctrl + Shift + P` → 输入 `Python: Select Interpreter` → 明确选中 `('pyexpert': conda)`，再重新调试。 |
| **坑 5** | `conda env create` 卡在 `Solving environment` 或报 `CondaHTTPError` / 超时 | 访问海外 `conda-forge` 源网络波动，或开启了代理导致加密连接校验失败（SSL/TLS 错误）。 | ① 若开了系统代理，先检查代理是否正常或临时关闭重试；② 国内网络可在用户目录 `C:\Users\<用户名>\.condarc` 配置清华大学/北外 TUNA 的 `conda-forge` 镜像源，再重跑 `conda env create`。 |
| **坑 6** | 在同一个环境里先 `pip install` 又 `conda install`，导致包依赖混乱 | `conda` 的依赖解析器有时无法完全感知后装的 `pip` 包细节，反复交叉混装容易破坏环境一致性。 | 牢记**“先 Conda 后 Pip”黄金法则**：优先把所有依赖统一写进 `environment.yml`，由 `conda env create / update` 一次性解析安装；真把环境玩坏了别硬修，直接 `conda env remove` 后用 YAML 1 分钟重建！ |

---

## 7. 分层练习与自测验收闭环

### 基础巩固题

1. **【动手实操】独立复现并验证环境**：  
   在你的 Windows 11 PowerShell 中，完成 `pyexpert` 环境的创建与激活，并依次运行以下命令，确认三项全部通过：
   - `python --version` 显示 `3.12.x`
   - `pytest --version` 与 `ruff --version` 均能正常输出版本号
   - `(Get-Command python).Source` 路径中明确包含 `envs\pyexpert`

2. **【动手排错】零 `print` 通关 `debug_playground.py`**：  
   不要修改测试订单数据，也不要在代码里加任何 `print()`，仅使用 VS Code 断点（`F9`）、单步跳过（`F10`）、单步进入（`F11`）和监视面板（`Watch`）定位并修复 `demos/M01/L02/debug_playground.py` 中的全部 2 处 Bug，直到终端打印 `[PASS]`。

3. **【概念自测】用自己的话回答**：  
   当你在 PowerShell 中执行 `conda activate pyexpert` 后，为什么直接敲 `python` 就能找到 `pyexpert` 里的解释器，而不会跑到 `base` 里？这和 M01-L01 学的哪个核心概念直接相关？

### 进阶思考与实战题

4. **【工程实战】条件断点（Conditional Breakpoint）初体验**：  
   假设购物车里不是 2 件商品，而是有 **500 件商品**，但只有第 387 件商品（名称为 `"限量手办"`）计算出错。如果你按 387 次 `F10` 手指都要按断了！  
   请查阅或尝试在 VS Code 的红点上**右键点击 → 编辑断点（Edit Breakpoint）→ 表达式（Expression）**，思考应该填入什么条件表达式，才能让程序全速跑过前 386 轮、**只在遇到 `"限量手办"` 那一轮自动暂停**？

5. **【架构思考】“在我电脑上明明能跑啊！”事故复盘**：  
   小王写完一个 Python 后端服务交给测试同事小李部署，小王在微信里发了一句：“你直接装个 Python 3.12，再 `pip install fastapi sqlalchemy` 就能跑。”结果小李装完后程序直接报错崩溃。  
   请结合今天学到的**语义化版本号**与 **`environment.yml`**，分析至少 2 个导致“小王能跑、小李报错”的真实原因，并给出工业级预防方案。

---

### 参考答案（先自己思考动手，再展开核对）

<details>
<summary>点击展开：全部练习题参考答案与 <code>debug_playground.py</code> 修复代码</summary>

#### 题 2：`debug_playground.py` 两处 Bug 定位与完整修复

1. **Bug 1（`checkout_cart` 函数）**：
   - 错误：`running_total_cents -= coupon_cents` 写在了 `for` 循环体内，导致每遍历 1 种商品就扣一次券，且在打 9 折之前就扣了券。
   - 修复：删掉循环体内的扣券行，在 `discounted_total_cents = apply_tier_discount(running_total_cents)` 之后一次性扣减 `coupon_cents`。
2. **Bug 2（`apply_tier_discount` 函数）**：
   - 错误：`if raw_total_cents > threshold_cents:` 漏掉了恰好等于 200.00 元（`20000` 分）的边界情况。
   - 修复：改为 `if raw_total_cents >= threshold_cents:`。

修复后的两个核心函数如下：

```python
def apply_tier_discount(raw_total_cents: int) -> int:
    """规则 2：原价满 200.00 元（20000 分）打 9 折。"""
    threshold_cents = 20000
    if raw_total_cents >= threshold_cents:
        discount_cents = raw_total_cents * 10 // 100
        return raw_total_cents - discount_cents
    return raw_total_cents


def checkout_cart(items: list[dict[str, int | str]], coupon_cents: int) -> int:
    """结算整张购物车，返回最终实付金额（单位：分）。"""
    running_total_cents = 0

    for item in items:
        price = int(item["unit_price_cents"])
        qty = int(item["quantity"])
        subtotal = calculate_item_subtotal(price, qty)
        running_total_cents += subtotal

    discounted_total_cents = apply_tier_discount(running_total_cents)
    final_cents = max(discounted_total_cents - coupon_cents, 0)
    return final_cents
```

#### 题 3：原理简答
- 与 M01-L01 学的 **`PATH` 环境变量的“顺序查找（最左优先）”机制**直接相关。
- `conda activate pyexpert` 会动态修改当前 PowerShell 进程的 `$env:PATH`，把 `...\envs\pyexpert` 与 `...\envs\pyexpert\Scripts` 插到最前面。此后你敲 `python`，操作系统扫描 `PATH` 时第一个命中的就是 `pyexpert\python.exe`。

#### 题 4：条件断点表达式
在 `for item in items:` 循环体内的红点上右键 → **编辑断点** → 选择 **表达式（Expression）**，填入：
```python
item["name"] == "限量手办"
```
设置完成后红点中间会出现一个等号 `=`，程序只有在条件为 `True` 时才会暂停，瞬间跳过前 386 次无关循环！

#### 题 5：“在我电脑上能跑”事故复盘
- **原因 1（未锁定主版本）**：小王半年前装的是某库的 `1.x` 版本，小李今天执行不带版本号的 `pip install` 装到了刚发布的 `2.x`（破坏性主版本更新），导致旧接口报错。
- **原因 2（隐式间接依赖差异）**：小王的全局环境里之前顺手装过其他包（比如你装的 A 包自己又依赖了 B 包，称为**传递依赖 / 间接依赖**），他没写进说明，小李的新环境里版本不一致或缺失。
- **工业级预防方案**：严禁口头传授安装命令；必须将精确的版本范围写进版本控制下的 **`environment.yml`**（或后续 M05 会学到的 `pyproject.toml` 与精确版本锁定文件 lockfile），所有人与生产容器统一用同一份配置文件构建干净环境。

</details>

---

### 自测验收清单（DoD Checklist）

完成以下全部 5 项打勾后，即可宣告 `M01-L02` 通关，进入下一节 `M01-L03`（Git 代码时光机与分支协作）：

- [ ] 成功通过 `conda env create -f .\env\environment.base.yml` 创建并激活 `pyexpert` 环境（Python 3.12）。
- [ ] 运行 `dep_conflict_demo.py`，亲眼对比了同一环境冲突与双 Conda 环境隔离的 `sys.executable` 与 `site-packages` 路径差异，并已清理临时实验环境 `demo_legacy`。
- [ ] 在 VS Code 右下角成功绑定 `Python 3.12 ('pyexpert': conda)` 解释器。
- [ ] 不使用 `print()`，仅靠断点、`F10`、`F11`、`Watch` 与 `Call Stack` 定位并修复了 `debug_playground.py` 的全部 2 处 Bug，终端输出 `[PASS]`。
- [ ] 牢记“不污染 `base`、不口头配环境、用调试器代替盲目 `print`”三条工程纪律。
