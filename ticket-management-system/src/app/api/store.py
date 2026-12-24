"""Where the API keeps its tickets for now: in memory, loaded from the Module 6 data file.

Module 15 replaces this with a repository on the database; the API code will not need to change,
because it only uses these five methods.
"""
import csv
from datetime import date
from pathlib import Path

DATA_FILE = Path("data/tickets_db.csv")
ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"


class Store:
    def __init__(self, rows: list[dict] | None = None):
        self._rows = {r[ID]: dict(r) for r in rows or []}

    @classmethod
    def from_csv(cls, path: Path | str = DATA_FILE) -> "Store":
        with open(path, newline="", encoding="utf-8") as f:
            rows = [{ID: r[ID], PARTY: r[PARTY], NUM: float(float(r[NUM])),
                     DATE: date.fromisoformat(r[DATE]), "status": r["status"]} for r in csv.DictReader(f)]
        return cls(rows)

    def list(self, status: str | None = None) -> list[dict]:
        """Every row (or only one status), sorted by ID."""
        rows = [r for r in self._rows.values() if status is None or r["status"] == status]
        return sorted(rows, key=lambda r: r[ID])

    def get(self, key: str) -> dict | None:
        return self._rows.get(key)

    def add(self, row: dict, actor_id: int | None = None) -> dict:
        """Add a new row; KeyError if the ID already exists. (Only the database keeps a history with actor_id.)"""
        if row[ID] in self._rows:
            raise KeyError(row[ID])
        self._rows[row[ID]] = dict(row)
        return self._rows[row[ID]]

    def update(self, key: str, changes: dict, actor_id: int | None = None) -> dict | None:
        """Change some fields of one row; None if the ID doesn't exist."""
        if key not in self._rows:
            return None
        self._rows[key].update(changes)
        return self._rows[key]
