"""Gate 1 tests for src/app/digest.py. Do not change this file."""
import copy
from datetime import date

import pytest

from app import digest, models, sample_data

TODAY = date(2026, 12, 10)


@pytest.fixture
def digest_records() -> list:
    good, _errors = models.load_all(copy.deepcopy(sample_data.ROWS))
    return good


def test_group_by_status(digest_records):
    assert digest.group_by_status(digest_records) == {'new': ['T-101', 'T-104', 'T-105'], 'resolved': ['T-102'], 'in_progress': ['T-103']}


def test_top_n(digest_records):
    assert digest.top_n(digest_records, 3) == ['T-103', 'T-105', 'T-101']
    assert digest.top_n(digest_records, 1) == ['T-103']


def test_days_from_today(digest_records):
    days = [digest.days_from_today(r, TODAY) for r in digest_records]
    assert days == [0, -1, 1, 2, 2]  # TODAY is 2026-12-10


def test_digest_lines(digest_records):
    lines = digest.digest_lines(digest_records, TODAY)
    assert lines[0] == "5 records"
    assert lines[-1] == 'earliest opened_on: T-102 (-1 days)'
