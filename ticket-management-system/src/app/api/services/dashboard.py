"""Numbers for the dashboards, counted in SQL with GROUP BY (Module 6)."""
from datetime import date, timedelta
from statistics import mean, median

from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from app.api import permissions
from app.api.security import as_utc
from app.api.repositories import activity as activity_repo
from app.api.repositories import categories as categories_repo
from app.api.repositories import tickets as tickets_repo
from app.api.repositories import users as users_repo
from app.api.repositories.tickets import OPEN_STATUSES
from app.schema import PRIORITIES, ROLE_NAMES, STATUSES, categories, ticket_activity, tickets

HIGH_PRIORITIES = ("high", "critical")
RECENT_ACTIVITY = 10
WEEKS = 8
DONE_STATUSES = ("resolved", "closed")
# Age of an open ticket in days since opened_on; course data also holds opened_on dates still to come.
AGE_BUCKETS = (("Opens later", None, -1), ("0-2 days", 0, 2), ("3-7 days", 3, 7), ("8-30 days", 8, 30),
               ("Over 30 days", 31, None))


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def age_label(days: int) -> str:
    for label, low, high in AGE_BUCKETS:
        if (low is None or days >= low) and (high is None or days <= high):
            return label
    raise ValueError(days)


class DashboardService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def summary(self, user: dict) -> dict:
        """Ticket counts and recent activity: every ticket for viewers and up, own tickets for users."""
        mine = None if permissions.sees_everything(user) else user["user_id"]
        scope = [] if mine is None else [tickets.c.reporter_id == mine]
        is_open = tickets.c.status.in_(OPEN_STATUSES)
        with self.engine.connect() as conn:
            by_status = tickets_repo.count_by(conn, "status", mine)
            by_priority = tickets_repo.count_by(conn, "priority", mine)
            counts = {
                "total": sum(by_status.values()),
                "open": sum(by_status.get(s, 0) for s in OPEN_STATUSES),
                "high_priority_open": tickets_repo.count_where(
                    conn, is_open, tickets.c.priority.in_(HIGH_PRIORITIES), *scope),
                "assigned_to_me": tickets_repo.count_where(conn, is_open, tickets.c.assignee_id == user["user_id"]),
                "unassigned_open": tickets_repo.count_where(conn, is_open, tickets.c.assignee_id.is_(None), *scope),
            }
            recent, _ = activity_repo.recent(conn, limit=RECENT_ACTIVITY, reporter_id=mine)
        return {
            "scope": "all" if mine is None else "mine",
            "counts": counts,
            "by_status": {s: by_status.get(s, 0) for s in STATUSES},
            "by_priority": {p: by_priority.get(p, 0) for p in PRIORITIES},
            "recent_activity": recent,
        }

    def analytics(self, user: dict, today: date | None = None) -> dict:
        """Trends from the tickets and their history; requesters see only their own tickets."""
        today = today or date.today()
        first_week = week_start(today) - timedelta(weeks=WEEKS - 1)
        mine = None if permissions.sees_everything(user) else user["user_id"]
        scope = [] if mine is None else [tickets.c.reporter_id == mine]
        resolved_at = func.min(ticket_activity.c.created_at).label("resolved_at")
        first_resolution = (select(ticket_activity.c.ticket_id, resolved_at)
                            .where(ticket_activity.c.action == "status_changed",
                                   ticket_activity.c.new_value.in_(DONE_STATUSES))
                            .group_by(ticket_activity.c.ticket_id).subquery())
        with self.engine.connect() as conn:
            created = conn.execute(select(tickets.c.created_at).where(*scope)).scalars().all()
            resolutions = conn.execute(
                select(tickets.c.created_at, first_resolution.c.resolved_at)
                .select_from(tickets.join(first_resolution, first_resolution.c.ticket_id == tickets.c.ticket_id))
                .where(*scope)).all()
            opened = conn.execute(select(tickets.c.opened_on)
                                  .where(tickets.c.status.in_(OPEN_STATUSES), *scope)).scalars().all()
            per_category = conn.execute(
                select(func.coalesce(categories.c.name, "Uncategorised").label("label"), func.count().label("value"))
                .select_from(tickets.outerjoin(categories, categories.c.category_id == tickets.c.category_id))
                .where(*scope).group_by(categories.c.name).order_by(func.count().desc())).mappings().all()

        weeks = {first_week + timedelta(weeks=n): {"created": 0, "resolved": 0} for n in range(WEEKS)}
        for stamp in created:
            week = weeks.get(week_start(as_utc(stamp).date()))
            if week is not None:
                week["created"] += 1
        hours = []
        for created_at, done_at in resolutions:
            done_week = weeks.get(week_start(as_utc(done_at).date()))
            if done_week is not None:
                done_week["resolved"] += 1
            if as_utc(done_at) >= as_utc(created_at):
                hours.append((as_utc(done_at) - as_utc(created_at)).total_seconds() / 3600)
        ages = {label: 0 for label, _, _ in AGE_BUCKETS}
        for day in opened:
            ages[age_label((today - day).days)] += 1
        return {
            "scope": "all" if mine is None else "mine",
            "weeks": [{"week_start": start, **counts} for start, counts in weeks.items()],
            "backlog_age": [{"label": label, "value": n} for label, n in ages.items()],
            "by_category": [dict(r) for r in per_category],
            "resolution": {"resolved_tickets": len(hours),
                           "average_hours": round(mean(hours), 1) if hours else None,
                           "median_hours": round(median(hours), 1) if hours else None},
        }

    def admin_overview(self) -> dict:
        """People, workload and categories, for the admin dashboard."""
        with self.engine.connect() as conn:
            role_rows = users_repo.count_by_role(conn)
            workload = users_repo.workload(conn, OPEN_STATUSES)
            by_category = categories_repo.tickets_by_category(conn)
        by_role = {r: 0 for r in ROLE_NAMES}
        active = inactive = 0
        for row in role_rows:
            by_role[row["role"]] = by_role.get(row["role"], 0) + row["n"]
            if row["is_active"]:
                active += row["n"]
            else:
                inactive += row["n"]
        return {"users": {"by_role": by_role, "active": active, "inactive": inactive},
                "workload": workload, "by_category": by_category}
