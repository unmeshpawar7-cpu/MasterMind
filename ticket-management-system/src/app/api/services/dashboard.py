"""Numbers for the dashboards, counted in SQL with GROUP BY (Module 6)."""
from sqlalchemy.engine import Engine

from app.api import permissions
from app.api.repositories import activity as activity_repo
from app.api.repositories import categories as categories_repo
from app.api.repositories import tickets as tickets_repo
from app.api.repositories import users as users_repo
from app.api.repositories.tickets import OPEN_STATUSES
from app.schema import PRIORITIES, ROLE_NAMES, STATUSES, tickets

HIGH_PRIORITIES = ("high", "critical")
RECENT_ACTIVITY = 10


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
