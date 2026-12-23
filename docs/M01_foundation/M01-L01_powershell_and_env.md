# M01-L01｜破除黑框恐惧：Windows PowerShell、文件系统与环境变量

> **所属阶段**：M01 计算机通识与现代开发环境基石（第 1 / 4 单元）  
> **前置依赖**：无（纯 0 基础起点）  
> **适用环境**：Windows 11 + PowerShell（5.1 / 7+ 均适用）  
> **配套文件**：
> - `demos/M01/L01/path_lookup_demo.ps1`（零 Python 依赖：`PATH` 寻址实证脚本）
> - `demos/M01/L01/env_inspector.py`（Python 视角：`os.environ` 与 `PATH` 透视器）
> - `demos/M01/L01/encoding_lab.py`（Python 视角：UTF-8 vs GBK 中文乱码复现实验）
> - `env/init_powershell_profile.ps1`（Windows 11 PowerShell UTF-8 与常用快捷函数配置）

---

## 0. 本节学习导航与知识点难度分析

很多人学编程的第一道心理阴影不是代码，而是那个“黑漆漆、只能敲英文、稍微敲错就飘红报错”的窗口。今天这节课的目标非常明确：**把黑框彻底变成透明的玻璃窗**——让你看清它背后到底发生了什么，从此像资深后端工程师一样精准、优雅地操控计算机。

### 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 进程、终端（Terminal）与壳程序（Shell）的本质区别 | `L1` | 误以为“黑框”本身就是电脑或就是 Python，分不清“窗口外壳”和“干活的翻译官”。 |
| 文件系统树、绝对路径、相对路径（`.` / `..`）与 PowerShell 高频命令 | `L1` | 习惯了鼠标双击找文件，切换到命令行后经常“迷路”（不知道自己当前在哪个文件夹），或把正斜杠 `/` 与反斜杠 `\` 混用搞懵。 |
| **环境变量（Environment Variables）与 `PATH` 寻址机制** | `L2` | 装完一个软件，在终端敲名字却报错“无法将项识别为可运行程序”，完全不知道操作系统到底去哪找这个程序；改完环境变量不知道为什么“当前窗口不生效、必须重开窗口”。 |
| **字符编码（UTF-8 vs GBK）与 Windows 乱码真相** | `L2` | 看到 `浣犲ソ` 这种乱码以为文件损坏了，不知道其本质是“写入和读取用了两套不同的汉字密码本”，更不知道 Windows 历史默认的 GBK（CP936）与后端世界通用的 UTF-8 之间的冲突。 |

### 本节学完后你能做到什么（DoD 验收目标）
1. **盲操文件系统**：不碰鼠标，仅用 PowerShell 命令完成目录创建、切换、复制、内容搜索、文本查看与清理。
2. **讲清底层寻址链路**：能用自己的话完整解释“当我在终端敲下 `python` 并按下回车时，操作系统在幕后到底经历了哪几步”。
3. **根治 Windows 乱码**：理解 UTF-8 与 GBK 的差异，并成功配置好自己的 PowerShell UTF-8 开发环境。

---

## 1. 破除黑框恐惧：进程、终端与 Shell 到底是什么？

在打开命令行之前，我们先用 3 分钟把三个高频词彻底讲透——以后无论在 Windows、macOS 还是 Linux 服务器上，它们都是同一个意思。

### 1.1 三个核心术语的大白话解释

- **操作系统（Operating System, OS）**：电脑里的“大管家”（比如 Windows 11、Linux）。它直接管着 CPU、内存、硬盘和网卡；任何程序想读硬盘文件或发网络数据，都必须向操作系统打申请，绝不能自己硬抢。
- **进程（Process）**：一个“正在运行中的程序实例”。你硬盘上的微信安装包或 `notepad.exe` 只是一堆静态文件；当你双击它，操作系统把它加载到内存里跑起来，并分配一个唯一编号 **PID（Process ID，进程号）**，此时它才叫一个“进程”。你开两个记事本窗口，就是两个互不干扰的进程。
- **终端（Terminal）**：你眼睛看到的那个“黑框窗口软件”（比如 Windows 11 自带的 **Windows Terminal**）。它本质上是个**显示器和键盘的传话筒**——只负责把你敲的字传给里面的翻译官，再把翻译官吐出来的文字画在屏幕上。
- **Shell（壳程序）**：真正住在这个窗口里的**指令翻译官**（Windows 11 默认的现代 Shell 是 **PowerShell**，Linux 服务器常见的是 **Bash**）。操作系统核心（Kernel）只懂极其底层的机器指令，Shell 像一层“外壳”包在操作系统外面：你用人类可读的命令（如 `Get-ChildItem` 或 `ls`）告诉 Shell，Shell 翻译给操作系统去干活，再把结果打印回终端给你看。

```mermaid
flowchart LR
    User["你（敲键盘命令）"] --> Terminal["终端 Terminal\n（只负责显示与收发字符的窗口）"]
    Terminal --> Shell["Shell 翻译官\n（PowerShell / Bash）"]
    Shell --> OS["操作系统内核 OS\n（真正操作硬盘/内存/启动进程）"]
    OS --> Proc["目标进程\n（如 python.exe / git.exe）"]
    Proc -.->|返回输出结果| Terminal
```

### 1.2 为什么资深后端都用命令行，而不用鼠标点？

你可能会问：“Windows 图形界面（GUI，Graphical User Interface）这么直观，为什么后端工程师还要学命令行（CLI，Command-Line Interface）？”

主要有三个无法替代的工程原因：
1. **生产服务器没有显示器**：真实部署 Python 后端服务的云服务器几乎全是纯命令行界面的 Linux，根本没有“桌面”和“鼠标”给你点。
2. **可复现、可自动化**：用鼠标点 10 次配置步骤，换台电脑或者过两周你自己就忘了；而 5 行命令写进脚本文件，跑一万次结果一模一样。
3. **可组合（管道 Pipeline）**：命令行可以把前一个命令的输出直接喂给下一个命令处理（比如“找出今天所有包含 ERROR 的日志行并统计前 10 名”），鼠标根本做不到。

### 1.3 立刻打开你的 Windows 11 PowerShell

在 Windows 11 上，按快捷键 `Win + X`，在弹出的左下角菜单中点击 **“终端（Terminal）”**（或者按 `Win` 键直接搜索 `PowerShell` 并打开）。

输入第一条命令，确认你的 PowerShell 版本与当前工作目录：

```powershell
$PSVersionTable.PSVersion
```

**预期终端输出**（版本号细节可能略有不同，Windows 11 自带的是 5.1，若自行安装了新版则是 7.x，本课程两者均兼容）：

```text
Major  Minor  Build  Revision
-----  -----  -----  --------
5      1      26100  10248
```

> **提示**：你看到的 `$PSVersionTable` 里的 `$` 符号，在 PowerShell 中代表**变量（Variable）**——就像数学里的 `x`，用来存放某个值。

---

## 2. 像 GPS 一样驾驭文件系统：路径与 PowerShell 高频命令

### 2.1 文件系统是一棵倒立的树

硬盘上的所有文件夹（专业称 **目录，Directory**）和文件，都按“树状层级”组织。在 Windows 上，每个磁盘分区（如 `C:\`、`E:\`）都是一棵树的树根（**根目录，Root Directory**）。

当你在命令行里工作时，你的 Shell 永远“站”在某一个具体目录里，这个位置叫做 **当前工作目录（Current Working Directory, CWD）**——就像你在地图上的“当前位置蓝点”。

- **绝对路径（Absolute Path）**：从磁盘根目录一路写到目标的“完整门牌号”。不管你当前站在哪，绝对路径永远指向同一个地方。例如：`E:\workspace\pythonExpert\MASTER_PLAN.md`。
- **相对路径（Relative Path）**：以“你当前站的位置”为起点的指路方式。记住两个全世界通用的特殊符号：
  - `.`（一个点）：代表**当前目录**。
  - `..`（两个点）：代表**上一级父目录**。

举个例子：假如你当前正站在 `E:\workspace\pythonExpert`：
- `./docs/M01_foundation` 或 `.\docs\M01_foundation` 指向的是 `E:\workspace\pythonExpert\docs\M01_foundation`。
- `..` 指向的是上一级 `E:\workspace`。

> **Windows 路径分隔符小贴士**：Windows 传统使用反斜杠 `\`（如 `demos\M01\L01`），而 Linux/macOS 及网页网址使用正斜杠 `/`（如 `demos/M01/L01`）。好消息是：**PowerShell 和 Python 都同时兼容正斜杠 `/` 和反斜杠 `\`**！另外在编程语言的字符串里，`\` 常被当成 **转义字符（Escape Character，用来表示换行 `\n`、制表符 `\t` 等特殊含义的前缀）**，写 Windows 路径容易“误伤”；所以后续写 Python 代码时，统一用 `/` 或 Python 内置的 `pathlib` 路径工具（会在 M02 专门学习）能省去无数麻烦。

### 2.2 必须肌肉记忆的 10 个 PowerShell 高频命令

PowerShell 的原生命令遵循非常规范的 **`动词-名词`（Verb-Noun）** 命名法（例如 `Get-ChildItem` 表示“获取子项”），专业名称叫 **Cmdlet（Command-let，轻量命令）**。为了照顾从 Linux/macOS 转过来的开发者，PowerShell 内置了大量短别名（**Alias，别名**，即命令的快捷外号）。

| 场景 | PowerShell 原生命令（推荐理解） | 常用短别名（顺手敲） | 作用大白话 |
| :--- | :--- | :--- | :--- |
| 查看我在哪 | `Get-Location` | `pwd` | 打印当前工作目录（Print Working Directory） |
| 切换目录 | `Set-Location <路径>` | `cd <路径>` | 走进某个目录（Change Directory） |
| 列出目录内容 | `Get-ChildItem` | `ls` / `dir` | 看看当前目录里有哪些文件和文件夹 |
| 创建文件夹 | `New-Item -ItemType Directory <名>` | `mkdir <名>` | 新建一个空目录 |
| 创建空文件 | `New-Item -ItemType File <名>` | — | 新建一个空文件 |
| 查看文件内容 | `Get-Content <文件>` | `cat <文件>` | 把文本文件的内容打印到终端 |
| 复制文件/目录 | `Copy-Item <源> <目标>` | `cp` | 复制（复制整个文件夹需加 `-Recurse` 递归参数） |
| 移动/重命名 | `Move-Item <源> <目标>` | `mv` | 移动位置，或者在同一目录下改名 |
| 删除文件/目录 | `Remove-Item <目标>` | `rm` | **注意：命令行删除不进回收站！**删非空目录需加 `-Recurse` |
| 搜索文本内容 | `Select-String -Pattern "<词>" -Path <文件>` | `sls` | 在文件里搜索包含指定关键词的行 |

### 2.3 动手演练：1 分钟完成一次完整的文件操作闭环

请打开 PowerShell，逐条敲入以下命令（不要一次性全复制，感受每一步的反馈），并核对预期输出：

**① 进入我们的课程工作区并确认当前位置**（如果你的学习目录放在其他盘符，请把 `E:\workspace\pythonExpert` 替换为你自己的实际路径）：

```powershell
cd E:\workspace\pythonExpert
pwd
```

预期输出：

```text
Path
----
E:\workspace\pythonExpert
```

**② 列出工作区文件（加上 `-Force` 可以连同 `.gitignore` 这种隐藏文件一起显示）：**

```powershell
ls -Force
```

预期输出（包含你当前工作区里的目录和文件）：

```text
    目录: E:\workspace\pythonExpert

Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
d-----        2026/12/23     22:45                demos
d-----        2026/12/23     22:45                docs
d-----        2026/12/23     22:45                env
-a----        2026/12/23     22:37          57292 MASTER_PLAN.md
```

> **看懂 `Mode` 列**：开头是 `d` 表示 **Directory（文件夹）**，开头是 `-` 表示普通文件。

**③ 在临时目录建一个练手沙盒，创建文件、写入内容、搜索、查看并清理：**

```powershell
mkdir $env:TEMP\ps_practice -Force | Out-Null
cd $env:TEMP\ps_practice
Set-Content -Path note.txt -Value "Day 1: PowerShell is transparent!`nDay 2: Next stop is Conda." -Encoding UTF8
cat note.txt
```

预期输出：

```text
Day 1: PowerShell is transparent!
Day 2: Next stop is Conda.
```

> **符号小拆解**：
> - `|` 叫 **管道符（Pipe）**：把左边命令的输出，像接水管一样直接传给右边命令处理。`| Out-Null` 的意思是“把左边烦人的创建成功回显倒进黑洞（不打印到屏幕）”。
> - `` `n `` 在 PowerShell 双引号字符串里代表**换行符（Newline）**（注意反引号 `` ` `` 在键盘左上角 `Esc` 下方）。

**④ 用 `Select-String` 搜索包含 `Conda` 的行，并最后退回课程目录、清理沙盒：**

```powershell
Select-String -Path note.txt -Pattern "Conda"
cd E:\workspace\pythonExpert
Remove-Item -Path $env:TEMP\ps_practice -Recurse -Force
```

预期输出：

```text
note.txt:2:Day 2: Next stop is Conda.
```

看到 `note.txt:2:...` 了吗？它直接告诉你在 `note.txt` 的**第 2 行**命中了关键词。以后排查几万行线上报错日志，这就是你的显微镜。

---

## 3. L2 核心难点一：环境变量与 `PATH` 寻址真相

从这里开始进入本节第一个 **L2（中等难度）** 知识点。90% 的新手在配开发环境时都被 `xxx 不是内部或外部命令` 或 `The term 'python' is not recognized...` 折磨过——学完这一节，你这辈子都不会再被它吓到。

### 3.1 四段式 Demo 设计卡（环境变量与 `PATH` 寻址）

- **生活类比引入**：
  把操作系统想象成一个“只认门牌号的快递员”。你想找一个叫 `python` 的人办事，如果直接喊名字 `python`，快递员怎么知道他住在 `C:\` 还是 `D:\` 几百万个文件夹里的哪一个？
  为了省事，操作系统手里攥着一张**“常用通讯录”**，这张通讯录就叫 **`PATH` 环境变量**——里面按顺序写了几十个文件夹路径。每次你在终端只敲程序名，操作系统就拿着通讯录**从第 1 行往下挨个文件夹翻找**，找到第一个同名的可执行文件就立刻启动它；如果翻完整本通讯录都没找到，它就会摊手报错：`CommandNotFound`！
- **最小可运行代码**：
  1. 零 Python 依赖版：`demos/M01/L01/path_lookup_demo.ps1`（现场造一个自定义命令 `hello_backend.cmd`，亲眼见证加入 `PATH` 前后从报错到成功的瞬间变化）。
  2. Python 视角版：`demos/M01/L01/env_inspector.py`（用 Python 透视 `os.environ`、`PATH` 分隔列表与 `shutil.which()` 寻址结果）。
- **预期观测现象**：
  - 未加入 `PATH` 时，直接敲 `hello_backend` 必然触发红字报错；但敲它的完整绝对路径却能正常运行。
  - 把目录追加到 `$env:PATH` 后，再敲 `hello_backend`（不带路径）瞬间成功输出 `[SUCCESS]`，且 `Get-Command` 精准指向该文件。
- **揭示的底层原理**：
  1. **环境变量（Environment Variable）** 是操作系统挂在每个进程身上的“键值对（`Key=Value`）配置便签”，用来传递路径（`PATH`）、用户名（`USERNAME`）、编码（`PYTHONUTF8`）以及后端项目中的数据库密码/运行环境（`APP_ENV=prod`）。
  2. **作用域与单向继承铁律**：子进程启动时会**拷贝一份**父进程的环境变量；子进程里修改环境变量**只影响自己和它的子进程，绝不会反向修改父进程（终端）或 Windows 全局设置**。这也是为什么你在 Windows“系统属性”里改完环境变量后，**已经打开的旧终端看不到新值，必须重开一个新终端**（因为旧终端的环境变量是在它启动那一刻拷贝的快照）。

### 3.2 什么是环境变量？为什么后端开发离不开它？

在真实的企业级后端开发中，环境变量有两大核心使命：
1. **操作系统基础设施配置**：最典型的就是 `PATH`（去哪找命令）、`TEMP`（临时文件放哪）、`USERPROFILE`（当前用户主目录）。
2. **代码与敏感配置解耦（12-Factor App 原则，即工业界公认的现代后端应用十二条架构规范之一：配置与代码分离）**：
   - **天真写法（线上灾难）**：把数据库密码 `DB_PASSWORD = "MySecret123!"` 直接写死在 Python 代码里，然后一不小心提交到了 Git 仓库——不到 5 分钟就会被全网爬虫扫走，数据库惨遭勒索清空。
   - **工业界标准写法**：代码里只写 `os.environ["DB_PASSWORD"]`，密码本身通过环境变量注入到运行进程中。同一份代码，在本地开发机读本地测试库，放到生产服务器读生产库，代码一行不用改，密码永不进仓库。

> **Windows 11 进阶小知识：为什么“环境变量”设置界面里有两个 `Path`？**  
> 如果你在 Windows 搜索栏打开“编辑系统环境变量”，会看到上下两个框：**“用户变量”**（只对你当前登录的 Windows 账号生效）和**“系统变量”**（对这台电脑的所有账号生效），且两边都有 `Path`。当你打开终端时，Windows 会自动把它们**拼接合并**成一条完整的 `PATH`（系统 `Path` 在前，用户 `Path` 在后）。日常开发优先修改**用户变量**即可，既安全又不需要管理员权限。

在 PowerShell 中，所有环境变量都通过 `$env:变量名` 访问（Windows 环境变量名不区分大小写，但行业习惯全大写）：

```powershell
$env:USERNAME
$env:USERPROFILE
```

预期输出（以你自己的 Windows 用户名显示）：

```text
Upsil
C:\Users\Upsil
```

### 3.3 实操实验 A：零依赖亲手见证 `PATH` 寻址（立刻可跑）

> **目标文件路径**：`demos/M01/L01/path_lookup_demo.ps1`  
> **为什么先跑它**：因为下一节（M01-L02）我们才会统一安装 Conda 和 Python 3.12，这个脚本**完全不依赖 Python**，任何刚装好 Windows 11 的电脑现在就能直接跑通！

完整脚本代码（`demos/M01/L01/path_lookup_demo.ps1`）：

```powershell
<#
.SYNOPSIS
    M01-L01 难点 Demo（零 Python 依赖版）：亲眼见证 PATH 环境变量如何决定“命令能不能运行”
.DESCRIPTION
    本脚本无需预先安装 Python，可直接在任意 Windows 11 PowerShell 中运行：
    1. 在临时目录创建一个自定义可执行脚本 hello_backend.cmd。
    2. 在未加入 PATH 时直接输入 hello_backend，观察系统如何报 CommandNotFoundException。
    3. 仅在当前进程中把该目录追加到 $env:PATH，再次直接输入 hello_backend，观察它瞬间生效。
    4. 演示结束后自动恢复原 PATH 并清理临时目录，不污染你的电脑。
#>

$ErrorActionPreference = 'Stop'

# 保存原始 PATH，结束时恢复
$originalPath = $env:PATH
$sandboxDir = Join-Path $env:TEMP "pyexpert_m01_l01_path_lab"

try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  M01-L01 实验：揭开 'command not found' 与 PATH 寻址的真相" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan

    # 第 1 步：创建一个临时目录，并在里面放一个极简的命令行程序 hello_backend.cmd
    New-Item -ItemType Directory -Path $sandboxDir -Force | Out-Null
    $cmdFile = Join-Path $sandboxDir "hello_backend.cmd"
    $cmdContent = @"
@echo off
echo [SUCCESS] Hello! I am custom command 'hello_backend' running from: %~dp0
"@
    # .cmd 批处理脚本用 ASCII 编码写入，确保在任何 Windows 区域设置下 cmd.exe 都能稳定执行
    Set-Content -Path $cmdFile -Value $cmdContent -Encoding ASCII

    Write-Host "`n[步骤 1] 已在临时目录创建程序文件：" -ForegroundColor Yellow
    Write-Host "         $cmdFile"

    # 第 2 步：在未加入 PATH 时直接尝试运行 hello_backend
    Write-Host "`n[步骤 2] 现在目录尚未加入 PATH，尝试直接运行 'hello_backend'..." -ForegroundColor Yellow
    try {
        hello_backend
    } catch {
        Write-Host "[预期报错] 系统找不到该命令！" -ForegroundColor Red
        Write-Host "           报错摘要：$($_.Exception.Message)" -ForegroundColor DarkRed
    }

    # 第 3 步：验证使用“绝对路径”其实可以直接运行它
    Write-Host "`n[步骤 3] 只要给出完整绝对路径，系统就能直接找到并运行它：" -ForegroundColor Yellow
    & $cmdFile

    # 第 4 步：把临时目录加入当前终端会话的 PATH 环境变量
    Write-Host "`n[步骤 4] 将临时目录追加到当前会话的 `$env:PATH：" -ForegroundColor Yellow
    $env:PATH = "$env:PATH;$sandboxDir"
    Write-Host "         已追加：$sandboxDir"

    # 用 Get-Command 透视操作系统现在是如何找到它的
    $resolved = Get-Command hello_backend
    Write-Host "         Get-Command 寻址结果：$($resolved.Source)" -ForegroundColor Green

    # 第 5 步：再次直接敲名字 hello_backend（不写任何路径！）
    Write-Host "`n[步骤 5] 再次直接输入 'hello_backend'（不带路径）：" -ForegroundColor Yellow
    hello_backend

    Write-Host "`n[结论] 你在终端敲的任何命令名，本质上都是操作系统按顺序遍历 PATH 里的文件夹，" -ForegroundColor Cyan
    Write-Host "       找到第一个同名可执行文件并启动它。找不到就会报 CommandNotFound！" -ForegroundColor Cyan
}
finally {
    # 恢复现场，不留垃圾
    $env:PATH = $originalPath
    if (Test-Path $sandboxDir) {
        Remove-Item -Path $sandboxDir -Recurse -Force
    }
    Write-Host "`n[清理完成] 已恢复原始 PATH 并删除临时实验目录。" -ForegroundColor DarkGray
}
```

**运行命令**（在 `E:\workspace\pythonExpert` 目录下）：

```powershell
.\demos\M01\L01\path_lookup_demo.ps1
```

> **首次运行 `.ps1` 脚本前的权限小提示**：Windows 11 默认禁止运行本地 `.ps1` 脚本。如果下面命令飘红报“在此系统上禁止运行脚本”，请先运行这一行安全解锁命令（仅对当前用户生效，输入 `Y` 回车确认），然后再重新运行脚本：
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```
> *（脚本第 3 步中的 `& $cmdFile` 里，`&` 是 PowerShell 的**调用运算符（Call Operator）**，意思是“把后面变量里存的路径当成可执行程序来运行”。）*

**预期终端输出**（请重点盯住 `[步骤 2]` 与 `[步骤 5]` 的对比）：

```text
============================================================
  M01-L01 实验：揭开 'command not found' 与 PATH 寻址的真相
============================================================

[步骤 1] 已在临时目录创建程序文件：
         C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l01_path_lab\hello_backend.cmd

[步骤 2] 现在目录尚未加入 PATH，尝试直接运行 'hello_backend'...
[预期报错] 系统找不到该命令！
           报错摘要：The term 'hello_backend' is not recognized as the name of a cmdlet, function, script file, or operable program...

[步骤 3] 只要给出完整绝对路径，系统就能直接找到并运行它：
[SUCCESS] Hello! I am custom command 'hello_backend' running from: C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l01_path_lab\

[步骤 4] 将临时目录追加到当前会话的 $env:PATH：
         已追加：C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l01_path_lab
         Get-Command 寻址结果：C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l01_path_lab\hello_backend.cmd

[步骤 5] 再次直接输入 'hello_backend'（不带路径）：
[SUCCESS] Hello! I am custom command 'hello_backend' running from: C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l01_path_lab\

[结论] 你在终端敲的任何命令名，本质上都是操作系统按顺序遍历 PATH 里的文件夹，
       找到第一个同名可执行文件并启动它。找不到就会报 CommandNotFound！

[清理完成] 已恢复原始 PATH 并删除临时实验目录。
```

### 3.4 敲下 `python` 回车后，操作系统到底经历了哪 5 步？

结合刚才的实验，你现在可以用一张图彻底掌握命令执行的幕后真相：

```mermaid
flowchart TD
    A["1. 你在 PowerShell 输入 python 并回车"] --> B["2. Shell 拆分命令名与参数\n（检查是否为内置命令/函数/别名）"]
    B -->|不是内置命令| C["3. 读取当前会话的 PATH 环境变量\n（按英文分号 ; 拆成目录列表）"]
    C --> D["4. 从上到下逐个目录扫描\n结合 PATHEXT（.exe / .cmd / .bat）查找 python.*"]
    D -->|在某个目录命中！| E["5. 操作系统创建新进程（分配 PID）\n拷贝当前环境变量并运行 python.exe"]
    D -->|全部目录翻完都没找到| F["报错：CommandNotFoundException\n（无法将 'python' 识别为可运行程序）"]
```

> **为什么敲 `python` 不用写后缀 `.exe` 也能找到？**  
> 因为 Windows 还有一个搭档环境变量叫 **`PATHEXT`（可执行文件扩展名列表）**，你可以在 PowerShell 中敲 `$env:PATHEXT` 查看，它默认包含 `.COM;.EXE;.BAT;.CMD;...`。当你输入 `python` 时，系统会自动按这个后缀顺序帮你尝试补全成 `python.exe`、`python.cmd` 等文件！
>
> **资深工程师排错秘籍**：以后只要怀疑“我到底运行的是电脑里哪一个版本的 `python` / `git` / `docker`？”，立刻在 PowerShell 里敲：
> ```powershell
> where.exe python
> ```
> 或
> ```powershell
> Get-Command python -All
> ```
> 它会按 `PATH` 优先级把**所有同名程序**全部列出来——排在**第一行**的，就是真正被执行的那一个！（如果排第一的是 `WindowsApps\python.exe`，那就是著名的微软商店假桩坑，详见第 5 节踩坑清单。）

### 3.5 实操实验 B：用 Python 透视 `os.environ` 与进程隔离

> **目标文件路径**：`demos/M01/L01/env_inspector.py`  
> **运行前提**：如果你电脑上已经装好了 Python（或学完下一节 M01-L02 装好 Conda 后回来运行），强烈建议亲自跑一遍！如果你当前完全 0 基础、电脑上还没装 Python，可以先通读代码逻辑和预期输出，等 M01-L02 配好 Conda 环境后再回来运行复验。  
> **0 基础阅读心态提示**：此时你**完全不需要**看懂或背诵里面的 Python 语法（比如 `def`、`-> None`、`if __name__ == "__main__":`，这些会在 M02 逐行拆解）。今天你只需把它当成一台**透视镜工具**来运行，重点盯住终端打印出来的现象和结论！

完整代码（`demos/M01/L01/env_inspector.py`）：

```python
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
```

**运行命令**（先在 PowerShell 里临时注入一个自定义变量 `APP_ENV`，再运行脚本观察它如何被子进程继承）：

```powershell
$env:APP_ENV = "development"
python demos/M01/L01/env_inspector.py
echo "回到父终端检查 PYEXPERT_TEMP_FLAG: [$env:PYEXPERT_TEMP_FLAG]"
```

**预期终端输出（缩略示意）**：

```text
================================================================
  1. 当前进程的核心环境变量快照
================================================================
当前进程 PID        : 18420
父进程 PID (PPID)   : 12056
Python 解释器路径   : C:\Users\你的用户名\miniconda3\envs\pyexpert\python.exe
环境变量总数        : 58 个

  USERNAME             = 你的用户名
  USERPROFILE          = C:\Users\你的用户名
  TEMP                 = C:\Users\你的用户名\AppData\Local\Temp
  PYTHONUTF8           = 1
  CONDA_DEFAULT_ENV    = pyexpert
  APP_ENV              = development

================================================================
  2. PATH 寻址目录列表（按搜索优先级从上到下排列）
================================================================
操作系统 PATH 分隔符: ';'
PATH 共包含目录数   : 28 个（以下展示前 12 个）

   1. [OK  ] C:\Users\你的用户名\miniconda3\envs\pyexpert
   2. [OK  ] C:\Users\你的用户名\miniconda3\envs\pyexpert\Scripts
   3. [OK  ] C:\Windows\system32
  ...

================================================================
  3. 模拟终端命令寻址（shutil.which）
================================================================
  命令 'python              ' -> 找到！位于: C:\Users\你的用户名\miniconda3\envs\pyexpert\python.exe
  命令 'powershell          ' -> 找到！位于: C:\Windows\System32\WindowsPowerShell\v1.0\powershell.EXE
  命令 'git                 ' -> 找到！位于: C:\Program Files\Git\cmd\git.EXE
  命令 'docker              ' -> 找到！位于: C:\Program Files\Docker\Docker\resources\bin\docker.EXE
  命令 'not_a_real_tool_xyz ' -> 未找到！（终端将报 CommandNotFound）

================================================================
  4. 进程级环境变量隔离实验
================================================================
  修改前 os.environ.get('PYEXPERT_TEMP_FLAG') = None
  修改后 os.environ.get('PYEXPERT_TEMP_FLAG') = 'only_visible_inside_this_process'
  提示：脚本退出回到 PowerShell 后，执行 `echo $env:PYEXPERT_TEMP_FLAG` 会发现它是空的。
        因为子进程无法反向修改父进程（终端）的环境变量！
回到父终端检查 PYEXPERT_TEMP_FLAG: []
```

---

## 4. L2 核心难点二：字符编码（UTF-8）与 Windows 乱码终结方案

计算机底层只认识 `0` 和 `1`（二进制）。那它是怎么在硬盘里存下 `"你好，后端工程师！"` 这 9 个汉字的呢？答案是靠一本**“汉字 ↔ 二进制数字”对照字典**，这本字典就叫做 **字符编码（Character Encoding）**。

### 4.1 为什么 Windows 下特别容易出现中文乱码？

历史上计算机世界出现过很多本“密码本”：
- **ASCII（美国信息交换标准代码）**：最早的密码本，只收了 128 个英文字母、数字和标点（1 个字符占 1 字节），根本没有中文。
- **GBK / CP936**：中国大陆早期制定的中文扩展密码本（1 个汉字占 2 字节）。为了兼容几十年前的老旧中文软件，简体中文版 Windows 的控制台和部分系统底层接口（API，Application Programming Interface，即程序之间互相调用的约定入口）历史上长期默认使用 **GBK（代码页 936）**。
- **UTF-8（Unicode Transformation Format - 8-bit）**：**现代互联网与后端开发的全球唯一事实标准**。它能表示地球上几乎所有语言文字以及 Emoji 表情（英文占 1 字节，常见汉字占 3 字节）。Linux、macOS、Docker 容器、PostgreSQL、Redis 以及网页前后端传输的数据（JSON）全世界默认都是 UTF-8。

**乱码的本质**：从来不是“文件坏了”，而是**“写入时用了 UTF-8 密码本，读取时却傻乎乎地拿 GBK 密码本去硬翻译”**！

### 4.2 四段式 Demo 设计卡（UTF-8 vs GBK 乱码复现）

- **生活类比引入**：你用“摩斯密码本 A”把“你好”加密成一串电报发给朋友，结果朋友拿了一本完全不同的“电报码本 B”去翻译，译出来的自然是牛头不对马嘴的“浣犲ソ”。
- **最小可运行代码**：`demos/M01/L01/encoding_lab.py`。
- **预期观测现象**：
  - 同样的 9 个字 `"你好，后端工程师！"`，UTF-8 占 27 字节，GBK 占 18 字节，十六进制字节流完全不同。
  - 将 UTF-8 字节强行用 GBK 解码，屏幕上立刻蹦出经典乱码 `浣犲ソ锛屽悗绔伐绋嬪笀锛`。
- **揭示的底层原理**：
  - 在 Windows 上写 Python，如果 `open("a.txt")` **不显式写 `encoding="utf-8"`**，在未开启 `PYTHONUTF8=1` 时 Python 会跟随 Windows 区域设置默认用 `cp936`（GBK），一旦读到队友在 Mac/Linux 上写的 UTF-8 文件就会立刻报错 `UnicodeDecodeError` 或静默乱码！
  - **后端工程铁律**：① 环境层开启 `PYTHONUTF8=1` 并将终端统一为 UTF-8（代码页 `65001`）；② 代码层读写任何文本文件永远显式声明 `encoding="utf-8"`。

### 4.3 实操实验 C：现场复现中文乱码

> **0 基础阅读心态提示**：同上，不需要逐行背诵 Python 语法，重点看第 `[2]` 步的字节数对比与第 `[3]` 步的乱码现象即可。

完整代码（`demos/M01/L01/encoding_lab.py`）：

```python
"""
M01-L01 难点 Demo：字符编码（UTF-8 vs GBK）与 Windows 中文乱码真相

运行方式（在项目根目录 e:\\workspace\\pythonExpert 下）：
    python demos/M01/L01/encoding_lab.py

演示目标：
1. 展示同一句中文在 UTF-8（全球通用标准）与 GBK（Windows 简体中文历史默认编码）下
   对应的底层十六进制字节完全不同。
2. 现场复现“UTF-8 编码写入，却用 GBK 错误解码”导致的经典中文乱码（如 '浣犲ソ'）。
3. 演示读写文本文件时显式指定 encoding="utf-8" 的工程铁律。
"""

from __future__ import annotations

import locale
import sys
import tempfile
from pathlib import Path


def main() -> None:
    sample_text = "你好，后端工程师！"

    print("=" * 64)
    print("  M01-L01 实验：为什么 Windows 下经常出现中文乱码？")
    print("=" * 64)

    # 1. 查看当前 Python 运行环境的编码配置
    print("\n[1] 当前 Python 编码环境诊断：")
    print(f"  sys.getdefaultencoding()       = {sys.getdefaultencoding()}")
    print(f"  sys.stdout.encoding            = {sys.stdout.encoding}")
    print(f"  locale.getpreferredencoding()  = {locale.getpreferredencoding(False)}")
    print(f"  sys.flags.utf8_mode            = {sys.flags.utf8_mode}  (1 表示已开启 PYTHONUTF8=1)")

    # 2. 对比同一句中文在不同编码规则下的“二进制翻译结果”
    utf8_bytes = sample_text.encode("utf-8")
    gbk_bytes = sample_text.encode("gbk")

    print("\n[2] 同一句中文的底层字节对比：")
    print(f"  原始文本 : {sample_text}")
    print(f"  UTF-8    : 占用 {len(utf8_bytes):>2} 字节 -> {utf8_bytes.hex(' ')}")
    print(f"  GBK      : 占用 {len(gbk_bytes):>2} 字节 -> {gbk_bytes.hex(' ')}")
    print("  观察结论 : 在 UTF-8 中一个常见汉字占 3 字节；在 GBK 中占 2 字节，字节序列完全不同！")

    # 3. 复现经典乱码现场：用 UTF-8 写入，却拿 GBK 的字典去硬读
    print("\n[3] 乱码复现实验（UTF-8 字节被错误当成 GBK 解码）：")
    garbled = utf8_bytes.decode("gbk", errors="replace")
    print(f"  错误解码结果 : {garbled}")
    print("  真相揭晓     : 乱码不是文件坏了，而是“写入用的密码本”和“读取用的密码本”不一致！")

    # 4. 工程正确示范：永远显式声明 encoding="utf-8"
    print("\n[4] 工程标准做法：文件读写永远显式指定 encoding='utf-8'")
    with tempfile.TemporaryDirectory(prefix="pyexpert_enc_") as tmp_dir:
        demo_file = Path(tmp_dir) / "greeting.txt"
        demo_file.write_text(sample_text, encoding="utf-8")

        correct_read = demo_file.read_text(encoding="utf-8")
        print(f"  写入文件       : {demo_file.name}")
        print(f"  UTF-8 正确读取 : {correct_read}")


if __name__ == "__main__":
    main()
```

**运行命令**（待安装 Python 后运行）：

```powershell
python demos/M01/L01/encoding_lab.py
```

**预期终端输出**：

```text
================================================================
  M01-L01 实验：为什么 Windows 下经常出现中文乱码？
================================================================

[1] 当前 Python 编码环境诊断：
  sys.getdefaultencoding()       = utf-8
  sys.stdout.encoding            = utf-8
  locale.getpreferredencoding()  = utf-8
  sys.flags.utf8_mode            = 1  (1 表示已开启 PYTHONUTF8=1)

[2] 同一句中文的底层字节对比：
  原始文本 : 你好，后端工程师！
  UTF-8    : 占用 27 字节 -> e4 bd a0 e5 a5 bd ef bc 8c e5 90 8e e7 ab af e5 b7 a5 e7 a8 8b e5 b8 88 ef bc 81
  GBK      : 占用 18 字节 -> c4 e3 ba c3 a3 ac ba f3 b6 cb b9 a4 b3 cc ca a6 a3 a1
  观察结论 : 在 UTF-8 中一个常见汉字占 3 字节；在 GBK 中占 2 字节，字节序列完全不同！

[3] 乱码复现实验（UTF-8 字节被错误当成 GBK 解码）：
  错误解码结果 : 浣犲ソ锛屽悗绔伐绋嬪笀锛
  真相揭晓     : 乱码不是文件坏了，而是“写入用的密码本”和“读取用的密码本”不一致！

[4] 工程标准做法：文件读写永远显式指定 encoding='utf-8'
  写入文件       : greeting.txt
  UTF-8 正确读取 : 你好，后端工程师！
```

### 4.4 一劳永逸：配置你的 Windows 11 PowerShell 开发环境

为了让你在未来 6 个月的学习中彻底告别中文乱码，并拥有 `ll`、`mkcd`、`showpath` 三个顺手小工具，我们准备好了标准初始化脚本 **`env/init_powershell_profile.ps1`**。

完整脚本内容（`env/init_powershell_profile.ps1`）：

```powershell
<#
.SYNOPSIS
    Windows 11 PowerShell 开发环境初始化脚本（M01-L01 配套）
.DESCRIPTION
    1. 将当前 PowerShell 会话的输入/输出编码统一为 UTF-8，告别中文乱码。
    2. 设置 PYTHONUTF8=1 与 PYTHONIOENCODING=utf-8，确保 Python 读写文件与控制台默认使用 UTF-8。
    3. 提供若干开发高频实用函数（如 ll、mkcd、showpath），并保持原汁原味的 PowerShell 体验。
.USAGE
    方式一（仅对当前终端窗口临时生效）：
        . .\env\init_powershell_profile.ps1
    方式二（写入个人 $PROFILE，以后每次打开 PowerShell 自动生效）：
        详见 docs/M01_foundation/M01-L01_powershell_and_env.md
#>

# 1. 统一控制台代码页与 .NET 输入/输出编码为 UTF-8
#    chcp 65001 将底层控制台代码页切换为 UTF-8，Out-Null 隐藏 "Active code page: 65001" 提示
try {
    chcp 65001 | Out-Null
} catch {
    # 某些非交互式宿主环境不支持 chcp，忽略即可
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[Console]::InputEncoding  = $utf8NoBom
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding           = $utf8NoBom

# 让 PowerShell 5.1 的重定向符号（> / >>）及 Out-File 默认使用 UTF-8
$PSDefaultParameterValues['Out-File:Encoding']    = 'utf8'
$PSDefaultParameterValues['Set-Content:Encoding'] = 'utf8'

# 2. 为 Python 强制开启全局 UTF-8 模式（PEP 540，Python 3.7+ 原生支持）
$env:PYTHONUTF8       = '1'
$env:PYTHONIOENCODING = 'utf-8'

# 3. 实用快捷函数（模拟后端常用的 Linux/macOS 顺手体验）
function ll {
    <# 列出当前目录所有文件（含隐藏文件） #>
    param([string]$Path = '.')
    Get-ChildItem -Path $Path -Force
}

function mkcd {
    <# 创建目录并立即进入该目录 #>
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )
    New-Item -ItemType Directory -Path $Path -Force | Out-Null
    Set-Location -Path $Path
}

function showpath {
    <# 将冗长的 PATH 环境变量按行编号输出（支持管道过滤，例如 showpath | Select-String "Python"） #>
    $entries = $env:PATH -split ';' | Where-Object { $_ -ne '' }
    for ($i = 0; $i -lt $entries.Count; $i++) {
        $exists = Test-Path -LiteralPath $entries[$i] -ErrorAction SilentlyContinue
        $status = if ($exists) { '[OK]  ' } else { '[MISS]' }
        Write-Output ("{0,2}. {1} {2}" -f ($i + 1), $status, $entries[$i])
    }
}

Write-Host "[PyExpert] PowerShell UTF-8 开发环境已就绪！(PS $($PSVersionTable.PSVersion) | Encoding: $([Console]::OutputEncoding.WebName) | PYTHONUTF8=$env:PYTHONUTF8)" -ForegroundColor Green
```

#### 方式一：先在当前终端体验（临时生效）

注意命令最前面有一个**独立的点号和空格**（`. `），这在 PowerShell 里叫做 **点源加载（Dot Sourcing）**——意思是“把脚本里的变量和函数直接加载进**当前** PowerShell 进程”，而不是新开一个子进程跑完就销毁：

```powershell
. .\env\init_powershell_profile.ps1
showpath | Select-Object -First 5
```

预期输出：

```text
[PyExpert] PowerShell UTF-8 开发环境已就绪！(PS 5.1.26100.10248 | Encoding: utf-8 | PYTHONUTF8=1)
 1. [OK]   C:\Windows\system32
 2. [OK]   C:\Windows
 3. [OK]   C:\Windows\System32\Wbem
 4. [OK]   C:\Windows\System32\WindowsPowerShell\v1.0\
 5. [OK]   C:\Windows\System32\OpenSSH\
```

#### 方式二：写入个人启动配置文件 `$PROFILE`（以后每次开终端自动生效）

**Profile（Shell 启动配置文件）** 是 PowerShell 每次启动时自动读取并执行的个人脚本。**请先确认你已执行过前文的 `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`**（否则重开终端时会报无权限加载 Profile），然后运行下面三条命令把初始化脚本挂接到你的 `$PROFILE`（若路径不同请替换为你的实际路径）：

```powershell
# 1. 确保 $PROFILE 所在的父目录存在
New-Item -ItemType Directory -Path (Split-Path $PROFILE) -Force | Out-Null
# 2. 追加一行自动加载命令（只追加，不覆盖你原有的配置）
Add-Content -Path $PROFILE -Value "`n. 'E:\workspace\pythonExpert\env\init_powershell_profile.ps1'" -Encoding UTF8
# 3. 查看你的 $PROFILE 内容确认无误
cat $PROFILE
```

预期输出：

```text
. 'E:\workspace\pythonExpert\env\init_powershell_profile.ps1'
```

关掉当前终端窗口，重新打开一个新终端——如果第一行自动弹出绿色的 `[PyExpert] PowerShell UTF-8 开发环境已就绪！`，恭喜你，你的 Windows 11 命令行已经正式升级为后端开发工作站！

---

## 5. Windows 11 专属踩坑与排错清单

下面这 5 个坑是 Windows 11 新手 99% 会踩到的，遇到红字报错时直接来这里按症状查表：

| # | 常见报错 / 诡异现象 | 根本原因 | 一行解决法 |
| :---: | :--- | :--- | :--- |
| **坑 1** | 运行 `.ps1` 脚本报错：`无法加载文件 xxx.ps1，因为在此系统上禁止运行脚本（UnauthorizedAccess）` | Windows 11 默认的 **执行策略（ExecutionPolicy）** 为 `Restricted`，为了防病毒禁止运行任何本地 `.ps1` 脚本。 | 在当前 PowerShell 中运行一次（仅影响当前用户，安全且无需管理员权限）：<br>`Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`<br>提示确认时输入 `Y` 回车即可。 |
| **坑 2** | 敲 `python` 时弹出微软应用商店，或报 `The file cannot be accessed by the system`，且 `where.exe python` 指向 `...\WindowsApps\python.exe` | Windows 11 自带了一个微软商店的“**应用执行别名（App Execution Alias）假桩**”，它不是真的 Python！ | 打开 Windows **设置 → 应用 → 高级应用设置 → 应用执行别名**，把 `python.exe` 和 `python3.exe` 两个开关**全部关闭**。 |
| **坑 3** | 在“系统属性 → 环境变量”里刚加完 `PATH`，回到已打开的 PowerShell 里敲命令还是找不到 | 环境变量是进程启动时从父进程拷贝的**静态快照**，旧终端不会自动热更新。 | **完全关闭当前终端窗口（包括 VS Code 里的话要重启 VS Code）**，再重新打开即可生效。 |
| **坑 4** | PowerShell 5.1 里把两条命令用 `&&` 连起来（例如 `mkdir test && cd test`）直接报语法错误 | `&&` 是 Bash 和 PowerShell 7+ 才支持的语法，Windows 11 预装的 PowerShell 5.1 不支持 `&&`！ | 在 PowerShell 5.1 中改用分号 `;` 分隔（`mkdir test; cd test`），或者一行一行分开敲。 |
| **坑 5** | 路径里有空格（如 `C:\Program Files\...`）直接 `cd C:\Program Files` 报错 | 空格在命令行里用来分隔“参数”，不加引号会被拆成两个参数。 | **只要路径含空格，永远用双引号或单引号包起来**：`cd "C:\Program Files"`。 |
| **坑 6** | 自己写的含中文 `.ps1` 脚本在 PowerShell 5.1 运行时中文变乱码甚至报引号不匹配 | **BOM（Byte Order Mark，字节顺序标记）** 是文件最开头看不见的 3 个隐形字节（`EF BB BF`），用来提醒老程序“我是 UTF-8”。Windows PowerShell 5.1 解析**无 BOM 的 UTF-8 `.ps1` 文件**时会误按 GBK 读取（我们仓库提供的 `.ps1` 已自动做好 UTF-8 BOM 处理）。 | 在 VS Code 右下角编码栏点击 `UTF-8` → 选择 **“通过编码保存 → UTF-8 with BOM”**（仅 `.ps1` 脚本需要；`.py` Python 代码文件永远保持标准无 BOM 的 `UTF-8`！）。 |

---

## 6. 分层练习与自测验收闭环

不要只用眼睛“看懂”，请关掉参考答案，在 PowerShell 里亲手把下面 4 道题做完。

### 基础巩固题

1. **【纯命令行文件操作】** 不使用鼠标，仅用 PowerShell 命令完成以下操作：
   - 在 `$env:TEMP` 下创建嵌套目录 `m01_quiz\logs`；
   - 在 `logs` 目录中创建文件 `app.log`，写入 3 行日志（其中 1 行包含 `ERROR`，2 行包含 `INFO`）；
   - 把 `app.log` 复制一份命名为 `app_backup.log`；
   - 用命令筛选出 `app.log` 中包含 `ERROR` 的行；
   - 最后删除整个 `m01_quiz` 目录。
2. **【路径与寻址诊断】** 在你的 PowerShell 里运行一条命令，查出 `powershell` 和 `notepad` 这两个程序在你的电脑硬盘上究竟位于哪个绝对路径？然后用 `showpath` 配合管道命令，只筛选出 `PATH` 中包含 `Windows` 的目录行。

### 进阶思考与实战题

3. **【环境变量排错推演】** 某天你在电脑上先后安装了两个不同版本的 Python：
   - 老版本位于 `C:\Python39\python.exe`
   - 新版本位于 `C:\Users\Me\miniconda3\envs\pyexpert\python.exe`
   结果你在终端敲 `python --version` 发现出来的始终是 `3.9`，请你结合 `PATH` 的工作机制解释**为什么会发生这种情况**，并给出**至少两种**验证和解决思路。
4. **【子进程隔离思考】** 为什么我们加载 `env/init_powershell_profile.ps1` 时必须在最前面加一个点号和空格（`. .\env\init_powershell_profile.ps1`），而如果直接敲 `.\env\init_powershell_profile.ps1`（不加前面的点），脚本跑完后在当前终端里敲 `showpath` 却会报错找不到命令？

<details>
<summary>点击展开参考答案（建议先自己动手与思考后再核对）</summary>

**题 1 参考答案：**
```powershell
New-Item -ItemType Directory -Path "$env:TEMP\m01_quiz\logs" -Force | Out-Null
cd "$env:TEMP\m01_quiz\logs"
Set-Content -Path app.log -Value "INFO server started`nERROR database connection timeout`nINFO health check ok" -Encoding UTF8
Copy-Item -Path app.log -Destination app_backup.log
Select-String -Path app.log -Pattern "ERROR"
cd E:\workspace\pythonExpert
Remove-Item -Path "$env:TEMP\m01_quiz" -Recurse -Force
```

**题 2 参考答案：**
```powershell
where.exe powershell
where.exe notepad
# 或者：Get-Command powershell, notepad | Select-Object Name, Source

# 筛选 PATH 中包含 Windows 的条目（需先加载 init_powershell_profile.ps1）
showpath | Select-String "Windows"
```

**题 3 参考答案：**
- **原因**：操作系统遍历 `PATH` 是**严格按从上到下的顺序，命中第一个即停止**的。`C:\Python39` 排在了 `miniconda3\envs\pyexpert` 的前面，所以每次敲 `python` 都会被老版本截胡。
- **验证方法**：执行 `where.exe python` 或 `Get-Command python -All`，观察列出的先后顺序。
- **解决思路**：
  1. 调整 `PATH` 顺序（把需要优先使用的环境目录放到更靠前的位置，下一节 Conda 的 `conda activate` 本质上就是自动把当前环境目录**插到 `PATH` 最前面**！）。
  2. 卸载不再需要的旧版本或使用绝对路径/Conda 隔离环境调用。

**题 4 参考答案：**
- 直接运行 `.\script.ps1` 时，PowerShell 会为这个脚本创建一个**独立的子作用域（Child Scope）**；脚本里定义的 `ll`、`mkcd`、`showpath` 函数都只活在这个子作用域里，脚本一结束就被销毁，不会泄漏到当前终端。
- 加上前导点号 `. .\script.ps1`（Dot Sourcing，点源加载）告诉 PowerShell：“别开子作用域，直接在**当前终端作用域**里逐行执行这个脚本”，这样定义好的函数和编码设置才会留在你的当前窗口里持续生效。

</details>

---

### 自测验收清单（Definition of Done）

完成以下全部勾选，即可进入下一单元 **M01-L02（Conda 环境隔离与 VS Code 断点调试）**：

- [ ] 能用自己的话区分**终端（Terminal）**、**Shell（PowerShell）**与**进程（Process）**。
- [ ] 能不查资料写出“查看当前目录、切换目录、建文件夹、复制、搜索文本、删除目录”的 PowerShell 命令，并牢记相对路径 `.` 与 `..`。
- [ ] 亲自运行了 `.\demos\M01\L01\path_lookup_demo.ps1`，亲眼看到加入 `PATH` 前后的行为变化。
- [ ] 能合上文档，独立复述“敲 `python` 回车后操作系统经历的 5 个步骤”以及“为何改完系统环境变量必须重开终端”。
- [ ] 理解了 UTF-8 与 GBK 产生乱码的根本原因，并成功运行 `. .\env\init_powershell_profile.ps1`（建议已挂接到 `$PROFILE`）。
