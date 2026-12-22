"""Tests for src/app/loaders.py."""
import json

import pytest

from app import loaders


def test_read_rows_from_csv(tmp_path):
    data_file = tmp_path / "rows.csv"
    data_file.write_text("ticket_id,estimate_hours\nX-1,10\n", encoding="utf-8")
    assert loaders.read_rows(data_file) == [{"ticket_id": "X-1", "estimate_hours": "10"}]


def test_read_rows_rejects_other_suffix(tmp_path):
    data_file = tmp_path / "rows.txt"
    data_file.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported"):
        loaders.read_rows(data_file)


def test_write_summary_round_trip(tmp_path, records):
    out = loaders.write_summary(records, ["one bad row"], tmp_path / "reports" / "summary.json")
    summary = json.loads(out.read_text(encoding="utf-8"))
    assert summary["records"] == 5
    assert summary["rejected"] == 1
    assert summary["needs_attention"] == ['T-101', 'T-104', 'T-105']
