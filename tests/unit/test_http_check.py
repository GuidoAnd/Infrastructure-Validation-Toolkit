"""Exercise the requests response lifecycle without opening sockets."""

from io import BytesIO
from unittest.mock import Mock

import pytest
import requests

from checks import http_check
from core import models


@pytest.fixture
def check(monkeypatch):
    """Prepare an HTTP check isolated from proxy settings."""
    # requests consults these variables even when its transport is mocked.
    for name in ("REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        monkeypatch.delenv(name, raising=False)
    return {"id": "web-a", "type": "http",
            "url": "https://example.invalid/?token=sensitive",
            "expected_status": 200, "max_response_ms": 1000}


@pytest.mark.parametrize("body_ms,code,expected", [
    (999, 200, "PASS"), (1000, 200, "PASS"), (1001, 200, "FAIL"),
    (50, 503, "FAIL"), (50, 302, "FAIL"),
])
def test_complete_response(monkeypatch, check, body_ms, code, expected):
    """Include the time taken to consume the response body."""
    now = 0
    sent_urls = []

    class Body(BytesIO):
        """Simulate time spent reading the response."""
        def read(self, *args):
            """Advance the simulated clock while reading."""
            nonlocal now
            now = body_ms * 1_000_000
            return super().read(*args)

    def send(adapter, request, **options):
        """Return a controlled HTTP response without network access."""
        nonlocal now
        sent_urls.append(request.url)
        assert options["timeout"] == 5
        assert options["verify"] is True
        now = 10_000_000  # Headers arrive at 10 ms.
        response = requests.Response()
        response.request = request
        response.status_code = code
        response.url = request.url
        if code == 302:
            response.headers["Location"] = "/other"
        response.raw = Body(b"response body")
        return response

    monkeypatch.setattr(http_check, "monotonic_ns", lambda: now)
    monkeypatch.setattr(models, "monotonic_ns", lambda: now)
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    record = http_check.check_http(check)
    assert sent_urls == [check["url"]]
    assert record["id"] == "web-a"
    assert record["type"] == "http"
    assert record["status"] == expected
    assert record["details"]["response_ms"] == body_ms
    assert record["duration_ms"] >= body_ms
    assert "sensitive" not in str(record)


@pytest.mark.parametrize("error,status", [
    (requests.Timeout, "FAIL"), (requests.ConnectionError, "FAIL"),
    (requests.exceptions.ChunkedEncodingError, "FAIL"),
    (requests.exceptions.ContentDecodingError, "FAIL"),
    (PermissionError, "ERROR"),
])
def test_request_errors(monkeypatch, check, error, status):
    """Classify HTTP exceptions without exposing the target."""
    get = Mock(side_effect=error(check["url"]))
    monkeypatch.setattr(requests, "get", get)
    record = http_check.check_http({**check, "timeout": 1.5})
    assert get.call_args.kwargs["timeout"] == 1.5
    assert record["status"] == status
    assert record["id"] == check["id"]
    assert "sensitive" not in str(record)


def test_configured_non_200_status(monkeypatch, check):
    """Accept a configured success code other than 200."""
    from contextlib import closing

    monkeypatch.setattr(http_check, "monotonic_ns", lambda: 0)
    monkeypatch.setattr(models, "monotonic_ns", lambda: 0)
    response = Mock(status_code=204)
    monkeypatch.setattr(requests, "get", Mock(return_value=closing(response)))
    record = http_check.check_http({**check, "expected_status": 204})
    assert record["status"] == "PASS"
    response.close.assert_called_once_with()
