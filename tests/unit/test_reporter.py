"""Verify interactive table formatting with a simulated color terminal."""

from rich.console import Console

from ivt.core import reporter


def test_interactive_results(monkeypatch, capsys):
    """Match summary colors to table rows and preserve literal text."""
    console = Console(force_terminal=True, color_system="standard", width=100,
                      no_color=False)
    monkeypatch.setattr(reporter, "Console", lambda: console)
    results = [
        {"status": status, "id": "[bold]local", "type": "filesystem",
         "duration_ms": 1.125, "message": "[red]literal"}
        for status in ("PASS", "FAIL", "ERROR")
    ]
    reporter.print_results(results)
    output = capsys.readouterr().out
    assert "Status" in output and "Time (ms)" in output
    assert "[bold]local" in output and "[red]literal" in output
    assert "\x1b[" in output
    table, summary = output.split("Summary: ")
    for status, ansi in [("PASS", "32"), ("FAIL", "33"), ("ERROR", "1;31")]:
        style = f"\x1b[{ansi}m"
        assert f"{style}{status}" in table
        assert f"{style}{status}=1\x1b[0m" in summary


def test_export_sync_failure(monkeypatch, tmp_path, caplog):
    """Report a failed sync without leaving a partial file or secrets."""
    import main

    def fail_sync(fd):
        raise OSError("private-storage-detail")

    config = tmp_path / "config.json"
    config.write_text(
        '{"checks":[{"id":"local","type":"filesystem","path":"."}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter.os, "fsync", fail_sync)
    code = main.main(["--config", str(config), "--output",
                      str(tmp_path / "out.json")])
    assert code == 2 and "Cannot write results" in caplog.text
    assert "private-storage-detail" not in caplog.text
    assert list(tmp_path.iterdir()) == [config]
