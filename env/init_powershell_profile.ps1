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
