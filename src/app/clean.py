# Module 9 | Day 4 | Cleaning
"""Clean the raw export: tidy text, parse numbers and dates, remove duplicates, reject bad rows.

Usage (from the repository root):
    uv run python -m app.clean
Reads  data/raw/tickets_export.csv
Writes data/tickets_clean.csv and reports/rejected.csv
"""
import sys
from pathlib import Path

import pandas as pd

RAW_FILE = Path("data/raw/tickets_export.csv")
CLEAN_FILE = Path("data/tickets_clean.csv")
REJECTED_FILE = Path("reports/rejected.csv")
ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
TEXT_COLUMNS = [ID, PARTY, "status"]
STATUSES = ['new', 'in_progress', 'resolved']


def read_raw(path: Path | str = RAW_FILE) -> pd.DataFrame:
    """Read every column as text: we decide the types ourselves."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def tidy_text(df: pd.DataFrame) -> pd.DataFrame:
    """Strip spaces, collapse double spaces, lower-case status; an empty ID becomes missing."""
    out = df.copy()
    for col in TEXT_COLUMNS:
        out[col] = out[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    out["status"] = out["status"].str.lower()
    out[ID] = out[ID].replace("", pd.NA)
    return out


def parse_number(series: pd.Series) -> pd.Series:
    """'₹1,200.50', ' 953.77 ', '2.5 h' -> 1200.5, 953.77, 2.5; anything unreadable -> NaN."""
    digits = series.astype("string").str.replace(r"[^0-9.\-]", "", regex=True)
    return pd.to_numeric(digits, errors="coerce")


def parse_date(series: pd.Series) -> pd.Series:
    """'2026-12-20' and '20/12/2026' -> the same date; anything else -> NaT."""
    text = series.astype("string").str.strip()
    iso = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    day_first = pd.to_datetime(text, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(day_first)


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Drop exact repeats, then keep the latest export of each ID."""
    out = df.drop_duplicates()
    out = out.sort_values("exported_at").drop_duplicates(subset=[ID], keep="last")
    return out.sort_values(ID).reset_index(drop=True)


def split_valid(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate good rows from bad ones; every bad row gets a reason."""
    reason = pd.Series(pd.NA, index=df.index, dtype="string")
    reason = reason.mask(df[DATE].isna(), "missing or bad opened_on")
    reason = reason.mask(~df["status"].isin(STATUSES), "unknown status")
    reason = reason.mask(df[NUM] < 0, "negative estimate_hours")
    reason = reason.mask(df[NUM].isna(), "missing or bad estimate_hours")
    reason = reason.mask(df[ID].isna(), "missing ticket_id")
    bad = reason.notna()
    rejected = df[bad].assign(reason=reason[bad])
    return df[~bad].reset_index(drop=True), rejected.reset_index(drop=True)


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The whole pipeline: raw text in, (clean rows, rejected rows) out."""
    df = tidy_text(raw)
    df[NUM] = parse_number(df[NUM])
    df[DATE] = parse_date(df[DATE])
    good, rejected = split_valid(df)
    good = remove_duplicates(good)
    return good[[ID, PARTY, NUM, DATE, "status"]], rejected


def main() -> int:
    raw = read_raw()
    good, rejected = clean(raw)
    CLEAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    REJECTED_FILE.parent.mkdir(parents=True, exist_ok=True)
    good.to_csv(CLEAN_FILE, index=False, date_format="%Y-%m-%d")
    rejected.to_csv(REJECTED_FILE, index=False, date_format="%Y-%m-%d")
    print(f"{len(raw)} raw rows -> {len(good)} clean, {len(rejected)} rejected, "
          f"{len(raw) - len(good) - len(rejected)} duplicates removed")
    print(f"wrote {CLEAN_FILE} and {REJECTED_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
