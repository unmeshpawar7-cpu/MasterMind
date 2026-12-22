"""The solo model incident (Module 30, Day 16): a new week of predictions arrives and the drift alarm fires.

  uv run python tools/drift_incident.py start --who YOURNAME     week 7 arrives (monitoring/weeks/week-07.csv)
  uv run python tools/drift_incident.py report                   what changed since week 6, feature by feature
Facilitator only: start --scenario 1|2
Decide: is it a data bug or real drift, which feature, and what to do. Notes: docs/incidents/YOURNAME-model-incident.md
"""
import argparse
import base64
import csv
import hashlib
import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app import risk_model as ml  # noqa: E402
from app.drift import psi, status  # noqa: E402
from app.registry import Registry  # noqa: E402

WEEKS = Path("monitoring/weeks")
STATE_DIR = Path(".incident")


def slug(who: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
    if not s:
        raise SystemExit("give your name: --who yourname")
    return s


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def start(who: str, scenario: int | None) -> int:
    n = scenario or int(hashlib.sha256((slug(who) + "-model").encode()).hexdigest(), 16) % 2 + 1
    _, model = Registry().get("risk")
    f1, f2 = model["features"]
    base = read(WEEKS / "week-06.csv")
    rng = random.Random(slug(who))
    sd2 = (sum((float(r[f2]) - sum(float(x[f2]) for x in base) / len(base)) ** 2 for r in base) / len(base)) ** 0.5
    rows = []
    for _ in range(500):
        r = dict(rng.choice(base))
        a, b = float(r[f1]), max(0.0, float(r[f2]) + rng.gauss(0, sd2 * 0.1))
        if n == 1:
            a = 0.0                      # a broken join upstream: the feature arrives empty
        else:
            b = b + 1.5 * sd2            # the world changed: this feature really moved
        r = {f1: round(a, 2), f2: round(b, 1)}
        s = ml.score(model, r)
        rows.append({**r, "score": round(s, 4), "prediction": str(int(s >= model["threshold"])), "label": ""})
    with open(WEEKS / "week-07.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    STATE_DIR.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    state = {"who": slug(who), "scenario": n, "started": now.isoformat(timespec="seconds")}
    (STATE_DIR / f"{slug(who)}-model.state").write_text(base64.b64encode(json.dumps(state).encode()).decode() + "\n")
    notes = Path("docs/incidents") / f"{slug(who)}-model-incident.md"
    tpl = Path("docs/incidents/TEMPLATE-model-incident.md")
    if not notes.exists() and tpl.exists():
        notes.write_text(tpl.read_text().replace("NAME", slug(who)).replace("STARTED", now.strftime("%H:%M")))
    print(f"MODEL INCIDENT started {now:%H:%M} UTC for {slug(who)}: week 7 has arrived and the weekly drift report alerts.")
    print(f"Run: uv run python tools/drift_incident.py report    Notes: {notes}")
    return 0


def report() -> int:
    prev, new = read(WEEKS / "week-06.csv"), read(WEEKS / "week-07.csv")
    cols = [c for c in new[0] if c not in ("prediction", "label")]
    print("week 7 against week 6 (PSI: OK < 0.10 <= WATCH < 0.25 <= ALERT)\n")
    print(f"{'column':>16} {'PSI':>8} {'status':>7} {'mean wk6':>10} {'mean wk7':>10} {'zeros wk7':>10}")
    for c in cols:
        a, b = [float(r[c]) for r in prev], [float(r[c]) for r in new]
        v = psi(a, b)
        print(f"{c:>16} {v:8.3f} {status(v):>7} {sum(a) / len(a):10.2f} {sum(b) / len(b):10.2f} {sum(x == 0 for x in b) / len(b):10.0%}")
    pos6 = sum(r["prediction"] == "1" for r in prev) / len(prev)
    pos7 = sum(r["prediction"] == "1" for r in new) / len(new)
    print(f"\npositive predictions: week 6 {pos6:.0%}, week 7 {pos7:.0%}; labels for week 7: none yet")
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["start", "report"])
    p.add_argument("--who")
    p.add_argument("--scenario", type=int)
    a = p.parse_args()
    if a.cmd == "start":
        if not a.who:
            raise SystemExit("give your name: --who yourname")
        return start(a.who, a.scenario)
    return report()


if __name__ == "__main__":
    sys.exit(main())
