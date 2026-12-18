"""Command line for the app.

Usage (from the repository root):
    uv run python -m app.cli data/<file>.csv [reports/summary.json]
"""
import sys

from app.loaders import load_records, write_summary


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: python -m app.cli <data file> [summary file]")
        return 2
    records, errors = load_records(argv[1])
    out = write_summary(records, errors, argv[2] if len(argv) > 2 else "reports/summary.json")
    print(f"{len(records)} records loaded, {len(errors)} rejected, summary written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
