"""The pipeline's data stages: read a source, clean it, set duplicates aside, check the contract and the business rules.

Nothing here touches the database, so each stage can be tested on its own. The cleaning (Module 9), the contract
and the quality metrics (Module 10) are the course's own functions: this module puts them in order and keeps a
reason for every row it sets aside.
"""
import json
import math
from pathlib import Path

import pandas as pd

from app.clean import parse_date, parse_number, tidy_text
from app.contract import DATE, FIELDS, ID, NUM, validate_rows, validate_table
from app.dq import THRESHOLDS, compute_metrics, quality_gate
from app.schema import tickets

ROW = "row_number"            # 1 = the first data row of the source
STAMP = "exported_at"         # when the source system produced the row
TIMESTAMP_COLUMNS = ("exported_at", "updated_at")   # files say exported_at, API extracts say updated_at
API_FOLDER = "landing"        # app.pull lands API extracts in data/landing/
# Incremental feeds are small and replayed later, so row count and freshness are not gated (strict=False).
FEED_THRESHOLDS = {**THRESHOLDS, "min_rows": 1, "max_freshness_hours": math.inf}
_PRECISION, _SCALE = tickets.c.estimate_hours.type.precision, tickets.c.estimate_hours.type.scale
MAX_ESTIMATE = 10 ** (_PRECISION - _SCALE) - 10 ** -_SCALE     # the largest value the column can hold


class SourceError(ValueError):
    """The source cannot be read as ticket rows at all (wrong format or missing columns)."""


def detect_kind(path: Path | str) -> str:
    """csv, json, or api (a CSV extract that app.pull landed from the REST API)."""
    path = Path(path)
    if path.suffix.lower() == ".json":
        return "json"
    if path.suffix.lower() != ".csv":
        raise SourceError(f"{path.name}: only .csv and .json sources can be read")
    return "api" if path.parent.name == API_FOLDER else "csv"


def read_source(path: Path | str, kind: str) -> pd.DataFrame:
    """Every value as text, plus the row number. Raises SourceError when required columns are missing."""
    path = Path(path)
    if kind == "json":
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as err:
            raise SourceError(f"{path.name}: not valid JSON ({err.msg} at line {err.lineno})") from None
        records = data.get("items") if isinstance(data, dict) else data   # a v1 API page or a plain list
        if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
            raise SourceError(f"{path.name}: expected a list of ticket objects")
        raw = pd.DataFrame(records).astype("object").where(lambda df: df.notna(), "").astype(str)
    else:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    raw.columns = [str(c).strip() for c in raw.columns]   # spreadsheets add a BOM or stray spaces to headers
    missing = [c for c in FIELDS if c not in raw.columns]
    if missing:
        raise SourceError(f"{path.name}: missing column(s) {', '.join(missing)}")
    stamp = next((c for c in TIMESTAMP_COLUMNS if c in raw.columns), None)
    raw = raw[FIELDS + ([stamp] if stamp else [])].rename(columns={stamp: STAMP} if stamp else {})
    if STAMP not in raw.columns:
        raw[STAMP] = ""
    raw.insert(0, ROW, range(1, len(raw) + 1))
    return raw


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """The course cleaning: tidy text, then read numbers and dates (unreadable values become missing)."""
    df = tidy_text(raw)
    df[NUM] = parse_number(df[NUM])
    df[DATE] = parse_date(df[DATE])
    df[STAMP] = pd.to_datetime(df[STAMP].replace("", None), errors="coerce")
    return df


def set_aside(rows: pd.DataFrame, kind: str, rule: str, reasons: pd.Series) -> list[dict]:
    """Rejections for a set of rows: which row, which rule, and why (with_raw adds the row as it arrived)."""
    return [{"row_number": int(number), "ticket_id": None if pd.isna(tid) else str(tid), "kind": kind,
             "rule": rule, "reason": str(reason)}
            for number, tid, reason in zip(rows[ROW].tolist(), rows[ID].tolist(), reasons.loc[rows.index].tolist())]


def with_raw(rejections: list[dict], raw: pd.DataFrame) -> list[dict]:
    """Attach each rejected row exactly as the source sent it, by row number."""
    if not rejections:
        return []
    wanted = raw[raw[ROW].isin({r["row_number"] for r in rejections})]
    by_row = dict(zip(wanted[ROW].tolist(), wanted.drop(columns=ROW).to_dict(orient="records")))
    return [{**r, "record": by_row[r["row_number"]]} for r in rejections]


def find_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Keep one row per ticket: drop exact repeats, then older versions (the newest export wins, then the later row).

    Rows without an ID stay, so the contract rejects each one with its own reason.
    """
    with_id = df[df[ID].notna()]
    values = [c for c in df.columns if c != ROW]
    repeat = with_id.duplicated(subset=values, keep="first")
    first_row = with_id.groupby(values, dropna=False)[ROW].transform("first")
    rejections = set_aside(with_id[repeat], "duplicate", "exact_repeat",
                           first_row[repeat].map(lambda n: f"exact repeat of row {n}"))
    rest = with_id[~repeat]
    newest = rest.sort_values([STAMP, ROW], kind="stable", na_position="first").drop_duplicates(ID, keep="last")
    newest_row = newest.set_index(ID)[ROW]
    older = rest.drop(index=newest.index)
    reasons = [f"older version of {tid}; row {row} is newer" for tid, row in zip(older[ID], older[ID].map(newest_row))]
    rejections += set_aside(older, "duplicate", "older_version", pd.Series(reasons, index=older.index, dtype=object))
    dropped = with_id[repeat].index.union(older.index)
    return df.drop(index=dropped).reset_index(drop=True), sorted(rejections, key=lambda r: r["row_number"])


def check_contract(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """The course row contract (Pydantic TicketRow). Each broken row is set aside with every error it has."""
    good, bad = validate_rows(df, keep=(ROW, STAMP))
    bad = bad.reset_index(drop=True)
    rule = bad["errors"].str.split(":").str[0] if len(bad) else pd.Series(dtype="string")
    rejections = []
    for field_name, group in bad.groupby(rule, sort=False):
        rejections += set_aside(group.drop(columns="errors"), "contract", f"contract:{field_name}",
                                group["errors"])
    return good, sorted(rejections, key=lambda r: r["row_number"])


def business_rules(df: pd.DataFrame, current_status: dict[str, str]) -> tuple[pd.DataFrame, list[dict]]:
    """Rules about the ticket system itself, checked after the contract.

    estimate_too_large: the estimate must fit the database column (the contract sets no upper limit).
    closed_in_app: a ticket an agent closed in the app is final for the feed (the source has no closed status);
                   reopen it in the app first.
    """
    rules = [
        ("estimate_too_large", df[NUM] > MAX_ESTIMATE,
         lambda r: f"estimate_hours {r[NUM]} is more than the {MAX_ESTIMATE} the database can store"),
        ("closed_in_app", df[ID].map(current_status).eq("closed"),
         lambda r: f"{r[ID]} is closed in the ticket system; reopen it there before the feed may change it"),
    ]
    rejections, broken = [], pd.Series(False, index=df.index)
    for rule, mask, explain in rules:
        hit = mask & ~broken           # one reason per row: the first rule it breaks
        rows = df[hit]
        rejections += set_aside(rows, "business_rule", rule, rows.apply(explain, axis=1))
        broken |= hit
    return df[~broken].reset_index(drop=True), sorted(rejections, key=lambda r: r["row_number"])


def quality(batch: pd.DataFrame, contract_good: pd.DataFrame, as_of: pd.Timestamp, strict: bool) -> dict:
    """The course quality metrics and gate. Freshness is None when the source carries no export time."""
    metrics = compute_metrics(batch, contract_good, as_of) if len(batch) else {
        "row_count": 0, "completeness": {c: 0.0 for c in FIELDS}, "validity": 0.0, "uniqueness": 0.0,
        "freshness_hours": None}
    if metrics["freshness_hours"] is not None and math.isnan(metrics["freshness_hours"]):
        metrics["freshness_hours"] = None
    thresholds = THRESHOLDS if strict else FEED_THRESHOLDS
    known = {**metrics, "freshness_hours": metrics["freshness_hours"] or 0.0}
    failures = quality_gate(known, thresholds)
    if strict and metrics["freshness_hours"] is None:
        failures.append("freshness unknown: the source has no exported_at or updated_at column")
    if len(contract_good):
        failures += validate_table(contract_good[FIELDS])
    return {**metrics, "thresholds": "strict" if strict else "feed", "gate_failures": failures}
