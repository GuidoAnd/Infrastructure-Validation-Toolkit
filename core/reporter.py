"""Render human-readable results and export the same records as JSON."""

from collections import Counter
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from uuid import uuid4

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from core.deadline import remaining
from core.models import IVT_VERSION


def _display(text):
    """Escape unsupported characters only in the terminal representation."""
    encoding = getattr(sys.stdout, "encoding", None)
    if not encoding:
        return text
    return text.encode(encoding, "backslashreplace").decode(encoding)


def summarize(results):
    """Count final outcomes once per check, including zero counts."""
    counts = Counter(item["status"] for item in results)
    return {
        "total": len(results),
        "pass": counts["PASS"],
        "fail": counts["FAIL"],
        "error": counts["ERROR"],
    }


def print_results(results):
    """Show a table on terminals and one plain line per check in logs."""
    console = Console()
    styles = {"PASS": "green", "FAIL": "yellow", "ERROR": "bold red"}
    if console.is_terminal:
        borders = box.HEAVY_HEAD if _display("┏") == "┏" else box.ASCII
        table = Table("Status", "ID", "Type", "Time (ms)", "Message",
                      box=borders)
        for item in results:
            status = item["status"]
            table.add_row(
                Text(status, style=styles[status]),
                Text(_display(item["id"])),
                Text(item["type"]), Text(f"{item['duration_ms']:.3f}"),
                Text(_display(item["message"])),
            )
        console.print(table)
    else:
        for item in results:
            line = (f"[{item['status']}] {item['id']} ({item['type']}, "
                    f"{item['duration_ms']} ms) {item['message']}")
            if "details" in item:
                line += " " + json.dumps(item["details"])
            print(_display(line))

    counts = summarize(results)
    summary = Text("Summary:")
    for status, style in styles.items():
        summary.append(" ")
        summary.append(f"{status}={counts[status.lower()]}", style=style)
    if console.is_terminal:
        console.print(summary)
    else:
        print(summary.plain, flush=True)


def export_results(path, results, deadline=None, *, environment=None,
                   started_at=None, duration_ms=None):
    """Publish a complete report without replacing an existing destination."""
    report = {
        "schema_version": "2.0",
        "ivt_version": IVT_VERSION,
        "run_id": str(uuid4()),
        "started_at_utc": (started_at or datetime.now(UTC)).isoformat(),
        "duration_ms": (duration_ms if duration_ms is not None else
                        sum(item["duration_ms"] for item in results)),
        "environment": environment,
        "summary": summarize(results),
        "results": results,
    }
    payload = json.dumps(report, indent=2, allow_nan=False)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete_on_close=False
    ) as output:
        output.write(payload + "\n")
        output.flush()
        os.fsync(output.fileno())
        output.close()
        remaining(deadline)
        temporary = Path(output.name)
        # Both operations fail if another writer has claimed the destination.
        if os.name == "nt":
            temporary.rename(path)
        else:
            path.hardlink_to(temporary)


def print_saved_path(path):
    """Escape characters that the output stream cannot represent."""
    message = f"JSON report saved to {path.absolute()}"
    print(_display(message), flush=True)
