# Module 3 | Ticket project
"""Domain model for the app's main record: Ticket triage."""
from dataclasses import dataclass
from datetime import date

VALID_STATUSES = {"new", "in_progress", "resolved"}
ATTENTION_STATUS = "new"


@dataclass
class Ticket:
    ticket_id: str
    customer: str
    estimate_hours: float
    opened_on: date
    status: str = "new"


def parse_record(raw: dict) -> Ticket:
    """Turn one row of text values into one Ticket. Raise ValueError if anything is wrong."""
    try:
        record_id = raw["ticket_id"].strip()
        customer = raw["customer"].strip()
        estimate_hours = float(raw["estimate_hours"])
        opened_on = date.fromisoformat(raw["opened_on"])
    except KeyError as err:
        raise ValueError(f"missing field {err} in {raw.get('ticket_id', '?')}") from err
    except ValueError as err:
        raise ValueError(f"bad value in {raw.get('ticket_id', '?')}: {err}") from err

    if estimate_hours < 0:
        raise ValueError(f"estimate_hours cannot be negative in {record_id}")

    status = raw.get("status", "new").strip().lower()
    if status not in VALID_STATUSES:
        raise ValueError(f"unknown status '{status}' in {record_id}")

    return Ticket(record_id, customer, estimate_hours, opened_on, status)


def load_all(rows: list[dict]) -> tuple[list[Ticket], list[str]]:
    """Parse every row. Keep the good records; collect an error message for each bad row."""
    records: list[Ticket] = []
    errors: list[str] = []
    for row in rows:
        try:
            records.append(parse_record(row))
        except ValueError as err:
            errors.append(str(err))
    return records, errors


def count_by_status(records: list[Ticket]) -> dict[str, int]:
    """How many records are in each status, for every valid status."""
    return {s: sum(1 for r in records if r.status == s) for s in sorted(VALID_STATUSES)}


def needs_attention(records: list[Ticket]) -> list[str]:
    """IDs of the records in the attention status."""
    return [r.ticket_id for r in records if r.status == ATTENTION_STATUS]


def total_value(records: list[Ticket]) -> float:
    """Sum of the estimate_hours field over all records, rounded to 2 decimals."""
    return round(sum(r.estimate_hours for r in records), 2)
