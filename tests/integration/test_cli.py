"""Exercise the real CLI in a temporary workspace with local-only targets."""

import gzip
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
from time import monotonic

import psutil
import pytest

from ivt import __version__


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
            if self.path == "/startup":
                self.send_response(503 if len(requests_seen) == 1 else 200)
            else:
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


def start_cli(tmp_path, checks, *options):
    """Start the CLI in an isolated directory and capture both streams."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"checks": checks}), encoding="utf-8")
    env = {k: v for k, v in os.environ.items()
           if not k.lower().endswith("_proxy") and k != "TTY_COMPATIBLE"}
    env.update(NO_PROXY="*", TTY_COMPATIBLE="0", PYTHONIOENCODING="utf-8")
    return subprocess.Popen(
        [sys.executable, str(MAIN), "--config", str(config), *options],
        cwd=tmp_path, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8",
    )


def invoke(tmp_path, checks, *options):
    """Collect a real CLI run with a separate test timeout."""
    with start_cli(tmp_path, checks, *options) as proc:
        try:
            out, err = proc.communicate(timeout=15)
        finally:
            if proc.poll() is None:
                proc.kill()
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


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
    assert record["reason_code"] == (reason or "ok")
    assert ("response_ms" in details) == (reason != "body_too_large")
    for secret in ("healthy", "degraded", "unavailable", "not json"):
        assert secret not in proc.stdout + proc.stderr + report


def test_supervised_recovery(tmp_path, endpoint):
    """Record one result after a real 503 followed by a successful GET."""
    port, seen, _ = endpoint
    check = dict(http_check(port), expected_status=200, attempts=2,
                 retry_delay_seconds=0, url=f"http://127.0.0.1:{port}/startup")
    proc = invoke(tmp_path, [check], "--timeout-total", "8",
                  "--output", "report.json")
    assert proc.returncode == 0, proc.stderr
    assert seen == ["/startup", "/startup"]
    report = (tmp_path / "report.json").read_text(encoding="utf-8")
    record, = json.loads(report)["results"]
    assert record["details"]["attempts_used"] == 2
    assert record["details"]["status_code"] == 200
    assert record["duration_ms"] >= record["details"]["response_ms"]


@pytest.mark.parametrize("checks,code", [
    ([filesystem("missing", "absent")], 1), ([{}], 2),
])
def test_supervised_exit_codes(tmp_path, checks, code):
    """Preserve ordinary failures independently of deadline expiry."""
    proc = invoke(tmp_path, checks, "--timeout-total", "8")
    assert proc.returncode == code and "deadline_exceeded" not in proc.stderr


def test_drip_deadline(tmp_path):
    """Interrupt a live response, reap the worker and skip later checks."""
    started = Event()
    stop = Event()
    seen = []

    class Drip(BaseHTTPRequestHandler):
        """Keep the socket active until the supervisor closes it."""
        def do_GET(self):
            """Send one byte every 50 ms without completing the response."""
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()
            try:
                while not stop.is_set():
                    self.wfile.write(b"x")
                    started.set()
                    stop.wait(0.05)
            except OSError:
                pass

        def log_message(self, *args):
            """Suppress local server logging."""

    with HTTPServer(("127.0.0.1", 0), Drip) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            check = dict(http_check(server.server_port), expected_status=200,
                         timeout=1)
            checks = [check, dict(check, id="next")]
            before = monotonic()
            with start_cli(tmp_path, checks, "--timeout-total", "2",
                           "--output", "report.json") as proc:
                try:
                    assert started.wait(3)
                    workers = [
                        child for child in psutil.Process(proc.pid).children()
                        if "resource_tracker" not in " ".join(child.cmdline())
                    ]
                    assert workers
                    out, err = proc.communicate(timeout=5)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            elapsed = monotonic() - before
            assert proc.returncode == 2 and "deadline_exceeded" in err
            assert 1.8 <= elapsed <= 4
            assert not out and seen == ["/"]
            assert not (tmp_path / "report.json").exists()
            assert not any(child.is_running() for child in workers)
        finally:
            stop.set()
            server.shutdown()
            thread.join()


def test_report_metadata(tmp_path, monkeypatch):
    """Match the summary, ordered outcomes and explicit environment."""
    from datetime import datetime, timedelta
    from uuid import UUID

    monkeypatch.setenv("IVT_PRIVATE_TEST", "hidden-value")
    checks = [filesystem("missing", "absent"),
              {"type": "disk", "id": "disk", "path": "absent",
               "min_free_percent": 0}, filesystem("last", ".")]
    proc = invoke(tmp_path, checks, "--environment", "pruebas",
                  "--timeout-total", "8", "--output", "report.json")
    assert proc.returncode == 2 and "PASS=1 FAIL=1 ERROR=1" in proc.stdout
    text = (tmp_path / "report.json").read_text(encoding="utf-8")
    assert "hidden-value" not in text and "IVT_PRIVATE_TEST" not in text
    report = json.loads(text)
    assert report["schema_version"] == "2.0"
    assert report["ivt_version"] == __version__
    assert UUID(report["run_id"]).version == 4
    start = datetime.fromisoformat(report["started_at_utc"])
    assert start.utcoffset() == timedelta(0)
    assert report["environment"] == "pruebas"
    assert report["summary"] == {"total": 3, "pass": 1, "fail": 1, "error": 1}
    rows = report["results"]
    assert [r["reason_code"] for r in rows] == [
        "path_missing", "disk_error", "ok"
    ]
    assert report["duration_ms"] >= sum(r["duration_ms"] for r in rows)


def test_legacy_report_reader(tmp_path):
    """Compare old and new reports through the original consumer fields."""
    fixtures = MAIN.parent / "tests" / "fixtures" / "v0.1"

    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    def consume(report):
        return [(r["id"], r["status"], r.get("details", {}).get("path"))
                for r in report["results"]]

    checks = read(fixtures / "config.json")["checks"]
    expected = consume(read(fixtures / "report.json"))
    ids = set()
    for name in ("first.json", "second.json"):
        proc = invoke(tmp_path, checks, "--output", name)
        assert proc.returncode == 0
        report = read(tmp_path / name)
        assert consume(report) == expected
        assert report["environment"] is None
        assert report["summary"] == {
            "total": 2, "pass": 2, "fail": 0, "error": 0
        }
        ids.add(report["run_id"])
    assert len(ids) == 2


def test_sensitive_http_fields(tmp_path, endpoint):
    """Keep request secrets and expected content out of logs and JSON."""
    port, _, _ = endpoint
    check = dict(http_check(port), expected_json={"secret": "private-value"},
                 url=f"http://127.0.0.1:{port}/?token=private-token")
    proc = invoke(tmp_path, [check], "--output", "report.json")
    assert proc.returncode == 1
    text = (tmp_path / "report.json").read_text(encoding="utf-8")
    for value in ("private-token", "private-value", check["url"]):
        assert value not in text + proc.stdout + proc.stderr


def test_pipeline_artifacts(tmp_path):
    """Keep each exit code and stderr even when there is no report."""
    script = MAIN.parent / "examples" / "run_pipeline.py"
    config = tmp_path / "input.json"
    root = tmp_path / "runs"
    for code, check in enumerate([filesystem("ok", "."),
                                  filesystem("fail", "absent"), {}]):
        config.write_text(json.dumps({"checks": [check]}), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(script), "--config", str(config),
             "--artifacts", str(root)], cwd=tmp_path, timeout=15,
            capture_output=True,
        )
        assert proc.returncode == code
    folders = list(root.iterdir())
    assert len(folders) == 3
    for folder in folders:
        code = int((folder / "exit-code.txt").read_text(encoding="utf-8"))
        assert (folder / "report.json").exists() == (code != 2)
        assert bool((folder / "stderr.log").read_bytes()) == (code == 2)
