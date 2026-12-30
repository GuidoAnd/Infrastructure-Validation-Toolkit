"""Exercise TCP checks with a simulated connection."""

import errno
import json
import socket
from unittest.mock import Mock

import pytest

from ivt.checks.tcp_check import check_tcp
from ivt.core.config_loader import ConfigError, load_checks

CHECK = {"id": "tcp-a", "type": "tcp", "host": "localhost", "port": 1234}


@pytest.mark.parametrize(
    "options,timeout", [({}, 5), ({"timeout": 0.25}, 0.25)]
)
def test_connect_and_close(monkeypatch, options, timeout):
    """Pass the timeout and close the connected socket."""
    sock = Mock()
    connect = Mock(return_value=sock)
    monkeypatch.setattr(socket, "create_connection", connect)
    record = check_tcp({**CHECK, **options})
    connect.assert_called_once_with(("localhost", 1234), timeout=timeout)
    sock.close.assert_called_once_with()
    assert record["status"] == "PASS"
    assert record["id"] == CHECK["id"]
    assert record["duration_ms"] >= 0


@pytest.mark.parametrize("exc,status", [
    (ConnectionRefusedError(), "FAIL"), (TimeoutError(), "FAIL"),
    (OSError(errno.ENETUNREACH, "unreachable"), "FAIL"),
    (PermissionError(), "ERROR"),
    (socket.gaierror(socket.EAI_NONAME, "unknown host"), "FAIL"),
])
def test_connection_failure(monkeypatch, exc, status):
    """Classify network and local connection errors."""
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=exc))
    assert check_tcp(CHECK)["status"] == status


def test_close_failure(monkeypatch):
    """Surface socket cleanup errors."""
    sock = Mock()
    sock.close.side_effect = ConnectionResetError()
    monkeypatch.setattr(socket, "create_connection", Mock(return_value=sock))
    record = check_tcp(CHECK)
    sock.close.assert_called_once_with()
    assert record["id"] == CHECK["id"]
    assert record["status"] == "ERROR"


def test_local_resolver_failure(monkeypatch):
    """Distinguish local resolver errors from unknown hosts."""
    monkeypatch.setattr(socket, "EAI_SYSTEM", -11, raising=False)
    error = socket.gaierror(socket.EAI_SYSTEM, "system failure")
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=error))
    assert check_tcp(CHECK)["status"] == "ERROR"


@pytest.mark.parametrize(
    "host", ["localhost:8000", "127.0.0.1:80", "[::1]:80"]
)
def test_reject_embedded_port(tmp_path, host):
    """Reject a port inside the host field before running any checks."""
    config = tmp_path / "config.json"
    data = {"checks": [dict(CHECK, host=host)]}
    config.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="without a port"):
        load_checks(config)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1"])
def test_tcp_host_without_port(tmp_path, host):
    """Accept hostnames, IPv4 and IPv6 with a separate port."""
    config = tmp_path / "config.json"
    data = {"checks": [dict(CHECK, host=host)]}
    config.write_text(json.dumps(data), encoding="utf-8")
    assert load_checks(config)[0]["host"] == host
