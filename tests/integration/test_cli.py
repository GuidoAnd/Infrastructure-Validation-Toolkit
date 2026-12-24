"""Exercise the real CLI in a temporary workspace with local-only targets."""

import gzip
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
def endpoint(request):
    """Serve local requests on an ephemeral port for one test."""
    requests_seen = []
    code, body, headers = getattr(request, "param", (204, b"", {}))

    class Handler(BaseHTTPRequestHandler):
        """Record loopback requests and serve the selected response."""
        def do_GET(self):
            """Record the path of each GET request."""
            requests_seen.append(self.path)
            self.send_response(code)
            for key, value in headers.items():
                self.send_header(key, value)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def log_message(self, *args):
            """Suppress the test server access log."""
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port, requests_seen, code
        finally:
            server.shutdown()
            thread.join()


def invoke(tmp_path, checks, *options):
    """Run the CLI in an isolated directory and capture both streams."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"checks": checks}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if not k.lower().endswith("_proxy") and k != "TTY_COMPATIBLE"}
    env.update(NO_PROXY="*", TTY_COMPATIBLE="0", PYTHONIOENCODING="utf-8")
    return subprocess.run(
        [sys.executable, str(MAIN), "--config", str(config), *options],
        cwd=tmp_path, env=env, capture_output=True,
        encoding="utf-8", timeout=15,
    )


def http_check(port):
    """Build an HTTP check for the local fixture."""
    return {"type": "http", "id": "http", "url": f"http://127.0.0.1:{port}/",
            "expected_status": 204, "max_response_ms": 10000}


def filesystem(name, path):
    """Build a path check relative to the test workspace."""
    return {"type": "filesystem", "id": name, "path": path}


def test_all_checks_and_export(tmp_path, endpoint):
    """Compare ordered CLI results with the saved report."""
    port, requests_seen, _ = endpoint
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
    """Check exit priority and execution after individual failures."""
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


@pytest.mark.parametrize(
    "options", [("--output", "out.json"), ("--validate-only",)]
)
def test_invalid_config_prevents_first_request(tmp_path, endpoint, options):
    """Reject the entire configuration before connecting."""
    port, requests_seen, _ = endpoint
    proc = invoke(tmp_path, [http_check(port), {}], *options)
    assert proc.returncode == 2
    assert "checks[1]" in proc.stderr
    assert requests_seen == [] and proc.stdout == ""
    assert not (tmp_path / "out.json").exists()


@pytest.mark.parametrize(
    "destination", ["existing.json", "absent/report.json"]
)
def test_output_failure(tmp_path, destination):
    """Preserve existing files and report export failures."""
    existing = tmp_path / "existing.json"
    existing.write_bytes(b"original")
    proc = invoke(
        tmp_path, [filesystem("local", ".")], "--output", destination
    )
    assert proc.returncode == 2 and proc.stderr
    assert "JSON report saved" not in proc.stdout
    assert existing.read_bytes() == b"original"


def test_cpu_and_independent_io(tmp_path):
    """Export three local checks in order through the real CLI."""
    target = tmp_path / "target"
    target.mkdir()
    checks = [
        {"id": "sample", "type": "cpu", "interval_seconds": 0.1,
         "max_usage_percent": 100},
        {"id": "input", "type": "read", "path": "config.json"},
        {"id": "output", "type": "write", "path": "target"},
    ]
    proc = invoke(tmp_path, checks, "--output", "results.json")
    assert proc.returncode == 0, proc.stderr
    output = (tmp_path / "results.json").read_text(encoding="utf-8")
    cpu, reader, writer = json.loads(output)["results"]
    assert cpu["id"] == "sample"
    assert reader["id"] == "input" and writer["id"] == "output"
    assert 0 <= cpu["details"]["usage_percent"] <= 100
    assert reader["details"]["bytes_read"] > 0
    assert writer["details"]["bytes_written"] == 3
    assert "Summary: PASS=3 FAIL=0 ERROR=0" in proc.stdout
    assert not list(target.iterdir())


@pytest.mark.parametrize("failed", ["read", "write"])
def test_independent_io_status(tmp_path, failed):
    """Report each access independently, including after a failure."""
    checks = [
        {"id": kind, "type": kind,
         "path": "missing" if kind == failed else path}
        for kind, path in [("read", "config.json"), ("write", ".")]
    ]
    proc = invoke(tmp_path, checks)
    assert proc.returncode == 1
    assert f"[FAIL] {failed} " in proc.stdout
    assert "Summary: PASS=1 FAIL=1 ERROR=0" in proc.stdout


def test_validate_only(tmp_path, endpoint):
    """Validate without contacting the server or accessing missing targets."""
    port, requests_seen, _ = endpoint
    checks = [
        http_check(port),
        filesystem("missing", "absent"),
        {"type": "write", "id": "write", "path": "absent"},
    ]
    proc = invoke(tmp_path, checks, "--validate-only")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "Configuration valid.\n" and proc.stderr == ""
    assert requests_seen == []
    assert list(tmp_path.iterdir()) == [tmp_path / "config.json"]


def test_validate_only_rejects_output(tmp_path):
    """Reject conflicting flags before creating a report."""
    proc = invoke(tmp_path, [filesystem("local", ".")],
                  "--validate-only", "--output", "report.json")
    assert proc.returncode == 2 and proc.stdout == ""
    assert "--validate-only" in proc.stderr and "--output" in proc.stderr
    assert not (tmp_path / "report.json").exists()


_HEALTH = b'{"status":"healthy","checks":{},"issues":[]}'
_EXACT = _HEALTH.ljust(65536)
_COMPRESSED = gzip.compress(_EXACT + b" ")


@pytest.mark.parametrize("endpoint,reason", [
    ((200, _HEALTH, {}), None),
    ((200, b'{"status":"degraded"}', {}), "json_mismatch"),
    ((503, b'{"status":"unavailable"}', {}), "unexpected_status"),
    ((404, b"not found", {}), "unexpected_status"),
    ((200, b"not json", {}), "invalid_json"),
    ((200, b'{"other":true}', {}), "missing_json_key"),
    ((200, _EXACT, {}), None),
    ((200, _EXACT + b" ", {}), "body_too_large"),
    ((200, _COMPRESSED, {"Content-Encoding": "gzip",
                         "Content-Length": str(len(_COMPRESSED))}),
     "body_too_large"),
    ((302, _EXACT + b" ", {"Location": "/next"}), "body_too_large"),
], indirect=["endpoint"])
def test_application_health(tmp_path, endpoint, reason):
    """Run the example against local status, content and size variations."""
    port, requests_seen, code = endpoint
    example = MAIN.parent / "examples" / "application-health.json"
    checks = json.loads(example.read_text(encoding="utf-8"))["checks"]
    checks[0]["url"] = f"http://127.0.0.1:{port}/api/health"
    proc = invoke(tmp_path, checks, "--output", "report.json")
    assert proc.returncode == (1 if reason else 0), proc.stderr
    assert requests_seen == ["/api/health"]
    report = (tmp_path / "report.json").read_text(encoding="utf-8")
    record, = json.loads(report)["results"]
    details = record["details"]
    assert f"HTTP {code}" in proc.stdout and "expected 200" in proc.stdout
    assert details["status_code"] == code and details["expected_status"] == 200
    assert details.get("reason") == reason
    assert ("response_ms" in details) == (reason != "body_too_large")
    for secret in ("healthy", "degraded", "unavailable", "not json"):
        assert secret not in proc.stdout + proc.stderr + report
