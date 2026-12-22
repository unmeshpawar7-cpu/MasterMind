"""Characterization ("golden master") tests for app.aging.

They pin what the code does TODAY, odd parts included, so a change shows exactly what it changed.
Record:  UPDATE_GOLDEN=1 uv run pytest tests/characterization     (then keep tests/characterization/golden/ with the code)
Check:   uv run pytest tests/characterization
"""
import os
from datetime import date
from pathlib import Path

from app.aging import core, digest_mail

GOLDEN = Path(__file__).parent / "golden"
TODAY = date(2027, 3, 20)  # fixed: without a date the code uses date.today()


def check_golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return
    assert path.exists(), f"no golden file {name}: record it with UPDATE_GOLDEN=1"
    assert text == path.read_text(encoding="utf-8"), f"{name} differs from the golden file"


def report():
    return core.build(rows=core.load(), today=TODAY)


def test_text_report():
    check_golden("report.txt", core.render_text(report()))


def test_csv_report():
    check_golden("report.csv", core.render_csv(report()))


def test_digest():
    check_golden("digest.txt", digest_mail.digest(report()))


def test_bucket_edges_as_they_are():
    # bucket() returns an index, not a label; exactly 90 days is still in "61-90"
    assert [core.bucket(d) for d in (-1, 0, 30, 31, 60, 61, 90, 91)] == [0, 1, 1, 2, 2, 3, 3, 4]
