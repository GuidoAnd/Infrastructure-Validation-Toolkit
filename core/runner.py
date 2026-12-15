"""Dispatch validated checks in order and aggregate their outcomes."""

import logging
from time import monotonic_ns
from traceback import extract_tb

from checks.filesystem_check import check_filesystem, check_read, check_write
from checks.http_check import check_http
from checks.system_check import check_cpu, check_disk, check_memory
from checks.tcp_check import check_tcp
from core.models import result


_HANDLERS = {
    "http": check_http,
    "tcp": check_tcp,
    "memory": check_memory,
    "cpu": check_cpu,
    "read": check_read,
    "write": check_write,
    "disk": check_disk,
    "filesystem": check_filesystem,
}


def run_checks(checks):
    """Produce one result per check, including unexpected validator errors."""
    results = []
    for check in checks:
        start = monotonic_ns()
        try:
            record = _HANDLERS[check["type"]](check)
        except Exception as exc:
            # Report the failing code location without logging target data.
            frame = extract_tb(exc.__traceback__)[-1]
            logging.getLogger(__name__).error(
                "Check %s raised %s in %s at line %d",
                check["id"], type(exc).__name__, frame.name, frame.lineno,
            )
            record = result(
                check, start, "ERROR",
                f"Unexpected validator error: {type(exc).__name__}.",
            )
        results.append(record)
    return results


def exit_code(results):
    """Return the highest severity across all results."""
    severity = {"PASS": 0, "FAIL": 1, "ERROR": 2}
    return max(severity[item["status"]] for item in results)
