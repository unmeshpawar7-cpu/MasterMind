# Module 10 | Day 5 | Data contracts and quality checks
"""Data-quality metrics for one batch, and the quality gate that decides whether it may be loaded."""
import pandas as pd

from app.contract import FIELDS, ID

# The thresholds agreed in contracts/tickets.md, section "Quality thresholds".
THRESHOLDS = {
    "min_rows": 25,
    "min_completeness": 0.9,
    "min_validity": 0.7,
    "min_uniqueness": 1.0,
    "max_freshness_hours": 24,
}


def completeness(df: pd.DataFrame, columns: list[str]) -> dict[str, float]:
    """Share of present values per column."""
    result = {}
    for col in columns:
        values = df[col]
        not_blank = values.astype("string").str.strip().ne("").fillna(False)
        present = values.notna() & not_blank
        result[col] = round(float(present.mean()), 3)
    return result


def compute_metrics(batch: pd.DataFrame, good: pd.DataFrame, as_of: str | pd.Timestamp) -> dict:
    """The five metrics for one batch (after tidying and de-duplication)."""
    newest = pd.to_datetime(batch["exported_at"]).max()
    return {
        "row_count": len(batch),
        "completeness": completeness(batch, FIELDS),
        "validity": round(len(good) / len(batch), 3) if len(batch) else 0.0,
        "uniqueness": round(batch[ID].nunique(dropna=True) / len(batch), 3) if len(batch) else 0.0,
        "freshness_hours": round((pd.Timestamp(as_of) - newest).total_seconds() / 3600, 1),
    }


def quality_gate(metrics: dict, thresholds: dict = THRESHOLDS) -> list[str]:
    """One message per broken threshold. An empty list means: load it."""
    failures = []
    if metrics["row_count"] < thresholds["min_rows"]:
        failures.append(f"row_count {metrics['row_count']} < {thresholds['min_rows']}")
    for col, share in metrics["completeness"].items():
        if share < thresholds["min_completeness"]:
            failures.append(f"completeness of {col} {share} < {thresholds['min_completeness']}")
    if metrics["validity"] < thresholds["min_validity"]:
        failures.append(f"validity {metrics['validity']} < {thresholds['min_validity']}")
    if metrics["uniqueness"] < thresholds["min_uniqueness"]:
        failures.append(f"uniqueness {metrics['uniqueness']} < {thresholds['min_uniqueness']}")
    if metrics["freshness_hours"] > thresholds["max_freshness_hours"]:
        failures.append(f"freshness_hours {metrics['freshness_hours']} > {thresholds['max_freshness_hours']}")
    return failures
