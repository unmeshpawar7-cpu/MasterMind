"""Module 17: reason about the data before any model.

The question:  Will this ticket miss its response deadline (SLA)?
The label:     breached_sla (1 = yes, 0 = no), known only after the outcome.
The history:   data/history/tickets_history.csv (600 made-up past records, for training only).

Run the report:  uv run python -m app.reasoning
"""
from pathlib import Path

import pandas as pd

HISTORY = Path("data/history/tickets_history.csv")
ID = "history_id"
DATE = "opened_on"
LABEL = "breached_sla"
GROUP = "channel"
CUTOFF = "2026-09-01"          # train on the past, test on what came after

# TODO 3: list the columns we may use as features: only what we know when the ticket is opened.
#   Never the ID, the date, the label, or anything recorded after the outcome.
#   Run leak_suspects() (or Live demo 2) if you are unsure.
FEATURES = ["estimate_hours", "attachments", "is_urgent", "customer_past_breaches", "queue_size", "channel"]


def load_history(path: Path = HISTORY) -> pd.DataFrame:
    """The history, sorted by date (given)."""
    return pd.read_csv(path).sort_values(DATE, kind="stable").reset_index(drop=True)


def label_rate(df: pd.DataFrame) -> float:
    """Share of rows where the label is 1, between 0 and 1. A small number means class imbalance."""
    # TODO 1: the mean of the label column is the share of 1s. Return it as a float.
    return float(df[LABEL].mean())


def time_split(df: pd.DataFrame, cutoff: str = CUTOFF) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train on rows before the cutoff date, test on rows on or after it. Never shuffle time."""
    # TODO 2: train = rows where df[DATE] < cutoff; test = the rest (dates are ISO text, so < works).
    before = df[DATE] < cutoff
    return df[before], df[~before]


def leak_suspects(df: pd.DataFrame, min_lift: float = 0.05) -> list[tuple[str, float]]:
    """Columns that predict the label 'too well' on their own (given).

    For each column, find the best one-column rule (a threshold, or one value) and its accuracy.
    A column that beats 'always 0' by min_lift or more is a suspect: check WHEN it is recorded.
    """
    rate = float(df[LABEL].mean())
    majority = max(rate, 1 - rate)
    found = []
    for col in df.columns:
        if col in (ID, DATE, LABEL):
            continue
        values = df[col]
        best = majority
        if pd.api.types.is_numeric_dtype(values):
            for cut in values.quantile([i / 10 for i in range(1, 10)]).unique():
                for pred in ((values >= cut), (values < cut)):
                    best = max(best, float((pred.astype(int) == df[LABEL]).mean()))
        else:
            for value in values.unique():
                best = max(best, float(((values == value).astype(int) == df[LABEL]).mean()))
        if best - majority >= min_lift:
            found.append((col, round(best, 3)))
    return found


def majority_baseline(train: pd.DataFrame, test: pd.DataFrame) -> pd.Series:
    """Predict the most common label from the training rows, for every test row (given)."""
    most_common = int(train[LABEL].mode()[0])
    return pd.Series(most_common, index=test.index)


def rule_baseline(test: pd.DataFrame) -> pd.Series:
    """A rule a colleague could write without ML: 1 when marked urgent (is_urgent = 1) (given)."""
    return (test["is_urgent"] == 1).astype(int)


def scores(y_true: pd.Series, y_pred: pd.Series) -> dict:
    """Counts and scores for the label 1.

    tp: predicted 1, really 1 · fp: predicted 1, really 0 · fn: predicted 0, really 1 · tn: the rest.
    accuracy = (tp + tn) / all · precision = tp / (tp + fp) · recall = tp / (tp + fn).
    When a denominator is 0, the score is 0.0. Round the three scores to 3 places.
    """
    # TODO 4: count tp, fp, fn and tn, then return
    #   {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": ..., "precision": ..., "recall": ...}
    #   Hint: tp = int(((y_true == 1) & (y_pred == 1)).sum())
    tp = int(((y_true == 1) & (y_pred == 1)).sum())
    fp = int(((y_true == 0) & (y_pred == 1)).sum())
    fn = int(((y_true == 1) & (y_pred == 0)).sum())
    tn = int(((y_true == 0) & (y_pred == 0)).sum())
    total = tp + fp + fn + tn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "accuracy": round((tp + tn) / total, 3) if total else 0.0,
        "precision": round(tp / (tp + fp), 3) if tp + fp else 0.0,
        "recall": round(tp / (tp + fn), 3) if tp + fn else 0.0,
    }


def recall_by_group(test: pd.DataFrame, y_pred: pd.Series) -> dict[str, float]:
    """Recall for each value of GROUP: does the rule find the 1s equally well for everyone?"""
    # TODO 5: for each group value, take that group's rows (and the same rows of y_pred),
    #   and put scores(...)["recall"] in the result: {"<group value>": recall, ...}
    result = {}
    for value, rows in test.groupby(GROUP):
        result[str(value)] = scores(rows[LABEL], y_pred.loc[rows.index])["recall"]
    return result


def report() -> None:
    df = load_history()
    print(f"history: {len(df)} rows, label '{LABEL}' = 1 in {label_rate(df):.1%}")
    train, test = time_split(df)
    print(f"train: {len(train)} rows before {CUTOFF} · test: {len(test)} rows from {CUTOFF}")
    print(f"features: {', '.join(FEATURES) or '(none yet)'}")
    print("\nbaseline                  accuracy  precision  recall")
    for name, pred in (("always the majority", majority_baseline(train, test)),
                       ("rule: is_urgent = 1", rule_baseline(test))):
        s = scores(test[LABEL], pred)
        print(f"{name:<26}{s['accuracy']:>8}{s['precision']:>11}{s['recall']:>8}")
    print(f"\nrecall of the rule by {GROUP}: {recall_by_group(test, rule_baseline(test))}")


if __name__ == "__main__":
    report()
