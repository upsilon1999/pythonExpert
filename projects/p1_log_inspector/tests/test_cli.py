"""cli 与 reporter 模块端到端单元测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from log_inspector.cli import main


def test_cli_markdown_stdout(
    sample_log_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main([str(sample_log_file), "--top", "2", "--format", "markdown"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "# 访问日志诊断报告" in captured.out
    assert "GET /api/export" in captured.out
    assert "192.168.1.9" in captured.out


def test_cli_json_output_file(sample_log_file: Path, tmp_path: Path) -> None:
    out_file = tmp_path / "nested" / "report.json"
    exit_code = main(
        [str(sample_log_file), "--format", "json", "--output", str(out_file)],
    )

    assert exit_code == 0
    assert out_file.exists()

    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["valid_requests"] == 3
    assert data["malformed_lines"] == 1
    assert data["error_requests"] == 2


def test_cli_missing_file_returns_nonzero(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main([str(tmp_path / "ghost.log")])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "[ERROR]" in captured.err
