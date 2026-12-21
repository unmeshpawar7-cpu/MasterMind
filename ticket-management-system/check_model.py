"""Self-checker for the Module 18 lab: features, a pipeline, a leaderboard, MLflow tracking and a champion.

Run from the repository root:  export PYTHONPATH=src && uv run python check_model.py
MLflow runs and model files go to a scratch folder; your mlflow.db and models/ are not touched.
"""
import json
import os
import shutil
import sys
import tempfile
import warnings
from pathlib import Path

EXPECTED = json.loads(r"""{"rows": 600, "feature_columns": ["estimate_hours", "attachments", "is_urgent", "customer_past_breaches", "queue_size", "channel", "hours_per_attachment", "long_queue"], "features_head": {"hours_per_attachment": [326.5342, 819.92, 545.4557, 1213.19, 451.4471], "long_queue": [1.0, 1.0, 0.0, 0.0, 0.0]}, "width": 9, "board": [{"model": "logistic regression", "avg_precision": 0.407, "recall": 0.857, "precision": 0.316}, {"model": "random forest", "avg_precision": 0.291, "recall": 0.81, "precision": 0.354}, {"model": "decision tree", "avg_precision": 0.248, "recall": 0.714, "precision": 0.294}, {"model": "always 0", "avg_precision": 0.186, "recall": 0.0, "precision": 0.0}], "champion": "logistic regression"}""")
SCRATCH = Path(tempfile.mkdtemp(prefix="check_model_"))
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{SCRATCH / 'mlflow.db'}"
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_LOGGING_LEVEL", "WARNING")
warnings.filterwarnings("ignore")
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{label}: {err}" if str(err) in label else f"{label}: finish {err} first")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


def finish():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    print(f"\n{passed} of {total} checks passed.")
    if passed == total:
        print("\nDone. Train with  uv run python -m app.ml.train  (README step 4), then compare the runs in the MLflow UI (README step 5).")
    sys.exit(0 if passed == total else 1)


print("Checking your model pipeline\n")
try:
    import logging
    logging.getLogger("mlflow").setLevel(logging.ERROR)
    import mlflow
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from app.ml import features as F, pipeline as P, tracking as T, train as TR
    from app.reasoning import DATE, GROUP, LABEL, load_history
    df = load_history()
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {type(err).__name__}: {err}. Run README steps 0-2 from the repository root, with export PYTHONPATH=src")
    finish()

if len(df) == EXPECTED["rows"] and F.FEATURE_COLUMNS == EXPECTED["feature_columns"]:
    ok(f"Step 1: scikit-learn and MLflow installed; {len(df)} rows; {len(F.FEATURE_COLUMNS)} feature columns")
else:
    todo(f"Step 1: expected {EXPECTED['rows']} rows and features {EXPECTED['feature_columns']}; check Module 17's FEATURES")


def raw_split():
    train = df[df[DATE] < P.VALID_FROM]
    valid = df[(df[DATE] >= P.VALID_FROM) & (df[DATE] < P.HOLDOUT_FROM)]
    return train, valid


def check_features():
    head = df.head(5)
    before = head.copy()
    out = F.add_features(head)
    if not head.equals(before):
        return todo("TODO 1: add_features changed its input; work on df.copy()")
    for col in F.NEW_FEATURES:
        if col not in out.columns:
            return todo(f"TODO 1: the column '{col}' is missing")
        got = [round(float(v), 4) for v in out[col]]
        if got != EXPECTED["features_head"][col]:
            return todo(f"TODO 1: '{col}' for the first five rows should be {EXPECTED['features_head'][col]}, got {got}")
    ok(f"TODO 1: {', '.join(F.NEW_FEATURES)} added, input left unchanged")


def check_pipeline():
    pipe = P.build_pipeline(LogisticRegression(max_iter=1000))
    if not isinstance(pipe, Pipeline) or list(pipe.named_steps) != ["prep", "model"]:
        return todo("TODO 2: return Pipeline([('prep', ...), ('model', model)])")
    train, _ = raw_split()
    train = F.add_features(train)
    pipe.fit(train[F.FEATURE_COLUMNS], train[LABEL])
    width = pipe.named_steps["prep"].transform(train[F.FEATURE_COLUMNS]).shape[1]
    if width != EXPECTED["width"]:
        return todo(f"TODO 2: the prepared data should have {EXPECTED['width']} columns (numbers + one per group value), got {width}")
    odd = train[F.FEATURE_COLUMNS].head(1).copy()
    odd[GROUP] = "a value never seen"
    pipe.predict_proba(odd)
    ok(f"TODO 2: numbers imputed and scaled, '{GROUP}' one-hot encoded ({width} columns); an unseen value doesn't crash")


def check_board():
    train, valid = raw_split()
    board, fitted = P.leaderboard(F.add_features(train), F.add_features(valid))
    if list(board.columns) != ["model", "avg_precision", "recall", "precision"]:
        return todo(f"TODO 3: columns should be model, avg_precision, recall, precision; got {list(board.columns)}")
    got = board.to_dict("records")
    if got != EXPECTED["board"]:
        return todo(f"TODO 3: expected the leaderboard {EXPECTED['board']}, got {got}")
    if set(fitted) != {r["model"] for r in got}:
        return todo("TODO 3: return every fitted pipeline in the dict, by name")
    ok(f"TODO 3: four candidates; best by average precision: {got[0]['model']} ({got[0]['avg_precision']})")


def check_tracking():
    run_id = T.log_run("checker run", {"max_depth": 4}, {"recall": 0.5}, {"source": "checker"})
    run = mlflow.get_run(run_id)
    if run.data.params.get("max_depth") != "4" or run.data.metrics.get("recall") != 0.5 or run.data.tags.get("source") != "checker":
        return todo("TODO 4: the run should hold the params, the metrics and the tags you passed in")
    if run.info.run_name != "checker run":
        return todo("TODO 4: name the run with run_name=name")
    ok(f"TODO 4: MLflow run {run_id[:8]} has its params, metrics and tags (experiment '{T.EXPERIMENT}')")


def check_champion():
    fake = pd.DataFrame([{"model": "always 0", "avg_precision": 0.9, "recall": 0.0, "precision": 0.0},
                         {"model": "a", "avg_precision": 0.5, "recall": 0.2, "precision": 0.5},
                         {"model": "b", "avg_precision": 0.4, "recall": 0.6, "precision": 0.3}])
    if TR.pick_champion(fake, 0.5) != "b":
        return todo("TODO 5: with a rule recall of 0.5, the champion should be 'b' (best that catches as many as the rule)")
    if TR.pick_champion(fake, 0.9) is not None:
        return todo("TODO 5: when no model reaches the rule's recall, return None (keep the rule)")
    ok("TODO 5: the champion is the best model that catches at least as many 1s as the rule")


def check_end_to_end():
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        card = TR.main(models_dir=SCRATCH / "models")
    if card.get("champion") != EXPECTED["champion"]:
        return todo(f"Step 7: expected the champion {EXPECTED['champion']}, got {card.get('champion')}")
    if EXPECTED["champion"] and not (SCRATCH / "models/champion.joblib").exists():
        return todo("Step 7: models/champion.joblib was not written")
    runs = mlflow.search_runs(experiment_names=[T.EXPERIMENT])
    if len(runs[runs["tags.mlflow.runName"] != "checker run"]) < 4:
        return todo("Step 7: expected one MLflow run per candidate (4)")
    ok(f"Step 7: end to end: 4 runs tracked, champion '{card['champion']}' saved with its card")


attempt("TODO 1, features", check_features)
attempt("TODO 2, pipeline", check_pipeline)
attempt("TODO 3, leaderboard", check_board)
attempt("TODO 4, tracking", check_tracking)
attempt("TODO 5, champion", check_champion)
attempt("Step 7, end to end", check_end_to_end)
finish()
