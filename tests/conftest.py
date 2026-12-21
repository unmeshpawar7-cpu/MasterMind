# Module 5 | Day 2 | Automated tests
"""Shared fixtures. pytest hands these to any test that names them as a parameter."""
import copy

import pytest

from app import models, sample_data


@pytest.fixture
def rows() -> list[dict]:
    """A fresh copy of the 8 sample rows (5 good, 3 bad) for every test."""
    return copy.deepcopy(sample_data.ROWS)


@pytest.fixture
def good_row(rows) -> dict:
    """One valid row: the first sample row."""
    return rows[0]


@pytest.fixture
def records(rows) -> list:
    """The 5 good records parsed from the sample rows."""
    valid, _ = models.load_all(rows)
    return valid
