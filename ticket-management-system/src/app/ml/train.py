"""Train, compare, track and keep a champion (Module 18).  export PYTHONPATH=src && uv run python -m app.ml.train"""
import json
from pathlib import Path

import joblib
import mlflow
import pandas as pd

from app.ml.features import FEATURE_COLUMNS
from app.ml.pipeline import HOLDOUT_FROM, VALID_FROM, leaderboard, three_way_split
from app.ml.tracking import EXPERIMENT, log_run
from app.reasoning import LABEL, load_history, rule_baseline, scores

MODELS = Path("models")


def pick_champion(board: pd.DataFrame, rule_recall: float) -> str | None:
    """The best model by average precision that also catches at least as many 1s as the rule.

    Skip "always 0". Return None when no model beats the rule: then we keep the rule (Module 17's card).
    """
    # TODO 5: keep the rows where model != "always 0" and recall >= rule_recall;
    #   return the first one's "model" (the board is sorted best first), or None if there are none.
    good = board[(board["model"] != "always 0") & (board["recall"] >= rule_recall)]
    return None if good.empty else str(good.iloc[0]["model"])


def main(models_dir: Path = MODELS) -> dict:
    """Given: the whole run, using your TODOs."""
    train, valid, _holdout = three_way_split(load_history())
    rule = scores(valid[LABEL], rule_baseline(valid))
    board, fitted = leaderboard(train, valid)
    print(f"train {len(train)} rows · valid {len(valid)} rows ({VALID_FROM} to {HOLDOUT_FROM}) · holdout kept for Module 19")
    print(f"rule baseline on valid: precision {rule['precision']}, recall {rule['recall']}\n")
    print(board.to_string(index=False))
    run_ids = {}
    for row in board.to_dict("records"):
        params = {k: v for k, v in fitted[row["model"]].named_steps["model"].get_params().items()
                  if isinstance(v, (int, float, str, bool)) and v is not None}
        metrics = {k: row[k] for k in ("avg_precision", "recall", "precision")}
        run_ids[row["model"]] = log_run(row["model"], params, metrics,
                                        {"features": ",".join(FEATURE_COLUMNS), "valid_from": VALID_FROM})
    champ = pick_champion(board, rule["recall"])
    if champ is None:
        print("\nNo model beats the rule's recall: keep the rule.")
        return {"champion": None, "runs": len(run_ids)}
    models_dir.mkdir(exist_ok=True)
    joblib.dump(fitted[champ], models_dir / "champion.joblib")
    card = {"champion": champ, "label": LABEL, "features": FEATURE_COLUMNS, "trained_before": VALID_FROM,
            "validation": {k: v for k, v in board[board["model"] == champ].iloc[0].items() if k != "model"},
            "rule_on_validation": {"precision": rule["precision"], "recall": rule["recall"]},
            "mlflow": {"experiment": EXPERIMENT, "run_id": run_ids[champ], "tracking_uri": mlflow.get_tracking_uri()}}
    (models_dir / "champion.json").write_text(json.dumps(card, indent=2))
    print(f"\nchampion: {champ} -> {models_dir}/champion.joblib (MLflow run {run_ids[champ][:8]})")
    return card


if __name__ == "__main__":
    main()
