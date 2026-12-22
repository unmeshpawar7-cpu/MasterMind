"""Sample history: about 200 realistic tickets over the last 90 days, so every dashboard chart has something to show.

Run it with  uv run python -m app.seed --history  (after the normal seed). It only ever adds: new tickets
(T-1000 upwards) with their comments and history, and customers it needs. It is skipped when it has run before.

Every date is valid: created in the past, opened on the day it was created, and each later event (assignment,
first reply, status changes, closing) after the one before and before now. Resolution times follow the SLA
target of each priority, so most tickets are resolved in time and some are late. Deterministic for a given day.
"""
import math
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, insert, select
from sqlalchemy.engine import Connection

from app.api import sla
from app.api.repositories import tickets as tickets_repo
from app.api.repositories.customers import ensure_customer
from app.schema import categories, ticket_activity, ticket_comments, tickets, users

MARKER = "sample history"
TARGET_TOTAL = 200
DAYS = 90
PRIORITY_WEIGHTS = {"low": 25, "medium": 40, "high": 25, "critical": 10}
FIRST_REPLY_HOURS = {"critical": 0.4, "high": 1.5, "medium": 4.0, "low": 10.0}   # mean time to the first reply
CUSTOMERS = ["Contoso Ltd", "Fabrikam", "Tailspin Toys", "Adventure Works", "Litware Inc", "Proseware",
             "Wide World Importers", "Blue Yonder Airlines"]
ISSUES = [
    ("Laptop will not power on", "Hardware", "The laptop shows no lights after charging overnight."),
    ("Email does not sync on mobile", "Software", "New messages appear on the desktop but not on the phone."),
    ("VPN disconnects every few minutes", "Network", "Remote staff lose the VPN connection every few minutes."),
    ("Password reset link has expired", "Access & Accounts", "The reset email arrives after the link expired."),
    ("Invoice shows the wrong amount", "Billing", "Last month's invoice includes a cancelled service."),
    ("Printer queue is stuck", "Hardware", "Jobs to the second-floor printer never print."),
    ("Shared drive is read-only", "Access & Accounts", "The team folder became read-only after maintenance."),
    ("Checkout page returns an error", "Software", "Customers see an error at the last step of checkout."),
    ("Wi-Fi drops in the meeting rooms", "Network", "Video calls freeze when the Wi-Fi drops."),
    ("Request for a new software licence", "General", "A new starter needs a licence for the design tool."),
    ("Monitor flickers after docking", "Hardware", "The external monitor flickers when the laptop is docked."),
    ("Cannot open attachments in the CRM", "Software", "PDF attachments fail to open with a blank page."),
    ("Account locked after holiday", "Access & Accounts", "Too many old-password attempts locked the account."),
    ("Duplicate charge on the card", "Billing", "The monthly plan was charged twice this month."),
    ("Slow file transfers to the data centre", "Network", "Copies to the data centre run at a tenth of normal speed."),
    ("Calendar invites show the wrong time zone", "Software", "Invites from partners appear an hour off."),
    ("New starter needs a laptop", "General", "A laptop and accounts are needed for Monday."),
    ("Refund not received", "Billing", "The refund promised two weeks ago has not arrived."),
]
AGENT_REPLIES = ["Thanks for reporting this. I am looking into it now.",
                 "I have reproduced the problem and am working on a fix.",
                 "Could you send a screenshot of the error, please?"]
REQUESTER_REPLIES = ["Thanks, it is still happening this morning.", "Here is the screenshot you asked for.",
                     "Any news on this? It is blocking the team."]


def has_run(conn: Connection) -> bool:
    return conn.execute(select(func.count()).select_from(ticket_activity).where(
        ticket_activity.c.action == "seeded", ticket_activity.c.new_value == MARKER)).scalar_one() > 0


def add_sample_history(conn: Connection, now: datetime | None = None, total: int = TARGET_TOTAL) -> int:
    """Add tickets until the database holds about `total`; returns how many were added (0 when already done)."""
    now = now or datetime.now(timezone.utc)
    if has_run(conn):
        return 0
    people = conn.execute(select(users.c.user_id, users.c.username, users.c.role)
                          .where(users.c.is_active.is_(True))).mappings().all()
    agents = [p for p in people if p["role"] in ("clerk", "admin")]
    reporters = [p for p in people if p["role"] == "user"] or agents
    if not agents:
        return 0
    category_ids = dict(conn.execute(select(categories.c.name, categories.c.category_id)
                                     .where(categories.c.is_active.is_(True))).all())
    targets = sla.load_targets(conn)
    existing = conn.execute(select(func.count()).select_from(tickets)).scalar_one()
    known = sorted(conn.execute(select(func.distinct(tickets.c.customer_id))).scalars())
    customer_ids = known + [ensure_customer(conn, name) for name in CUSTOMERS]
    rng = random.Random(now.date().toordinal())

    def activity(ticket_id, actor, action, at, field=None, old=None, new=None):
        conn.execute(insert(ticket_activity).values(ticket_id=ticket_id, actor_id=actor, action=action, field=field,
                                                    old_value=old, new_value=new, created_at=at))

    def comment(ticket_id, author, body, at):
        conn.execute(insert(ticket_comments).values(ticket_id=ticket_id, author_id=author, body=body, created_at=at))
        activity(ticket_id, author, "commented", at)

    added = 0
    for _ in range(max(0, total - existing)):
        created = _created_time(rng, now)
        priority = rng.choices(list(PRIORITY_WEIGHTS), weights=list(PRIORITY_WEIGHTS.values()))[0]
        title, category, description = rng.choice(ISSUES)
        reporter = rng.choice(reporters)
        agent = rng.choice(agents)
        target = timedelta(hours=targets[priority])
        # How long it takes: mostly well inside the target, about one in six late.
        takes = target * math.exp(rng.gauss(-0.7, 0.75))
        stuck = rng.random() < 0.08                       # a few stay open long after their target
        resolved_at = None if stuck or created + takes >= now else created + takes

        events = []                                       # (time, kind, details): applied in order below
        assigned_at = created + timedelta(minutes=rng.randint(3, 90))
        assigned = assigned_at < now and (resolved_at is not None or rng.random() < 0.85)
        if assigned:
            events.append((assigned_at, "assign", None))
        reply_at = created + timedelta(hours=rng.expovariate(1 / FIRST_REPLY_HOURS[priority]))
        if (assigned and assigned_at < reply_at < (resolved_at or now) - timedelta(minutes=2)
                and rng.random() < 0.95):
            events.append((reply_at, "reply", None))
            events.append((reply_at + timedelta(minutes=1), "status", "in_progress"))
        if resolved_at:
            if not assigned:
                events.append((created + (resolved_at - created) / 3, "assign", None))
            events.append((resolved_at, "status", "resolved"))
            closed_at = resolved_at + timedelta(hours=rng.uniform(12, 96))
            if closed_at < now and rng.random() < 0.65:
                events.append((closed_at, "status", "closed"))
        elif any(kind == "reply" for _, kind, _ in events):
            roll = rng.random()
            later = reply_at + timedelta(hours=rng.uniform(1, 30))
            if later < now and roll < 0.35:               # waiting for the requester
                events.append((later, "pending", None))
            elif later < now and roll < 0.7:              # the requester answered: waiting on the agent
                events.append((later, "requester", None))
        events.sort(key=lambda e: e[0])

        ticket_id = tickets_repo.next_ticket_id(conn)
        status, assignee, last = "new", None, created
        conn.execute(insert(tickets).values(
            ticket_id=ticket_id, customer_id=rng.choice(customer_ids), estimate_hours=rng.choice([0.5, 1, 2, 4, 8]),
            opened_on=created.astimezone().date(), status="new", title=title, description=description,
            priority=priority, category_id=category_ids.get(category), reporter_id=reporter["user_id"],
            assignee_id=None, created_at=created, updated_at=created))
        activity(ticket_id, reporter["user_id"], "created", created, new=title)
        for at, kind, detail in events:
            if kind == "assign":
                assignee = agent
                activity(ticket_id, agent["user_id"], "assigned", at, "assignee_id", None, agent["username"])
            elif kind == "reply":
                comment(ticket_id, agent["user_id"], rng.choice(AGENT_REPLIES[:2]), at)
            elif kind == "requester":
                comment(ticket_id, reporter["user_id"], rng.choice(REQUESTER_REPLIES), at)
            elif kind == "pending":
                comment(ticket_id, agent["user_id"], AGENT_REPLIES[2], at)
                activity(ticket_id, agent["user_id"], "status_changed", at, "status", status, "pending")
                status = "pending"
            elif kind == "status" and detail != status:
                activity(ticket_id, agent["user_id"], "status_changed", at, "status", status, detail)
                status = detail
            last = at
        conn.execute(tickets.update().where(tickets.c.ticket_id == ticket_id).values(
            status=status, assignee_id=assignee["user_id"] if assignee else None, updated_at=last))
        if added == 0:
            activity(ticket_id, None, "seeded", created, new=MARKER)
        added += 1
    return added


def _created_time(rng: random.Random, now: datetime) -> datetime:
    """A moment in the last DAYS days, more often on weekdays and in working hours (server time zone)."""
    local_now = now.astimezone()
    while True:
        day = local_now.date() - timedelta(days=rng.randrange(DAYS))
        if day.weekday() >= 5 and rng.random() < 0.7:
            continue
        hour = min(23.9, max(0.0, rng.gauss(12.5, 3.0)))
        moment = datetime.combine(day, datetime.min.time()).astimezone() + timedelta(hours=hour)
        if moment < local_now - timedelta(minutes=10):
            return moment.astimezone(timezone.utc)
