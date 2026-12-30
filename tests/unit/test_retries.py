"""Check retry decisions and shared deadlines without network or real waits."""

from contextlib import closing
import json
import socket
from unittest.mock import Mock

import pytest
import requests

from ivt.checks import http_check, tcp_check
from ivt.core import deadline, models, runner
from ivt.core.config_loader import ConfigError, load_checks
from main import main


HTTP = {"type": "http", "id": "web", "url": "https://example.invalid/",
        "expected_status": 200, "max_response_ms": 1000, "attempts": 3}
TCP = {"type": "tcp", "id": "port", "host": "localhost", "port": 1234,
       "attempts": 3}


@pytest.fixture
def clock(monkeypatch):
    """Advance the monotonic clock only when a retry sleeps."""
    waits = []

    def now_ns():
        return int(sum(waits) * 1_000_000_000)

    monkeypatch.setattr(deadline, "monotonic", lambda: sum(waits))
    monkeypatch.setattr(runner, "sleep", waits.append)
    monkeypatch.setattr(runner, "monotonic_ns", now_ns)
    monkeypatch.setattr(models, "monotonic_ns", now_ns)
    monkeypatch.setattr(http_check, "monotonic_ns", now_ns)
    monkeypatch.setattr(tcp_check, "monotonic_ns", now_ns)
    return waits


def response(code, body=b""):
    """Return a streamed response for a mocked get call."""
    reply = Mock(status_code=code)
    reply.iter_content.return_value = [body]
    return closing(reply)


@pytest.mark.parametrize("first", [502, 503, 504, requests.Timeout(),
                                   requests.ConnectionError()])
def test_http_recovery(monkeypatch, clock, first):
    """Keep the last HTTP latency separate from total duration."""
    initial = response(first) if isinstance(first, int) else first
    get = Mock(side_effect=[initial, response(200)])
    monkeypatch.setattr(requests, "get", get)
    record, = runner.run_checks([HTTP])
    assert record["status"] == "PASS" and get.call_count == 2
    assert clock == [1] and record["duration_ms"] == 1000
    assert record["details"]["response_ms"] == 0
    assert record["details"]["attempts_used"] == 2
    assert record["details"]["status_code"] == 200


@pytest.mark.parametrize("first,options", [
    (requests.exceptions.SSLError(), {}),
    (requests.exceptions.ContentDecodingError(), {}),
    (response(404), {}),
    (response(503), {"expected_status": 503}),
    (response(200, b'{}'), {"expected_json": {"ok": True}}),
    (response(503, b"large"), {"max_body_bytes": 1}),
])
def test_no_http_retry(monkeypatch, clock, first, options):
    """Do not retry permanent failures or an expected 503."""
    get = Mock(side_effect=[first])
    monkeypatch.setattr(requests, "get", get)
    record, = runner.run_checks([{**HTTP, **options}])
    assert record["status"] == ("PASS" if "expected_status" in options
                                else "FAIL")
    assert record["details"]["attempts_used"] == 1
    assert get.call_count == 1 and not clock


def test_tcp_recovery(monkeypatch, clock):
    """Reconnect after a refusal and close the successful socket."""
    sock = Mock()
    connect = Mock(side_effect=[ConnectionRefusedError(), sock])
    monkeypatch.setattr(socket, "create_connection", connect)
    record, = runner.run_checks([{**TCP, "retry_delay_seconds": 0}])
    assert record["status"] == "PASS" and not clock
    assert record["details"]["attempts_used"] == 2
    sock.close.assert_called_once_with()


def test_exhaustion(monkeypatch, clock):
    """Delay only between attempts and continue with the next check."""
    connect = Mock(side_effect=TimeoutError())
    monkeypatch.setattr(socket, "create_connection", connect)
    first, second = runner.run_checks([
        {**TCP, "retry_delay_seconds": 0.25},
        {"id": "next", "type": "filesystem", "path": "."},
    ])
    assert clock == [0.25, 0.25] and connect.call_count == 3
    assert first["status"] == "FAIL" and first["duration_ms"] == 500
    assert first["details"] == {"attempts_used": 3}
    assert second["status"] == "PASS"


def test_deadline_shared_across_checks(monkeypatch, clock):
    """Spend a single budget across two checks and stop inside a delay."""
    connect = Mock(side_effect=[TimeoutError(), Mock(), TimeoutError()])
    monkeypatch.setattr(socket, "create_connection", connect)
    with pytest.raises(deadline.DeadlineExceeded):
        runner.run_checks([TCP, dict(TCP, id="next"), HTTP], deadline=1.5)
    assert clock == [1, 0.5] and connect.call_count == 3


@pytest.mark.parametrize("key,value", [
    ("attempts", 0), ("attempts", 6), ("attempts", True), ("attempts", 1.5),
    ("retry_delay_seconds", -1), ("retry_delay_seconds", 10.1),
    ("retry_delay_seconds", False), ("retry_delay_seconds", float("inf")),
])
def test_retry_config(tmp_path, key, value):
    """Reject invalid retry settings before any network access."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"checks": [{**HTTP, key: value}]}),
                      encoding="utf-8")
    with pytest.raises(ConfigError, match=key):
        load_checks(config)


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "invalid"])
def test_invalid_total(value):
    """Require a positive finite CLI deadline."""
    with pytest.raises(SystemExit) as exc:
        main(["--config", "unused", "--timeout-total", value])
    assert exc.value.code == 2


@pytest.mark.parametrize("kind", ["http", "tcp"])
def test_permanent_dns_failure(monkeypatch, clock, kind):
    """Avoid retries when the resolver reports a permanent failure."""
    error = socket.gaierror(socket.EAI_NONAME, "unknown host")
    if kind == "http":
        wrapped = requests.ConnectionError()
        wrapped.__cause__ = error
        monkeypatch.setattr(requests, "get", Mock(side_effect=wrapped))
        check = HTTP
    else:
        connect = Mock(side_effect=error)
        monkeypatch.setattr(socket, "create_connection", connect)
        check = TCP
    record, = runner.run_checks([check])
    assert record["status"] == "FAIL" and not clock
    assert record["details"]["attempts_used"] == 1


def test_expired_export(tmp_path, clock):
    """An expired deadline must prevent publication and clean the temporary."""
    from ivt.core.reporter import export_results

    with pytest.raises(deadline.DeadlineExceeded):
        export_results(tmp_path / "report.json", [], deadline=0)
    assert not list(tmp_path.iterdir())


def test_defaults_and_boundaries(tmp_path):
    """Load retry defaults and the inclusive upper bounds."""
    path = tmp_path / "checks.json"
    tcp = dict(TCP)
    del tcp["attempts"]
    http = dict(HTTP, attempts=5, retry_delay_seconds=10)
    path.write_text(json.dumps({"checks": [tcp, http]}), encoding="utf-8")
    first, second = load_checks(path)
    assert (first["attempts"], first["retry_delay_seconds"]) == (1, 1)
    assert (second["attempts"], second["retry_delay_seconds"]) == (5, 10)
