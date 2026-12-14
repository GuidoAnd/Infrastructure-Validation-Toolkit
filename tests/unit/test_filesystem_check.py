"""Check real temporary paths and simulate access failures."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from checks.filesystem_check import check_filesystem


@pytest.mark.parametrize("path,kind,status", [
    ("sample", None, "PASS"), ("sample", "file", "PASS"),
    ("sample", "directory", "FAIL"), (".", "directory", "PASS"),
    (".", "file", "FAIL"), ("absent", None, "FAIL"),
    ("sample/child", None, "FAIL"),
])
def test_path(tmp_path, path, kind, status):
    (tmp_path / "sample").touch()
    check = {"id": "path-a", "type": "filesystem", "path": str(tmp_path / path)}
    if kind is not None:
        check["kind"] = kind
    record = check_filesystem(check)
    assert record["status"] == status
    assert record["type"] == "filesystem"
    assert record["duration_ms"] >= 0


def test_access_denied(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(Path, "stat", Mock(side_effect=PermissionError()))
        record = check_filesystem({"id": "private", "type": "filesystem", "path": "."})
    assert record["id"] == "private"
    assert record["status"] == "ERROR"
