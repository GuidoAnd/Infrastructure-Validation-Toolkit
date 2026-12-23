"""Command-line entry point for the Infrastructure Validation Toolkit."""

import argparse
import logging
from pathlib import Path

from core.config_loader import ConfigError, load_checks


def main(argv=None):
    """Validate input, optionally run checks and return the exit code."""
    parser = argparse.ArgumentParser(description="Run infrastructure checks.")
    parser.add_argument("--config", required=True, type=Path,
                        help="JSON file containing the checks to execute")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="create a new JSON report")
    mode.add_argument("--validate-only", action="store_true",
                      help="validate the configuration without running checks")
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s")
    logger = logging.getLogger(__name__)
    try:
        checks = load_checks(args.config)
    except ConfigError as exc:
        logger.error("%s", exc)
        return 2

    if args.validate_only:
        print("Configuration valid.")
        return 0

    # Keep runtime dependencies out of static validation.
    from core.reporter import export_results, print_results, print_saved_path
    from core.runner import exit_code, run_checks

    results = run_checks(checks)
    try:
        print_results(results)
        if args.output is not None:
            export_results(args.output, results)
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


if __name__ == "__main__":
    raise SystemExit(main())
