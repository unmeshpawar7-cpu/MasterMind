"""Numbers for the dashboards.

Every figure is counted from one read of the tickets in the caller's scope (app.api.ticket_facts.fetch) and comes
with `query`: the ticket-list parameters that show exactly the tickets it counts. A figure whose filters
contradict each other counts 0 and has no query (no single list can show it).

Scope: requesters count only the tickets they reported; viewers and up count every ticket.
Period: the date range picks tickets by the day they were created (server time zone). The previous period is the
same number of days just before it. Trends over time (created vs resolved, backlog) and sparklines use the
filters but place each ticket by its own dates. "My work" ignores the dashboard filters: it is your queue now.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from statistics import mean, median

from sqlalchemy import select
from sqlalchemy.engine import Engine

from app.api import permissions, sla
from app.api.errors import AppError
from app.api.repositories import activity as activity_repo
from app.api.repositories import categories as categories_repo
from app.api.repositories import tickets as tickets_repo
from app.api.repositories import users as users_repo
from app.api.repositories.tickets import OPEN_STATUSES
from app.api.security import has_role
from app.api.ticket_facts import EARLIEST, FIRST_RESPONSE, Context, Counter, day_end, day_start, fetch, to_ticket_query
from app.schema import PRIORITIES, ROLE_NAMES, STATUSES, tickets, users

RANGE_DAYS = {"today": 1, "7d": 7, "30d": 30, "90d": 90}
MAX_DAYS = 731
RECENT_ACTIVITY = 10
DAILY_UP_TO = 14          # longer periods chart by week, so one busy day does not flatten the rest
MAINTENANCE = ("seeded",)   # data clean-ups by the system: kept in each ticket's history, not shown as recent activity
WEEKS = 8
SPARK_DAYS = 7
TOP_CUSTOMERS = 5
DONE = "resolved,closed"
# Age of an unresolved ticket in days since opened_on. The app refuses future dates, but the v1 course API and the
# pipeline still accept them, so they get their own bucket, listed only when it holds tickets.
FUTURE_BUCKET = "Opened date in the future"
AGE_BUCKETS = ((FUTURE_BUCKET, None, -1), ("0-2 days", 0, 2), ("3-7 days", 3, 7), ("8-30 days", 8, 30),
               ("Over 30 days", 31, None))


@dataclass
class DashboardFilters:
    """The dashboard's filters, as they appear in its URL."""
    range: str = "all"                 # all, today, 7d, 30d, 90d or custom
    start: date | None = None          # custom range only
    end: date | None = None
    status: str | None = None
    priority: str | None = None
    category_id: str | None = None     # an id or "none"
    assignee: str | None = None        # me, none or an id
    customer_id: int | None = None

    def params(self) -> dict[str, str]:
        """The filters (not the date range) as ticket-list parameters."""
        values = {"status": self.status, "priority": self.priority, "category_id": self.category_id,
                  "assignee": self.assignee, "customer_id": self.customer_id}
        return {k: str(v) for k, v in values.items() if v not in (None, "")}

    def echo(self, period: dict) -> dict:
        return {"range": self.range, "from": period["from"], "to": period["to"], **self.params()}


def resolve_period(f: DashboardFilters, today: date, earliest: date | None) -> dict:
    """The days the range covers, and the same number of days just before (none for "all")."""
    if f.range in RANGE_DAYS:
        start, end = today - timedelta(days=RANGE_DAYS[f.range] - 1), today
    elif f.range == "custom":
        if not f.start or not f.end:
            raise AppError(422, "A custom range needs both from and to")
        if f.start > f.end:
            raise AppError(422, "The range must start on or before the day it ends")
        if f.end > today:
            raise AppError(422, "The range cannot end after today")
        if f.start < EARLIEST:
            raise AppError(422, f"The range cannot start before {EARLIEST.year}")
        start, end = f.start, f.end
    else:   # all time: every ticket counts; the time charts cover at most the last MAX_DAYS days
        start, end = max(min(earliest or today, today), today - timedelta(days=MAX_DAYS - 1)), today
    days = (end - start).days + 1
    if days > MAX_DAYS:
        raise AppError(422, f"Choose a range of at most {MAX_DAYS} days")
    previous = None if f.range == "all" else (start - timedelta(days=days), start - timedelta(days=1))
    return {"range": f.range, "from": start, "to": end, "days": days,
            "previous_from": previous[0] if previous else None, "previous_to": previous[1] if previous else None,
            "unit": "day" if days <= DAILY_UP_TO else "week"}


def created_between(start: date, end: date) -> dict[str, str]:
    return {"created_from": start.isoformat(), "created_to": end.isoformat()}


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def buckets(period: dict) -> list[tuple[date, date]]:
    """The period cut into days, or into weeks (Monday to Sunday, clipped to the period) when it is long."""
    start, end = period["from"], period["to"]
    if period["unit"] == "day":
        return [(start + timedelta(days=n),) * 2 for n in range(period["days"])]
    out, first = [], week_start(start)
    while first <= end:
        out.append((max(first, start), min(first + timedelta(days=6), end)))
        first += timedelta(weeks=1)
    return out


def kpi_definitions(agent: bool) -> list[tuple[str, dict, str | None]]:
    """(key, the tickets it counts, which way is better)."""
    return [
        ("total", {}, None),
        ("new", {"status": "new"}, "down"),
        ("in_progress", {"status": "in_progress"}, None),
        ("pending", {"status": "pending"}, "down"),
        ("resolved", {"status": "resolved"}, "up"),
        ("closed", {"status": "closed"}, "up"),
        ("high_unresolved", {"priority": "high,critical", "open_only": "true"}, "down"),
        ("assigned_to_me", {"assignee": "me", "open_only": "true"}, None) if agent
        else ("waiting_for_agent", {"assignee": "none", "open_only": "true"}, "down"),
    ]


def my_work_definitions(agent: bool) -> list[tuple[str, dict]]:
    if agent:
        return [("assigned", {"assignee": "me", "open_only": "true"}), ("overdue", {"assignee": "me", "sla": "breached"}),
                ("waiting_on_me", {"waiting_on_me": "true"})]
    return [("reported", {"mine": "true", "open_only": "true"}), ("overdue", {"mine": "true", "sla": "breached"}),
            ("waiting_on_me", {"waiting_on_me": "true"})]


class DashboardService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def _read(self, conn, user: dict, now: datetime) -> tuple[list, Context, int | None]:
        mine = None if permissions.sees_everything(user) else user["user_id"]
        ctx = Context(user["user_id"], has_role(user, "clerk"), now, sla.load_targets(conn))
        facts = fetch(conn, [] if mine is None else [tickets.c.reporter_id == mine])
        return facts, ctx, mine

    @staticmethod
    def _counter(facts, filters: DashboardFilters, ctx: Context, today: date) -> tuple[Counter, dict]:
        period = resolve_period(filters, today, min((f.created_day for f in facts), default=None))
        in_period = {} if filters.range == "all" else created_between(period["from"], period["to"])
        return Counter(facts, filters.params(), in_period, ctx), period

    # ------------------------------------------------------------ call 1: counts, SLA, my work, activity

    def summary(self, user: dict, filters: DashboardFilters | None = None, today: date | None = None,
                now: datetime | None = None) -> dict:
        filters = filters or DashboardFilters()
        today, now = today or date.today(), now or datetime.now(timezone.utc)
        with self.engine.connect() as conn:
            facts, ctx, mine = self._read(conn, user, now)
            counter, period = self._counter(facts, filters, ctx, today)
            sql_filters = tickets_repo.simple_conditions(to_ticket_query(filters.params(), user["user_id"])[0])
            window = {} if filters.range == "all" else {"since": day_start(period["from"]),
                                                        "until": day_end(period["to"])}
            recent, _ = activity_repo.recent(conn, limit=RECENT_ACTIVITY, reporter_id=mine, skip_actions=MAINTENANCE,
                                             ticket_where=tuple(sql_filters), **window)
            current = tickets_repo.by_ids(conn, sorted({r["ticket_id"] for r in recent}))
            categories = categories_repo.list_all(conn, include_inactive=False)
            agents = users_repo.assignable(conn)
            me = conn.execute(select(users.c.user_id, users.c.username, users.c.full_name, users.c.email,
                                     users.c.role).where(users.c.user_id == user["user_id"])).mappings().one()

        spark_days = [period["to"] - timedelta(days=n) for n in range(SPARK_DAYS - 1, -1, -1)]
        kpis = []
        for key, extra, better in kpi_definitions(ctx.agent):
            now_count = counter.count(extra)
            before = (counter.count({**extra, **created_between(period["previous_from"], period["previous_to"])},
                                    in_range=False) if period["previous_from"] else None)
            kpis.append({"key": key, **now_count, "better": better,
                         "previous": before["value"] if before else None,
                         "previous_query": before["query"] if before else None,
                         "spark": [{"day": d, **counter.count({**extra, **created_between(d, d)}, in_range=False)}
                                   for d in spark_days]})
        by_status = {s: counter.count({"status": s}) for s in STATUSES}
        by_priority = {p: counter.count({"priority": p}) for p in PRIORITIES}
        everything = Counter(facts, {}, {}, ctx)
        return {
            "scope": "all" if mine is None else "mine",
            "filters": filters.echo(period),
            "period": period,
            "generated_at": now,
            "me": dict(me),
            "counts": {"total": counter.count({})["value"],
                       "open": counter.count({"open_only": "true"})["value"],
                       "high_priority_open": counter.count({"priority": "high,critical", "open_only": "true"})["value"],
                       "assigned_to_me": counter.count({"assignee": "me", "open_only": "true"})["value"],
                       "unassigned_open": counter.count({"assignee": "none", "open_only": "true"})["value"]},
            "by_status": {s: c["value"] for s, c in by_status.items()},
            "by_priority": {p: c["value"] for p, c in by_priority.items()},
            "kpis": kpis,
            "status_chart": [{"key": s, **c} for s, c in by_status.items()],
            "priority_chart": [{"key": p, **c} for p, c in by_priority.items()],
            "sla": {"targets": ctx.targets, "at_risk_share": sla.AT_RISK_SHARE,
                    "states": [{"key": state, **counter.count({"sla": state})} for state in sla.STATES]},
            "my_work": {"role": "agent" if ctx.agent else "reporter",
                        "items": [{"key": key, **everything.count(extra)}
                                  for key, extra in my_work_definitions(ctx.agent)]},
            "options": {"categories": [{"id": c["category_id"], "name": c["name"]} for c in categories],
                        "assignees": [{"id": a["user_id"], "name": a["full_name"]} for a in agents],
                        "customers": [{"id": i, "name": n} for i, n in
                                      sorted({(f.customer_id, f.customer) for f in facts}, key=lambda c: c[1].lower())]},
            "recent_activity": recent,
            "tickets": current,
        }

    # ------------------------------------------------------------ call 2: trends and breakdowns

    def analytics(self, user: dict, filters: DashboardFilters | None = None, today: date | None = None,
                  now: datetime | None = None) -> dict:
        filters = filters or DashboardFilters()
        today, now = today or date.today(), now or datetime.now(timezone.utc)
        with self.engine.connect() as conn:
            facts, ctx, mine = self._read(conn, user, now)
            counter, period = self._counter(facts, filters, ctx, today)
            names = dict(conn.execute(select(users.c.user_id, users.c.full_name)).all())
            category_names = {c["category_id"]: c["name"] for c in categories_repo.list_all(conn, include_inactive=True)}

        flow = [{"start": a, "end": b, "created": counter.count(created_between(a, b)),
                 "resolved": counter.count({"resolved_from": a.isoformat(), "resolved_to": b.isoformat()},
                                           in_range=False)} for a, b in buckets(period)]
        backlog_days = [end for _, end in buckets(period)]       # the last day of each day or week
        backlog = [{"day": d, **counter.count({"backlog_on": d.isoformat()}, in_range=False)} for d in backlog_days]

        unresolved = [f for f in counter.in_range if f.status in OPEN_STATUSES]
        people = {f.assignee_id for f in unresolved}
        workload = sorted(({"assignee_id": a, "name": names.get(a, "Unknown") if a else "Unassigned",
                            **counter.count({"assignee": str(a) if a else "none", "open_only": "true"})}
                           for a in people), key=lambda w: (-w["value"], w["assignee_id"] is None, w["name"]))

        volume: dict[tuple[int, str], int] = {}
        for f in counter.in_range:
            volume[(f.customer_id, f.customer)] = volume.get((f.customer_id, f.customer), 0) + 1
        top = sorted(volume, key=lambda c: (-volume[c], c[1].lower()))[:TOP_CUSTOMERS]
        top_customers = [{"customer_id": cid, "name": name, **counter.count({"customer_id": str(cid)})}
                         for cid, name in top]

        responded = [(f.first_response - f.created).total_seconds() for f in counter.in_range if f.first_response]
        first_response = {"buckets": [{"key": key, "label": label, **counter.count({"first_response": key})}
                                      for key, label, _, _ in FIRST_RESPONSE],
                          "responded": len(responded),
                          "median_seconds": round(median(max(0.0, s) for s in responded)) if responded else None}

        in_category = {f.category_id for f in counter.in_range}
        by_category = sorted(({"label": category_names.get(c, "Uncategorised") if c else "Uncategorised",
                               **counter.count({"category_id": str(c) if c else "none"})} for c in in_category),
                             key=lambda r: (-r["value"], r["label"]))

        ages = []
        for label, low, high in AGE_BUCKETS:   # days since opened: [low, high] -> opened between today-high, today-low
            extra = {"open_only": "true"}
            if high is not None:
                extra["opened_from"] = (today - timedelta(days=high)).isoformat()
            if low is not None:
                extra["opened_to"] = (today - timedelta(days=low)).isoformat()
            bucket = {"label": label, **counter.count(extra)}
            if bucket["value"] or label != FUTURE_BUCKET:
                ages.append(bucket)

        timed = [f for f in counter.in_range if f.first_done_at]
        seconds = [s for s in ((f.first_done_at - f.created).total_seconds() for f in timed) if s >= 0]
        done = counter.count({"status": DONE})
        imported = counter.count({"status": DONE, "resolved_in_app": "false"})
        in_app = counter.count({"resolved_in_app": "true"})

        first_week = week_start(today) - timedelta(weeks=WEEKS - 1)   # the 8 Monday-based UTC weeks (v2 1.0)
        weeks = {first_week + timedelta(weeks=n): {"created": 0, "resolved": 0} for n in range(WEEKS)}
        for f in counter.filtered:
            for key, moment in (("created", f.created), ("resolved", f.first_done_at)):
                week = weeks.get(week_start(moment.date())) if moment else None
                if week is not None:
                    week[key] += 1
        return {
            "scope": "all" if mine is None else "mine",
            "filters": filters.echo(period),
            "period": period,
            "flow": flow,
            "backlog_trend": backlog,
            "workload": workload,
            "first_response": first_response,
            "top_customers": top_customers,
            "weeks": [{"week_start": start, **counts} for start, counts in weeks.items()],
            "backlog_age": ages,
            "by_category": by_category,
            "resolution": {"resolved_tickets": in_app["value"],
                           "average_hours": round(mean(seconds) / 3600, 1) if seconds else None,
                           "median_hours": round(median(seconds) / 3600, 1) if seconds else None,
                           "average_seconds": round(mean(seconds)) if seconds else None,
                           "median_seconds": round(median(seconds)) if seconds else None,
                           "done_tickets": done["value"], "done_without_history": imported["value"],
                           "done_query": done["query"], "imported_query": imported["query"],
                           "timed_query": in_app["query"]},
        }

    # ------------------------------------------------------------ SLA targets and the admin overview

    def sla_targets(self) -> dict[str, float]:
        with self.engine.connect() as conn:
            return sla.load_targets(conn)

    def set_sla_targets(self, changes: dict[str, float]) -> dict[str, float]:
        with self.engine.begin() as conn:
            return sla.save_targets(conn, changes)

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
