"""Evaluate the champion honestly (Module 19): time-based cross-validation, one look at the holdout,
calibration, feature impact, a per-row explanation and a fairness check.

Run:  uv run python -m app.ml.evaluate      (needs models/champion.joblib from Module 18)
"""
import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.metrics import brier_score_loss
from sklearn.model_selection import TimeSeriesSplit, cross_val_score

from app.ml.features import FEATURE_COLUMNS
from app.ml.pipeline import evaluate, three_way_split
from app.reasoning import LABEL, load_history, recall_by_group, rule_baseline, scores

warnings.filterwarnings("ignore")
MODELS = Path("models")
BINS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def development_rows() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train + validation (everything before the holdout), and the holdout (given)."""
    train, valid, holdout = three_way_split(load_history())
    return pd.concat([train, valid]), holdout


def time_cv(champion, dev: pd.DataFrame, n_splits: int = 4) -> dict:
    """Cross-validation that respects time: each fold trains on the past and tests on the next period."""
    # TODO 1: folds = cross_val_score(clone(champion), dev[FEATURE_COLUMNS], dev[LABEL],
    #             cv=TimeSeriesSplit(n_splits=n_splits), scoring="average_precision")
    #   return {"folds": [round(float(f), 3) for f in folds],
    #           "mean": round(float(folds.mean()), 3), "std": round(float(folds.std()), 3)}
    folds = cross_val_score(clone(champion), dev[FEATURE_COLUMNS], dev[LABEL],
                            cv=TimeSeriesSplit(n_splits=n_splits), scoring="average_precision")
    return {"folds": [round(float(f), 3) for f in folds],
            "mean": round(float(folds.mean()), 3), "std": round(float(folds.std()), 3)}


def final_model(champion, dev: pd.DataFrame):
    """The champion's recipe, refitted on all development rows (given). The holdout is never used to fit."""
    return clone(champion).fit(dev[FEATURE_COLUMNS], dev[LABEL])


def holdout_report(model, holdout: pd.DataFrame) -> dict:
    """The one look at the holdout: the model's scores next to the rule's."""
    # TODO 2: rule = scores(holdout[LABEL], rule_baseline(holdout))
    #   return {"model": evaluate(model, holdout),
    #           "rule": {"precision": rule["precision"], "recall": rule["recall"]}}
    rule = scores(holdout[LABEL], rule_baseline(holdout))
    return {"model": evaluate(model, holdout),
            "rule": {"precision": rule["precision"], "recall": rule["recall"]}}


def calibration_table(y: pd.Series, proba: np.ndarray) -> pd.DataFrame:
    """Do scores mean chances? For each score band: rows, the average score, and the real share of 1s."""
    # TODO 3: band = pd.cut(proba, BINS, include_lowest=True)
    #   table = pd.DataFrame({"score": proba, "actual": y.to_numpy()}).groupby(band, observed=False)
    #   return table.agg(rows=("actual", "size"), predicted=("score", "mean"), actual=("actual", "mean")).round(3)
    band = pd.cut(proba, BINS, include_lowest=True)
    table = pd.DataFrame({"score": proba, "actual": y.to_numpy()}).groupby(band, observed=False)
    return table.agg(rows=("actual", "size"), predicted=("score", "mean"), actual=("actual", "mean")).round(3)


def feature_impact(model, rows: pd.DataFrame) -> list[tuple[str, float]]:
    """How much average precision drops when one column is shuffled. Biggest drop first."""
    # TODO 4: result = permutation_importance(model, rows[FEATURE_COLUMNS], rows[LABEL],
    #             scoring="average_precision", n_repeats=10, random_state=0)
    #   pairs = [(name, round(float(drop), 3)) for name, drop in zip(FEATURE_COLUMNS, result.importances_mean)]
    #   return sorted(pairs, key=lambda pair: pair[1], reverse=True)
    result = permutation_importance(model, rows[FEATURE_COLUMNS], rows[LABEL],
                                    scoring="average_precision", n_repeats=10, random_state=0)
    pairs = [(name, round(float(drop), 3)) for name, drop in zip(FEATURE_COLUMNS, result.importances_mean)]
    return sorted(pairs, key=lambda pair: pair[1], reverse=True)


def explain_row(model, row: pd.DataFrame, background: pd.DataFrame, top: int = 3) -> list[tuple[str, float]]:
    """Why this score? For a linear model, each column's push = weight x (its value - the average value).

    These are exactly the SHAP values of a linear model (in log-odds); the shap package computes them
    for any model. Given.
    """
    prep, clf = model.named_steps["prep"], model.named_steps["model"]
    if not hasattr(clf, "coef_"):
        return []
    x = prep.transform(row[FEATURE_COLUMNS])
    mean = prep.transform(background[FEATURE_COLUMNS]).mean(axis=0)
    push = clf.coef_[0] * (np.asarray(x)[0] - np.asarray(mean).ravel())
    names = [n.split("__", 1)[1] for n in prep.get_feature_names_out()]
    pairs = sorted(zip(names, push.round(3)), key=lambda pair: abs(pair[1]), reverse=True)
    return [(n, float(v)) for n, v in pairs[:top]]


def fairness(model, holdout: pd.DataFrame) -> dict:
    """Recall by group for the model and for the rule, on the holdout (given)."""
    proba = model.predict_proba(holdout[FEATURE_COLUMNS])[:, 1]
    pred = pd.Series((proba >= 0.5).astype(int), index=holdout.index)
    return {"model": recall_by_group(holdout, pred), "rule": recall_by_group(holdout, rule_baseline(holdout))}


def main(models_dir: Path = MODELS) -> dict:
    """Given: the whole evaluation, using your TODOs. Saves models/final.joblib and models/evaluation.json."""
    champion = joblib.load(models_dir / "champion.joblib")
    dev, holdout = development_rows()
    cv = time_cv(champion, dev)
    print(f"time-based cross-validation (average precision): folds {cv['folds']} · mean {cv['mean']} · std {cv['std']}")
    model = final_model(champion, dev)
    hold = holdout_report(model, holdout)
    print(f"holdout ({len(holdout)} rows, one look): model {hold['model']} · rule {hold['rule']}")
    proba = model.predict_proba(holdout[FEATURE_COLUMNS])[:, 1]
    brier = round(float(brier_score_loss(holdout[LABEL], proba)), 3)
    print(f"\ncalibration (Brier score {brier}; real share of 1s {holdout[LABEL].mean():.3f}):")
    print(calibration_table(holdout[LABEL], proba).to_string())
    impact = feature_impact(model, holdout)
    print("\nfeature impact (drop in average precision when shuffled):")
    for name, drop in impact:
        print(f"  {name:<28}{drop:>7}")
    top_row = holdout.iloc[[int(np.argmax(proba))]]
    why = explain_row(model, top_row, dev)
    print(f"\nwhy the highest score ({proba.max():.2f}): {why}")
    fair = fairness(model, holdout)
    print(f"recall by group · model {fair['model']} · rule {fair['rule']}")
    joblib.dump(model, models_dir / "final.joblib")
    result = {"cv": cv, "holdout": hold, "brier": brier, "impact": impact, "fairness": fair}
    (models_dir / "evaluation.json").write_text(json.dumps(result, indent=2))
    print(f"\nsaved {models_dir}/final.joblib and {models_dir}/evaluation.json")
    return result


if __name__ == "__main__":
    main()
