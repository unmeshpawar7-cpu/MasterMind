# who gets a notice, and which one
CLOSED = "resolved"
FIRST_NOTICE_DAYS = 14
LEVELS = [(90, 3), (60, 2), (14, 1)]  # (from day, level), checked in order


def age(row, today):
    return (today - row["opened_on"]).days


def level(days):
    for start, lvl in LEVELS:
        if days >= start:
            return lvl
    return 0


def due(rows, today):
    out = []
    for r in rows:
        d = age(r, today)
        if r["status"] != CLOSED and d >= FIRST_NOTICE_DAYS:
            out.append((r, level(d)))
    return out
