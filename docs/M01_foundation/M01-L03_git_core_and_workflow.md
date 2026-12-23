# M01-L03｜代码时光机：Git 核心原理与分支协作工作流

> **所属阶段**：M01 计算机通识与现代开发环境基石（第 3 / 4 单元）  
> **前置依赖**：`M01-L01`（已掌握 PowerShell 路径、终端命令与 UTF-8 编码）  
> **适用环境**：Windows 11 + PowerShell + Git for Windows + VS Code  
> **配套文件**：
> - `demos/M01/L03/git_three_zones_lab.ps1`（L2 Demo 1：工作区 / 暂存区 / 版本库三区模型透视实验）
> - `demos/M01/L03/git_conflict_lab.ps1`（L2 Demo 2：手造真实合并冲突与优雅解决实验室）
> - `demos/M01/L03/gitignore_security_lab.ps1`（配套实验：`.gitignore` 精准拦截与误提交密钥补救演练）
> - `.gitignore`（仓库根目录全局忽略规则标准模板）

---

## 0. 本节学习导航与知识点难度分析

写代码最让人崩溃的瞬间是什么？不是报错，而是：**昨天还能完美运行的程序，今天你“顺手改了三处地方”后彻底瘫痪，而且 `Ctrl + Z` 已经按不到底了**。更可怕的是，在真实后端团队里，5 个工程师同时修改同一个项目的代码，如果没有版本管理工具，大家只能靠微信群互传 `项目_最终版_真最终版_打死不改版.zip`。

今天，我们将掌握软件工程领域绝对的通用基础设施——**Git**。学完本节，你不仅会敲命令，更会从底层理解 Git 的**三区快照模型**、**分支指针本质**与**安全提交纪律**。

### 知识点分级与 0 基础认知障碍点

| 知识点 | 难度 | 0 基础常见认知障碍点（为什么容易卡壳） |
| :--- | :---: | :--- |
| 版本控制与 Git 首次全局初始化（身份、默认分支、中文与换行符） | `L1` | 没配置 `user.name`/`user.email` 就直接 `git commit` 导致报错；Windows 下默认 `CRLF` 换行符和中文路径乱码（`\346\226\207...`）引发莫名其妙的差异。 |
| 日常核心命令闭环（`init / add / commit / status / log / diff`） | `L1` | 死记硬背命令却不看 `git status` 的提示，不知道每条命令究竟在操作哪个区域；看不懂 `git diff` 里的 `---`/`+++`/`@@` 符号。 |
| **L2 难点 1：工作区 / 暂存区 / 本地版本库三区模型** | `L2` | ① 最经典困惑：“为什么保存代码要多此一举先 `git add` 再 `git commit`，不能一步到位吗？”；② 看到同一个文件同时出现在 `git status` 的**绿色区**和**红色区**时彻底懵圈。 |
| **L2 难点 2：分支创建、合并与冲突解决（Merge Conflict）** | `L2` | ① 误以为“新建分支”是把整个项目文件夹复制了一份；② 一看到 `CONFLICT` 报错和满屏 `<<<<<<< / ======= / >>>>>>>` 就以为把仓库搞坏了，手足无措。 |
| `.gitignore` 规则与安全提交（防密钥泄露） | `L1` | ① 把 `.env` 里的数据库密码提交到仓库后，以为“在 `.gitignore` 里加上 `.env` 就万事大吉了”（实际上 Git 依然会继续追踪已入库的文件，且密码已永久留在历史记录中）；② 误把 `__pycache__` 等垃圾缓存传进仓库。 |

### 本节学完后你能做到什么（DoD 验收目标）
1. **讲清三区模型**：能用自己的话解释**工作区、暂存区、本地版本库**三者的关系，并能说明 `git diff` 与 `git diff --staged` 分别在对比哪两个区域。
2. **独立驾驭分支与冲突**：能完整跑通“从 `main` 切出特性分支 → 开发提交 → 模拟同一行冲突 → 手动化解冲突标记 → 合并回 `main` → 用 `git log --graph` 查看拓扑”全流程。
3. **守住安全提交红线**：能读懂项目根目录的 `.gitignore`，会用 `git check-ignore -v` 排查忽略规则，并知道误提交敏感文件时的正确止损手段。

---

## 1. 什么是 Git？从“改论文惨案”说起

### 1.1 三个必懂的基础术语

- **版本控制系统（Version Control System, VCS）**：专门记录文件每一次修改历史的工具，像游戏的“多存档位系统”，随时可以回滚到任意历史存档，也能精确对比任意两个存档改了哪一行。
- **Git**：由 Linux 之父 Linus Torvalds 打造的**分布式版本控制系统（Distributed VCS）**。所谓“分布式”，是指**你本地电脑上就保存着完整的历史版本库**，断网也能正常提交、切分支、查日志；等联网后再与远端代码托管平台（如 GitHub、GitLab）同步。
- **仓库（Repository，简称 Repo）**：被 Git 纳入版本管理的项目文件夹。开启 Git 后，项目根目录下会生成一个隐藏文件夹 `.git/`——**它就是整个“时光机”的大脑与数据库**，千万不要手删里面的文件！

### 1.2 Windows 11 安装与一次性工程初始化

> **如何确认自己是否已安装 Git？** 在 PowerShell 中运行：

```powershell
git --version
```

**预期终端输出**（版本号略有差异属正常）：

```text
git version 2.55.0.windows.2
```

如果提示“无法将 `git` 项识别为 cmdlet”，请前往官网 `https://git-scm.com/download/win` 下载 **64-bit Git for Windows Setup** 安装，全程保持默认选项即可（安装完后重启 PowerShell）。

#### 首次使用必做的 5 条全局初始化配置

在 PowerShell 中依次运行以下 5 条命令（把名字和邮箱换成你自己的，它们会写入每一条提交记录的“署名栏”）：

```powershell
# 1. 设置提交署名（必填，否则 git commit 会直接拒绝执行）
git config --global user.name "Your Name"
git config --global user.email "you@example.com"

# 2. 将新仓库默认主分支名统一为现代标准 main（替代历史遗留的 master）
git config --global init.defaultBranch main

# 3. 解决 Windows 中文文件名在 git status 中变成八进制数字乱码的问题
git config --global core.quotepath false

# 4. 将 Git 默认文本编辑器设为 VS Code（避免未来卡死在难退出的终端 Vim 编辑器里）
git config --global core.editor "code --wait"

# 5. 查看当前所有全局配置，确认生效
git config --global --list
```

**预期终端输出**：

```text
user.name=Your Name
user.email=you@example.com
init.defaultbranch=main
core.quotepath=false
core.editor=code --wait
```

> **Windows 11 专属提示：换行符 `CRLF` vs `LF`（`core.autocrlf`）**  
> Windows 记事本默认用 `\r\n`（`CRLF`）表示换行，而 Linux/macOS 与 Docker 容器用 `\n`（`LF`）。如果你在安装 Git for Windows 时保持了默认选项，Git 已自动设置 `core.autocrlf=true`（提交进仓库时自动转为 `LF`，检出到 Windows 时自动转为 `CRLF`）。对于纯后端跨平台开发，保持默认 `true` 或在 VS Code 右下角统一设为 `LF` 均可，切忌同一个项目里两种换行符混用导致满屏无意义的代码差异对比（Diff）。

---

## 2. L2 难点 1：Git 三区模型与日常核心命令

很多初学者把 Git 记成“每次保存代码都要连敲两句咒语：`git add .` 和 `git commit -m '...'`”，完全不知道为什么要分两步。**理解三区模型，是彻底摆脱死记硬背的分水岭。**

### 2.1 三区模型“四段式”Demo 设计卡

- **生活类比引入（超市购物结账）**：
  - **工作区（Working Directory）** = **超市货架 + 你手里正在挑的商品**：你在 VS Code 里正在编辑的真实磁盘文件。随时可以拿起来改、放回去、甚至弄乱，此时还没结账。
  - **暂存区（Staging Area / Index）** = **收银台前的购物篮**：你执行 `git add 文件名`，相当于把“确认这次要一起买单的商品”放进购物篮。哪怕你手里还拿着 3 个没改完的文件，你也可以只把改完的 1 个放进购物篮。
  - **本地版本库（Local Repository，藏在 `.git/` 里）** = **打印出来的正式购物小票存档**：你执行 `git commit`，Git 会给**购物篮（暂存区）里的所有内容**拍一张不可篡改的永久快照，并盖上时间、作者、说明和唯一**哈希指纹（Commit Hash，即根据提交内容算出来的一串几乎全球唯一的“数字身份证号”，如 `2ed597d`）**。

```mermaid
flowchart LR
    WD["工作区\nWorking Directory\n（你磁盘上正在编辑的文件）"]
    ST["暂存区\nStaging Area / Index\n（准备打包提交的购物篮）"]
    REPO["本地版本库\nLocal Repository (.git)\n（永久存档的历史快照链）"]

    WD -- "git add <file>" --> ST
    ST -- "git commit -m '...'" --> REPO
    ST -. "git restore --staged <file>\n（从购物篮拿出来）" .-> WD
    WD -. "git diff\n（对比：工作区 vs 暂存区）" .- ST
    ST -. "git diff --staged\n（对比：暂存区 vs 版本库）" .- REPO
```

> **为什么不能一步到位直接 `commit`，非要设计一个“暂存区”？**  
> 想象你在修一个登录 Bug，顺手又帮同事重构了一段支付日志代码。这两个改动属于**完全不同的业务目的**。如果没有暂存区，你只能把两件事混在一起提交成一条丑陋的记录；有了暂存区，你可以先 `git add login.py` 提交一条 `fix: 修复登录超时`，再 `git add payment.py` 提交一条 `refactor: 优化支付日志格式`——每一条历史记录都**原子化、职责单一、可随时精准回滚**！

### 2.2 最小可运行 Demo 1：亲眼透视三区独立快照

我们用一段完整可运行的 PowerShell 实验脚本，故意制造一个新手最容易懵的现场：**同一个文件 `app.py`，同时存在于版本库（`v1.0`）、暂存区（`v2.0`）和工作区（`v3.0`）三个完全不同的状态！**

> **目标文件路径**：`demos/M01/L03/git_three_zones_lab.ps1`（已内置在仓库中，完整源码如下）

```powershell
# ==============================================================================
# M01-L03 L2 Demo 1: Git 三区模型透视实验（工作区 / 暂存区 / 本地版本库）
# ------------------------------------------------------------------------------
# 运行方式（在仓库根目录 e:\workspace\pythonExpert 执行）：
#   powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\git_three_zones_lab.ps1
# ==============================================================================

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

# 0. 检查 Git 是否已安装
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "[错误] 未检测到 git 命令，请先安装 Git for Windows 并重启 PowerShell。" -ForegroundColor Red
    exit 1
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

# 1. 在系统临时目录创建独立沙盒仓库（避免嵌套 .git 污染学习工作区）
$sandbox = Join-Path $env:TEMP "pyexpert_m01_l03_three_zones"
if (Test-Path $sandbox) {
    Remove-Item -Path $sandbox -Recurse -Force
}
New-Item -ItemType Directory -Path $sandbox | Out-Null

Push-Location $sandbox
try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  M01-L03 Demo 1: Git 三区模型透视实验" -ForegroundColor Cyan
    Write-Host "  沙盒目录: $sandbox" -ForegroundColor DarkGray
    Write-Host "============================================================`n" -ForegroundColor Cyan

    # 初始化本地仓库并配置仅限本沙盒的提交身份
    git init -b main | Out-Null
    git config user.name "PyExpert Learner"
    git config user.email "learner@pyexpert.local"
    git config core.autocrlf false

    # 步骤 1：创建 v1 文件并完成首次提交（三区内容完全一致）
    Write-Host "[步骤 1] 创建 app.py (v1) 并提交到本地版本库" -ForegroundColor Yellow
    Write-Utf8NoBom -Path (Join-Path $sandbox "app.py") -Content "VERSION = 'v1.0'`nPORT = 8000`n"
    git add app.py
    git commit -m "chore: init app.py v1.0" | Out-Null
    Write-Host "  此时三区状态：工作区(v1) == 暂存区(v1) == 版本库(v1)`n"

    # 步骤 2：修改为 v2，并执行 git add 放入暂存区
    Write-Host "[步骤 2] 将 app.py 改为 v2.0 并执行 git add（送入暂存区）" -ForegroundColor Yellow
    Write-Utf8NoBom -Path (Join-Path $sandbox "app.py") -Content "VERSION = 'v2.0'`nPORT = 8000`n"
    git add app.py

    # 步骤 3：不提交，继续在工作区修改为 v3.0
    Write-Host "[步骤 3] 暂不提交，继续在工作区将 app.py 改为 v3.0（并加一行 DEBUG）" -ForegroundColor Yellow
    Write-Utf8NoBom -Path (Join-Path $sandbox "app.py") -Content "VERSION = 'v3.0'`nPORT = 8000`nDEBUG = True`n"

    # 观测 1：git status -s 与完整 git status
    Write-Host "`n--- [观测 1] git status 输出（注意同一文件同时出现在绿区和红区！）---" -ForegroundColor Green
    git status

    # 观测 2：git diff（对比：工作区 vs 暂存区）
    Write-Host "`n--- [观测 2] git diff（对比：工作区 v3 vs 暂存区 v2）---" -ForegroundColor Green
    git diff

    # 观测 3：git diff --staged（对比：暂存区 vs 版本库）
    Write-Host "`n--- [观测 3] git diff --staged（对比：暂存区 v2 vs 版本库 v1）---" -ForegroundColor Green
    git diff --staged

    # 观测 4：此时直接 git commit，究竟会提交哪个版本？
    Write-Host "`n--- [观测 4] 执行 git commit，验证提交进版本库的究竟是 v2 还是 v3 ---" -ForegroundColor Green
    git commit -m "feat: bump version to v2.0" | Out-Null
    Write-Host "版本库最新提交 (HEAD) 中的 app.py 内容：" -ForegroundColor Cyan
    git show HEAD:app.py
    Write-Host "当前工作区磁盘上的 app.py 实际内容：" -ForegroundColor Cyan
    Get-Content -Path (Join-Path $sandbox "app.py") -Raw -Encoding UTF8

    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  结论：git commit 只打包【暂存区】里的快照（v2.0），" -ForegroundColor White
    Write-Host "        工作区里尚未 git add 的改动（v3.0）不会被偷带进去！" -ForegroundColor White
    Write-Host "============================================================" -ForegroundColor Cyan
}
finally {
    Pop-Location
}
```

#### 运行命令（在 `e:\workspace\pythonExpert` 根目录执行）

```powershell
powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\git_three_zones_lab.ps1
```

#### 预期观测现象（盯住 4 个关键输出点）

```text
============================================================
  M01-L03 Demo 1: Git 三区模型透视实验
  沙盒目录: C:\Users\你的用户名\AppData\Local\Temp\pyexpert_m01_l03_three_zones
============================================================

[步骤 1] 创建 app.py (v1) 并提交到本地版本库
  此时三区状态：工作区(v1) == 暂存区(v1) == 版本库(v1)

[步骤 2] 将 app.py 改为 v2.0 并执行 git add（送入暂存区）
[步骤 3] 暂不提交，继续在工作区将 app.py 改为 v3.0（并加一行 DEBUG）

--- [观测 1] git status 输出（注意同一文件同时出现在绿区和红区！）---
On branch main
Changes to be committed:
  (use "git restore --staged <file>..." to unstage)
	modified:   app.py

Changes not staged for commit:
  (use "git add <file>..." to update what will be committed)
  (use "git restore <file>..." to discard changes in working directory)
	modified:   app.py


--- [观测 2] git diff（对比：工作区 v3 vs 暂存区 v2）---
diff --git a/app.py b/app.py
index b913b4d..3d0228c 100644
--- a/app.py
+++ b/app.py
@@ -1,2 +1,3 @@
-VERSION = 'v2.0'
+VERSION = 'v3.0'
 PORT = 8000
+DEBUG = True

--- [观测 3] git diff --staged（对比：暂存区 v2 vs 版本库 v1）---
diff --git a/app.py b/app.py
index b20e51c..b913b4d 100644
--- a/app.py
+++ b/app.py
@@ -1,2 +1,2 @@
-VERSION = 'v1.0'
+VERSION = 'v2.0'
 PORT = 8000

--- [观测 4] 执行 git commit，验证提交进版本库的究竟是 v2 还是 v3 ---
版本库最新提交 (HEAD) 中的 app.py 内容：
VERSION = 'v2.0'
PORT = 8000
当前工作区磁盘上的 app.py 实际内容：
VERSION = 'v3.0'
PORT = 8000
DEBUG = True
```

#### 揭示的底层原理
1. **为什么同一个 `app.py` 同时出现在绿区和红区？**  
   - **绿区（`Changes to be committed`）** 表示：**暂存区（`v2.0`）与版本库（`v1.0`）不一致**。
   - **红区（`Changes not staged for commit`）** 表示：**工作区（`v3.0`）与暂存区（`v2.0`）不一致**。
2. **`git add` 不是“把文件名登记到清单”，而是“拍下此刻的文件内容快照存进暂存区”！** 所以哪怕你后续把工作区改成了 `v3.0`，只要没重新 `git add`，执行 `git commit` 时进入版本库的依然是暂存区里定格的 `v2.0`！（注：观测 4 中的 `HEAD` 代表“当前分支的最新一次提交快照”，下一节会详细解剖它。）
3. **如何看懂 `git diff` 输出？**
   - `@@ -1,2 +1,3 @@`：表示旧版本从第 1 行起共 2 行，新版本从第 1 行起共 3 行；
   - `-` 开头（红色）：被删除或替换掉的旧行；
   - `+` 开头（绿色）：新增或替换后的新行；
   - 空格开头（白色）：未改动的上下文参考行。

### 2.3 日常高频命令速查表（L1 核心闭环）

| 命令 | 大白话作用 | 常见用法示例 |
| :--- | :--- | :--- |
| `git init -b main` | 把当前文件夹初始化为 Git 仓库（主分支叫 `main`） | `git init -b main` |
| `git status` | **随时可敲的安全体检命令**：查看三区当前状态与下一步提示 | `git status` 或精简版 `git status -s` |
| `git add <文件>` | 把工作区改动拍照放入暂存区 | `git add app.py`（推荐精准添加，慎用 `git add .` 防误加垃圾文件） |
| `git commit -m "说明"` | 把暂存区所有内容永久打包提交到本地版本库 | `git commit -m "feat: add user login"` |
| `git diff` | 对比 **工作区 vs 暂存区** 的逐行差异 | `git diff` |
| `git diff --staged` | 对比 **暂存区 vs 最新提交** 的逐行差异（提交前必看！） | `git diff --staged` |
| `git log` | 查看提交历史时间线 | `git log --oneline --graph --all`（最清晰的树状图） |
| `git restore <文件>` | **放弃工作区的未暂存修改**（⚠️ 不可逆，慎用） | `git restore app.py` |
| `git restore --staged <文件>` | 把文件从暂存区撤回工作区（代码内容不丢失，完全安全） | `git restore --staged app.py` |

> **工业界提交信息规范（Conventional Commits 约定式提交）**  
> 专业工程师绝不写 `"update"`、`"修改1"`、`"asdf"` 这种毫无意义的提交信息，而是采用 `类型: 简明摘要` 格式：
> - `feat:` 新功能（如 `feat: add rate limit config`）
> - `fix:` 修复 Bug（如 `fix: handle empty order items`）
> - `refactor:` 重构代码（不改外部行为）
> - `docs:` 仅修改文档
> - `chore:` 构建脚本、依赖或配置文件杂项

---

## 3. L2 难点 2：分支（Branch）、合并与冲突解决

### 3.1 分支的真相：它不是复制文件夹，而是一张轻如鸿毛的“便签指针”

- **提交节点（Commit）**：每一次 `git commit` 都会生成一个带唯一编号（如 `4cb9553`）的快照节点，每个新节点都指向它的**父节点（Parent Commit）**，连成一条单向历史链表。
- **分支（Branch）**：本质上只是**一个 41 字节的文本文件，里面只存了一个 Commit 编号**！它就像一张贴在某个历史节点上的“活动书签”。每当你提交一次新代码，当前分支这张书签就会自动往前挪一格。
- **`HEAD` 指针**：一个指向**“你当前正在哪个分支上干活”**的超级指针（例如 `HEAD -> main`）。

正因为分支只是一个极小的指针文件，**在 Git 里创建分支只需要几毫秒，几乎不占硬盘空间**。下面这张图直观展示了“从 `main` 切出特性分支并各自前进”时的真实指针结构：

```mermaid
flowchart RL
    C2["ceacf26\nhotfix: 调优限流与超时"] --> C0["4cb9553\nchore: init app_config.py\n（公共祖先）"]
    C1["b314f13\nfeat: 限流改为500并加重试"] --> C0
    Main["main 分支指针"] -.-> C2
    Feat["feature/rate-limit 分支指针"] -.-> C1
    HEAD["HEAD（你当前所在位置）"] -.-> Main
```

#### 为什么工业界铁律是“严禁直接在 `main` 上开发”？
- **天真做法**：所有功能都直接在 `main` 分支上边写边提交。结果新功能写到一半，线上突然爆出紧急支付 Bug 需要立刻修复发布——此时 `main` 里混着半成品代码，发也不是、删也不是，全员抓狂。
- **工业界标准（Feature Branch 工作流）**：
  1. `main` 分支永远保持**干净、随时可上线**；
  2. 每开发一个新功能，从 `main` 切出独立特性分支：`git switch -c feature/rate-limit`（其中 `-c` 是 `create` 的缩写，表示“新建并立刻切换过去”；现代 Git 推荐用职责单一的 `git switch` 替代老教程里容易混淆的 `git checkout -b`）；
  3. 在特性分支上自由试验、多次提交，丝毫不影响 `main`；
  4. 如果线上出紧急 Bug，直接 `git switch main` 切回干净的主干修 Bug；
  5. 等特性分支开发并测试通过后，再通过 `git merge`（或在 GitHub 上提 **Pull Request / PR，即合并请求**）优雅合入 `main`。

### 3.2 合并冲突（Merge Conflict）“四段式”Demo 设计卡

当两个分支修改了**不同的文件**（或者同一文件的不同行），Git 可以全自动完美合并；但当两个分支修改了**同一个文件的同一行**时，Git 无法替人类做业务决定（到底保留同事 A 的 `200` 还是同事 B 的 `500`？），于是它会**优雅地暂停合并，把选择权交还给程序员**——这就是 **合并冲突（Merge Conflict）**。

- **生活类比引入（双人协同改合同）**：
  合同原稿写着“违约金 100 元”。法务 A 在副本里改成了“200 元”，商务 B 在另一份副本里改成了“500 元”。秘书合并两份副本时发现同一条条款被改出了两个版本，绝对不敢擅自拍板，只能在合同上用红笔把两人的方案上下并排框出来，请两位负责人当面敲定最终数字后再签字归档。
- **最小可运行代码**：`demos/M01/L03/git_conflict_lab.ps1`（在独立沙盒中自动构造公共祖先 → 两个分叉分支改同一行 → 触发真实冲突并停在冲突态）。

> **目标文件路径**：`demos/M01/L03/git_conflict_lab.ps1`（完整源码如下）

```powershell
# ==============================================================================
# M01-L03 L2 Demo 2: 手造并解决 Git 合并冲突（Merge Conflict Lab）
# ------------------------------------------------------------------------------
# 运行方式（在仓库根目录 e:\workspace\pythonExpert 执行）：
#   powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\git_conflict_lab.ps1
# ==============================================================================

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

# 0. 检查 Git 是否已安装
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "[错误] 未检测到 git 命令，请先安装 Git for Windows 并重启 PowerShell。" -ForegroundColor Red
    exit 1
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

# 1. 创建独立沙盒仓库
$sandbox = Join-Path $env:TEMP "pyexpert_m01_l03_conflict_lab"
if (Test-Path $sandbox) {
    Remove-Item -Path $sandbox -Recurse -Force
}
New-Item -ItemType Directory -Path $sandbox | Out-Null

Push-Location $sandbox
try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  M01-L03 Demo 2: 模拟真实团队合并冲突实验室" -ForegroundColor Cyan
    Write-Host "  沙盒目录: $sandbox" -ForegroundColor DarkGray
    Write-Host "============================================================`n" -ForegroundColor Cyan

    git init -b main | Out-Null
    git config user.name "PyExpert Learner"
    git config user.email "learner@pyexpert.local"
    git config core.autocrlf false

    # 公共祖先提交（Base Commit）
    Write-Host "[步骤 1] 在 main 分支创建初始配置 app_config.py（公共祖先）" -ForegroundColor Yellow
    $baseConfig = @"
# 电商后端服务核心配置
SERVICE_NAME = "flash-commerce"
MAX_REQUESTS_PER_MIN = 100
TIMEOUT_SECONDS = 30
"@
    Write-Utf8NoBom -Path (Join-Path $sandbox "app_config.py") -Content ($baseConfig + "`n")
    git add app_config.py
    git commit -m "chore: init app_config.py" | Out-Null

    # 创建特性分支 feature/rate-limit（模拟同事 B 的改动）
    Write-Host "[步骤 2] 切出分支 feature/rate-limit，将限流阈值改为 500 并新增重试配置" -ForegroundColor Yellow
    git switch -q -c feature/rate-limit
    $featureConfig = @"
# 电商后端服务核心配置
SERVICE_NAME = "flash-commerce"
MAX_REQUESTS_PER_MIN = 500
TIMEOUT_SECONDS = 30
RETRY_TIMES = 3
"@
    Write-Utf8NoBom -Path (Join-Path $sandbox "app_config.py") -Content ($featureConfig + "`n")
    git add app_config.py
    git commit -m "feat(rate-limit): raise limit to 500 and add retry" | Out-Null

    # 切回 main 分支（模拟你或同事 A 在主干紧急调优同一行）
    Write-Host "[步骤 3] 切回 main 分支，紧急将同一行限流阈值改为 200 并把超时缩短为 10" -ForegroundColor Yellow
    git switch -q main
    $mainHotfixConfig = @"
# 电商后端服务核心配置
SERVICE_NAME = "flash-commerce"
MAX_REQUESTS_PER_MIN = 200
TIMEOUT_SECONDS = 10
"@
    Write-Utf8NoBom -Path (Join-Path $sandbox "app_config.py") -Content ($mainHotfixConfig + "`n")
    git add app_config.py
    git commit -m "hotfix: tune limit to 200 and timeout to 10s" | Out-Null

    # 尝试合并，刻意触发真实冲突（合并冲突返回非 0 退出码，此处允许捕获展示）
    Write-Host "`n[步骤 4] 在 main 分支执行 git merge feature/rate-limit（触发冲突！）" -ForegroundColor Red
    $ErrorActionPreference = "Continue"
    git merge feature/rate-limit
    $mergeExitCode = $LASTEXITCODE
    $ErrorActionPreference = "Stop"

    Write-Host "`n--- [观测 1] git status（Unmerged paths / both modified）---" -ForegroundColor Green
    git status

    Write-Host "`n--- [观测 2] 冲突后的 app_config.py 原始内容（注意三道标记线）---" -ForegroundColor Green
    Get-Content -Path (Join-Path $sandbox "app_config.py") -Encoding UTF8

    Write-Host "`n============================================================" -ForegroundColor Cyan
    Write-Host "  实验环境已停在真实的【合并冲突态】（退出码: $mergeExitCode）！" -ForegroundColor White
    Write-Host "  接下来请按教程指示，亲自进入沙盒手动解决冲突：" -ForegroundColor White
    Write-Host "    cd `"$sandbox`"" -ForegroundColor Yellow
    Write-Host "  1. 用 VS Code 或记事本打开 app_config.py，删掉冲突标记并保留协商后的正确配置" -ForegroundColor White
    Write-Host "  2. 执行: git add app_config.py" -ForegroundColor White
    Write-Host "  3. 执行: git commit -m `"merge: resolve config conflict with rate-limit`"" -ForegroundColor White
    Write-Host "  4. 执行: git log --oneline --graph --all" -ForegroundColor White
    Write-Host "============================================================" -ForegroundColor Cyan
}
finally {
    Pop-Location
}
```

#### 第一步：运行脚本，亲眼触发真实冲突

```powershell
powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\git_conflict_lab.ps1
```

**预期观测现象**：

```text
[步骤 4] 在 main 分支执行 git merge feature/rate-limit（触发冲突！）
Auto-merging app_config.py
CONFLICT (content): Merge conflict in app_config.py
Automatic merge failed; fix conflicts and then commit the result.

--- [观测 1] git status（Unmerged paths / both modified）---
On branch main
You have unmerged paths.
  (fix conflicts and run "git commit")
  (use "git merge --abort" to abort the merge)

Unmerged paths:
  (use "git add <file>..." to mark resolution)
	both modified:   app_config.py

--- [观测 2] 冲突后的 app_config.py 原始内容（注意三道标记线）---
# 电商后端服务核心配置
SERVICE_NAME = "flash-commerce"
<<<<<<< HEAD
MAX_REQUESTS_PER_MIN = 200
TIMEOUT_SECONDS = 10
=======
MAX_REQUESTS_PER_MIN = 500
TIMEOUT_SECONDS = 30
RETRY_TIMES = 3
>>>>>>> feature/rate-limit
```

#### 逐行解剖三道冲突标记（彻底消除恐惧）

| 标记行 | 含义 |
| :--- | :--- |
| `<<<<<<< HEAD` 到 `=======` 之间 | **当前分支（`main`）的版本**：限流 `200`，超时 `10` |
| `=======` | **中线分隔符**（把两个版本隔开） |
| `=======` 到 `>>>>>>> feature/rate-limit` 之间 | **即将合入分支（`feature/rate-limit`）的版本**：限流 `500`，超时 `30`，新增 `RETRY_TIMES = 3` |

> **后悔药提示**：如果你在真实项目里合并冲突时发现改乱了，随时可以敲 `git merge --abort`，一秒彻底撤销本次合并，恢复到合并前毫发无损的状态！

#### 第二步：亲手解决冲突并完成提交

假设你和同事协商后决定：**限流折中定为 `300`，保留主干的超时 `10`，同时保留特性分支新增的 `RETRY_TIMES = 3`**。

1. 进入沙盒并用 VS Code 打开冲突文件（VS Code 还会贴心地在冲突块上方显示 `Accept Current / Incoming / Both` 快捷按钮，但本节建议你亲手编辑，真正看懂本质；如果敲 `code` 提示未识别，可用 Windows 自带记事本 `notepad app_config.py` 替代）：

```powershell
cd "$env:TEMP\pyexpert_m01_l03_conflict_lab"
code app_config.py
```

2. 删除全部三道冲突标记线（`<<<<<<<`、`=======`、`>>>>>>>`），把 `app_config.py` 改写成最终协商版本并按 **`Ctrl + S` 保存**：

```python
# 电商后端服务核心配置
SERVICE_NAME = "flash-commerce"
MAX_REQUESTS_PER_MIN = 300
TIMEOUT_SECONDS = 10
RETRY_TIMES = 3
```

3. 告诉 Git “冲突已解决”并生成合并提交，最后用 `--graph` 观赏分支合流拓扑：

```powershell
git add app_config.py
git commit -m "merge: resolve config conflict with rate-limit"
git log --oneline --graph --all
```

**预期终端输出**（哈希值前 7 位会随时间戳不同而变化，图形结构完全一致）：

```text
[main 2ed597d] merge: resolve config conflict with rate-limit
*   2ed597d merge: resolve config conflict with rate-limit
|\  
| * b314f13 feat(rate-limit): raise limit to 500 and add retry
* | ceacf26 hotfix: tune limit to 200 and timeout to 10s
|/  
* 4cb9553 chore: init app_config.py
```

#### 揭示的底层原理（三方合并 vs 快进合并）
- **三方合并（Three-Way Merge）**：为什么 `SERVICE_NAME = "flash-commerce"` 没有冲突？因为 Git 并不是只对比两个分支，而是找到它们的**公共祖先（`4cb9553`）**做三方对比：两边都没动过的行直接保留，只有一边改过的行自动采纳，只有两边都改了同一区域的才报冲突。
- **合并提交（Merge Commit）**：注意最新的 `2ed597d` 节点有**两条向下连线（两个父提交 `ceacf26` 和 `b314f13`）**，它完整保留了两条开发线的历史真相。
- **扩展对比：快进合并（Fast-Forward）**：如果从你切出 `feature/rate-limit` 到合并回来的这段时间里，`main` 分支**没有任何新提交**（没有分叉），Git 执行 `git merge` 时就不需要生成合并提交，只需把 `main` 指针直接“快进”滑到特性分支的最新节点即可。
- 合并完成后，如果 `feature/rate-limit` 分支使命已结束，可以安全删除这条无用书签（代码已合入 `main`，删分支不会丢代码）：

```powershell
git branch -d feature/rate-limit
```

**预期终端输出**：

```text
Deleted branch feature/rate-limit (was b314f13).
```

> **实验收尾提醒**：别忘了切回你的主学习工作区 `cd e:\workspace\pythonExpert`！

---

## 4. `.gitignore` 与安全提交红线（防密钥泄露）

### 4.1 哪些文件绝对不能提交进 Git 仓库？

1. **敏感密钥与凭证（最高安全红线！）**：`.env`（包含数据库密码、用户登录签名密钥、第三方支付 API Key）、`*.pem`、`*.key`。一旦误推送到公网仓库（如 GitHub），**全世界的自动化爬虫会在 30 秒内扫走你的密钥并盗刷云资源或拖库（把整个数据库里的敏感数据全部偷走）**。
2. **机器自动生成的缓存与临时产物**：`__pycache__/`、`*.pyc`、`.pytest_cache/`、`.ruff_cache/`、日志文件 `*.log`。它们体积大、每台电脑都不一样，混进 Git 只会制造无尽的垃圾冲突。
3. **庞大的本地依赖目录**：`.venv/`、`venv/`、`node_modules/`。记住 `M01-L02` 的工程纪律：依赖应该靠 `environment.yml` 清单复现，绝不把成千上万个第三方库文件直接传进 Git。

### 4.2 解剖本仓库根目录的真实 `.gitignore`

打开你工作区根目录的完整 83 行 [`.gitignore`](file:///e:/workspace/pythonExpert/.gitignore)，下面节选最核心的三组工业级 Python 后端规则进行解剖：

```gitignore
# --- 1. Python 编译缓存与运行产物 ---
__pycache__/
*.py[cod]

# --- 2. 虚拟环境与 Conda 本地环境 ---
.venv/
venv/
.conda/
# 注意：Windows 文件系统不区分大小写，切勿写 env/ 或 ENV/，否则会误忽略本仓库根目录的 env/ 配置模板目录！

# --- 3. 环境变量与敏感密钥（安全铁律：真实密钥绝不入库）---
.env
.env.*
!.env.example
*.pem
*.key
```

重点盯住这三行精妙配合：
- `.env` 与 `.env.*`：把所有真实环境配置文件一网打尽（`.env`、`.env.local`、`.env.prod`）；
- `!.env.example`：感叹号 `!` 表示**例外放行**！我们只提交一个不含真实密码的“填空模板” `.env.example`，队友拉下代码后复制一份改名为 `.env` 并填入自己的本地密码即可。

### 4.3 配套实测：`.gitignore` 验证与“事后补救”大坑

> **目标文件路径**：`demos/M01/L03/gitignore_security_lab.ps1`（完整源码如下）

```powershell
# ==============================================================================
# M01-L03 配套实验: .gitignore 规则验证与误提交密钥补救演练
# ------------------------------------------------------------------------------
# 运行方式（在仓库根目录 e:\workspace\pythonExpert 执行）：
#   powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\gitignore_security_lab.ps1
# ==============================================================================

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "[错误] 未检测到 git 命令，请先安装 Git for Windows 并重启 PowerShell。" -ForegroundColor Red
    exit 1
}

function Write-Utf8NoBom {
    param([string]$Path, [string]$Content)
    $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
    [System.IO.File]::WriteAllText($Path, $Content, $utf8NoBom)
}

$sandbox = Join-Path $env:TEMP "pyexpert_m01_l03_gitignore_lab"
if (Test-Path $sandbox) {
    Remove-Item -Path $sandbox -Recurse -Force
}
New-Item -ItemType Directory -Path $sandbox | Out-Null

Push-Location $sandbox
try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  M01-L03 配套实验: .gitignore 与密钥防泄露验证" -ForegroundColor Cyan
    Write-Host "  沙盒目录: $sandbox" -ForegroundColor DarkGray
    Write-Host "============================================================`n" -ForegroundColor Cyan

    git init -b main | Out-Null
    git config user.name "PyExpert Learner"
    git config user.email "learner@pyexpert.local"

    # 1. 写入精简版 .gitignore（演示忽略 .env 但放行 .env.example）
    $gitignoreContent = @"
# Python 字节码缓存
__pycache__/
*.pyc

# 真实密钥绝不入库，但模板文件必须入库
.env
.env.*
!.env.example
"@
    Write-Utf8NoBom -Path (Join-Path $sandbox ".gitignore") -Content ($gitignoreContent + "`n")

    # 2. 创建几类典型文件
    New-Item -ItemType Directory -Path (Join-Path $sandbox "__pycache__") | Out-Null
    Write-Utf8NoBom -Path (Join-Path $sandbox "__pycache__\demo.cpython-312.pyc") -Content "fake_bytecode"
    Write-Utf8NoBom -Path (Join-Path $sandbox ".env") -Content "DB_PASSWORD=SuperSecret_DO_NOT_COMMIT_123`n"
    Write-Utf8NoBom -Path (Join-Path $sandbox ".env.example") -Content "DB_PASSWORD=replace_with_your_local_password`n"
    Write-Utf8NoBom -Path (Join-Path $sandbox "main.py") -Content "print('hello gitignore')`n"

    Write-Host "--- [观测 1] git status -s（只有 .gitignore、.env.example、main.py 可见）---" -ForegroundColor Green
    git status -s

    Write-Host "`n--- [观测 2] git check-ignore -v（精准定位每条文件是被哪一行规则拦截的）---" -ForegroundColor Green
    $ErrorActionPreference = "Continue"
    git check-ignore -v .env .env.example __pycache__/demo.cpython-312.pyc main.py
    $ErrorActionPreference = "Stop"

    Write-Host "`n--- [观测 3] 演示经典大坑：已被追踪的密钥文件，事后加 .gitignore 无效 ---" -ForegroundColor Yellow
    Write-Utf8NoBom -Path (Join-Path $sandbox "secret.key") -Content "API_KEY=live_999999`n"
    git add secret.key
    git commit -m "oops: accidentally commit secret.key" | Out-Null

    # 事后才把 secret.key 写进 .gitignore
    Add-Content -Path (Join-Path $sandbox ".gitignore") -Value "secret.key" -Encoding UTF8
    # 修改 secret.key 内容
    Write-Utf8NoBom -Path (Join-Path $sandbox "secret.key") -Content "API_KEY=live_888888`n"

    Write-Host "事后加完 .gitignore 并修改 secret.key 后，git status -s 仍然显示它被追踪：" -ForegroundColor Red
    git status -s

    Write-Host "`n[正确止损] 使用 git rm --cached secret.key（只从 Git 索引移除，保留本地文件）：" -ForegroundColor Green
    git rm --cached secret.key
    Write-Host "本地磁盘上的 secret.key 还在吗？" (Test-Path (Join-Path $sandbox "secret.key"))
    Write-Host "再次查看 git status -s：" -ForegroundColor Green
    git status -s
}
finally {
    Pop-Location
}
```

#### 运行命令与预期输出

```powershell
powershell -ExecutionPolicy Bypass -File .\demos\M01\L03\gitignore_security_lab.ps1
```

**预期终端输出**：

```text
--- [观测 1] git status -s（只有 .gitignore、.env.example、main.py 可见）---
?? .env.example
?? .gitignore
?? main.py

--- [观测 2] git check-ignore -v（精准定位每条文件是被哪一行规则拦截的）---
.gitignore:6:.env	.env
.gitignore:8:!.env.example	.env.example
.gitignore:2:__pycache__/	__pycache__/demo.cpython-312.pyc

--- [观测 3] 演示经典大坑：已被追踪的密钥文件，事后加 .gitignore 无效 ---
事后加完 .gitignore 并修改 secret.key 后，git status -s 仍然显示它被追踪：
 M secret.key
?? .env.example
?? .gitignore
?? main.py

[正确止损] 使用 git rm --cached secret.key（只从 Git 索引移除，保留本地文件）：
rm 'secret.key'
本地磁盘上的 secret.key 还在吗？ True
再次查看 git status -s：
D  secret.key
?? .env.example
?? .gitignore
?? main.py
```

> **如何看懂 `git status -s`（精简状态码）的两列符号？**  
> 每行最前面有**两个字符位**：**第 1 列代表暂存区状态，第 2 列代表工作区状态**。  
> - `??`：从未被 Git 追踪过的新文件（Untracked）；  
> - ` M`（左空右 M）：工作区已修改，但尚未 `git add` 进暂存区；  
> - `D `（左 D 右空）：已从暂存区标记删除（等待 `git commit` 生效）。

> **核心安全铁律（务必牢记！）**：
> 1. `.gitignore` **只对“从未被 Git 追踪过（Untracked）”的新文件生效**！如果 `secret.key` 已经提交过，必须先用 `git rm --cached secret.key` 把它从暂存区/追踪列表中移除（本地磁盘文件不受影响），再提交一次，后续改动才会被 `.gitignore` 忽略。
> 2. **如果真实密钥已经推送到过远端仓库（GitHub/GitLab）**：仅仅删除文件重新提交是**绝对不够的**（任何人都能用 `git log -p` 翻出历史快照里的旧密码）！第一优先级动作永远是：**立刻去云平台/数据库吊销并轮换（Rotate）泄露的密钥**，不要心存侥幸！

---

## 5. Windows 11 常见报错与排错指南（踩坑清单）

| 序号 | 报错现象 / 症状 | 根本原因 | 标准解决方案 |
| :---: | :--- | :--- | :--- |
| **坑 1** | `Author identity unknown / Please tell me who you are.` | 首次使用 Git，未配置全局 `user.name` 和 `user.email`。 | 执行 `git config --global user.name "你的名字"` 和 `git config --global user.email "你的邮箱"` 后重试。 |
| **坑 2** | `git status` 里中文文件名变成 `\346\226\207\346\241\243.md` 乱码 | Git 默认开启了路径八进制转义（`core.quotepath=true`）。 | 执行 `git config --global core.quotepath false` 一劳永逸修复。 |
| **坑 3** | 敲了 `git commit`（忘加 `-m`）后终端突然进入一个黑底界面，按键盘乱跳、怎么也退不出来 | 触发了默认终端编辑器 **Vim**。 | 按一下 `Esc` 键 → 输入 `:q!` → 按回车强行退出；随后立刻执行 `git config --global core.editor "code --wait"` 把默认编辑器换成 VS Code。 |
| **坑 4** | `warning: in the working copy of 'xxx.py', LF will be replaced by CRLF the next time Git touches it` | Windows 默认换行符 `CRLF` 与 Linux `LF` 混用，触发了 Git 提示。 | 这只是**提示（Warning）不是报错（Error）**，代码无损。可在 VS Code 右下角点击 `CRLF` 统一切换为 `LF` 保持团队一致。 |
| **坑 5** | 在 VS Code 终端里运行 `.ps1` 脚本提示“在此系统上禁止运行脚本” | Windows PowerShell 默认执行策略（ExecutionPolicy）限制运行本地脚本。 | 用本文档统一的命令 `powershell -ExecutionPolicy Bypass -File .\demos\...` 运行，或执行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`（参考 `M01-L01`）。 |
| **坑 6** | 刚在 `.gitignore` 里加上 `.env`，`git status` 却依然报 `modified: .env` | 该文件在加入 `.gitignore` 之前已经被 `git add`/`commit` 追踪过了。 | 运行 `git rm --cached .env`（只取消追踪、不删本地文件），然后提交这次变更；若已推送过远端，立即更换密码。 |
| **坑 7** | `git branch -d feature/xxx` 报错 `The branch is not fully merged` | 该分支还有未合并进 `main` 的提交，Git 在保护你防止误删心血。 | 先确认是否需要合入 `main`；如果确定是废弃的实验分支，把小写 `-d` 改为强制删除大写 `-D`：`git branch -D feature/xxx`。 |

---

## 6. 分层练习与自测验收（DoD）

### 基础巩固题（必做）

1. **三区实操判断**：假设你把 `order.py` 改了第 10 行后执行了 `git add order.py`，接着又改了第 20 行但**没有**再次 `git add`。此时立刻执行 `git commit -m "update"`：
   - 进入版本库的快照包含第 20 行的改动吗？
   - 执行完 `git commit` 后立刻敲 `git status`，界面会显示干净（`nothing to commit`）吗？
2. **手操完整分支工作流**：在 `$env:TEMP\my_git_practice` 目录下，纯手工（不靠脚本）完成：
   - 初始化仓库（主分支 `main`），创建 `notes.txt` 写入 `line1` 并提交；
   - 切出 `feature/add-header` 分支，修改 `notes.txt` 第一行并提交；
   - 切回 `main`，也修改 `notes.txt` 第一行为不同内容并提交；
   - 在 `main` 上执行 `git merge feature/add-header`，亲手解决冲突并提交，最后用 `git log --oneline --graph --all` 确认分叉合并图，并删除特性分支。
3. **`.gitignore` 精准排查**：进入前面实验脚本生成的沙盒目录 `cd "$env:TEMP\pyexpert_m01_l03_gitignore_lab"`（一个已初始化 `.git` 的仓库），用 `git check-ignore -v .env.prod .env.example` 命令测试：这两个文件名分别会命中 `.gitignore` 的哪一行规则？为什么结果一正一反？

### 进阶思考 / 实战题（资深后端视野）

4. **代码审查与事故复盘**：你在实习第一天写代码时，把包含生产数据库密码的 `.env` 不小心 `git add .` 并 `git push` 到了公司的 GitHub 仓库。你同事说：“别慌，赶紧删掉 `.env` 再提交一次 `git push` 就没事了。”——**你同事的说法对吗？为什么？正确且完整的应急处理顺序应该是什么？**
5. **为何严禁随手敲 `git add .`？**：结合本节的三区模型与安全提交原则，说明在真实后端开发中，养成“提交前必看 `git status` + `git diff --staged`，并按功能分批精准 `git add <file>`”的习惯能避免哪 3 类真实工程灾难？

<details>
<summary>点击展开：参考答案与解析</summary>

1. **题 1 解析**：
   - **不包含**第 20 行的改动，因为 `git commit` 只打包**暂存区**里定格的快照（只含第 10 行改动）。
   - 执行完 `git commit` 后，`git status` **不会**显示干净，它仍会在红区（`Changes not staged for commit`）提示 `modified: order.py`（即第 20 行尚未暂存的改动）。
2. **题 2 核心命令参考**：
   ```powershell
   New-Item -ItemType Directory -Force "$env:TEMP\my_git_practice" | Out-Null
   cd "$env:TEMP\my_git_practice"
   git init -b main
   "line1" | Out-File -Encoding utf8 notes.txt
   git add notes.txt; git commit -m "chore: init notes"
   git switch -c feature/add-header
   "header-from-feature" | Out-File -Encoding utf8 notes.txt
   git add notes.txt; git commit -m "feat: add header"
   git switch main
   "header-from-main" | Out-File -Encoding utf8 notes.txt
   git add notes.txt; git commit -m "fix: update main header"
   git merge feature/add-header
   # 手动编辑 notes.txt 删除冲突标记后保存（Ctrl + S）
   git add notes.txt; git commit -m "merge: resolve notes conflict"
   git log --oneline --graph --all
   git branch -d feature/add-header
   ```
3. **题 3 解析**：
   - `.env.prod` 会命中 `.gitignore` 第 7 行的 `.env.*` 规则（被精准忽略，防止生产配置入库）；
   - `.env.example` 会命中第 8 行的 `!.env.example` 规则（感叹号 `!` 表示例外放行，允许提交模板文件给队友参考）。
4. **题 4 解析**：
   - **同事的说法完全错误且极其危险！** Git 是追加式快照数据库，新提交删除 `.env` 并推送（`git push`，把本地提交上传到远端仓库）只会让“最新版本”看不到它，但旧的 Commit 快照依然完整保存在 `.git` 历史里，任何人用 `git log -p`（查看每次提交的逐行代码改动）都能一秒还原出明文密码。
   - **正确应急顺序**：
     1. **第一优先级（立刻止血）**：马上前往数据库/云平台**吊销并更换（Rotate）泄露的密码或密钥**——假设它已被窃取！
     2. **第二优先级（清理当前与历史）**：把 `.env` 加入 `.gitignore`，执行 `git rm --cached .env` 提交；若为私有仓库需彻底抹除历史痕迹，使用 `git filter-repo` 等历史重写工具清理并强制推送（需全团队协同）。
     3. **第三优先级（制度防复发）**：接入 `pre-commit`（提交前自动本地安检钩子）或 GitHub Secret Scanning（远端自动密钥扫描拦截）。
5. **题 5 解析**：
   - ① **防止敏感密钥/临时调试文件意外入库**（如临时写的 `test_debug.py`、导出的数据库备份 `.sql`、`.env`）；
   - ② **保证提交原子性**（不把“修 Bug”和“改格式/写新功能”混在一条提交里，方便 Code Review 和线上出故障时单点回滚）；
   - ③ **防止把调试用的 `print()` 或临时注释掉的校验逻辑带上线**（通过提交前看 `git diff --staged` 最后把关）。

</details>

---

### 自测验收清单（DoD Checklist）

在进入下一节 `M01-L04（Docker 容器与 Compose 入门）` 之前，请逐项勾选确认：
- [ ] 已完成本机 Git 全局配置（`user.name`、`user.email`、`init.defaultBranch=main`、`core.quotepath=false`）。
- [ ] 已亲手运行 `git_three_zones_lab.ps1`，彻底看懂为何同一文件会同时出现在绿区与红区。
- [ ] 已亲手运行 `git_conflict_lab.ps1`，并独立完成手动去标记、解决冲突、`git add`、`git commit` 与 `git log --graph` 观测。
- [ ] 已亲手运行 `gitignore_security_lab.ps1`，理解 `.gitignore` 对已追踪文件不生效以及 `git rm --cached` 的作用。
- [ ] 能不看笔记，用大白话向别人讲清楚“暂存区为什么存在”和“分支的底层本质是什么”。
