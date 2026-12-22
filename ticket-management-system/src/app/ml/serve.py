"""Serve the model (Module 19): the same scoring code for a nightly batch file and for the live API.

Batch:  uv run python -m app.ml.serve data/history/tickets_history.csv scores.csv
"""
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

from app.ml.features import FEATURE_COLUMNS, add_features

MODEL_PATH = Path(os.environ.get("MODEL_PATH", "models/final.joblib"))
THRESHOLD = 0.5


@lru_cache(maxsize=1)
def load_model(path: str = str(MODEL_PATH)):
    """Load the model once and keep it in memory (given). FileNotFoundError if it isn't there."""
    return joblib.load(path)


def model_name(path: Path = MODEL_PATH) -> str:
    """The champion's name from models/champion.json, if it is there (given)."""
    card = path.parent / "champion.json"
    return json.loads(card.read_text())["champion"] if card.exists() else "unknown"


def score_frame(model, rows: pd.DataFrame, threshold: float = THRESHOLD) -> pd.DataFrame:
    """A copy of rows with two new columns: score (0 to 1, 3 decimals) and flag (1 if score >= threshold)."""
    # TODO 5: out = add_features(rows)            (the same feature code as training)
    #   out["score"] = model.predict_proba(out[FEATURE_COLUMNS])[:, 1].round(3)
    #   out["flag"] = (out["score"] >= threshold).astype(int)
    #   return out
    out = add_features(rows)
    out["score"] = model.predict_proba(out[FEATURE_COLUMNS])[:, 1].round(3)
    out["flag"] = (out["score"] >= threshold).astype(int)
    return out


def score_file(source: Path, target: Path) -> int:
    """Batch scoring: read a CSV, score every row, write a CSV (given). Returns the number of flags."""
    scored = score_frame(load_model(), pd.read_csv(source))
    scored.to_csv(target, index=False)
    return int(scored["flag"].sum())


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    flags = score_file(src, dst)
    print(f"scored {sum(1 for _ in open(src)) - 1} rows from {src} -> {dst} · {flags} flagged at {THRESHOLD}")
