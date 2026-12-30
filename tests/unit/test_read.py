"""Verify bounded reads without creating or changing the input."""

from pathlib import Path
from unittest.mock import patch

import pytest

from ivt.checks.filesystem_check import check_read


def _check(path):
    return check_read({"id": "input", "type": "read", "path": str(path)})


@pytest.mark.parametrize("size", [0, 3, 8192])
def test_read_sample(tmp_path, size):
    """Accept empty files and sample at most 4096 bytes."""
    path = tmp_path / "input"
    payload = b"x" * size
    path.write_bytes(payload)
    with patch("ivt.checks.filesystem_check.TemporaryFile") as factory:
        record = _check(path)
    factory.assert_not_called()
    assert record["status"] == "PASS"
    assert record["id"] == "input"
    details = record["details"]
    assert details["bytes_read"] == min(size, 4096)
    assert 0 <= details["read_ms"] <= record["duration_ms"]
    assert "bytes_written" not in details
    assert path.read_bytes() == payload


def test_missing_or_directory(tmp_path):
    """Reject directories and missing files without creating anything."""
    assert _check(tmp_path)["status"] == "FAIL"
    assert _check(tmp_path / "absent")["status"] == "FAIL"
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("error,status", [
    (PermissionError(), "FAIL"), (OSError(), "ERROR"),
])
def test_read_failure(tmp_path, error, status):
    """Classify errors and close the input after a failed read."""
    path = tmp_path / "input"
    path.touch()
    with patch.object(Path, "open") as stream:
        stream.return_value.__enter__.return_value.read.side_effect = error
        record = _check(path)
    stream.assert_called_once_with("rb")
    stream.return_value.__exit__.assert_called_once()
    assert record["status"] == status
    assert record["details"]["failed_stage"] == "read"
    assert record["details"]["read_ms"] is None
