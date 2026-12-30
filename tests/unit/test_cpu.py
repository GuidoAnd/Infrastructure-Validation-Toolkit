"""Verify CPU sampling and configuration without waiting for real samples."""

import json
from unittest.mock import patch

import psutil
import pytest

from ivt.checks.system_check import check_cpu
from ivt.core.config_loader import ConfigError, load_checks


def _load_cpu(tmp_path, **options):
    config = tmp_path / "cpu.json"
    check = {"id": "cpu-a", "type": "cpu", "max_usage_percent": 80, **options}
    config.write_text(json.dumps({"checks": [check]}), encoding="utf-8")
    return load_checks(config)[0]


@pytest.mark.parametrize(
    "usage,status", [(79, "PASS"), (80, "PASS"), (81, "FAIL")]
)
def test_cpu_threshold(tmp_path, usage, status):
    """Compare the aggregate sample against the inclusive limit."""
    check = _load_cpu(tmp_path, interval_seconds=0.25)
    with patch.object(psutil, "cpu_percent", return_value=usage) as sample:
        record = check_cpu(check)
    sample.assert_called_once_with(interval=0.25)
    assert record["status"] == status
    assert record["details"] == {
        "usage_percent": usage,
        "max_usage_percent": 80,
        "interval_seconds": 0.25,
    }


@pytest.mark.parametrize("error", [OSError(), psutil.Error()])
def test_cpu_unavailable(tmp_path, error):
    """Keep the identity and default interval when sampling fails."""
    check = _load_cpu(tmp_path)
    with patch.object(psutil, "cpu_percent", side_effect=error) as sample:
        record = check_cpu(check)
    sample.assert_called_once_with(interval=1)
    assert record["status"] == "ERROR"
    assert record["id"] == "cpu-a"
    assert record["details"] == {
        "max_usage_percent": 80, "interval_seconds": 1,
    }


@pytest.mark.parametrize("interval,limit", [(0.1, 0), (60, 100)])
def test_cpu_bounds(tmp_path, interval, limit):
    """Accept both endpoints of the sampling and percentage ranges."""
    check = _load_cpu(
        tmp_path, interval_seconds=interval, max_usage_percent=limit
    )
    assert check["interval_seconds"] == interval


@pytest.mark.parametrize("options", [
    {"interval_seconds": 0.09}, {"interval_seconds": 61},
    {"interval_seconds": True}, {"max_usage_percent": -1},
    {"max_usage_percent": 101},
])
def test_cpu_invalid_options(tmp_path, options):
    """Reject invalid input before sampling."""
    with pytest.raises(ConfigError):
        _load_cpu(tmp_path, **options)
