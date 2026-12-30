"""Check real temporary paths and simulate access failures."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from ivt.checks.filesystem_check import check_filesystem


@pytest.mark.parametrize("path,kind,status", [
    ("sample", None, "PASS"), ("sample", "file", "PASS"),
    ("sample", "directory", "FAIL"), (".", "directory", "PASS"),
    (".", "file", "FAIL"), ("absent", None, "FAIL"),
    ("sample/child", None, "FAIL"),
])
def test_path(tmp_path, path, kind, status):
    """Check existence and optional path type against real entries."""
    (tmp_path / "sample").touch()
    target = str(tmp_path / path)
    check = {"id": "path-a", "type": "filesystem", "path": target}
    if kind is not None:
        check["kind"] = kind
    record = check_filesystem(check)
    assert record["status"] == status
    assert record["type"] == "filesystem"
    assert record["duration_ms"] >= 0


def test_access_denied(monkeypatch):
    """Report a failed stat separately from a missing path."""
    with monkeypatch.context() as patch:
        patch.setattr(Path, "stat", Mock(side_effect=PermissionError()))
        check = {"id": "private", "type": "filesystem", "path": "."}
        record = check_filesystem(check)
    assert record["id"] == "private"
    assert record["status"] == "ERROR"
