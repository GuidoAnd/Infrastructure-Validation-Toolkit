"""Check availability of a configured TCP endpoint."""

import errno
import socket
from time import monotonic_ns

from ivt.core.models import DEFAULT_TIMEOUT_SECONDS, result


def check_tcp(check):
    """Connect to the configured endpoint and release the socket."""
    start = monotonic_ns()
    try:
        connection = socket.create_connection(
            (check["host"], check["port"]),
            timeout=check.get("timeout", DEFAULT_TIMEOUT_SECONDS),
        )
    except socket.gaierror as exc:
        if (exc.errno is not None
                and exc.errno == getattr(socket, "EAI_SYSTEM", None)):
            return result(
                check, start, "ERROR",
                "Local name resolution failed.",
            )
        return result(
            check, start, "FAIL",
            "TCP hostname could not be resolved.",
            reason_code="dns_failed",
            retryable=exc.errno == socket.EAI_AGAIN,
        )
    except (TimeoutError, ConnectionError) as exc:
        return result(
            check, start, "FAIL",
            f"TCP connection failed: {type(exc).__name__}",
            reason_code=("tcp_timeout" if isinstance(exc, TimeoutError)
                         else "connection_failed"),
            retryable=True,
        )
    except OSError as exc:
        if exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH):
            return result(check, start, "FAIL",
                          "TCP endpoint is unreachable.",
                          reason_code="unreachable", retryable=True)
        return result(
            check, start, "ERROR",
            f"Cannot evaluate TCP: {type(exc).__name__}",
        )
    try:
        connection.close()
    except OSError as exc:
        return result(check, start, "ERROR",
                      f"Cannot close local TCP socket: {type(exc).__name__}")
    return result(check, start, "PASS", "TCP connection established.")
