import csv
from datetime import date

DATA = "data/tickets_db.csv"


def load(path=DATA):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["opened_on"] = date.fromisoformat(r["opened_on"])
        r["estimate_hours"] = float(r["estimate_hours"])
    return rows
