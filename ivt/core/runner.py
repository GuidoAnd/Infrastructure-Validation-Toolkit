"""Dispatch validated checks in order and aggregate their outcomes."""

import logging
from time import monotonic_ns, sleep
from traceback import extract_tb

from ivt.checks.filesystem_check import (
    check_filesystem, check_read, check_write,
)
from ivt.checks.http_check import check_http
from ivt.checks.system_check import check_cpu, check_disk, check_memory
from ivt.checks.tcp_check import check_tcp
from ivt.core.deadline import DeadlineExceeded, remaining
from ivt.core.models import elapsed_ms, result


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


def run_checks(checks, deadline=None):
    """Produce one result per check, including unexpected validator errors."""
    results = []
    for check in checks:
        start = monotonic_ns()
        network = check["type"] in ("http", "tcp")
        attempts = check.get("attempts", 1)
        try:
            for attempt in range(1, attempts + 1):
                remaining(deadline)
                record = _HANDLERS[check["type"]](check)
                remaining(deadline)
                retryable = record.get("details", {}).pop("retryable", False)
                if not retryable or attempt == attempts:
                    break
                delay = check.get("retry_delay_seconds", 1)
                if delay:
                    budget = remaining(deadline)
                    sleep(delay if budget is None else min(delay, budget))
        except DeadlineExceeded:
            raise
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
                reason_code="validator_error",
            )
        if network:
            record.setdefault("details", {})["attempts_used"] = attempt
            record["duration_ms"] = elapsed_ms(start)
            if attempts > 1:
                record["message"] += f" Attempts: {attempt}/{attempts}."
        results.append(record)
    return results


def exit_code(results):
    """Return the highest severity across all results."""
    severity = {"PASS": 0, "FAIL": 1, "ERROR": 2}
    return max(severity[item["status"]] for item in results)
