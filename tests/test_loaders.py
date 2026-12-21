# Module 5 | Day 2 | Automated tests
"""Tests for src/app/loaders.py."""
import json

import pytest

from app import loaders


def test_read_rows_from_csv(tmp_path):
    data_file = tmp_path / "rows.csv"
    data_file.write_text("ticket_id,estimate_hours\nX-1,10\n", encoding="utf-8")
    assert loaders.read_rows(data_file) == [{"ticket_id": "X-1", "estimate_hours": "10"}]


def test_read_rows_rejects_other_suffix(tmp_path):
    path = tmp_path / "rows.txt"
    path.touch()
    with pytest.raises(ValueError, match="unsupported file type"):
        loaders.read_rows(path)


def test_write_summary_round_trip(tmp_path, records):
    path = tmp_path / "reports" / "summary.json"
    loaders.write_summary(records, ["bad row"], path)
    summary = json.loads(path.read_text(encoding="utf-8"))
    assert summary["records"] == 5
    assert summary["rejected"] == 1
    assert summary["total"] == 11.0
    assert summary["by_status"] == {"new": 3, "resolved": 1, "in_progress": 1}
    assert summary["needs_attention"] == ["T-101", "T-104", "T-105"]
    assert summary["errors"] == ["bad row"]
