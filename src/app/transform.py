# Module 9 | Day 5 | Transformation
"""Reshape the clean data into the reports the app needs, with pandas (and one with Polars).

Usage (from the repository root, after: uv run python -m app.clean):
    uv run python -m app.transform
Reads  data/tickets_clean.csv
Writes reports/by_party_status.csv, reports/monthly.csv, reports/party_totals.csv
"""
import sys
from pathlib import Path

import pandas as pd
import polars as pl

CLEAN_FILE = Path("data/tickets_clean.csv")
ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
STATUSES = ['new', 'in_progress', 'resolved']
THRESHOLD = 20


def read_clean(path: Path | str = CLEAN_FILE) -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=[DATE])


def by_party_status(df: pd.DataFrame) -> pd.DataFrame:
    """Wide table: one row per customer, one column per status, total estimate_hours in each cell."""
    table = df.pivot_table(index=PARTY, columns="status", values=NUM, aggfunc="sum", fill_value=0)
    return table.reindex(columns=STATUSES, fill_value=0).round(2)


def monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """One row per month of opened_on: month ("2026-12"), n, total."""
    month = df[DATE].dt.strftime("%Y-%m")
    out = df.assign(month=month).groupby("month", as_index=False).agg(n=(ID, "count"), total=(NUM, "sum"))
    out["total"] = out["total"].round(2)
    return out.sort_values("month").reset_index(drop=True)


def party_totals(df: pd.DataFrame) -> pd.DataFrame:
    """The same question as sql/transform/party_totals.sql, answered in pandas."""
    out = df.groupby(PARTY, as_index=False).agg(n=(ID, "count"), total=(NUM, "sum"))
    out["total"] = out["total"].round(2)
    return out.sort_values(["total", PARTY], ascending=[False, True]).reset_index(drop=True)


def flag_large_loop(df: pd.DataFrame, threshold: float = THRESHOLD) -> pd.Series:
    """True where estimate_hours is above the threshold, one row at a time (slow on purpose)."""
    flags = []
    for row in df.itertuples(index=False):
        flags.append(getattr(row, NUM) > threshold)
    return pd.Series(flags, index=df.index, name=NUM)


def flag_large_vectorised(df: pd.DataFrame, threshold: float = THRESHOLD) -> pd.Series:
    """The same, on the whole column at once."""
    return df[NUM] > threshold


def party_totals_polars(path: Path | str = CLEAN_FILE) -> pl.DataFrame:
    """party_totals again, with Polars."""
    out = (
        pl.read_csv(path)
        .group_by(PARTY)
        .agg(pl.len().alias("n"), pl.col(NUM).sum().round(2).alias("total"))
        .sort(["total", PARTY], descending=[True, False])
    )
    return out


def main(source: Path = CLEAN_FILE, out: Path = Path("reports")) -> int:
    df = read_clean(source)
    out.mkdir(exist_ok=True)
    by_party_status(df).to_csv(out / "by_party_status.csv")
    monthly_totals(df).to_csv(out / "monthly.csv", index=False)
    party_totals(df).to_csv(out / "party_totals.csv", index=False)
    print(by_party_status(df).to_string())
    print()
    print(monthly_totals(df).to_string(index=False))
    print(f"\nwrote 3 reports to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
