"""Check the temporary write lifecycle and failure classification."""

import errno
from unittest.mock import patch

import pytest

from ivt.checks.filesystem_check import check_write


def _check(path):
    check = {"id": "io", "type": "write", "path": str(path)}
    return check_write(check)


def test_temporary_write(tmp_path):
    """Verify the bytes, timings and preservation of adjacent files."""
    existing = tmp_path / "original"
    existing.write_bytes(b"keep")
    record = _check(tmp_path)
    assert record["status"] == "PASS"
    assert record["id"] == "io"
    details = record["details"]
    assert details["path"] == str(tmp_path)
    assert details["bytes_written"] == 3
    assert "read_ms" not in details and "bytes_read" not in details
    assert 0 <= details["write_ms"] <= record["duration_ms"]
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"keep"


@pytest.mark.parametrize("is_file", [False, True])
def test_invalid_directory(tmp_path, is_file):
    """Reject missing directories and ordinary files."""
    target = tmp_path / "target"
    if is_file:
        target.touch()
    record = _check(target)
    assert record["status"] == "FAIL"
    assert record["details"]["failed_stage"] == "create"
    assert target.exists() == is_file


@pytest.mark.parametrize("error,status", [
    (OSError(errno.ENOSPC, "full"), "FAIL"),
    (OSError(errno.EIO, "io"), "ERROR"),
])
def test_sync_failure(tmp_path, error, status):
    """Clean up after a failed sync and skip reading."""
    with patch("ivt.checks.filesystem_check.os.fsync", side_effect=error):
        record = _check(tmp_path)
    assert record["status"] == status
    assert record["details"]["failed_stage"] == "write"
    assert record["details"]["write_ms"] is None
    assert not list(tmp_path.iterdir())


def test_short_write(tmp_path):
    """Fail on a partial write and release the temporary file."""
    with patch("ivt.checks.filesystem_check.TemporaryFile") as factory, \
            patch("ivt.checks.filesystem_check.os.fsync"):
        probe = factory.return_value.__enter__.return_value
        probe.write.return_value = 1
        record = _check(tmp_path)
    factory.return_value.__exit__.assert_called_once()
    probe.read.assert_not_called()
    assert record["status"] == "FAIL"
    assert record["details"]["bytes_written"] == 1
