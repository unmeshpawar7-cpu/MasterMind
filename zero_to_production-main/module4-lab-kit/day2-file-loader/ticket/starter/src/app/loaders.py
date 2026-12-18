"""Read the app's records from CSV or JSON files, and write a summary report.

Fill in the TODOs in order. After each one, run:  uv run python check_loaders.py
"""
import csv
import json
import time
from functools import wraps
from pathlib import Path
from typing import Callable

from app import models


# TODO 5b (do this last): make timed a real decorator.
#   Inside, define wrapper(*args, **kwargs) that records time.perf_counter(),
#   calls func, prints f"{func.__name__} took {elapsed:.4f}s" and returns the result.
#   Put @wraps(func) on wrapper, and return wrapper.
def timed(func: Callable) -> Callable:
    """Decorator: print how long the wrapped function took."""
    return func


# TODO 5a: a closure. Return an inner function has_status(record) -> bool
#   that is True when record.status equals the lower-cased status.
def make_status_filter(status: str) -> Callable[[object], bool]:
    """Closure: return a function that tells whether a record has this status."""
    raise NotImplementedError("TODO 5a")


# TODO 2a: open the file with path.open(newline="", encoding="utf-8")
#   inside a with block, and return list(csv.DictReader(f)).
def read_csv(path: Path) -> list[dict]:
    """Read a CSV file with a header row into a list of dicts (all values are text)."""
    raise NotImplementedError("TODO 2a")


# TODO 2b: return json.loads(path.read_text(encoding="utf-8")).
def read_json(path: Path) -> list[dict]:
    """Read a JSON file holding a list of objects."""
    raise NotImplementedError("TODO 2b")


# TODO 3: turn path into a Path; raise FileNotFoundError if it does not exist;
#   call read_csv for ".csv", read_json for ".json" (use path.suffix);
#   otherwise raise ValueError(f"unsupported file type: {path.suffix}").
@timed
def read_rows(path: Path | str) -> list[dict]:
    """Read rows from a .csv or .json file, choosing the reader by the file's suffix."""
    raise NotImplementedError("TODO 3")


def load_records(path: Path | str) -> tuple[list, list[str]]:
    """Read a data file and turn its rows into records (good ones) and messages (bad ones)."""
    return models.load_all(read_rows(path))


# TODO 4: make the folder (out.parent.mkdir(parents=True, exist_ok=True)),
#   build the summary dict below, write it with json.dumps(summary, indent=2),
#   and return the Path.
def write_summary(records: list, errors: list[str], out_path: Path | str) -> Path:
    """Write a JSON summary of the load, creating the folder if needed. Return the path."""
    out = Path(out_path)
    summary = {
        "records": len(records),
        "rejected": len(errors),
        "by_status": models.count_by_status(records),
        "needs_attention": models.needs_attention(records),
        "total": models.total_value(records),
        "errors": errors,
    }
    raise NotImplementedError("TODO 4")
