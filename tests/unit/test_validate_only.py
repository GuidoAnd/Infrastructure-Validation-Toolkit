"""Check static CLI validation against the execution rules."""

from pathlib import Path

import pytest

from ivt.core import runner
from main import main


def test_validate_only_skips_runner(monkeypatch, capsys):
    """Keep all eight checks out of the execution path."""
    def unexpected_run(checks):
        pytest.fail("Static validation dispatched checks")

    monkeypatch.setattr(runner, "run_checks", unexpected_run)
    config = Path(__file__).resolve().parents[2] / "config.example.json"
    assert main(["--config", str(config), "--validate-only"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "Configuration valid.\n"
    assert captured.err == ""


@pytest.mark.parametrize("options", [[], ["--validate-only"]])
@pytest.mark.parametrize("invalid, reason", [
    ('{"id":"b","type":"read","path":".","extra":1}', "Unexpected field"),
    ('{"id":"b","id":"c","type":"read","path":"."}', "Duplicate JSON"),
    ('{"id":"a","type":"read","path":"."}', "Duplicate check id"),
    ('{"id":"b","type":"cpu","max_usage_percent":NaN}', "must be finite"),
    ('{"id":"b","type":"cpu","max_usage_percent":1e999}', "must be finite"),
])
def test_reject_invalid_last_check(tmp_path, caplog, options, invalid, reason):
    """Use raw JSON to preserve duplicate keys and overflowing numbers."""
    config = tmp_path / "checks.json"
    first = '{"id":"a","type":"filesystem","path":"."}'
    config.write_text('{"checks":[' + first + ',' + invalid + ']}',
                      encoding="utf-8")
    assert main(["--config", str(config), *options]) == 2
    assert reason in caplog.text
