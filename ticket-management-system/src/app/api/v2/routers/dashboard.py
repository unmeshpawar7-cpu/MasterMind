"""Dashboards and the activity monitor."""
from fastapi import APIRouter, Query

from app.api.deps import Activity, Admin, Dashboards, SignedIn
from app.api.errors import responses
from app.api.v2.pipeline_schemas import AnalyticsOut
from app.api.v2.schemas import ActivityOut, ActivityPage, AdminOverviewOut, DashboardOut, next_offset

router = APIRouter(tags=["v2: dashboards and activity"])


@router.get("/dashboard", response_model=DashboardOut, responses=responses(401))
def dashboard(user: SignedIn, dashboards: Dashboards) -> dict:
    """Ticket counts and recent activity: all tickets for viewers and up, own tickets for requesters."""
    summary = dashboards.summary(user)
    summary["recent_activity"] = [ActivityOut.from_row(r) for r in summary["recent_activity"]]
    return summary


@router.get("/dashboard/analytics", response_model=AnalyticsOut, responses=responses(401))
def analytics(user: SignedIn, dashboards: Dashboards) -> dict:
    """Tickets created and resolved per week, open backlog by age, tickets per category and time to resolve.
    Same scope as the dashboard: all tickets for viewers and up, own tickets for requesters."""
    return dashboards.analytics(user)


@router.get("/admin/overview", response_model=AdminOverviewOut, responses=responses(401, 403))
def admin_overview(admin: Admin, dashboards: Dashboards) -> dict:
    """Users by role, open tickets per agent and tickets per category."""
    return dashboards.admin_overview()


@router.get("/activity", response_model=ActivityPage, responses=responses(401, 403))
def activity_feed(admin: Admin, activity: Activity,
                  ticket_id: str | None = Query(None, max_length=20),
                  actor_id: int | None = None,
                  action: str | None = Query(None, max_length=30),
                  limit: int = Query(25, ge=1, le=100),
                  offset: int = Query(0, ge=0)) -> ActivityPage:
    """Every change on every ticket, newest first (admins)."""
    rows, total = activity.recent(limit=limit, offset=offset, ticket_id=ticket_id, actor_id=actor_id,
                                  action=action)
    return ActivityPage(items=[ActivityOut.from_row(r) for r in rows], total=total, limit=limit, offset=offset,
                        next_offset=next_offset(offset, limit, total))
