"""Tests for src/app/models.py."""
import pytest

from app import models


def test_good_row_parses(good_row):
    record = models.parse_record(good_row)
    assert record.ticket_id == "T-101"
    assert record.estimate_hours == 2.0


def test_status_is_normalised(rows):
    record = models.parse_record(rows[3])  # the file says "New"
    assert record.status == "new"


def test_records_fixture(records):
    assert len(records) == 5


# TODO 3: replace each pytest.skip line with one assert on the right answer
def test_count_by_status(records):
    pytest.skip("TODO 3")


def test_needs_attention(records):
    pytest.skip("TODO 3")


def test_total_value(records):
    pytest.skip("TODO 3")


# TODO 4: add three more cases: a missing opened_on (value None),
# a negative estimate_hours, and an unknown status
@pytest.mark.parametrize("field, value, message", [
    ("estimate_hours", "abc", "bad value"),
])
def test_bad_row_is_rejected(good_row, field, value, message):
    if value is None:
        del good_row[field]
    else:
        good_row[field] = value
    with pytest.raises(ValueError, match=message):
        models.parse_record(good_row)
