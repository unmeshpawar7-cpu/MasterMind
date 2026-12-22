"""Continuous training (CT) pipeline for the squad's model (Module 29, Day 16).

Run:  uv run python tools/ct_pipeline.py              train, evaluate, shadow, decide (registers a challenger)
      uv run python tools/ct_pipeline.py --promote    ... and promote it if the decision is "promote"
Steps: validate the data -> train a challenger on recent labelled weeks -> evaluate champion and challenger
on the latest labelled week (data neither was trained on) -> register the challenger -> shadow both on the
weeks without labels yet -> decide. In production a scheduler runs this (weekly, or when drift alerts fire).
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import risk_model as ml  # noqa: E402
from app.challenger import decide  # noqa: E402
from app.registry import Registry  # noqa: E402

NAME = "risk"


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--promote", action="store_true")
    p.add_argument("--models", default="models")
    p.add_argument("--window", type=int, default=2, help="labelled weeks to train on, before the latest")
    a = p.parse_args()
    reg = Registry(a.models)
    weeks = {int(f.stem.split("-")[1]): read(f) for f in sorted(Path("monitoring/weeks").glob("week-*.csv"))}

    # 1. validate
    champ_entry, champion = reg.get(NAME)
    features = champion["features"]
    for w, rows in weeks.items():
        for r in rows:
            if any(r.get(f, "") == "" for f in features) or r["label"] not in ("", "0", "1"):
                print(f"validate: FAILED in week {w}: {r}")
                return 1
    labelled = [w for w, rows in sorted(weeks.items()) if rows and rows[0]["label"] != ""]
    unlabelled = [w for w in sorted(weeks) if w not in labelled]
    holdout, train_weeks = labelled[-1], labelled[-1 - a.window:-1]
    print(f"validate: ok; labelled weeks {labelled}, not yet labelled {unlabelled}")

    # 2-3. train and evaluate
    train_rows = [r for w in train_weeks for r in weeks[w]]
    challenger = ml.train(train_rows, features)
    champ_acc, chall_acc = ml.accuracy(champion, weeks[holdout]), ml.accuracy(challenger, weeks[holdout])
    data = "weeks " + "-".join(str(w) for w in (train_weeks[0], train_weeks[-1]))
    print(f"train: challenger on {data} ({len(train_rows)} rows)")
    print(f"evaluate on week {holdout}: champion v{champ_entry['version']} {champ_acc:.2f}, challenger {chall_acc:.2f}")

    # 4. register
    version = reg.register(NAME, challenger, {"accuracy_week": holdout, "accuracy": round(chall_acc, 4)}, data)
    print(f"register: {NAME} v{version} (staging)")

    # 5. shadow
    new = [r for w in unlabelled for r in weeks[w]]
    agree = sum(ml.predict(champion, r) == ml.predict(challenger, r) for r in new) / len(new)
    print(f"shadow on weeks {unlabelled}: agreement {agree:.2f}; positive rate champion "
          f"{ml.positive_rate(champion, new):.2f}, challenger {ml.positive_rate(challenger, new):.2f}")

    # 6. decide
    decision = decide(champ_acc, chall_acc, agree)
    print(f"decision: {decision}")
    if decision == "promote" and a.promote:
        reg.promote(NAME, version)
        print(f"promoted: {NAME} v{version} is production; v{champ_entry['version']} archived")
    return 0


if __name__ == "__main__":
    sys.exit(main())
