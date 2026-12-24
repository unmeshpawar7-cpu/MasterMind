"""Dashboards, SLA targets and the activity monitor."""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import Activity, Admin, Dashboards, SignedIn
from app.api.errors import AppError, responses
from app.api.limits import ID_DIGITS, MAX_ID, RecordId
from app.api.services.dashboard import DashboardFilters
from app.api.v2.pipeline_schemas import AnalyticsOut
from app.api.v2.routers.tickets import PRIORITY_LIST, STATUS_LIST
from app.api.v2.schemas import (ActivityOut, ActivityPage, AdminOverviewOut, DashboardOut, RecentTicket, SlaTargetsIn,
                                next_offset)

router = APIRouter(tags=["v2: dashboards and activity"])


def dashboard_filters(
        range_: Literal["all", "today", "7d", "30d", "90d", "custom"] = Query(
            "all", alias="range", description="Tickets created in this period: all time (default), today, the last "
                                              "7, 30 or 90 days including today, or custom (from and to)"),
        from_: date | None = Query(None, alias="from", description="First day of a custom range"),
        to: date | None = Query(None, description="Last day of a custom range (today at the latest)"),
        status: str | None = Query(None, pattern=STATUS_LIST),
        priority: str | None = Query(None, pattern=PRIORITY_LIST),
        category_id: str | None = Query(None, pattern=rf"^(none|{ID_DIGITS})$"),
        assignee: str | None = Query(None, pattern=rf"^(me|none|{ID_DIGITS})$"),
        customer_id: RecordId | None = None) -> DashboardFilters:
    return DashboardFilters(range_, from_, to, status, priority, category_id, assignee, customer_id)


Filters = Annotated[DashboardFilters, Depends(dashboard_filters)]


@router.get("/dashboard", response_model=DashboardOut, responses=responses(401, 422))
def dashboard(user: SignedIn, dashboards: Dashboards, filters: Filters) -> dict:
    """Counts with trends and sparklines, SLA states, your work and recent activity: all tickets for viewers and up,
    own tickets for requesters. Every number carries the ticket-list query that shows exactly what it counts."""
    summary = dashboards.summary(user, filters)
    summary["recent_activity"] = [ActivityOut.from_row(r) for r in summary["recent_activity"]]
    summary["tickets"] = {tid: RecentTicket.from_row(r) for tid, r in summary["tickets"].items()}
    return summary


@router.get("/dashboard/analytics", response_model=AnalyticsOut, responses=responses(401, 422))
def analytics(user: SignedIn, dashboards: Dashboards, filters: Filters) -> dict:
    """Created vs resolved, backlog trend, workload, first response, top customers, categories, ages and time to
    resolve, for the same scope and filters as the dashboard."""
    return dashboards.analytics(user, filters)


@router.get("/sla-targets", response_model=dict[str, float], responses=responses(401))
def sla_targets(user: SignedIn, dashboards: Dashboards) -> dict[str, float]:
    """Hours to resolve a ticket of each priority."""
    return dashboards.sla_targets()


@router.put("/sla-targets", response_model=dict[str, float], responses=responses(400, 401, 403))
def set_sla_targets(body: SlaTargetsIn, admin: Admin, dashboards: Dashboards) -> dict[str, float]:
    """Change some SLA targets (admins). Send only the priorities to change."""
    changes = body.changes()
    if not changes:
        raise AppError(400, "Send at least one target")
    return dashboards.set_sla_targets(changes)


@router.get("/admin/overview", response_model=AdminOverviewOut, responses=responses(401, 403))
def admin_overview(admin: Admin, dashboards: Dashboards) -> dict:
    """Users by role, open tickets per agent and tickets per category."""
    return dashboards.admin_overview()


@router.get("/activity", response_model=ActivityPage, responses=responses(401, 403))
def activity_feed(admin: Admin, activity: Activity,
                  ticket_id: str | None = Query(None, max_length=20),
                  actor_id: RecordId | None = None,
                  action: str | None = Query(None, max_length=30),
                  limit: int = Query(25, ge=1, le=100),
                  offset: int = Query(0, ge=0, le=MAX_ID)) -> ActivityPage:
    """Every change on every ticket, newest first (admins)."""
    rows, total = activity.recent(limit=limit, offset=offset, ticket_id=ticket_id, actor_id=actor_id,
                                  action=action)
    return ActivityPage(items=[ActivityOut.from_row(r) for r in rows], total=total, limit=limit, offset=offset,
                        next_offset=next_offset(offset, limit, total))
