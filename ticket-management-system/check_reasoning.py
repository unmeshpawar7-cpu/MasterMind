"""Self-checker for the Module 17 lab: data reasoning before any model.

Run from the repository root:  export PYTHONPATH=src && uv run python check_reasoning.py
It only reads data/history/ and docs/problem-card.md; nothing is changed.
"""
import json
import sys
from pathlib import Path

EXPECTED = json.loads(r"""{"rows": 600, "label": "breached_sla", "rate": 0.13666666666666666, "split": [435, 165], "rule": {"tp": 13, "fp": 19, "fn": 11, "tn": 122, "accuracy": 0.818, "precision": 0.406, "recall": 0.542}, "majority": {"tp": 0, "fp": 0, "fn": 24, "tn": 141, "accuracy": 0.855, "precision": 0.0, "recall": 0.0}, "groups": {"email": 0.818, "phone": 0.308}, "leak": "resolution_hours", "rule_col": "is_urgent"}""")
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
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


print("Checking your data reasoning\n")
try:
    import pandas as pd
    from app import reasoning as r
    df = r.load_history()
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {type(err).__name__}: {err}. Run README steps 0-2 from the repository root, with export PYTHONPATH=src")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

if len(df) == EXPECTED["rows"] and r.LABEL in df.columns:
    ok(f"Step 1: {len(df)} rows of history with the label '{r.LABEL}'")
else:
    todo(f"Step 1: expected {EXPECTED['rows']} rows with a '{EXPECTED['label']}' column; copy the kit's data/history/ again")


def split():
    before = df[r.DATE] < r.CUTOFF          # the checker's own split, so each TODO is checked on its own
    return df[before], df[~before]


def check_rate():
    got = r.label_rate(df)
    if not isinstance(got, float) or abs(got - EXPECTED["rate"]) > 1e-9:
        return todo(f"TODO 1: label_rate should be {EXPECTED['rate']:.3f} (a float), got {got!r}")
    ok(f"TODO 1: label rate {got:.1%}: about {round(1 / got)} rows for every 1, so this is imbalanced")


def check_split():
    train, test = r.time_split(df)
    if (len(train), len(test)) != tuple(EXPECTED["split"]):
        return todo(f"TODO 2: expected {EXPECTED['split'][0]} train and {EXPECTED['split'][1]} test rows, got {len(train)} and {len(test)}")
    if train[r.DATE].max() >= r.CUTOFF or test[r.DATE].min() < r.CUTOFF:
        return todo("TODO 2: train must be all before the cutoff date, test all on or after it")
    if set(train.index) & set(test.index):
        return todo("TODO 2: a row is in both train and test")
    ok(f"TODO 2: {len(train)} train rows before {r.CUTOFF}, {len(test)} test rows after: no peeking at the future")


def check_features():
    feats = list(r.FEATURES)
    if not feats:
        raise NotImplementedError("TODO 3")
    missing = [f for f in feats if f not in df.columns]
    if missing:
        return todo(f"TODO 3: these are not columns of the history: {missing}")
    banned = {r.ID: "the ID is memorisation, not a pattern", r.DATE: "the date alone is not a cause",
              r.LABEL: "the label is the answer itself", EXPECTED["leak"]: "it is recorded after the outcome (a leak)"}
    for f in feats:
        if f in banned:
            return todo(f"TODO 3: remove '{f}' from FEATURES: {banned[f]}")
    if len(feats) < 3 or EXPECTED["rule_col"] not in feats:
        return todo(f"TODO 3: keep at least three known-at-the-time columns, including '{EXPECTED['rule_col']}'")
    ok(f"TODO 3: {len(feats)} features, all known at prediction time; '{EXPECTED['leak']}' left out")


def check_scores():
    t = pd.Series([1, 1, 0, 0, 0, 1])
    p = pd.Series([1, 0, 1, 0, 0, 0])
    got = r.scores(t, p)
    want = {"tp": 1, "fp": 1, "fn": 2, "tn": 2, "accuracy": 0.5, "precision": 0.5, "recall": 0.333}
    if got != want:
        return todo(f"TODO 4: on a small example expected {want}, got {got}")
    zero = r.scores(pd.Series([1, 0]), pd.Series([0, 0]))
    if zero.get("precision") != 0.0 or zero.get("recall") != 0.0:
        return todo("TODO 4: when nothing is predicted 1, precision should be 0.0 (no division by zero)")
    train, test = split()
    s = r.scores(test[r.LABEL], r.rule_baseline(test))
    m = r.scores(test[r.LABEL], r.majority_baseline(train, test))
    if s != EXPECTED["rule"] or m != EXPECTED["majority"]:
        return todo(f"TODO 4: on the test rows expected rule {EXPECTED['rule']}, got {s}")
    ok(f"TODO 4: always 0 scores accuracy {m['accuracy']} but recall {m['recall']}; the rule: precision {s['precision']}, recall {s['recall']}")


def check_groups():
    train, test = split()
    got = r.recall_by_group(test, r.rule_baseline(test))
    if got != EXPECTED["groups"]:
        return todo(f"TODO 5: expected recall by {r.GROUP} {EXPECTED['groups']}, got {got}")
    worst = min(got, key=got.get)
    ok(f"TODO 5: recall by {r.GROUP} {got}: the rule serves '{worst}' worst")


def check_card():
    card = Path("docs/problem-card.md")
    if not card.exists():
        return todo("TODO 6: copy docs/problem-card.md from the kit and fill it in")
    text = card.read_text(encoding="utf-8")
    left = text.count("| TODO |")
    if left:
        return todo(f"TODO 6: {left} line(s) of docs/problem-card.md still say TODO")
    for word, why in ((r.LABEL, "name the label column"), (EXPECTED["leak"], "name the leak you found"),
                      ("recall", "say which metric you report (and why not accuracy alone)")):
        if word.lower() not in text.lower():
            return todo(f"TODO 6: the card should {why} ('{word}')")
    ok("TODO 6: the problem card is filled in: question, label, moment, features, leak, metric, baseline, groups, decision")


attempt("label rate", check_rate)
attempt("time split", check_split)
attempt("features", check_features)
attempt("scores", check_scores)
attempt("recall by group", check_groups)
attempt("problem card", check_card)

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run  uv run python -m app.reasoning  (README step 4) and copy the numbers into docs/problem-card.md.")
sys.exit(0 if passed == total else 1)
