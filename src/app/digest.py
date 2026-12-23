# Module 5 | Day 3 | Gate 1 debugging and logging
"""Daily digest for the Ticket triage app: what needs a look today."""
from datetime import date


def group_by_status(records: list) -> dict[str, list[str]]:
    """The IDs of the records in each status."""
    groups: dict[str, list[str]] = {}
    for r in records:
        groups.setdefault(r.status, []).append(r.ticket_id)
    return groups


def top_n(records: list, n: int = 3) -> list[str]:
    """The IDs of the n records with the largest estimate_hours, largest first."""
    ranked = sorted(records, key=lambda r: r.estimate_hours, reverse=True)
    return [r.ticket_id for r in ranked[:max(0, n)]]


def days_from_today(record, today: date) -> int:
    """Days from today to the record's opened_on. Negative means it is in the past."""
    return (record.opened_on - today).days


def digest_lines(records: list, today: date) -> list[str]:
    """The digest as lines of text, ready to print."""
    lines = [f"{len(records)} records"]
    if not records:
        return lines
    for status, ids in sorted(group_by_status(records).items()):
        lines.append(f"{status}: {', '.join(ids)}")
    lines.append("largest estimate_hours: " + ", ".join(top_n(records)))
    earliest = min(records, key=lambda r: days_from_today(r, today))
    lines.append(f"earliest opened_on: {earliest.ticket_id} ({days_from_today(earliest, today)} days)")
    return lines
