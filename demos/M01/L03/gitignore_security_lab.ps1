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
