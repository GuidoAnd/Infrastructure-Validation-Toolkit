"""Run IVT and retain each invocation's diagnostics in a separate directory."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp


def main():
    """Return the IVT exit code after saving the available artifacts."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--environment")
    parser.add_argument("--timeout-total")
    args = parser.parse_args()
    cli = Path(__file__).resolve().parents[1] / "main.py"
    try:
        args.artifacts.mkdir(parents=True, exist_ok=True)
        folder = Path(mkdtemp(prefix="ivt-", dir=args.artifacts))
        command = [sys.executable, str(cli), "--config", str(args.config),
                   "--output", str(folder / "report.json")]
        if args.environment is not None:
            command.extend(["--environment", args.environment])
        if args.timeout_total is not None:
            command.extend(["--timeout-total", args.timeout_total])
        print(f"Artifacts: {folder}", flush=True)
        with (folder / "stderr.log").open("xb") as errors:
            code = subprocess.run(command, stderr=errors).returncode
        (folder / "exit-code.txt").write_text(f"{code}\n", encoding="utf-8")
    except OSError as exc:
        print(f"Pipeline error: {type(exc).__name__}", file=sys.stderr)
        return 2
    if code not in (0, 1, 2):
        print(f"IVT interrupted ({code}).", file=sys.stderr)
        return 2
    if code == 0 and not (folder / "report.json").is_file():
        print("Missing IVT report.", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
