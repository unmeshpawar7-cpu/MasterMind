# aging report - ops team, v1.4 (CR-24: 90+ split into 91-120 and 120+)
# The mail digest finds buckets by label (digest_mail.OVER_90), not by position.
import csv
from datetime import date

from app.aging import util

DATA = "data/tickets_db.csv"
BUCKETS = ["not yet", "0-30", "31-60", "61-90", "91-120", "120+"]


def load(path=DATA):
    if path in util.CACHE:
        return util.CACHE[path]
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["opened_on"] = util.parse_date(r["opened_on"])
            r["estimate_hours"] = float(r["estimate_hours"])
            rows.append(r)
    util.CACHE[path] = rows
    return rows


def bucket(days):
    if days < 0:
        return 0
    if days <= 30:
        return 1
    if days <= 60:
        return 2
    if days <= 90:
        return 3
    if days <= 120:
        return 4
    return 5


def build(rows=None, today=None):
    rows = load() if rows is None else rows
    today = today or date.today()
    counts = [0] * len(BUCKETS)
    totals = [0.0] * len(BUCKETS)
    ids = [[] for _ in BUCKETS]
    for r in rows:
        b = bucket((today - r["opened_on"]).days)
        counts[b] += 1
        totals[b] += r["estimate_hours"]
        ids[b].append(r["ticket_id"])
    return {"today": today, "labels": BUCKETS, "counts": counts, "totals": totals, "ids": ids}


def render_text(rep):
    out = ["Aging report for tickets as of " + rep["today"].isoformat(), ""]
    for i in range(len(rep["labels"])):
        out.append("%-8s %4d  %s" % (rep["labels"][i], rep["counts"][i], util.money(rep["totals"][i])))
    out.append("%-8s %4d  %s" % ("total", sum(rep["counts"]), util.money(sum(rep["totals"]))))
    return "\n".join(out) + "\n"


def render_csv(rep):
    head = ",".join(["as_of"] + rep["labels"])
    row = ",".join([rep["today"].isoformat()] + [str(c) for c in rep["counts"]])
    return head + "\n" + row + "\n"
