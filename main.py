"""Command-line entry point for the Infrastructure Validation Toolkit."""

import argparse
import logging
from pathlib import Path

from core.config_loader import ConfigError, load_checks
from core.reporter import export_results, print_results
from core.runner import exit_code, run_checks


def main(argv=None):
    """Validate configuration, execute checks and return the process exit code."""
    parser = argparse.ArgumentParser(description="Run infrastructure checks.")
    parser.add_argument("--config", required=True, type=Path,
                        help="JSON file containing the checks to execute")
    parser.add_argument("--output", type=Path, help="create a new JSON report")
    args = parser.parse_args(argv)
    logging.basicConfig(format="%(levelname)s: %(message)s")
    logger = logging.getLogger(__name__)
    try:
        checks = load_checks(args.config)
    except ConfigError as exc:
        logger.error("%s", exc)
        return 2

    results = run_checks(checks)
    try:
        print_results(results)
        if args.output is not None:
            export_results(args.output, results)
            print(f"JSON report saved to {args.output.absolute()}", flush=True)
    except FileExistsError:
        logger.error("Output already exists. Choose a new report path.")
        return 2
    except (OSError, ValueError) as exc:
        logger.error("Cannot write results (%s).", type(exc).__name__)
        return 2
    return exit_code(results)


if __name__ == "__main__":
    raise SystemExit(main())
