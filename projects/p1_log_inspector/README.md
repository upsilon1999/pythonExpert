# P1-log-inspector（流式升级版 v0.2.0｜M03-L01）

高性能命令行访问日志分析与异常诊断引擎。已完成 **M03-L01 惰性流式读取与恒定内存聚合升级**，后续将在 **M03-L05** 引入多进程分片加速。

## 核心功能与架构亮点

- **惰性生成器流式解析（`iter_log_entries`）**：逐行从磁盘读取并按需产出 `LogEntry`，绝不将整个大文件载入内存；
- **恒定内存聚合（`analyze_entries` / `analyze_log_file`）**：
  - 每个接口采用 $O(1)$ 增量累加器（仅存次数/总耗时/最大耗时）；
  - P95 / P99 尾延迟采用有界蓄水池抽样（默认样本上限 `100,000` 条：中小型日志 100% 精确，GB 级千万行日志仍将峰值内存锁死在几十 MB 以内）；
- **完整运维诊断维度**：总有效请求数、畸形行数、错误率（`4xx/5xx`）、状态码分布、平均/最大/P95/P99 耗时、Top-N 慢接口、高频异常 IP；
- 支持导出 **Markdown** 与 **JSON** 两种结构化诊断报告。

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
conda activate pyexpert          # 或使用本项目独立环境 p1-log-inspector
pip install -e .                 # 可编辑安装，将 src/log_inspector 注册进环境

# 1. 流式运行日志分析（Markdown 报告）
python -m log_inspector .\sample_logs\sample_access.log --top 3

# 2. 输出 JSON 报告并保存到文件（可按需调整 --sample-size）
python -m log_inspector .\sample_logs\sample_access.log --format json --output .\report.json

# 3. 工程质量三板斧（全绿通关）
ruff check .
mypy src tests
pytest --cov=log_inspector --cov-report=term-missing
```
