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
