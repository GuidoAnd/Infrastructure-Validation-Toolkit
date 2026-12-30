"""Check inclusive resource thresholds using controlled metrics."""

from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from ivt.checks.system_check import check_disk, check_memory

MEMORY = {"id": "ram", "type": "memory", "max_usage_percent": 90}
DISK = {"id": "disk-a", "type": "disk", "path": ".", "min_free_percent": 10}


@pytest.mark.parametrize(
    "usage,status", [(89, "PASS"), (90, "PASS"), (91, "FAIL")]
)
def test_memory(monkeypatch, usage, status):
    """Check the inclusive RAM limit and decimal gigabytes."""
    memory = SimpleNamespace(
        percent=usage, total=16_000_000_000, available=1_750_000_000
    )
    monkeypatch.setattr(psutil, "virtual_memory", lambda: memory)
    record = check_memory(MEMORY)
    assert record["status"] == status
    assert record["details"]["usage_percent"] == usage
    assert record["details"]["total_gb"] == 16
    assert record["details"]["available_gb"] == 1.75
    assert record["id"] == MEMORY["id"]


@pytest.mark.parametrize(
    "free,status", [(9, "FAIL"), (10, "PASS"), (11, "PASS")]
)
def test_disk(monkeypatch, free, status):
    """Compare available disk space with the inclusive minimum."""
    usage = SimpleNamespace(free=free * 25_000_000, total=2_500_000_000)
    query = Mock(return_value=usage)
    monkeypatch.setattr(psutil, "disk_usage", query)
    monkeypatch.setattr(psutil, "disk_partitions", lambda all: [])
    record = check_disk(DISK)
    query.assert_called_once_with(DISK["path"])
    assert record["status"] == status
    assert record["details"]["free_percent"] == free
    assert record["details"]["total_gb"] == 2.5


@pytest.mark.parametrize("function,check,query,error", [
    (check_memory, MEMORY, "virtual_memory", PermissionError()),
    (check_disk, DISK, "disk_usage", FileNotFoundError()),
    (check_disk, DISK, "disk_usage", PermissionError()),
])
def test_unavailable_metric(monkeypatch, function, check, query, error):
    """Preserve the check ID on a failed system query."""
    monkeypatch.setattr(psutil, query, Mock(side_effect=error))
    record = function(check)
    assert record["id"] == check["id"]
    assert record["status"] == "ERROR"


def test_disk_without_capacity(monkeypatch):
    """Handle a filesystem reporting zero capacity."""
    monkeypatch.setattr(psutil, "disk_usage",
                        lambda path: SimpleNamespace(total=0, free=0))
    assert check_disk(DISK)["status"] == "ERROR"


def test_disk_mount_for_target(monkeypatch, tmp_path):
    """Choose the most specific matching mount."""
    nested = tmp_path / "data"
    nested.mkdir()
    mounts = [SimpleNamespace(mountpoint=str(root), device=name)
              for root, name in [(nested, "volume2"), (tmp_path, "volume1")]]
    monkeypatch.setattr(psutil, "disk_partitions", lambda all: mounts)
    monkeypatch.setattr(psutil, "disk_usage",
                        lambda path: SimpleNamespace(total=100, free=9))
    record = check_disk(dict(DISK, path=str(nested)))
    assert record["status"] == "FAIL"
    assert record["details"]["partition"] == "volume2"
    assert record["details"]["disk_name"] == "volume2"
    assert record["details"]["mountpoint"] == str(nested)


def test_disk_inaccessible_mount_info(monkeypatch):
    """Keep capacity results if mount metadata is unavailable."""
    monkeypatch.setattr(psutil, "disk_usage",
                        lambda path: SimpleNamespace(total=100, free=10))
    partitions = Mock(side_effect=PermissionError)
    monkeypatch.setattr(psutil, "disk_partitions", partitions)
    record = check_disk(DISK)
    assert record["status"] == "PASS"
    for key in ("partition", "disk_name", "mountpoint"):
        assert record["details"][key] is None
