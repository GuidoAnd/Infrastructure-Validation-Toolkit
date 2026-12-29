"""Common result format for validated checks."""

from time import monotonic_ns

IVT_VERSION = "0.1.4"
DEFAULT_TIMEOUT_SECONDS = 5


def elapsed_ms(start_ns):
    """Return elapsed monotonic time in milliseconds."""
    return (monotonic_ns() - start_ns) / 1_000_000


def result(check, start_ns, status, message, *, reason_code=None, **details):
    """Build a JSON result with the configured identity."""
    if reason_code is None:
        reason_code = details.get("reason") or {
            "PASS": "ok",
            "FAIL": f"{check['type']}_failed",
            "ERROR": f"{check['type']}_error",
        }[status]
    record = {
        "id": check["id"],
        "type": check["type"],
        "status": status,
        "reason_code": reason_code,
        "message": message,
        "duration_ms": elapsed_ms(start_ns),
    }
    if details:
        record["details"] = details
    return record
