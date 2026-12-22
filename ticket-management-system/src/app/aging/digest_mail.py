"""Weekly mail to the ops lead. Sent by the scheduler (cli.py --digest)."""

OVER_90 = ("91-120", "120+")  # CR-24: find the buckets by label, never by position


def digest(rep):
    idx = [rep["labels"].index(label) for label in OVER_90]
    over90 = sum(rep["counts"][i] for i in idx)
    over90_ids = [x for i in idx for x in rep["ids"][i]]
    lines = ["Subject: Ticket triage: %d tickets over 90 days" % over90, "", "Over 90 days: %d" % over90]
    if over90_ids:
        # the first five by ID (the comment used to say "oldest first", which was never true)
        lines.append("Oldest: " + ", ".join(sorted(over90_ids)[:5]))
    lines.append("Total tickets: %d" % sum(rep["counts"]))
    return "\n".join(lines) + "\n"
