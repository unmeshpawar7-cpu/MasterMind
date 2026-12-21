# Module 4 | CSV and JSON loaders
"""Command line for the app.

Usage (from the repository root):
    uv run python -m app.cli data/<file>.csv [reports/summary.json]
Set LOG_LEVEL in .env (DEBUG, INFO, WARNING, ERROR) to choose how much is logged.
"""
import logging
import os
import sys
from datetime import date

from app.config import load_dotenv
from app.digest import digest_lines
from app.loaders import load_records, write_summary


def setup_logging() -> None:
    """Send log lines to the terminal, at the level named by LOG_LEVEL (default INFO)."""
    load_dotenv()
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )


def main(argv: list[str]) -> int:
    setup_logging()
    if len(argv) < 2:
        print("usage: python -m app.cli <data file> [summary file]")
        return 2
    records, errors = load_records(argv[1])
    out = write_summary(records, errors, argv[2] if len(argv) > 2 else "reports/summary.json")
    print(f"{len(records)} records loaded, {len(errors)} rejected, summary written to {out}")
    for line in digest_lines(records, date.today()):
        print("  " + line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
