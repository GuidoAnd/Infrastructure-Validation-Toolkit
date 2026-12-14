"""Check local path existence and optional file type."""

from pathlib import Path
import stat
from time import monotonic_ns

from core.models import result


def check_filesystem(check):
    """Inspect the target with one stat call, preserving access errors."""
    start = monotonic_ns()
    try:
        mode = Path(check["path"]).stat().st_mode
    except (FileNotFoundError, NotADirectoryError):
        return result(check, start, "FAIL", "Local path does not exist.")
    except OSError as exc:
        return result(check, start, "ERROR", f"Cannot inspect local path: {type(exc).__name__}")
    kind = check.get("kind")
    if kind is None:
        return result(check, start, "PASS", "Local path exists.")
    matches = {"file": stat.S_ISREG, "directory": stat.S_ISDIR}[kind](mode)
    if matches:
        return result(check, start, "PASS", f"Local path matches requested kind: {kind}.")
    return result(check, start, "FAIL", f"Local path differs from requested kind: {kind}.")
