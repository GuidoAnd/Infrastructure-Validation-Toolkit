"""Check HTTP status, full-response latency and optional body conditions."""

from http import HTTPStatus
import json
import socket
from time import monotonic_ns

import requests

from ivt.core.models import DEFAULT_TIMEOUT_SECONDS, elapsed_ms, result


def _skip_redirect_preparation(response, **kwargs):
    # Requests otherwise consumes redirect bodies to prepare Response.next
    # even with allow_redirects=False, bypassing the streaming limit.
    if response.is_redirect:
        response.headers.pop("Location")


def _read_body(response, limit, keep):
    body = bytearray()
    size = 0
    chunk_size = min(8192, limit + 1) if limit is not None else 8192
    for chunk in response.iter_content(chunk_size=chunk_size):
        size += len(chunk)
        if limit is not None and size > limit:
            return None
        if keep:
            body.extend(chunk)
    return body


def _invalid_constant(value):
    raise ValueError("Nonstandard JSON constant.")


def _json_failure(body, expected):
    try:
        actual = json.loads(body, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        return "invalid_json"
    if not isinstance(actual, dict):
        return "json_mismatch"
    for key, value in expected.items():
        if key not in actual:
            return "missing_json_key"
        if actual[key] != value:
            return "json_mismatch"
        # JSON numbers share a type, but Python also treats True as 1.
        if isinstance(actual[key], bool) != isinstance(value, bool):
            return "json_mismatch"
    return None


def _transient_error(exc):
    if isinstance(exc, requests.exceptions.SSLError):
        return False
    if not isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return False
    # Requests wraps DNS errors in transport and connection exceptions.
    cause = exc
    seen = set()
    while cause is not None and id(cause) not in seen:
        seen.add(id(cause))
        if isinstance(cause, socket.gaierror):
            return cause.errno == socket.EAI_AGAIN
        cause = cause.__cause__ or cause.__context__
    return True


def check_http(check):
    """Evaluate a streamed response without exposing the URL or body."""
    start = monotonic_ns()
    limit = check.get("max_body_bytes")
    expected = check.get("expected_json")
    target = check["expected_status"]
    details = {"expected_status": target}
    summary = f"No HTTP status received (expected {target})."
    try:
        with requests.get(
            check["url"],
            timeout=check.get("timeout", DEFAULT_TIMEOUT_SECONDS),
            allow_redirects=False,
            verify=True,
            stream=True,
            hooks={"response": _skip_redirect_preparation},
        ) as response:
            code = response.status_code
            details["status_code"] = code
            try:
                phrase = " " + HTTPStatus(code).phrase
            except ValueError:
                phrase = ""
            summary = f"HTTP {code}{phrase} (expected {target})."
            body = _read_body(response, limit, expected is not None)
            if body is None:
                return result(
                    check, start, "FAIL",
                    f"{summary} Body exceeds {limit} bytes.",
                    reason="body_too_large", max_body_bytes=limit, **details,
                )
            response_ms = elapsed_ms(start)
    except (requests.Timeout, requests.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
            requests.exceptions.ContentDecodingError) as exc:
        return result(
            check, start, "FAIL",
            f"{summary} Request failed: {type(exc).__name__}.",
            reason="request_failed", retryable=_transient_error(exc),
            **details,
        )
    except (requests.RequestException, OSError) as exc:
        return result(
            check, start, "ERROR",
            f"{summary} Cannot evaluate HTTP: {type(exc).__name__}.",
            reason="request_error", **details,
        )

    maximum = check["max_response_ms"]
    details.update(response_ms=response_ms, max_response_ms=maximum)
    message = f"{summary} Full response took {response_ms:.3f} ms."
    if code != target:
        details["reason"] = "unexpected_status"
        details["retryable"] = code in (502, 503, 504)
    elif response_ms > maximum:
        details["reason"] = "response_too_slow"
        message += f" Exceeded {maximum} ms."
    elif expected is not None:
        reason = _json_failure(body, expected)
        if reason:
            details["reason"] = reason
            message += " " + {
                "invalid_json": "Invalid JSON.",
                "missing_json_key": "Missing JSON key.",
                "json_mismatch": "Unexpected JSON value or type.",
            }[reason]
    status = "FAIL" if "reason" in details else "PASS"
    return result(check, start, status, message, **details)
