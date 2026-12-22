from pathlib import Path

from app.notices import letters, rules, store

NO_CONTACT = Path("config/no_contact.txt")  # CR-31: one name per line; missing file = nobody


def no_contact():
    """Names that must not get notices, compared without capitals or surrounding spaces."""
    if not NO_CONTACT.exists():
        return set()
    lines = NO_CONTACT.read_text(encoding="utf-8").splitlines()
    return {line.strip().lower() for line in lines if line.strip()}


def run(today, rows=None):
    rows = store.load() if rows is None else rows
    notices = []
    skip = no_contact()
    for row, lvl in rules.due(rows, today):
        if row["customer"].strip().lower() in skip:
            continue
        notices.append({"id": row["ticket_id"], "party": row["customer"], "level": lvl,
                        "text": letters.render(row, lvl, today)})
    return sorted(notices, key=lambda n: n["id"])


def summary(notices):
    counts = [0, 0, 0]
    for n in notices:
        counts[n["level"] - 1] += 1
    return "Reminders: %d, second: %d, final: %d (total %d)" % (counts[0], counts[1], counts[2], len(notices))


def write_outbox(notices, folder="outbox"):
    p = Path(folder)
    p.mkdir(exist_ok=True)
    for n in notices:
        (p / f"{n['id']}-L{n['level']}.txt").write_text(n["text"], encoding="utf-8")
    return len(notices)
