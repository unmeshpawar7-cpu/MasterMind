"""The ingestion pipeline: raw batch -> tidy and parse (Module 9) -> contract -> quarantine -> quality gate.

Usage (from the repository root):
    uv run python -m app.ingest --as-of 2026-12-15T09:00:00
    uv run python -m app.ingest --file demo/bad_batch.csv --as-of 2026-12-15T09:00:00
--as-of is the time the batch is checked; leave it out to use the current time.
Exit code 0 = loaded, 1 = stopped by the quality gate.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from app.clean import parse_date, parse_number, read_raw, remove_duplicates, tidy_text
from app.contract import CONTRACT_VERSION, DATE, ID, NUM, validate_rows, validate_table
from app.dq import compute_metrics, quality_gate

BATCH_FILE = Path("data/raw/tickets_batch_2026-12-15.csv")
VALIDATED_FILE = Path("data/tickets_validated.csv")
QUARANTINE_FILE = Path("data/quarantine/tickets_quarantine.csv")
METRICS_FILE = Path("reports/dq_metrics.json")


def drop_duplicate_ids(batch: pd.DataFrame) -> pd.DataFrame:
    """De-duplicate the rows that have an ID. Rows without one all stay, so the contract quarantines each."""
    has_id = batch[ID].notna()
    return pd.concat([remove_duplicates(batch[has_id]), batch[~has_id]], ignore_index=True)


def run(batch_file: Path | str = BATCH_FILE, as_of: str | None = None) -> dict:
    """Run the whole pipeline; write the outputs; return the result."""
    as_of = as_of or pd.Timestamp.now().isoformat(timespec="seconds")
    raw = read_raw(batch_file)
    batch = tidy_text(raw)
    batch[NUM] = parse_number(batch[NUM])
    batch[DATE] = parse_date(batch[DATE])
    batch = drop_duplicate_ids(batch)

    good, quarantined = validate_rows(batch)
    table_problems = validate_table(good)
    metrics = compute_metrics(batch, good, as_of)
    failures = quality_gate(metrics) + table_problems
    passed = not failures

    for path in (VALIDATED_FILE, QUARANTINE_FILE, METRICS_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
    quarantined.to_csv(QUARANTINE_FILE, index=False, date_format="%Y-%m-%d")
    if passed:
        good.to_csv(VALIDATED_FILE, index=False, date_format="%Y-%m-%d")
    result = {"contract_version": CONTRACT_VERSION, "batch": str(batch_file), "as_of": as_of,
              "passed": passed, "failures": failures, "metrics": metrics,
              "accepted": len(good), "quarantined": len(quarantined)}
    METRICS_FILE.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", default=str(BATCH_FILE))
    parser.add_argument("--as-of", default=None)
    args = parser.parse_args(argv)
    result = run(args.file, args.as_of)
    m = result["metrics"]
    print(f"batch {result['batch']}: {m['row_count']} rows, {result['accepted']} accepted, "
          f"{result['quarantined']} quarantined")
    print(f"validity {m['validity']} · uniqueness {m['uniqueness']} · freshness {m['freshness_hours']} h")
    print("completeness " + ", ".join(f"{k} {v}" for k, v in m["completeness"].items()))
    if result["passed"]:
        print(f"QUALITY GATE: PASS. Wrote {VALIDATED_FILE}")
        return 0
    print("QUALITY GATE: FAIL. Nothing loaded:")
    for failure in result["failures"]:
        print("  - " + failure)
    return 1


if __name__ == "__main__":
    sys.exit(main())
