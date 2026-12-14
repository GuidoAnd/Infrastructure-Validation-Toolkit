"""Render human-readable results and export the same records as JSON."""

import json
import sys


def print_results(results):
    """Print one line per check, preserving order and metric details."""
    for item in results:
        details = json.dumps(item["details"]) if "details" in item else ""
        print(f"[{item['status']}] {item['id']} ({item['type']}, "
              f"{item['duration_ms']} ms) {item['message']}", details, sep=" " if details else "")
    sys.stdout.flush()


def export_results(path, results):
    """Write results to a new UTF-8 JSON file with exclusive creation."""
    payload = json.dumps({"results": results}, indent=2, allow_nan=False)
    with path.open("x", encoding="utf-8") as output:
        output.write(payload + "\n")
