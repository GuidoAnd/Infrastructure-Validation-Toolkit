"""Command-line entry point for the Infrastructure Validation Toolkit."""

import argparse
from datetime import UTC, datetime
import logging
import math
from pathlib import Path
from time import monotonic, monotonic_ns

from ivt import __version__
from ivt.core.config_loader import ConfigError, load_checks
from ivt.core.deadline import DeadlineExceeded, remaining


# Reserve separate child exit codes so a worker crash (1) cannot mean FAIL.
_WORKER_CODES = {0: 10, 1: 11, 2: 12}
_WORKER_TIMEOUT = 13


def _environment(value):
    if not value.strip() or not value.isprintable():
        raise argparse.ArgumentTypeError("expected a printable label")
    return value.strip()


def _positive_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("expected positive finite seconds")
    return seconds


def _worker(args, deadline):
    logging.basicConfig(format="%(levelname)s: %(message)s")
    try:
        code = _execute(args, deadline)
    except DeadlineExceeded:
        raise SystemExit(_WORKER_TIMEOUT) from None
    raise SystemExit(_WORKER_CODES[code])


def _supervise(args):
    from multiprocessing import get_context

    deadline = monotonic() + args.timeout_total
    context = get_context("spawn")
    worker = context.Process(target=_worker, args=(args, deadline))
    remaining(deadline)
    worker.start()
    try:
        while worker.exitcode is None:
            # Bound individual waits even for extremely large CLI values.
            worker.join(min(remaining(deadline), 3600))
        remaining(deadline)
        if worker.exitcode == _WORKER_TIMEOUT:
            raise DeadlineExceeded
        for code, worker_code in _WORKER_CODES.items():
            if worker.exitcode == worker_code:
                return code
        logging.error("Unexpected worker exit (%s).", worker.exitcode)
        return 2
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join()
        worker.close()


def main(argv=None):
    """Validate input, optionally run checks and return the exit code."""
    parser = argparse.ArgumentParser(description="Run infrastructure checks.")
    parser.add_argument("--version", action="version",
                        version=f"ivt {__version__}")
    parser.add_argument("--config", required=True, type=Path,
                        help="JSON file containing the checks to execute")
    parser.add_argument("--timeout-total", type=_positive_seconds,
                        metavar="SECONDS", help="limit the entire run")
    parser.add_argument("--environment", type=_environment, metavar="LABEL",
                        help="label the environment in the JSON report")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="create a new JSON report")
    mode.add_argument("--validate-only", action="store_true",
                      help="validate the configuration without running checks")
    args = parser.parse_args(argv)
    args.started_at = datetime.now(UTC)
    args.start_ns = monotonic_ns()
    logging.basicConfig(format="%(levelname)s: %(message)s")
    if args.timeout_total is None:
        return _execute(args, None)
    try:
        return _supervise(args)
    except DeadlineExceeded:
        logging.error("deadline_exceeded")
    except OSError as exc:
        logging.error("Cannot supervise checks (%s).", type(exc).__name__)
    return 2


def _execute(args, deadline):
    remaining(deadline)
    logger = logging.getLogger(__name__)
    try:
        checks = load_checks(args.config)
    except ConfigError as exc:
        logger.error("%s", exc)
        return 2

    remaining(deadline)
    if args.validate_only:
        print("Configuration valid.")
        return 0

    # Keep runtime dependencies out of static validation.
    from ivt.core.reporter import (
        export_results, print_results, print_saved_path,
    )
    from ivt.core.runner import exit_code, run_checks

    results = run_checks(checks, deadline)
    remaining(deadline)
    finished_ns = monotonic_ns()
    try:
        print_results(results)
        if args.output is not None:
            remaining(deadline)
            export_results(
                args.output, results, deadline, environment=args.environment,
                started_at=args.started_at,
                duration_ms=(finished_ns - args.start_ns) / 1_000_000,
            )
    except FileExistsError:
        logger.error("Output already exists. Choose a new report path.")
        return 2
    except (OSError, ValueError) as exc:
        logger.error("Cannot write results (%s).", type(exc).__name__)
        return 2
    if args.output is not None:
        try:
            print_saved_path(args.output)
        except (OSError, ValueError) as exc:
            logger.error("JSON saved, but cannot display its path (%s).",
                         type(exc).__name__)
            return 2
    return exit_code(results)
