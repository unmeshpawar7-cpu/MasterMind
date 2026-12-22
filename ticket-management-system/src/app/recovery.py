"""Checking a restore (Module 29): is the restored database the same as the one we backed up?

A backup you have never restored is a hope, not a backup. tools/backup.py takes a backup with pg_dump,
restores it into a second database, and asks each database for every table's row count and checksum
(an md5 of all its rows). compare() decides whether the restore is good.
"""
from datetime import datetime


def rpo_minutes(backups: list[datetime], incident: datetime) -> float:
    """Data lost if we restore the last backup taken before the incident (the recovery point), in minutes."""
    before = [b for b in backups if b <= incident]
    if not before:
        raise ValueError("no backup before the incident")
    return round((incident - max(before)).total_seconds() / 60, 1)


def compare(source: dict[str, tuple[int, str]], restored: dict[str, tuple[int, str]]) -> list[str]:
    """Problems with a restore; an empty list means it is good. Each dict maps table -> (row count, checksum)."""
    problems = []
    for table in sorted(source):
        if table not in restored:
            problems.append(f"{table}: missing")
        elif source[table][0] != restored[table][0]:
            problems.append(f"{table}: {source[table][0]} rows, restored {restored[table][0]}")
        elif source[table][1] != restored[table][1]:
            problems.append(f"{table}: rows differ")
    problems += [f"{table}: not in the source" for table in sorted(set(restored) - set(source))]
    return problems
