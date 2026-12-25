"""pytest 共享测试夹具（Fixtures）。"""

from __future__ import annotations

from pathlib import Path

import pytest

from log_inspector.models import LogEntry


@pytest.fixture
def sample_entries() -> list[LogEntry]:
    return [
        LogEntry("2026-12-25T10:00:01Z", "10.0.0.1", "GET", "/api/items", 200, 20.0),
        LogEntry("2026-12-25T10:00:02Z", "10.0.0.2", "GET", "/api/items", 200, 40.0),
        LogEntry("2026-12-25T10:00:03Z", "192.168.1.9", "POST", "/api/login", 401, 15.0),
        LogEntry("2026-12-25T10:00:04Z", "192.168.1.9", "POST", "/api/login", 429, 10.0),
        LogEntry("2026-12-25T10:00:05Z", "10.0.0.5", "GET", "/api/export", 504, 1200.0),
    ]


@pytest.fixture
def sample_log_file(tmp_path: Path) -> Path:
    file_path = tmp_path / "access.log"
    file_path.write_text(
        "\n".join(
            [
                "2026-12-25T10:00:01Z 10.0.0.1 GET /api/items 200 20.0ms",
                "2026-12-25T10:00:02Z 10.0.0.2 GET /api/export 504 1200.0ms",
                "",
                "MALFORMED LINE HERE",
                "2026-12-25T10:00:03Z 192.168.1.9 POST /api/login 401 15.0ms",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return file_path
