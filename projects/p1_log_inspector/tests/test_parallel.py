"""M03-L05 多进程字节分片与 Map-Reduce 合并回归测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from log_inspector.analyzer import analyze_log_file
from log_inspector.cli import main as cli_main
from log_inspector.parallel import analyze_log_file_parallel, compute_file_chunks


def test_compute_file_chunks_exact_coverage_no_split_lines(tmp_path: Path) -> None:
    log_file = tmp_path / "multiline.log"
    lines = [
        f"2026-12-26T10:00:{i:02d}Z 10.0.0.{i} GET /api/v1/items/{i} 200 {10 + i}.5ms\n"
        for i in range(1, 25)
    ]
    raw_content = "".join(lines).encode("utf-8")
    log_file.write_bytes(raw_content)

    chunks = compute_file_chunks(log_file, num_chunks=4, min_chunk_bytes=1)
    assert len(chunks) >= 2
    assert chunks[0][0] == 0
    assert chunks[-1][1] == len(raw_content)

    # 验证首尾连续无缝衔接且没有任何一行被腰斩
    reconstructed = b""
    for idx, (start, end) in enumerate(chunks):
        if idx > 0:
            assert start == chunks[idx - 1][1]
        segment = raw_content[start:end]
        assert segment.endswith(b"\n")
        reconstructed += segment

    assert reconstructed == raw_content


def test_parallel_analysis_matches_single_process_exactly(tmp_path: Path) -> None:
    """强制拆成 4 个分片跨进程并行分析，结果必须与单核流式 100% 完全一致！"""
    log_file = tmp_path / "parallel_sample.log"
    block = (
        "2026-12-26T10:00:01Z 10.0.0.1 GET /api/items 200 20.0ms\n"
        "2026-12-26T10:00:02Z 10.0.0.2 GET /api/export 504 1200.0ms\n"
        "\n"
        "CORRUPTED_LINE\n"
        "2026-12-26T10:00:03Z 192.168.1.9 POST /api/login 401 15.0ms\n"
    )
    log_file.write_text(block * 40, encoding="utf-8")

    single_report = analyze_log_file(log_file, top_n=3)
    parallel_report = analyze_log_file_parallel(
        log_file,
        workers=4,
        top_n=3,
        min_chunk_bytes=1,
    )

    assert parallel_report == single_report


def test_parallel_empty_and_invalid_workers(tmp_path: Path) -> None:
    empty_file = tmp_path / "empty.log"
    empty_file.write_text("", encoding="utf-8")

    report = analyze_log_file_parallel(empty_file, workers=4, min_chunk_bytes=1)
    assert report.valid_requests == 0
    assert report.total_lines == 0

    with pytest.raises(ValueError, match="workers"):
        analyze_log_file_parallel(empty_file, workers=0)


def test_cli_accepts_workers_flag(
    sample_log_file: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_ok = cli_main([str(sample_log_file), "--workers", "2", "--top", "2"])
    captured_ok = capsys.readouterr()
    assert exit_ok == 0
    assert "GET /api/export" in captured_ok.out

    exit_bad = cli_main([str(sample_log_file), "--workers", "0"])
    captured_bad = capsys.readouterr()
    assert exit_bad == 1
    assert "[ERROR]" in captured_bad.err
