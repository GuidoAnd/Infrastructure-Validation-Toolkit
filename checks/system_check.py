"""Check memory and disk metrics visible to the local process."""

from time import monotonic_ns

import psutil

from core.models import result


def check_memory(check):
    """Compare local memory usage with an inclusive upper limit."""
    start = monotonic_ns()
    try:
        usage = psutil.virtual_memory().percent
    except (OSError, psutil.Error) as exc:
        return result(check, start, "ERROR", f"Cannot read local memory: {type(exc).__name__}")
    limit = check["max_usage_percent"]
    return result(check, start, "PASS" if usage <= limit else "FAIL",
                  f"Local memory usage is {usage}% (maximum {limit}%).",
                  usage_percent=usage, max_usage_percent=limit)


def check_disk(check):
    """Compare space available to the process with total filesystem capacity."""
    start = monotonic_ns()
    try:
        usage = psutil.disk_usage(check["path"])
    except (OSError, psutil.Error) as exc:
        return result(check, start, "ERROR", f"Cannot read local disk: {type(exc).__name__}")
    if usage.total == 0:
        return result(check, start, "ERROR", "Local filesystem reports zero capacity.")
    free = 100 * usage.free / usage.total
    limit = check["min_free_percent"]
    return result(check, start, "PASS" if free >= limit else "FAIL",
                  f"Local disk has {free:.2f}% free (minimum {limit}%).",
                  free_percent=free, min_free_percent=limit)
