"""Self-checker for the Module 19 lab: honest evaluation, then batch and real-time serving.

Run from the repository root:  export PYTHONPATH=src && uv run python check_eval.py
It trains its own champion in a scratch folder (scratch MLflow store too); your models/ and mlflow.db are not touched.
"""
import contextlib
import io
import json
import os
import secrets
import shutil
import sys
import tempfile
import warnings
from pathlib import Path

EXPECTED = json.loads(r"""{"champion": "logistic regression", "sizes": [435, 165], "cv": {"folds": [0.15, 0.336, 0.354, 0.409], "mean": 0.312, "std": 0.097}, "holdout": {"model": {"avg_precision": 0.567, "recall": 0.917, "precision": 0.393}, "rule": {"precision": 0.406, "recall": 0.542}}, "calibration": [{"rows": 100, "predicted": 0.136, "actual": 0.01}, {"rows": 9, "predicted": 0.254, "actual": 0.111}, {"rows": 1, "predicted": 0.582, "actual": 1.0}, {"rows": 47, "predicted": 0.704, "actual": 0.319}, {"rows": 8, "predicted": 0.896, "actual": 0.75}], "impact": [["channel", 0.254], ["is_urgent", 0.243], ["customer_past_breaches", 0.041], ["attachments", 0.0], ["estimate_hours", -0.001], ["long_queue", -0.004], ["queue_size", -0.01], ["hours_per_attachment", -0.018]], "scores5": [0.674, 0.167, 0.105, 0.14, 0.796], "batch_flags": 56, "prefix": "/api/v1/tickets"}""")
SCRATCH = Path(tempfile.mkdtemp(prefix="check_eval_"))
os.environ["MLFLOW_TRACKING_URI"] = f"sqlite:///{SCRATCH / 'mlflow.db'}"
os.environ["MODEL_PATH"] = str(SCRATCH / "models/final.joblib")
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_LOGGING_LEVEL", "WARNING")
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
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
        print("\nDone. Run  uv run python -m app.ml.evaluate , score a file, and call the endpoint at /docs.")
    sys.exit(0 if passed == total else 1)


print("Checking your evaluation and serving\n")
try:
    import joblib
    import pandas as pd
    from app.ml import evaluate as E, serve as SV, train as TR
    from app.ml.features import FEATURE_COLUMNS
    from app.reasoning import FEATURES, LABEL
    with contextlib.redirect_stdout(io.StringIO()):
        card = TR.main(models_dir=SCRATCH / "models")
    champion = joblib.load(SCRATCH / "models/champion.joblib")
    dev, holdout = E.development_rows()
    model = E.final_model(champion, dev)
    joblib.dump(model, SCRATCH / "models/final.joblib")
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {type(err).__name__}: {err}. Is Module 18 merged (check_model.py 7 of 7), and src/app/ml/evaluate.py and serve.py copied?")
    finish()

if card.get("champion") == EXPECTED["champion"] and (len(dev), len(holdout)) == tuple(EXPECTED["sizes"]):
    ok(f"Step 1: champion '{card['champion']}' trained in a scratch folder; {len(dev)} development rows, {len(holdout)} holdout rows")
else:
    todo(f"Step 1: expected champion {EXPECTED['champion']} and sizes {EXPECTED['sizes']}; is Module 18 unchanged?")


def check_cv():
    got = E.time_cv(champion, dev)
    if got != EXPECTED["cv"]:
        return todo(f"TODO 1: expected {EXPECTED['cv']}, got {got}")
    ok(f"TODO 1: four time folds {got['folds']}: mean {got['mean']}, spread (std) {got['std']}")


def check_holdout():
    got = E.holdout_report(model, holdout)
    if got != EXPECTED["holdout"]:
        return todo(f"TODO 2: expected {EXPECTED['holdout']}, got {got}")
    ok(f"TODO 2: holdout recall {got['model']['recall']} for the model, {got['rule']['recall']} for the rule")


def check_calibration():
    proba = model.predict_proba(holdout[FEATURE_COLUMNS])[:, 1]
    table = E.calibration_table(holdout[LABEL], proba)
    if list(table.columns) != ["rows", "predicted", "actual"] or len(table) != 5:
        return todo("TODO 3: five bands with the columns rows, predicted, actual")
    got = table.reset_index(drop=True).to_dict("records")
    if got != EXPECTED["calibration"]:
        return todo(f"TODO 3: expected {EXPECTED['calibration']}, got {got}")
    top = got[-1]
    ok(f"TODO 3: the top band averages a score of {top['predicted']} but only {top['actual']} were real 1s")


def check_impact():
    got = [list(p) for p in E.feature_impact(model, holdout)]
    if got != EXPECTED["impact"]:
        return todo(f"TODO 4: expected {EXPECTED['impact'][:3]}... got {got[:3]}...")
    ok(f"TODO 4: shuffling '{got[0][0]}' costs the most average precision ({got[0][1]})")


def check_batch():
    rows = holdout[FEATURES].head(5).copy()
    before = rows.copy()
    out = SV.score_frame(model, rows)
    if not rows.equals(before):
        return todo("TODO 5: score_frame changed its input; add_features returns a copy, use that")
    if "score" not in out.columns or "flag" not in out.columns:
        return todo("TODO 5: add the columns score and flag")
    got = [float(v) for v in out["score"]]
    if got != EXPECTED["scores5"] or list(out["flag"]) != [int(v >= 0.5) for v in EXPECTED["scores5"]]:
        return todo(f"TODO 5: scores for the first five holdout rows should be {EXPECTED['scores5']}, got {got}")
    source, target = SCRATCH / "in.csv", SCRATCH / "out.csv"
    holdout[FEATURES].to_csv(source, index=False)
    flags = SV.score_file(source, target)
    if flags != EXPECTED["batch_flags"]:
        return todo(f"TODO 5: batch scoring the holdout should flag {EXPECTED['batch_flags']} rows, got {flags}")
    ok(f"TODO 5: batch scoring: {len(holdout)} rows scored, {flags} flagged at 0.5; same code as training")


def check_api():
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.api.store import Store
    client = TestClient(create_app(Store()))
    path = EXPECTED["prefix"] + "/score"
    body = {k: (v.item() if hasattr(v, "item") else v) for k, v in holdout[FEATURES].iloc[0].to_dict().items()}
    if client.post(path, json=body).status_code != 401:
        return todo("TODO 6: the endpoint must need a login (401 without a token); copy main.py's '# Module 19' lines")
    r = client.post("/token", data={"username": "vera", "password": "vera-pass-1"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post(path, json=body, headers=headers)
    if r.status_code == 404:
        return todo(f"TODO 6: POST {path} not found; include the scoring router in main.py ('# Module 19')")
    if r.status_code != 200:
        return todo(f"TODO 6: expected 200, got {r.status_code} {r.text[:120]}")
    got = r.json()
    if got.get("score") != EXPECTED["scores5"][0] or got.get("flag") != (EXPECTED["scores5"][0] >= 0.5):
        return todo(f"TODO 6: expected score {EXPECTED['scores5'][0]}, got {got}")
    bad = {**body, FEATURES[-1]: "not a group"}
    if client.post(path, json=bad, headers=headers).status_code != 422:
        return todo("TODO 6: an unknown group value should answer 422")
    ok(f"TODO 6: POST {path} as vera -> score {got['score']}, flag {got['flag']}, model '{got['model']}'; 401 without login, 422 for bad input")


attempt("TODO 1, time-based cross-validation", check_cv)
attempt("TODO 2, holdout", check_holdout)
attempt("TODO 3, calibration", check_calibration)
attempt("TODO 4, feature impact", check_impact)
attempt("TODO 5, batch scoring", check_batch)
attempt("TODO 6, real-time endpoint", check_api)
finish()
