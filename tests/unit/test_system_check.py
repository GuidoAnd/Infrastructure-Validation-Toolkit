"""Check inclusive resource thresholds using controlled metrics."""

from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from checks.system_check import check_disk, check_memory

MEMORY = {"id": "ram", "type": "memory", "max_usage_percent": 90}
DISK = {"id": "disk-a", "type": "disk", "path": ".", "min_free_percent": 10}


@pytest.mark.parametrize("usage,status", [(89, "PASS"), (90, "PASS"), (91, "FAIL")])
def test_memory(monkeypatch, usage, status):
    monkeypatch.setattr(psutil, "virtual_memory",
                        lambda: SimpleNamespace(percent=usage))
    record = check_memory(MEMORY)
    assert record["status"] == status
    assert record["details"]["usage_percent"] == usage
    assert record["id"] == MEMORY["id"]


@pytest.mark.parametrize("free,status", [(9, "FAIL"), (10, "PASS"), (11, "PASS")])
def test_disk(monkeypatch, free, status):
    query = Mock(return_value=SimpleNamespace(free=free, total=100))
    monkeypatch.setattr(psutil, "disk_usage", query)
    record = check_disk(DISK)
    query.assert_called_once_with(DISK["path"])
    assert record["status"] == status
    assert record["details"]["free_percent"] == free


@pytest.mark.parametrize("function,check,query,error", [
    (check_memory, MEMORY, "virtual_memory", PermissionError()),
    (check_disk, DISK, "disk_usage", FileNotFoundError()),
    (check_disk, DISK, "disk_usage", PermissionError()),
])
def test_unavailable_metric(monkeypatch, function, check, query, error):
    monkeypatch.setattr(psutil, query, Mock(side_effect=error))
    record = function(check)
    assert record["id"] == check["id"]
    assert record["status"] == "ERROR"


def test_disk_without_capacity(monkeypatch):
    monkeypatch.setattr(psutil, "disk_usage",
                        lambda path: SimpleNamespace(total=0, free=0))
    assert check_disk(DISK)["status"] == "ERROR"
