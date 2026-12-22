"""Weekly drift and decay report for the model (Module 28, Day 16).

Run:  uv run python tools/drift_report.py              (reads monitoring/reference.csv and monitoring/weeks/*.csv)
Each week's file is that week's prediction log: the features, the model's score, its prediction, and the
real outcome (label) once it is known; an empty label means "not known yet".
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app.drift import psi, status  # noqa: E402

FOLDER = Path("monitoring")


def read(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def column(rows: list[dict], name: str) -> list[float]:
    return [float(r[name]) for r in rows]


def accuracy(rows: list[dict]) -> tuple[float | None, int]:
    labelled = [r for r in rows if r["label"] != ""]
    if not labelled:
        return None, 0
    right = sum(r["prediction"] == r["label"] for r in labelled)
    return right / len(labelled), len(labelled)


def main() -> int:
    ref = read(FOLDER / "reference.csv")
    features = [c for c in ref[0] if c not in ("score", "prediction", "label")]
    base_acc, _ = accuracy(ref)
    print(f"reference: {len(ref)} rows, accuracy {base_acc:.2f}; PSI: OK < 0.10 <= WATCH < 0.25 <= ALERT\n")
    head = ["week"] + features + ["score", "accuracy", "labels", "status"]
    print("  ".join(f"{h:>12}" for h in head))
    for path in sorted((FOLDER / "weeks").glob("*.csv")):
        rows = read(path)
        values = {f: psi(column(ref, f), column(rows, f)) for f in features + ["score"]}
        acc, n = accuracy(rows)
        notes = [f"{f} {status(v)}" for f, v in values.items() if status(v) != "OK"]
        if acc is not None and acc <= base_acc - 0.05:
            notes.append("accuracy down")
        cells = [path.stem] + [f"{values[f]:.3f}" for f in features + ["score"]]
        cells += ["-" if acc is None else f"{acc:.2f}", str(n)]
        print("  ".join(f"{c:>12}" for c in cells) + "  " + ("; ".join(notes) or "OK"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
