# P1-log-inspector（最终版 v1.0.0｜M03-L05 毕业交付物）

高性能命令行访问日志分析与异常诊断引擎。已完成 **M02 基础工程 → M03-L01 恒定内存流式 → M03-L05 多进程字节分片加速** 三阶段演进！

## 核心架构亮点

- **恒定内存流式解析（`iter_log_entries` + `analyze_log_file`）**：
  - 逐行读取 + 接口 $O(1)$ 增量累加器 + 有界蓄水池抽样（默认上限 `100,000` 条）；
  - 处理 100 MB ~ 1 GB+ 大日志时，内存占用恒定锁死在 **< 50 MB**（实测仅 ~4 MB）！
- **多进程字节分片并行引擎（`analyze_log_file_parallel`）**：
  - 按字节偏移切割并自动对齐换行符 `\n`，绝不腰斩任何一行；
  - `ProcessPoolExecutor` 绕过 GIL 打满多核并行解析，仅传回轻量 `ChunkPartialResult` 摘要无损归并（Map-Reduce）；
  - 小于 64 KB 文件自动回退单核，避免 Windows `spawn` 冷启动开销。
- **完整诊断维度与输出**：总请求数、畸形行数、错误率、状态码分布、平均/最大/P95/P99 耗时、Top-N 慢接口、高频异常 IP，支持 Markdown 与 JSON 导出。

## 快速上手（Windows 11 PowerShell）

```powershell
cd E:\workspace\pythonExpert\projects\p1_log_inspector
conda activate pyexpert          # 或使用本项目独立环境 p1-log-inspector
pip install -e .                 # 可编辑安装（刷新 v1.0.0 元数据）

# 1. 单核流式运行日志分析（Markdown 报告）
python -m log_inspector .\sample_logs\sample_access.log --top 3

# 2. 多进程加速运行（适合百 MB / GB 级大日志）
python -m log_inspector .\sample_logs\sample_access.log --workers 4 --format json --output .\report.json

# 3. 一键运行单核 vs 多核性能基准测试（自动生成 100 MB 临时日志并清理）
python .\benchmark.py --size-mb 100 --workers 4

# 4. 工程质量三板斧（全绿通关）
ruff check .
mypy src tests
pytest --cov=log_inspector --cov-report=term-missing
```
