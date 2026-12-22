"""Acceptance tests for CR-24 (docs/specs/cr24-buckets.md). They fail until the change is made."""
from datetime import date

from app.aging import core, digest_mail

TODAY = date(2027, 3, 20)
LABELS = ["not yet", "0-30", "31-60", "61-90", "91-120", "120+"]


def report():
    return core.build(rows=core.load(), today=TODAY)


def label(days):
    return core.BUCKETS[core.bucket(days)]


def test_cr24_ac1_six_buckets_in_order():
    assert core.BUCKETS == LABELS
    assert report()["labels"] == LABELS


def test_cr24_ac2_new_boundaries():
    assert [label(d) for d in (91, 120, 121)] == ["91-120", "91-120", "120+"]


def test_cr24_ac3_old_boundaries_unchanged():
    assert [label(d) for d in (-1, 0, 30, 31, 90)] == ["not yet", "0-30", "0-30", "31-60", "61-90"]


def test_cr24_ac4_counts_for_the_training_data():
    assert report()["counts"] == [0, 0, 2, 13, 10, 5]


def test_cr24_ac5_digest_counts_everything_over_90():
    text = digest_mail.digest(report())
    assert "Over 90 days: 15\n" in text


def test_cr24_ac6_csv_header():
    assert core.render_csv(report()).splitlines()[0] == "as_of,not yet,0-30,31-60,61-90,91-120,120+"
