"""Drift measures for the model's monitoring (Module 28, Day 16).

PSI, the population stability index, compares how values are spread in two samples:
cut the reference into 10 bins of equal size (deciles), count the share of each sample in each bin, and add up
    (actual% - expected%) * ln(actual% / expected%)
A common rule of thumb: below 0.1 stable; 0.1 to 0.25 watch; 0.25 or more, a real shift.
"""
import math
from bisect import bisect_left

EPS = 1e-4  # a floor for empty bins, so ln() is defined


def bin_edges(reference: list[float], bins: int = 10) -> list[float]:
    """The inner cut points: the reference's deciles (or other quantiles), without repeats."""
    values = sorted(reference)
    cuts = [values[min(len(values) - 1, int(len(values) * i / bins))] for i in range(1, bins)]
    return sorted(set(cuts))


def shares(values: list[float], edges: list[float]) -> list[float]:
    """The share of values in each bin: (-inf, e0], (e0, e1], ..., (e_last, inf)."""
    counts = [0] * (len(edges) + 1)
    for v in values:
        counts[bisect_left(edges, v)] += 1
    return [c / len(values) for c in counts]


def psi(reference: list[float], current: list[float], bins: int = 10) -> float:
    """Population stability index of current against reference."""
    if not reference or not current:
        return 0.0
    edges = bin_edges(reference, bins)
    expected = [max(s, EPS) for s in shares(reference, edges)]
    actual = [max(s, EPS) for s in shares(current, edges)]
    return round(sum((a - e) * math.log(a / e) for a, e in zip(actual, expected)), 4)


def status(value: float, watch: float = 0.1, alert: float = 0.25) -> str:
    """OK below watch; WATCH from watch; ALERT from alert."""
    return "ALERT" if value >= alert else "WATCH" if value >= watch else "OK"
