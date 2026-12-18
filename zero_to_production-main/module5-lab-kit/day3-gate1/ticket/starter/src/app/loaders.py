"""Read the app's records from CSV or JSON files, and write a summary report."""
import csv
import json
import logging
import time
from functools import wraps
from pathlib import Path
from typing import Callable

from app import models

# TODO 4: create a logger for this module: logging.getLogger(__name__)


def timed(func: Callable) -> Callable:
    """Decorator: print how long the wrapped function took."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        print(f"{func.__name__} took {elapsed:.4f}s")
        return result
    return wrapper


def make_status_filter(status: str) -> Callable[[object], bool]:
    """Closure: return a function that tells whether a record has this status."""
    wanted = status.strip().lower()

    def has_status(record) -> bool:
        return record.status == wanted

    return has_status


def read_csv(path: Path) -> list[dict]:
    """Read a CSV file with a header row into a list of dicts (all values are text)."""
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_json(path: Path) -> list[dict]:
    """Read a JSON file holding a list of objects."""
    return json.loads(path.read_text(encoding="utf-8"))


@timed
def read_rows(path: Path | str) -> list[dict]:
    """Read rows from a .csv or .json file, choosing the reader by the file's suffix."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")
    if path.suffix == ".csv":
        return read_csv(path)
    if path.suffix == ".json":
        return read_json(path)
    raise ValueError(f"unsupported file type: {path.suffix}")


def load_records(path: Path | str) -> tuple[list, list[str]]:
    """Read a data file and turn its rows into records (good ones) and messages (bad ones)."""
    records, errors = models.load_all(read_rows(path))
    # TODO 4: log a WARNING "rejected row: <message>" for each message in errors
    # TODO 5: log an INFO line "<n> records loaded, <m> rejected from <path>"
    return records, errors


def write_summary(records: list, errors: list[str], out_path: Path | str) -> Path:
    """Write a JSON summary of the load, creating the folder if needed. Return the path."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        "records": len(records),
        "rejected": len(errors),
        "by_status": models.count_by_status(records),
        "needs_attention": models.needs_attention(records),
        "total": models.total_value(records),
        "errors": errors,
    }
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    # TODO 5: log an INFO line "summary written to <out>"
    return out
