"""Characterization (golden master) tests for app.notices: record them BEFORE you change anything.

Record:  UPDATE_GOLDEN=1 uv run pytest tests/capstone/test_golden.py   (then commit tests/capstone/golden/)
Check:   uv run pytest tests/capstone/test_golden.py
"""
import os
from datetime import date
from pathlib import Path

from app.notices import batch

GOLDEN = Path(__file__).parent / "golden"
TODAY = date(2027, 3, 20)


def check_golden(name: str, text: str) -> None:
    path = GOLDEN / name
    if os.environ.get("UPDATE_GOLDEN"):
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return
    assert path.exists(), f"no golden file {name}: record it with UPDATE_GOLDEN=1"
    assert text == path.read_text(encoding="utf-8"), f"{name} differs from the golden file"


def test_letters():
    check_golden("letters.txt", "\n---\n".join(n["text"] for n in batch.run(TODAY)))


def test_summary():
    check_golden("summary.txt", batch.summary(batch.run(TODAY)) + "\n")
