"""Feature engineering (Module 18): one place that turns a raw record into model inputs.

Training and serving both call add_features(), so a feature means the same thing everywhere.
That is the idea behind a feature store, at the size of one file.
"""
import pandas as pd

from app.reasoning import FEATURES, GROUP

NEW_FEATURES = ["hours_per_attachment", "long_queue"]
FEATURE_COLUMNS = FEATURES + NEW_FEATURES          # what the model sees
CATEGORICAL = [GROUP]
NUMERIC = [c for c in FEATURE_COLUMNS if c not in CATEGORICAL]


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """A copy of df with the two new columns. Never change the input, never look at the label."""
    # TODO 1: out = df.copy(), then
    #   out["hours_per_attachment"] = estimate_hours divided by attachments
    #   out["long_queue"] = 1 when queue_size is 30 or more, else 0
    #   and return out.
    out = df.copy()
    out["hours_per_attachment"] = df['estimate_hours'] / df['attachments']
    out["long_queue"] = (df['queue_size'] >= 30).astype(int)
    return out
