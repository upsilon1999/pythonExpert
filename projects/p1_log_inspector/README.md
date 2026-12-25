# P1-log-inspector（基础版｜M02 阶段毕业项目）

高性能命令行访问日志分析与异常诊断引擎（基础版，将在 M03 阶段升级为流式生成器 + 多进程版本）。

## 核心功能

- 解析标准访问日志（时间戳、客户端 IP、HTTP 方法、请求路径、状态码、响应耗时 `ms`），自动跳过并统计空行/畸形行；
- 统计总有效请求数、畸形行数、错误率（`4xx/5xx`）、状态码分布；
- 计算全量请求延迟指标（平均值、最大值、**P95 / P99** 尾延迟）；
- 统计 **Top-N 慢接口**（按平均延迟降序）与 **高频异常 IP**（按 `4xx/5xx` 次数降序）；
- 支持导出 **Markdown** 与 **JSON** 两种结构化诊断报告。

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
conda activate pyexpert          # 或使用本项目独立环境 p1-log-inspector
pip install -e .                 # 可编辑安装，将 src/log_inspector 注册进环境

# 1. 运行日志分析（Markdown 报告）
python -m log_inspector .\sample_logs\sample_access.log --top 3

# 2. 输出 JSON 报告并保存到文件
python -m log_inspector .\sample_logs\sample_access.log --format json --output .\report.json

# 3. 工程质量三板斧（全绿通关）
ruff check .
mypy src tests
pytest --cov=log_inspector --cov-report=term-missing
```
