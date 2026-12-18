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
    # TODO 1: for each column in TEXT_COLUMNS: .astype("string"), .str.strip(),
    #         and collapse repeated spaces with .str.replace(r"\s+", " ", regex=True).
    #         Then lower-case status, and turn an empty ID ("") into pd.NA.
    raise NotImplementedError("TODO 1")


def parse_number(series: pd.Series) -> pd.Series:
    """'₹1,200.50', ' 953.77 ', '2.5 h' -> 1200.5, 953.77, 2.5; anything unreadable -> NaN."""
    # TODO 2: remove every character that is not a digit, "." or "-" (str.replace with
    #         the pattern r"[^0-9.\-]"), then pd.to_numeric(..., errors="coerce")
    raise NotImplementedError("TODO 2")


def parse_date(series: pd.Series) -> pd.Series:
    """'2026-12-20' and '20/12/2026' -> the same date; anything else -> NaT."""
    # TODO 3: parse with format="%Y-%m-%d" (errors="coerce"), parse again with
    #         format="%d/%m/%Y", and fill the gaps of the first with the second (.fillna)
    raise NotImplementedError("TODO 3")


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Drop exact repeats, then keep the latest export of each ID."""
    # TODO 4: drop exact duplicate rows, then keep only the LATEST export of each ID
    #         (sort by exported_at, drop_duplicates(subset=[ID], keep="last")); sort by ID
    raise NotImplementedError("TODO 4")


def split_valid(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate good rows from bad ones; every bad row gets a reason."""
    # TODO 5: build a "reason" Series (pd.NA where the row is fine) for:
    #         missing ticket_id, missing or bad estimate_hours, negative estimate_hours, unknown status,
    #         missing or bad opened_on. Keep the FIRST problem in that order.
    #         Return (good rows, bad rows with a "reason" column).
    raise NotImplementedError("TODO 5")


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
