# Modules 3-10 | End-to-end checks
import csv
import json
from pathlib import Path

from app import ingest, pipeline


def test_integrated_reports(tmp_path):
    out = tmp_path / "run"
    assert pipeline.run(ingest.BATCH_FILE, "2026-12-15T09:00:00", Path("data/worklogs.csv"), out) == 0
    assert json.loads((out / "summary.json").read_text())["records"] == 30
    assert len(list(out.glob("q*.csv"))) == 6
    for name, count in [("q6_rank_in_status.csv", 30), ("exceptions.csv", 13),
                        ("tickets_quarantine.csv", 10), ("party_totals.csv", 6)]:
        with (out / name).open(encoding="utf-8") as f:
            assert len(list(csv.DictReader(f))) == count


def test_stale_batch_stops_before_loading(tmp_path):
    out = tmp_path / "stale"
    assert pipeline.run(ingest.BATCH_FILE, "2027-01-01T00:00:00", Path("unused.csv"), out) == 1
    assert "freshness" in (out / "dq_metrics.json").read_text()
    assert not (out / "tickets.db").exists()
    assert not (out / "summary.json").exists()
