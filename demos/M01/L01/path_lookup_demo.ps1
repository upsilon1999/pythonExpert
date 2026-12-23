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
