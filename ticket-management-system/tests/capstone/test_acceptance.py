"""My acceptance tests: one per criterion in docs/capstone/spec.md, named test_ac<number>_<what>.

Run:  uv run pytest tests/capstone/test_acceptance.py -v
"""
from datetime import date, timedelta

from app.notices import batch, letters, rules, store

TODAY = date(2027, 3, 20)


def make_row(days_old, status="new", party="Test Party", key="TEST-1"):
    """A made-up record, days_old days after its opened_on, for tests that need an exact age."""
    return {"ticket_id": key, "customer": party, "opened_on": TODAY - timedelta(days=days_old), "estimate_hours": 100.0, "status": status}


import pytest
from pathlib import Path

FILE = Path("config/no_contact.txt")


@pytest.fixture
def no_contact_file():
    """Write config/no_contact.txt (or remove it with None) for one test, then put it back."""
    old = FILE.read_text(encoding="utf-8") if FILE.exists() else None

    def write(text):
        if text is None:
            FILE.unlink(missing_ok=True)
        else:
            FILE.parent.mkdir(exist_ok=True)
            FILE.write_text(text, encoding="utf-8")
    yield write
    if old is None:
        FILE.unlink(missing_ok=True)
    else:
        FILE.write_text(old, encoding="utf-8")


def test_ac1_listed_party_gets_no_notice(no_contact_file):
    no_contact_file("Northwind\n")
    assert all(n["party"] != "Northwind" for n in batch.run(TODAY))


def test_ac2_capitals_and_spaces_ignored(no_contact_file):
    no_contact_file("  NORTHWIND  \n")
    assert len(batch.run(TODAY)) == 20


def test_ac3_missing_file_changes_nothing(no_contact_file):
    no_contact_file(None)
    assert len(batch.run(TODAY)) == 26


def test_ac4_blank_lines_skip_nobody(no_contact_file):
    no_contact_file("\n   \n")
    assert len(batch.run(TODAY)) == 26
