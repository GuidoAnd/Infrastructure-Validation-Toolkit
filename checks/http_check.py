"""Check HTTP status and full-response latency."""

from time import monotonic_ns

import requests

from core.models import DEFAULT_TIMEOUT_SECONDS, elapsed_ms, result


def check_http(check):
    """Check HTTP status and latency without disclosing the URL."""
    start = monotonic_ns()
    try:
        with requests.get(
            check["url"],
            timeout=check.get("timeout", DEFAULT_TIMEOUT_SECONDS),
            allow_redirects=False,
            verify=True,
            stream=False,
        ) as response:
            response_ms = elapsed_ms(start)
            status_code = response.status_code
    except (requests.Timeout, requests.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
            requests.exceptions.ContentDecodingError) as exc:
        return result(
            check, start, "FAIL",
            f"HTTP request failed: {type(exc).__name__}",
        )
    except (requests.RequestException, OSError) as exc:
        return result(
            check, start, "ERROR",
            f"Cannot evaluate HTTP: {type(exc).__name__}",
        )

    passed = (status_code == check["expected_status"]
              and response_ms <= check["max_response_ms"])
    return result(
        check, start, "PASS" if passed else "FAIL",
        f"HTTP status {status_code}; full response took {response_ms:.3f} ms.",
        status_code=status_code, expected_status=check["expected_status"],
        response_ms=response_ms, max_response_ms=check["max_response_ms"],
    )
