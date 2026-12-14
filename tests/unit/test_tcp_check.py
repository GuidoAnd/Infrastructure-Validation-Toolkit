"""Exercise TCP checks with a simulated connection."""

import errno
import socket
from unittest.mock import Mock

import pytest

from checks.tcp_check import check_tcp

CHECK = {"id": "tcp-a", "type": "tcp", "host": "localhost", "port": 1234}


@pytest.mark.parametrize("options,timeout", [({}, 5), ({"timeout": 0.25}, 0.25)])
def test_connect_and_close(monkeypatch, options, timeout):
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
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=exc))
    assert check_tcp(CHECK)["status"] == status


def test_close_failure(monkeypatch):
    sock = Mock()
    sock.close.side_effect = ConnectionResetError()
    monkeypatch.setattr(socket, "create_connection", Mock(return_value=sock))
    record = check_tcp(CHECK)
    sock.close.assert_called_once_with()
    assert record["id"] == CHECK["id"]
    assert record["status"] == "ERROR"


def test_local_resolver_failure(monkeypatch):
    monkeypatch.setattr(socket, "EAI_SYSTEM", -11, raising=False)
    error = socket.gaierror(socket.EAI_SYSTEM, "system failure")
    monkeypatch.setattr(socket, "create_connection", Mock(side_effect=error))
    assert check_tcp(CHECK)["status"] == "ERROR"
