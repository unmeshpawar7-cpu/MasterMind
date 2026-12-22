"""Module 29, Lab C: deciding whether a restore is good."""
from datetime import datetime

import pytest

from app.recovery import compare, rpo_minutes

SRC = {"items": (30, "aaa"), "owners": (6, "bbb")}


def test_an_identical_restore_is_good():
    assert compare(SRC, dict(SRC)) == []


def test_a_missing_table():
    assert compare(SRC, {"items": (30, "aaa")}) == ["owners: missing"]


def test_a_missing_row():
    assert compare(SRC, {"items": (29, "zzz"), "owners": (6, "bbb")}) == ["items: 30 rows, restored 29"]


def test_same_count_different_rows():
    assert compare(SRC, {"items": (30, "ccc"), "owners": (6, "bbb")}) == ["items: rows differ"]


def test_an_extra_table():
    assert compare(SRC, {**SRC, "tmp": (1, "x")}) == ["tmp: not in the source"]


def test_rpo_is_the_gap_since_the_last_backup():
    backups = [datetime(2026, 12, 13, 2, 0), datetime(2026, 12, 14, 2, 0)]
    assert rpo_minutes(backups, datetime(2026, 12, 14, 10, 30)) == 510.0
    with pytest.raises(ValueError):
        rpo_minutes(backups, datetime(2026, 12, 12, 9, 0))
