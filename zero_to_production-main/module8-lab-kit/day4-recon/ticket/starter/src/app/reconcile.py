"""Reconcile tickets against worklogs and write an exception report.

Usage (from the repository root):
    uv run python -m app.reconcile
Writes reports/exceptions.csv: one row per problem a person must look at.
"""
import csv
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

from sqlalchemy.engine import Engine

from app.database import get_engine
from app.sql import run, run_file

SQL = Path("sql/recon")
NAME_THRESHOLD = 0.8          # names at least this similar count as the same customer
SUFFIXES = {"ltd", "pvt", "private", "limited", "inc", "llp", "co"}


def normalise_name(name: str) -> str:
    """Lower case, no punctuation, no company suffixes: 'ACME SUPPLIES PVT LTD' -> 'acme supplies'."""
    words = re.sub(r"[^a-z0-9 ]", " ", name.lower()).split()
    return " ".join(w for w in words if w not in SUFFIXES)


def name_similarity(a: str, b: str) -> float:
    """How alike two names are, from 0.0 (nothing in common) to 1.0 (the same)."""
    # TODO 6a: compare the two normalised names with SequenceMatcher(None, x, y).ratio()
    raise NotImplementedError("TODO 6a")


def build_report(engine: Engine | None = None) -> list[dict]:
    """Every exception, as a list of dicts with category, ticket_id, worklog_id and detail."""
    engine = engine or get_engine()
    report: list[dict] = []

    def add(category, record_id, source_id, detail):
        report.append({"category": category, "ticket_id": record_id or "", "worklog_id": source_id or "", "detail": detail})

    _, normalised = run_file(SQL / "r6_normalised_match.sql", engine)
    fixed_records = {row[2] for row in normalised}
    fixed_sources = {row[0] for row in normalised}

    for ticket_id, estimate_hours in run_file(SQL / "r2_unmatched_records.sql", engine)[1]:
        if ticket_id not in fixed_records:
            add("missing_worklog", ticket_id, None, f"no work log for {ticket_id}")
    for worklog_id, ref, hours_logged in run_file(SQL / "r3_orphan_sources.sql", engine)[1]:
        if worklog_id not in fixed_sources:
            add("unknown_reference", None, worklog_id, f"{ref!r} matches no ticket_id")
    for worklog_id, ref, ticket_id in normalised:
        add("reference_format", ticket_id, worklog_id, f"{ref!r} should be {ticket_id!r}")
    for ticket_id, worklog_id, _r, _s, diff in run_file(SQL / "r4_value_mismatch.sql", engine)[1]:
        add("value_mismatch", ticket_id, worklog_id, f"difference {diff}")
    for ref, first_id, second_id in run_file(SQL / "r5_duplicates.sql", engine)[1]:
        add("duplicate", ref, second_id, f"same ticket_ref as {first_id}")

    _, names = run(
        "SELECT r.ticket_id, s.worklog_id, p.name, s.customer_name "
        "FROM tickets AS r "
        "JOIN customers AS p ON p.customer_id = r.customer_id "
        "JOIN worklogs AS s ON s.ticket_ref = r.ticket_id "
        "ORDER BY r.ticket_id, s.worklog_id",
        engine,
    )
    # TODO 6b: for each row in names, add a "name_mismatch" exception when
    #          name_similarity(party, source_name) is below NAME_THRESHOLD
    #          (detail: f"{source_name!r} vs {party!r}")
    return report


def write_report(report: list[dict], out: str | Path = "reports/exceptions.csv") -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["category", "ticket_id", "worklog_id", "detail"])
        writer.writeheader()
        writer.writerows(report)
    return out


def main() -> int:
    report = build_report()
    out = write_report(report)
    counts: dict[str, int] = {}
    for row in report:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    for category, n in sorted(counts.items()):
        print(f"{category:20} {n}")
    print(f"{len(report)} exceptions written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
