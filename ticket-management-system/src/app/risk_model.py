"""A small logistic-regression model in plain Python (Module 29), so the pipeline needs no ML library.

The model is a dict that can be saved as JSON: features, their means and spreads, weights, bias, threshold.
"""
import math


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def train(rows: list[dict], features: list[str], epochs: int = 300, rate: float = 0.5) -> dict:
    """Fit weights by gradient descent on standardised features; rows need the features and a 0/1 "label"."""
    xs = [[float(r[f]) for f in features] for r in rows]
    ys = [int(r["label"]) for r in rows]
    n = len(xs)
    mean = [sum(x[j] for x in xs) / n for j in range(len(features))]
    sd = [max(1e-9, (sum((x[j] - mean[j]) ** 2 for x in xs) / n) ** 0.5) for j in range(len(features))]
    zs = [[(x[j] - mean[j]) / sd[j] for j in range(len(features))] for x in xs]
    w, b = [0.0] * len(features), 0.0
    for _ in range(epochs):
        gw, gb = [0.0] * len(features), 0.0
        for z, y in zip(zs, ys):
            err = _sigmoid(sum(wj * zj for wj, zj in zip(w, z)) + b) - y
            gb += err
            for j, zj in enumerate(z):
                gw[j] += err * zj
        w = [wj - rate * g / n for wj, g in zip(w, gw)]
        b -= rate * gb / n
    return {"kind": "logistic", "features": features, "mean": mean, "sd": sd,
            "weights": [round(v, 6) for v in w], "bias": round(b, 6), "threshold": 0.5}


def score(model: dict, row: dict) -> float:
    z = sum(w * (float(row[f]) - m) / s for f, w, m, s in zip(model["features"], model["weights"], model["mean"], model["sd"]))
    return _sigmoid(z + model["bias"])


def predict(model: dict, row: dict) -> int:
    return int(score(model, row) >= model["threshold"])


def accuracy(model: dict, rows: list[dict]) -> float:
    labelled = [r for r in rows if r.get("label", "") != ""]
    return sum(predict(model, r) == int(r["label"]) for r in labelled) / len(labelled) if labelled else float("nan")


def positive_rate(model: dict, rows: list[dict]) -> float:
    return sum(predict(model, r) for r in rows) / len(rows) if rows else 0.0
