"""Check CPU, memory and disk metrics visible to the local process."""

from pathlib import Path
import sys
from time import monotonic_ns

import psutil

from ivt.core.models import result

BYTES_PER_GB = 1_000_000_000


def check_cpu(check):
    """Measure aggregate local CPU usage over the configured interval."""
    start = monotonic_ns()
    interval = check["interval_seconds"]
    limit = check["max_usage_percent"]
    try:
        usage = psutil.cpu_percent(interval=interval)
    except (OSError, psutil.Error) as exc:
        return result(check, start, "ERROR",
                      f"Cannot measure local CPU: {type(exc).__name__}",
                      interval_seconds=interval, max_usage_percent=limit)
    return result(
        check, start, "PASS" if usage <= limit else "FAIL",
        f"Local CPU usage is {usage}% over {interval} s (maximum {limit}%).",
        reason_code="ok" if usage <= limit else "cpu_limit_exceeded",
        usage_percent=usage, max_usage_percent=limit,
        interval_seconds=interval,
    )


def check_memory(check):
    """Compare local memory usage with an inclusive upper limit."""
    start = monotonic_ns()
    try:
        memory = psutil.virtual_memory()
    except (OSError, psutil.Error) as exc:
        return result(
            check, start, "ERROR",
            f"Cannot read local memory: {type(exc).__name__}",
        )
    usage = memory.percent
    limit = check["max_usage_percent"]
    return result(check, start, "PASS" if usage <= limit else "FAIL",
                  f"Local memory usage is {usage}% (maximum {limit}%).",
                  reason_code=("ok" if usage <= limit
                               else "memory_limit_exceeded"),
                  usage_percent=usage, max_usage_percent=limit,
                  total_gb=memory.total / BYTES_PER_GB,
                  available_gb=memory.available / BYTES_PER_GB)


def _disk_location(path):
    location = {"partition": None, "disk_name": None, "mountpoint": None}
    try:
        target = Path(path).resolve()
        mounts = (
            part for part in psutil.disk_partitions(all=True)
            if part.mountpoint and target.is_relative_to(Path(part.mountpoint))
        )
        part = max(
            mounts, key=lambda p: len(Path(p.mountpoint).parts), default=None
        )
        if part is None:
            return location
        location["mountpoint"] = part.mountpoint
        location["partition"] = part.device or None
        if part.device:
            device = Path(part.device)
            location["disk_name"] = device.name or device.drive or None
            if (sys.platform.startswith("linux")
                    and part.device.startswith("/dev/")):
                block = Path("/sys/class/block") / device.resolve().name
                if (block / "partition").is_file():
                    location["disk_name"] = block.resolve().parent.name
    except (OSError, psutil.Error, NotImplementedError):
        # Mount metadata is optional when the capacity measurement succeeds.
        pass
    return location


def check_disk(check):
    """Compare available space with total filesystem capacity."""
    start = monotonic_ns()
    try:
        usage = psutil.disk_usage(check["path"])
    except (OSError, psutil.Error) as exc:
        return result(
            check, start, "ERROR",
            f"Cannot read local disk: {type(exc).__name__}",
        )
    if usage.total == 0:
        return result(
            check, start, "ERROR", "Local filesystem reports zero capacity.",
            reason_code="zero_capacity", total_gb=0.0,
        )
    free = 100 * usage.free / usage.total
    limit = check["min_free_percent"]
    return result(check, start, "PASS" if free >= limit else "FAIL",
                  f"Local disk has {free:.2f}% free (minimum {limit}%).",
                  reason_code="ok" if free >= limit else "low_disk_space",
                  free_percent=free, min_free_percent=limit,
                  total_gb=usage.total / BYTES_PER_GB,
                  **_disk_location(check["path"]))
