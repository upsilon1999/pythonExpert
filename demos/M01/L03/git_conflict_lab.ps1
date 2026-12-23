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
