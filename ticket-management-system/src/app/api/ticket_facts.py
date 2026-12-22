"""What the dashboard counts, and how every dashboard number turns into a ticket-list link that shows exactly it.

The ticket list's query parameters are the one vocabulary for both:
    status, priority          one value or several separated by commas ("high,critical")
    category_id               a category's id, or "none"
    assignee                  "me", "none" or a user's id
    customer_id, open_only, mine, q
    created_from, created_to  local dates (the server's time zone), inclusive
    opened_from, opened_to    the ticket's opened_on date, inclusive
    sla                       breached, at_risk or on_track (unresolved tickets only, see app.api.sla)
    waiting_on_me             support agents: assigned to me, new or in progress, and nobody has replied since
                              someone else last wrote; everyone else: reported by me and pending (waiting for me)
    resolved_from, resolved_to  resolved in the app on these local dates (resolved or closed now)
    backlog_on                unresolved at the end of that local day
    first_response            under_1h, 1_4h, 4_24h, over_24h or none: the first comment by anyone but the reporter
    resolved_in_app           true: moved to resolved or closed in the app at least once; false: never

The simple ones become SQL in the ticket list (repositories.tickets.simple_conditions); the others need a
ticket's history, so both the list and the dashboard decide them with matches() over the facts read by fetch().
The dashboard counts with matches() for every parameter, so its numbers and the list agree by construction.
"""
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.engine import Connection

from app.api import sla
from app.api.security import as_utc
from app.schema import PRIORITIES, STATUSES, customers, ticket_activity, ticket_comments, tickets

if TYPE_CHECKING:
    from app.api.repositories.tickets import TicketQuery

DONE = ("resolved", "closed")
UNRESOLVED = ("new", "in_progress", "pending")
FIRST_RESPONSE = (("under_1h", "Under 1 hour", 0, 3_600), ("1_4h", "1 to 4 hours", 3_600, 14_400),
                  ("4_24h", "4 to 24 hours", 14_400, 86_400), ("over_24h", "Over 24 hours", 86_400, None),
                  ("none", "No response yet", None, None))
COMPLEX = frozenset({"sla", "waiting_on_me", "resolved_from", "resolved_to", "backlog_on", "first_response",
                     "resolved_in_app"})
LIST_KEYS = frozenset({"status", "priority", "category_id", "assignee", "customer_id", "open_only", "mine", "q",
                       "created_from", "created_to", "opened_from", "opened_to"}) | COMPLEX


def local_day(moment: datetime) -> date:
    """The calendar day of a stored (UTC) time, in the server's time zone."""
    return as_utc(moment).astimezone().date()


def day_start(day: date) -> datetime:
    """Midnight at the start of a local day, as a UTC time."""
    return datetime.combine(day, time.min).astimezone().astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class Fact:
    ticket_id: str
    status: str
    priority: str
    category_id: int | None
    assignee_id: int | None
    reporter_id: int | None
    customer_id: int
    customer: str
    opened_on: date
    created: datetime                 # UTC
    created_day: date                 # local
    done_at: datetime | None          # resolved or closed now: when it happened (creation, for a ticket that arrived so)
    done_in_app: bool                 # ... and the history shows the move from unresolved
    done_day: date | None             # local day of done_at
    first_done_at: datetime | None    # the first move to resolved or closed, ever
    first_response: datetime | None   # the first comment by anyone but the reporter
    last_comment_by: int | None


@dataclass(frozen=True, slots=True)
class Context:
    user_id: int
    agent: bool                       # support agent or admin
    now: datetime                     # UTC
    targets: dict[str, float]         # SLA hours per priority


def fetch(conn: Connection, where: list | tuple = ()) -> list[Fact]:
    """Every ticket matching the SQL conditions, with what its history and comments say."""
    a, c = ticket_activity, ticket_comments
    into_done = and_(a.c.ticket_id == tickets.c.ticket_id, a.c.action == "status_changed", a.c.new_value.in_(DONE))
    resolved = (select(func.max(a.c.created_at))
                .where(into_done, or_(a.c.old_value.is_(None), a.c.old_value.notin_(DONE)))
                .correlate(tickets).scalar_subquery())
    first_done = select(func.min(a.c.created_at)).where(into_done).correlate(tickets).scalar_subquery()
    first_response = (select(func.min(c.c.created_at))
                      .where(c.c.ticket_id == tickets.c.ticket_id,
                             or_(tickets.c.reporter_id.is_(None), c.c.author_id != tickets.c.reporter_id))
                      .correlate(tickets).scalar_subquery())
    last_author = (select(c.c.author_id).where(c.c.ticket_id == tickets.c.ticket_id)
                   .order_by(c.c.created_at.desc(), c.c.comment_id.desc()).limit(1)
                   .correlate(tickets).scalar_subquery())
    query = (select(tickets.c.ticket_id, tickets.c.status, tickets.c.priority, tickets.c.category_id,
                    tickets.c.assignee_id, tickets.c.reporter_id, tickets.c.customer_id, customers.c.name,
                    tickets.c.opened_on, tickets.c.created_at, resolved, first_done, first_response, last_author)
             .select_from(tickets.join(customers, customers.c.customer_id == tickets.c.customer_id))
             .where(*where))
    facts = []
    for (ticket_id, status, priority, category_id, assignee_id, reporter_id, customer_id, customer, opened_on,
         created, resolved_at, first_done_at, responded, last_by) in conn.execute(query).all():
        created = as_utc(created)
        resolved_at = as_utc(resolved_at) if resolved_at else None
        first_done_at = as_utc(first_done_at) if first_done_at else None
        done = status in DONE
        facts.append(Fact(ticket_id, status, priority, category_id, assignee_id, reporter_id, customer_id, customer,
                          opened_on, created, local_day(created),
                          done_at=(resolved_at or first_done_at or created) if done else None,
                          done_in_app=done and resolved_at is not None,
                          done_day=local_day(resolved_at or first_done_at or created) if done else None,
                          first_done_at=first_done_at,
                          first_response=as_utc(responded) if responded else None, last_comment_by=last_by))
    return facts


# ---------------------------------------------------------------- the meaning of each parameter

def first_response_bucket(f: Fact) -> str:
    if f.first_response is None:
        return "none"
    seconds = max(0.0, (f.first_response - f.created).total_seconds())
    return next(key for key, _, low, high in FIRST_RESPONSE[:-1] if low <= seconds and (high is None or seconds < high))


def in_backlog(f: Fact, moment: datetime) -> bool:
    """Unresolved at that moment: created before it, and not yet resolved or closed (as far as the app knows)."""
    return f.created < moment and (f.done_at is None or f.done_at >= moment)


def waiting_on(f: Fact, ctx: Context) -> bool:
    if ctx.agent:
        return f.assignee_id == ctx.user_id and f.status in ("new", "in_progress") and f.last_comment_by != ctx.user_id
    return f.reporter_id == ctx.user_id and f.status == "pending"


@lru_cache(maxsize=4096)
def _day(text: str) -> date:
    return date.fromisoformat(text)


@lru_cache(maxsize=4096)
def _end_of_day(text: str) -> datetime:
    return day_start(date.fromisoformat(text) + timedelta(days=1))


@lru_cache(maxsize=256)
def _values(text: str) -> frozenset[str]:
    return frozenset(text.split(","))


def _in_set(value: str, allowed: str) -> bool:
    return value in _values(allowed)


def _assignee(f: Fact, value: str, ctx: Context) -> bool:
    if value == "none":
        return f.assignee_id is None
    return f.assignee_id == (ctx.user_id if value == "me" else int(value))


CHECKS = {
    "status": lambda f, v, ctx: _in_set(f.status, v),
    "priority": lambda f, v, ctx: _in_set(f.priority, v),
    "category_id": lambda f, v, ctx: f.category_id is None if v == "none" else f.category_id == int(v),
    "assignee": _assignee,
    "customer_id": lambda f, v, ctx: f.customer_id == int(v),
    "open_only": lambda f, v, ctx: v != "true" or f.status in UNRESOLVED,
    "mine": lambda f, v, ctx: v != "true" or f.reporter_id == ctx.user_id,
    "created_from": lambda f, v, ctx: f.created_day >= _day(v),
    "created_to": lambda f, v, ctx: f.created_day <= _day(v),
    "opened_from": lambda f, v, ctx: f.opened_on >= _day(v),
    "opened_to": lambda f, v, ctx: f.opened_on <= _day(v),
    "sla": lambda f, v, ctx: sla.state(f.status, f.priority, f.created, ctx.now, ctx.targets) == v,
    "waiting_on_me": lambda f, v, ctx: v != "true" or waiting_on(f, ctx),
    "resolved_from": lambda f, v, ctx: f.done_in_app and f.done_day >= _day(v),
    "resolved_to": lambda f, v, ctx: f.done_in_app and f.done_day <= _day(v),
    "backlog_on": lambda f, v, ctx: in_backlog(f, _end_of_day(v)),
    "first_response": lambda f, v, ctx: first_response_bucket(f) == v,
    "resolved_in_app": lambda f, v, ctx: (f.first_done_at is not None) == (v == "true"),
}


def matches(f: Fact, query: dict[str, str], ctx: Context) -> bool:
    return all(CHECKS[key](f, value, ctx) for key, value in query.items() if key != "q")


# ---------------------------------------------------------------- combining a filter with a widget's own condition

ORDER = {"status": STATUSES, "priority": PRIORITIES}
RANGES = (("created_from", "created_to"), ("opened_from", "opened_to"), ("resolved_from", "resolved_to"))
FROM_KEYS = {low for low, _ in RANGES}
TO_KEYS = {high for _, high in RANGES}


def merge(base: dict[str, str], extra: dict[str, str], user_id: int) -> tuple[dict | None, dict]:
    """The list query for 'base AND extra', and the part of it that narrows base.

    Two values for one parameter are combined when the list can say it with one (the common statuses or
    priorities, the overlap of two date ranges); when they contradict, nothing matches: (None, {})."""
    merged, narrowing = dict(base), {}
    for key, value in extra.items():
        old = merged.get(key)
        if old is None or old == value:
            new = value
        elif key in ORDER:
            common = set(old.split(",")) & set(value.split(","))
            if not common:
                return None, {}
            new = ",".join(v for v in ORDER[key] if v in common)
        elif key == "assignee":
            mine = {"me", str(user_id)}
            if not ({old, value} <= mine):
                return None, {}
            new = value
        elif key in FROM_KEYS:
            new = max(old, value)          # ISO dates compare as text
        elif key in TO_KEYS:
            new = min(old, value)
        else:
            return None, {}
        merged[key] = new
        if new != old:
            narrowing[key] = new
    for low, high in RANGES:
        if low in merged and high in merged and merged[low] > merged[high]:
            return None, {}
    return merged, narrowing


class Counter:
    """Counts the tickets behind one dashboard number and gives the list link that shows exactly them.

    in_range: the dashboard's filters including its date range (tickets created in the period);
    filtered: the same filters without the date range (for previous periods, sparklines, trends)."""

    def __init__(self, facts: list[Fact], filters: dict[str, str], period: dict[str, str], ctx: Context):
        self.ctx = ctx
        self.filters = filters
        self.in_range_query = {**filters, **period}
        self.filtered = [f for f in facts if matches(f, filters, ctx)]
        self.in_range = [f for f in self.filtered if matches(f, period, ctx)]

    def count(self, extra: dict[str, str], *, in_range: bool = True) -> dict:
        base = self.in_range_query if in_range else self.filters
        query, narrowing = merge(base, extra, self.ctx.user_id)
        if query is None:
            return {"value": 0, "query": None}
        pool = self.in_range if in_range else self.filtered
        return {"value": sum(1 for f in pool if matches(f, narrowing, self.ctx)), "query": query}


def to_ticket_query(params: dict[str, str], user_id: int, **paging) -> tuple["TicketQuery", dict[str, str]]:
    """Split list parameters into the SQL part (a TicketQuery) and the history-based part (for matches())."""
    from app.api.repositories.tickets import TicketQuery   # here: that module imports this one

    q = TicketQuery(**paging)
    q.q = params.get("q")
    q.status = params.get("status")
    q.priority = params.get("priority")
    q.open_only = params.get("open_only") == "true"
    category = params.get("category_id")
    q.category_none = category == "none"
    q.category_id = int(category) if category and category != "none" else None
    assignee = params.get("assignee")
    q.unassigned = assignee == "none"
    q.assignee_id = user_id if assignee == "me" else int(assignee) if assignee and assignee != "none" else None
    q.reporter_id = user_id if params.get("mine") == "true" else None
    q.customer_id = int(params["customer_id"]) if params.get("customer_id") else None
    for key in ("created_from", "created_to", "opened_from", "opened_to"):
        if params.get(key):
            setattr(q, key, date.fromisoformat(params[key]))
    return q, {k: v for k, v in params.items() if k in COMPLEX}
