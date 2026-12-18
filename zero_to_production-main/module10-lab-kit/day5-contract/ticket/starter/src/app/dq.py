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
    # TODO 4a: for each column, the share (0.0 to 1.0, 3 decimals) of values that are
    #          present: not missing (notna) and not blank text. Return {column: share}.
    raise NotImplementedError("TODO 4a")


def compute_metrics(batch: pd.DataFrame, good: pd.DataFrame, as_of: str | pd.Timestamp) -> dict:
    """The five metrics for one batch (after tidying and de-duplication)."""
    # TODO 4b: return a dict with
    #   row_count       : rows in the batch
    #   completeness    : completeness(batch, FIELDS)
    #   validity        : good rows / batch rows (3 decimals)
    #   uniqueness      : distinct IDs / batch rows (3 decimals)
    #   freshness_hours : hours from the newest exported_at to as_of (1 decimal)
    raise NotImplementedError("TODO 4b")


def quality_gate(metrics: dict, thresholds: dict = THRESHOLDS) -> list[str]:
    """One message per broken threshold. An empty list means: load it."""
    # TODO 5: compare each metric with its threshold and return one message per failure, e.g.
    #   "row_count 12 < 25", "completeness of vendor 0.8 < 0.9", "validity 0.5 < 0.7",
    #   "uniqueness 0.9 < 1.0", "freshness_hours 73.0 > 24". An empty list means the batch passes.
    raise NotImplementedError("TODO 5")
