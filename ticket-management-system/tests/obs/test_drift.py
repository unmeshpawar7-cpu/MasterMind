"""Module 28, Lab D: population stability index (PSI) and its status."""
import random

import pytest

from app import drift


def sample(seed, mean=100.0, sd=15.0, n=2000):
    rng = random.Random(seed)
    return [rng.gauss(mean, sd) for _ in range(n)]


def test_same_distribution_is_stable():
    assert drift.psi(sample(1), sample(2)) < 0.02


def test_a_shifted_distribution_is_flagged():
    assert drift.psi(sample(1), sample(2, mean=130)) >= 0.25


def test_a_small_shift_is_in_between():
    assert 0.02 < drift.psi(sample(1), sample(2, mean=106)) < 0.25


def test_values_outside_the_reference_range_are_counted():
    value = drift.psi(sample(1), [1000.0] * 500)
    assert value > 1


def test_empty_samples_give_zero():
    assert drift.psi([], sample(1)) == 0.0 and drift.psi(sample(1), []) == 0.0


def test_a_constant_reference_does_not_crash():
    assert drift.psi([5.0] * 100, [5.0] * 50) == pytest.approx(0.0, abs=1e-6)


@pytest.mark.parametrize("value, expected", [(0.0, "OK"), (0.0999, "OK"), (0.1, "WATCH"), (0.2499, "WATCH"), (0.25, "ALERT"), (3.0, "ALERT")])
def test_status_thresholds(value, expected):
    assert drift.status(value) == expected
