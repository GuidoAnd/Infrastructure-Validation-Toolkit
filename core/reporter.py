"""Render human-readable results and export the same records as JSON."""

from collections import Counter
import json

from rich.console import Console
from rich.table import Table
from rich.text import Text


def print_results(results):
    """Show a table on terminals and one plain line per check in logs."""
    console = Console()
    styles = {"PASS": "green", "FAIL": "yellow", "ERROR": "bold red"}
    if console.is_terminal:
        table = Table("Status", "ID", "Type", "Time (ms)", "Message")
        for item in results:
            status = item["status"]
            table.add_row(
                Text(status, style=styles[status]), Text(item["id"]),
                Text(item["type"]), Text(f"{item['duration_ms']:.3f}"),
                Text(item["message"]),
            )
        console.print(table)
    else:
        for item in results:
            line = (f"[{item['status']}] {item['id']} ({item['type']}, "
                    f"{item['duration_ms']} ms) {item['message']}")
            if "details" in item:
                line += " " + json.dumps(item["details"])
            print(line)

    counts = Counter(item["status"] for item in results)
    summary = Text("Summary:")
    for status, style in styles.items():
        summary.append(" ")
        summary.append(f"{status}={counts[status]}", style=style)
    if console.is_terminal:
        console.print(summary)
    else:
        print(summary.plain, flush=True)


def export_results(path, results):
    """Write results to a new UTF-8 JSON file with exclusive creation."""
    payload = json.dumps({"results": results}, indent=2, allow_nan=False)
    with path.open("x", encoding="utf-8") as output:
        output.write(payload + "\n")
