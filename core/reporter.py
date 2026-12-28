"""Render human-readable results and export the same records as JSON."""

from collections import Counter
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from core.deadline import remaining


def _display(text):
    """Escape unsupported characters only in the terminal representation."""
    encoding = getattr(sys.stdout, "encoding", None)
    if not encoding:
        return text
    return text.encode(encoding, "backslashreplace").decode(encoding)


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

    counts = Counter(item["status"] for item in results)
    summary = Text("Summary:")
    for status, style in styles.items():
        summary.append(" ")
        summary.append(f"{status}={counts[status]}", style=style)
    if console.is_terminal:
        console.print(summary)
    else:
        print(summary.plain, flush=True)


def export_results(path, results, deadline=None):
    """Publish a complete report without replacing an existing destination."""
    payload = json.dumps({"results": results}, indent=2, allow_nan=False)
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
