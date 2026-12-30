"""Check local paths and explicitly requested read/write access."""

import errno
import os
from pathlib import Path
import stat
from tempfile import TemporaryFile
from time import monotonic_ns

from ivt.core.models import elapsed_ms, result


def check_filesystem(check):
    """Inspect the target with one stat call, preserving access errors."""
    start = monotonic_ns()
    try:
        mode = Path(check["path"]).stat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return result(check, start, "FAIL", "Local path does not exist.",
                      reason_code="path_missing")
    except OSError as exc:
        return result(
            check, start, "ERROR",
            f"Cannot inspect local path: {type(exc).__name__}",
        )
    kind = check.get("kind")
    if kind is None:
        return result(check, start, "PASS", "Local path exists.")
    matches = {"file": stat.S_ISREG, "directory": stat.S_ISDIR}[kind](mode)
    if matches:
        return result(
            check, start, "PASS",
            f"Local path matches requested kind: {kind}.",
        )
    return result(
        check, start, "FAIL",
        f"Local path differs from requested kind: {kind}.",
        reason_code="path_kind_mismatch",
    )


def check_read(check):
    """Read a bounded sample from an existing regular file."""
    start = monotonic_ns()
    path = Path(check["path"])
    details = {"path": check["path"], "bytes_read": 0, "read_ms": None}
    stage = "open"
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return result(check, start, "FAIL", "Expected a local file.",
                          failed_stage=stage, **details)
        with path.open("rb") as source:
            stage = "read"
            read_start = monotonic_ns()
            details["bytes_read"] = len(source.read(4096))
            details["read_ms"] = elapsed_ms(read_start)
            stage = "close"
    except OSError as exc:
        unavailable = isinstance(
            exc, (PermissionError, FileNotFoundError, NotADirectoryError,
                  IsADirectoryError)
        )
        status = "FAIL" if unavailable and stage != "close" else "ERROR"
        return result(
            check, start, status,
            f"Local read failed at {stage}: {type(exc).__name__}",
            failed_stage=stage, **details,
        )
    return result(check, start, "PASS", "Local file read succeeded.",
                  **details)


def check_write(check):
    """Write and synchronize a temporary file in the requested directory."""
    start = monotonic_ns()
    payload = b"IVT"
    details = {"path": check["path"], "bytes_written": 0, "write_ms": None}
    stage = "create"
    try:
        with TemporaryFile(mode="wb", dir=check["path"]) as probe:
            stage = "write"
            write_start = monotonic_ns()
            details["bytes_written"] = probe.write(payload)
            probe.flush()
            os.fsync(probe.fileno())
            details["write_ms"] = elapsed_ms(write_start)
            stage = "close"
    except OSError as exc:
        unavailable = isinstance(
            exc, (PermissionError, FileNotFoundError, NotADirectoryError)
        ) or exc.errno in (
            errno.EROFS, errno.ENOSPC, getattr(errno, "EDQUOT", -1)
        )
        status = "FAIL" if unavailable and stage != "close" else "ERROR"
        return result(
            check, start, status,
            f"Local write failed at {stage}: {type(exc).__name__}",
            failed_stage=stage, **details,
        )
    if details["bytes_written"] != len(payload):
        return result(check, start, "FAIL", "Incomplete local write.",
                      reason_code="incomplete_write",
                      failed_stage="write", **details)
    return result(check, start, "PASS", "Local temporary write succeeded.",
                  **details)
