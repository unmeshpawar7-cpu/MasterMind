"""The tickets summary (Module 23, tasks T5 and T6): counts per status, the total estimate_hours, and what needs attention.

Spec: docs/specs/summary.md. Reviewed against tests/acceptance/test_summary.py.
"""
from collections import Counter

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.api.security import require_role
from app.models import ATTENTION_STATUS

STATUSES = ('new', 'in_progress', 'resolved')
# Version 2 added two statuses that version 1 does not know: count them where version 1's reader expects
# them, so by_status always adds up to total (AC-2). See docs/specs/summary.md, Changes after review.
V1_BUCKET = {"pending": "in_progress", "closed": "resolved"}
router = APIRouter(tags=["summary"])


class Summary(BaseModel):
    total: int
    by_status: dict[str, int]
    total_estimate_hours: float
    attention: list[str]


@router.get("/api/v1/tickets/summary", response_model=Summary, dependencies=[Depends(require_role("viewer"))])
def summary(request: Request) -> Summary:
    """Counts per status (zeros included), the total estimate_hours, and the IDs that need attention."""
    rows = request.app.state.store.list()
    counts = Counter(V1_BUCKET.get(r["status"], r["status"]) for r in rows)
    return Summary(
        total=len(rows),
        by_status={s: counts.get(s, 0) for s in STATUSES},
        total_estimate_hours=round(sum(float(r["estimate_hours"]) for r in rows), 2),
        attention=sorted(r["ticket_id"] for r in rows if r["status"] == ATTENTION_STATUS),
    )
