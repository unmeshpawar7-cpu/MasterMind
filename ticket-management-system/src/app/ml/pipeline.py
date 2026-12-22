"""Preprocessing + model in one object (Module 18): a scikit-learn Pipeline, our open-source blueprint."""
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from app.ml.features import CATEGORICAL, FEATURE_COLUMNS, NUMERIC, add_features
from app.reasoning import DATE, LABEL, scores

VALID_FROM = "2026-07-01"     # train: before this date
HOLDOUT_FROM = "2026-09-01"   # valid: up to this date; holdout: from it (kept for Module 19)


def candidates() -> dict:
    """The models we try, from simplest to most flexible (given). Fixed seeds: same result every run."""
    return {
        "always 0": DummyClassifier(strategy="most_frequent"),
        "logistic regression": LogisticRegression(class_weight="balanced", max_iter=1000),
        "decision tree": DecisionTreeClassifier(max_depth=4, class_weight="balanced", random_state=0),
        "random forest": RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced", random_state=0),
    }


def three_way_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Train, validation and holdout, by date (given). Never look at the holdout in this module."""
    train = df[df[DATE] < VALID_FROM]
    valid = df[(df[DATE] >= VALID_FROM) & (df[DATE] < HOLDOUT_FROM)]
    holdout = df[df[DATE] >= HOLDOUT_FROM]
    return add_features(train), add_features(valid), add_features(holdout)


def build_pipeline(model) -> Pipeline:
    """Numbers: fill gaps with the median, then scale. Categories: one column per value. Then the model."""
    # TODO 2: prep = ColumnTransformer([
    #       ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), NUMERIC),
    #       ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)])
    #   return Pipeline([("prep", prep), ("model", model)])
    prep = ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    return Pipeline([("prep", prep), ("model", model)])


def evaluate(pipeline: Pipeline, rows: pd.DataFrame) -> dict:
    """Average precision (ranking quality) plus precision and recall at a 0.5 threshold (given)."""
    proba = pipeline.predict_proba(rows[FEATURE_COLUMNS])[:, 1]
    at_half = scores(rows[LABEL], pd.Series((proba >= 0.5).astype(int), index=rows.index))
    return {"avg_precision": round(float(average_precision_score(rows[LABEL], proba)), 3),
            "recall": at_half["recall"], "precision": at_half["precision"]}


def leaderboard(train: pd.DataFrame, valid: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Fit every candidate on train, score it on valid. Best first, like an AutoML leaderboard."""
    # TODO 3: for each name, model in candidates().items():
    #     pipe = build_pipeline(model); pipe.fit(train[FEATURE_COLUMNS], train[LABEL])
    #     keep pipe in fitted[name], and add {"model": name, **evaluate(pipe, valid)} to rows
    #   board = pd.DataFrame(rows).sort_values("avg_precision", ascending=False, kind="stable").reset_index(drop=True)
    #   return board, fitted
    rows, fitted = [], {}
    for name, model in candidates().items():
        pipe = build_pipeline(model)
        pipe.fit(train[FEATURE_COLUMNS], train[LABEL])
        fitted[name] = pipe
        rows.append({"model": name, **evaluate(pipe, valid)})
    board = pd.DataFrame(rows).sort_values("avg_precision", ascending=False, kind="stable").reset_index(drop=True)
    return board, fitted
