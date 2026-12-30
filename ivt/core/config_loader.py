"""Load and validate all check definitions before execution."""

from ipaddress import IPv6Address
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

from ivt.core.models import DEFAULT_TIMEOUT_SECONDS


class ConfigError(ValueError):
    """Describe a configuration problem without exposing target values."""


_NETWORK = {"timeout", "attempts", "retry_delay_seconds"}
_FIELDS = {
    "http": {"url", "expected_status", "max_response_ms", *_NETWORK,
             "expected_json", "max_body_bytes"},
    "tcp": {"host", "port", *_NETWORK},
    "memory": {"max_usage_percent"},
    "cpu": {"max_usage_percent", "interval_seconds"},
    "read": {"path"},
    "write": {"path"},
    "disk": {"path", "min_free_percent"},
    "filesystem": {"path", "kind"},
}


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ConfigError("Duplicate JSON object key.")
        obj[key] = value
    return obj


def _text(check, key):
    value = check.get(key)
    if (not isinstance(value, str) or not value.strip()
            or not value.isprintable()):
        raise ConfigError(f"{key} must be a nonempty printable string.")
    return value


def _number(check, key, minimum, maximum=None, *, integer=False):
    value = check.get(key)
    if type(value) not in (int, float) or (integer and type(value) is not int):
        expected = "an integer" if integer else "a number"
        raise ConfigError(f"{key} must be {expected}.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ConfigError(f"{key} must be finite.")
    if value < minimum or (maximum is not None and value > maximum):
        raise ConfigError(f"{key} is outside its allowed range.")


def _validate_body_options(check):
    if "max_body_bytes" in check:
        _number(check, "max_body_bytes", 1, integer=True)
    if "expected_json" not in check:
        return
    expected = check["expected_json"]
    if not isinstance(expected, dict) or not expected:
        raise ConfigError("expected_json must be a nonempty object.")
    for value in expected.values():
        if isinstance(value, (dict, list)):
            raise ConfigError("expected_json requires scalar values.")
        if isinstance(value, float) and not math.isfinite(value):
            raise ConfigError("expected_json numbers must be finite.")


def _validate(check):
    if not isinstance(check, dict):
        raise ConfigError("Expected a check object.")
    _text(check, "id")
    kind = _text(check, "type")
    if kind not in _FIELDS:
        raise ConfigError("Unknown check type.")
    if check.keys() - (_FIELDS[kind] | {"id", "type"}):
        raise ConfigError(f"Unexpected field for a {kind} check.")
    if kind in ("http", "tcp"):
        check.setdefault("timeout", DEFAULT_TIMEOUT_SECONDS)
        check.setdefault("attempts", 1)
        check.setdefault("retry_delay_seconds", 1)
        _number(check, "attempts", 1, 5, integer=True)
        _number(check, "retry_delay_seconds", 0, 10)
        _number(check, "timeout", 0)
        if check["timeout"] == 0:
            raise ConfigError("timeout must be positive.")
    if kind == "http":
        url = _text(check, "url")
        try:
            target = urlsplit(url)
            port = target.port
        except ValueError:
            raise ConfigError("Invalid HTTP URL or port.") from None
        if (target.scheme not in ("http", "https") or not target.hostname
                or any(c.isspace() for c in target.netloc) or port == 0):
            raise ConfigError("Expected an HTTP(S) URL with a valid host.")
        _number(check, "expected_status", 100, 599, integer=True)
        _number(check, "max_response_ms", 0)
        _validate_body_options(check)
    elif kind == "tcp":
        host = _text(check, "host")
        if any(c.isspace() or c in "/?#@" for c in host):
            raise ConfigError("Expected a TCP hostname or address.")
        if ":" in host:
            try:
                IPv6Address(host)
            except ValueError:
                raise ConfigError(
                    "Expected a hostname or IP address without a port."
                ) from None
        _number(check, "port", 1, 65535, integer=True)
    elif kind in ("memory", "cpu"):
        _number(check, "max_usage_percent", 0, 100)
        if kind == "cpu":
            check.setdefault("interval_seconds", 1)
            _number(check, "interval_seconds", 0.1, 60)
    else:
        _text(check, "path")
        if kind == "disk":
            _number(check, "min_free_percent", 0, 100)
        elif "kind" in check and check["kind"] not in ("file", "directory"):
            raise ConfigError("kind must be file or directory.")


def load_checks(path: Path):
    """Validate checks and apply defaults in input order."""
    try:
        config = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_object
        )
    except ConfigError:
        raise
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Invalid JSON at line {exc.lineno}, column {exc.colno}."
        ) from None
    except (OSError, ValueError, RecursionError) as exc:
        raise ConfigError(
            f"Cannot read configuration ({type(exc).__name__})."
        ) from None

    if not isinstance(config, dict) or config.keys() != {"checks"}:
        raise ConfigError("Expected an object containing the checks list.")
    checks = config["checks"]
    if not isinstance(checks, list) or not checks:
        raise ConfigError("checks must be a nonempty list.")
    ids = set()
    for index, check in enumerate(checks):
        try:
            _validate(check)
            if check["id"] in ids:
                raise ConfigError("Duplicate check id.")
            ids.add(check["id"])
        except ConfigError as exc:
            raise ConfigError(f"checks[{index}]: {exc}") from None
    return checks
