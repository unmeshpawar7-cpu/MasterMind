"""Tests for src/app/loaders.py."""
import json

import pytest

from app import loaders


def test_read_rows_from_csv(tmp_path):
    data_file = tmp_path / "rows.csv"
    data_file.write_text("ticket_id,estimate_hours\nX-1,10\n", encoding="utf-8")
    assert loaders.read_rows(data_file) == [{"ticket_id": "X-1", "estimate_hours": "10"}]


# TODO 5a: a .txt file must raise ValueError
def test_read_rows_rejects_other_suffix(tmp_path):
    pytest.skip("TODO 5a")


# TODO 5b: write the summary into tmp_path, read it back, check three keys
def test_write_summary_round_trip(tmp_path, records):
    pytest.skip("TODO 5b")
