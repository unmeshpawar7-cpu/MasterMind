"""Gate 1 tests for logging in src/app/loaders.py. Do not change this file."""
import csv
import logging

import pytest

from app import loaders, sample_data


@pytest.fixture
def sample_csv(tmp_path):
    """The 8 sample rows written to a CSV file (5 good, 3 bad)."""
    path = tmp_path / "sample.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=sample_data.FIELDS)
        writer.writeheader()
        writer.writerows(sample_data.ROWS)
    return path


def test_each_rejected_row_is_a_warning(sample_csv, caplog):
    caplog.set_level(logging.INFO, logger="app.loaders")
    records, errors = loaders.load_records(sample_csv)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(errors) == 3
    assert len(warnings) == 3, "log one WARNING per rejected row"
    assert all(r.name == "app.loaders" for r in warnings), "use logging.getLogger(__name__)"
    assert all("rejected row" in r.getMessage() for r in warnings)


def test_load_and_summary_are_info(sample_csv, tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="app.loaders")
    records, errors = loaders.load_records(sample_csv)
    loaders.write_summary(records, errors, tmp_path / "out" / "summary.json")
    infos = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert any("5 records loaded, 3 rejected" in m for m in infos)
    assert any("summary written to" in m for m in infos)
