"""Common result format for validated checks."""

from time import monotonic_ns

DEFAULT_TIMEOUT_SECONDS = 5


def elapsed_ms(start_ns):
    """Return elapsed monotonic time in milliseconds."""
    return (monotonic_ns() - start_ns) / 1_000_000


def result(check, start_ns, status, message, **details):
    """Build a JSON-compatible result while preserving the configured identity."""
    record = {
        "id": check["id"],
        "type": check["type"],
        "status": status,
        "message": message,
        "duration_ms": elapsed_ms(start_ns),
    }
    if details:
        record["details"] = details
    return record
