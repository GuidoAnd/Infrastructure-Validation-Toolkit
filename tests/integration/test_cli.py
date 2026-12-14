"""Exercise the real CLI in a temporary workspace with local-only targets."""

import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest


MAIN = Path(__file__).resolve().parents[2] / "main.py"


@pytest.fixture
def endpoint():
    requests_seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests_seen.append(self.path)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port, requests_seen
        finally:
            server.shutdown()
            thread.join()


def invoke(tmp_path, checks, *options):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"checks": checks}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if not k.lower().endswith("_proxy") and k != "TTY_COMPATIBLE"}
    env.update(NO_PROXY="*", TTY_COMPATIBLE="0", PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, str(MAIN), "--config", str(config), *options],
        cwd=tmp_path, env=env, capture_output=True, encoding="utf-8", timeout=15,
    )


def http_check(port):
    return {"type": "http", "id": "http", "url": f"http://127.0.0.1:{port}/",
            "expected_status": 204, "max_response_ms": 10000}


def filesystem(name, path):
    return {"type": "filesystem", "id": name, "path": path}


def test_all_checks_and_export(tmp_path, endpoint):
    port, requests_seen = endpoint
    checks = [
        http_check(port),
        {"type": "tcp", "id": "tcp", "host": "127.0.0.1", "port": port},
        {"type": "memory", "id": "memory", "max_usage_percent": 100},
        {"type": "disk", "id": "disk", "path": ".", "min_free_percent": 0},
        filesystem("[local]", "."),
    ]
    report = tmp_path / "report.json"
    proc = invoke(tmp_path, checks, "--output", report.name)
    assert proc.returncode == 0, proc.stderr
    assert requests_seen == ["/"]
    results = json.loads(report.read_text(encoding="utf-8"))["results"]
    assert [r["id"] for r in results] == [c["id"] for c in checks]
    lines = proc.stdout.splitlines()
    for record, line in zip(results, lines[:-2], strict=True):
        assert record["status"] == "PASS"
        assert line.startswith(f"[PASS] {record['id']} ({record['type']}, ")
        assert str(record["duration_ms"]) in line and record["message"] in line
    assert lines[-2:] == ["Summary: PASS=5 FAIL=0 ERROR=0",
                          f"JSON report saved to {report}"]
    assert "\x1b" not in proc.stdout


@pytest.mark.parametrize("with_error,code", [(False, 1), (True, 2)])
def test_mixed_results_continue(tmp_path, with_error, code):
    checks = [filesystem("missing", "absent")]
    if with_error:
        checks.append({"type": "disk", "id": "disk", "path": "absent",
                       "min_free_percent": 0})
    checks.append(filesystem("last", "."))
    proc = invoke(tmp_path, checks)
    assert proc.returncode == code, proc.stderr
    lines = proc.stdout.splitlines()
    assert lines[0].startswith("[FAIL] missing")
    if with_error:
        assert lines[1].startswith("[ERROR] disk")
    assert lines[-2].startswith("[PASS] last")
    assert lines[-1] == f"Summary: PASS=1 FAIL=1 ERROR={int(with_error)}"
    assert "JSON report saved" not in proc.stdout


def test_invalid_config_prevents_first_request(tmp_path, endpoint):
    port, requests_seen = endpoint
    proc = invoke(tmp_path, [http_check(port), {}], "--output", "out.json")
    assert proc.returncode == 2
    assert "checks[1]" in proc.stderr
    assert requests_seen == [] and proc.stdout == ""
    assert not (tmp_path / "out.json").exists()


@pytest.mark.parametrize("destination", ["existing.json", "absent/report.json"])
def test_output_failure(tmp_path, destination):
    existing = tmp_path / "existing.json"
    existing.write_bytes(b"original")
    proc = invoke(tmp_path, [filesystem("local", ".")], "--output", destination)
    assert proc.returncode == 2 and proc.stderr
    assert "JSON report saved" not in proc.stdout
    assert existing.read_bytes() == b"original"
