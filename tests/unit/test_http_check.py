"""Exercise the requests response lifecycle without opening sockets."""

from contextlib import closing
from io import BytesIO
import json
from unittest.mock import Mock

import pytest
import requests

from ivt.checks import http_check
from ivt.core import models
from ivt.core.config_loader import ConfigError, load_checks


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
    assert "status_code" not in record["details"]
    assert record["details"]["expected_status"] == 200
    assert record["status"] == status
    assert record["id"] == check["id"]
    assert "sensitive" not in str(record)


def test_configured_non_200_status(monkeypatch, check):
    """Accept a configured success code other than 200."""
    monkeypatch.setattr(http_check, "monotonic_ns", lambda: 0)
    monkeypatch.setattr(models, "monotonic_ns", lambda: 0)
    response = Mock(status_code=204)
    response.iter_content.return_value = ()
    monkeypatch.setattr(requests, "get", Mock(return_value=closing(response)))
    record = http_check.check_http({**check, "expected_status": 204})
    assert record["status"] == "PASS"
    response.close.assert_called_once_with()


@pytest.mark.parametrize("body,expected,reason", [
    (b'{"x":null,"other":[]}', None, None),
    (b'{}', None, "missing_json_key"),
    (b'{"x":true}', 1, "json_mismatch"),
    (b'{"x":0}', False, "json_mismatch"),
    (b'{"x":"1"}', 1, "json_mismatch"),
    (b'{"x":1.0}', 1, None),
    (b'{"x":false}', False, None),
    (b'{"x":{}}', "private", "json_mismatch"),
    (b'{"x":NaN}', None, "invalid_json"),
    (b'[]', None, "json_mismatch"),
    (b'\xff', None, "invalid_json"),
])
def test_json_comparison(monkeypatch, check, body, expected, reason):
    """Compare all required keys without disclosing either value."""
    response = Mock(status_code=200)
    response.iter_content.return_value = [body[:3], body[3:]]
    monkeypatch.setattr(requests, "get", Mock(return_value=closing(response)))
    check["expected_json"] = {"x": expected}
    record = http_check.check_http(check)
    assert record["status"] == ("FAIL" if reason else "PASS")
    assert record["details"].get("reason") == reason
    assert "private" not in str(record) and "sensitive" not in str(record)
    response.close.assert_called_once_with()


@pytest.mark.parametrize("error", [None, requests.ConnectionError])
def test_interrupted_body(monkeypatch, check, error):
    """Stop after exceeding the limit and retain the received HTTP code."""
    def chunks():
        yield b"1234"
        if error:
            raise error("sensitive")
        yield b"5"
        pytest.fail("Read beyond the oversize chunk")

    response = Mock(status_code=413)
    response.iter_content.return_value = chunks()
    monkeypatch.setattr(requests, "get", Mock(return_value=closing(response)))
    record = http_check.check_http({**check, "max_body_bytes": 4})
    details = record["details"]
    assert record["status"] == "FAIL"
    assert details["status_code"] == 413 and details["expected_status"] == 200
    assert "413" in record["message"] and "200" in record["message"]
    reason = "request_failed" if error else "body_too_large"
    assert details["reason"] == reason
    assert "response_ms" not in details and "sensitive" not in str(record)
    response.close.assert_called_once_with()


@pytest.mark.parametrize("field,value", [
    ("expected_json", {}), ("expected_json", []), ("expected_json", None),
    ("expected_json", {"x": []}), ("expected_json", {"x": {}}),
    ("expected_json", {"x": float("inf")}),
    ("max_body_bytes", None), ("max_body_bytes", True),
    ("max_body_bytes", 0), ("max_body_bytes", -1), ("max_body_bytes", 1.5),
])
def test_invalid_body_options(tmp_path, check, field, value):
    """Reject invalid HTTP body settings before executing any checks."""
    path = tmp_path / "config.json"
    check[field] = value
    path.write_text(json.dumps({"checks": [check]}), encoding="utf-8")
    with pytest.raises(ConfigError, match=field):
        load_checks(path)
