"""Development seed: accounts, categories and demo ticket details. Safe to run again.

Usage (from the repository root, after: uv run alembic upgrade head  and  uv run python -m app.load):
    uv run python -m app.seed             accounts, categories and demo details
    uv run python -m app.seed --no-demo   accounts and categories only
    uv run python -m app.seed --fix-dates only correct opened dates that lie in the future (step 4)
    uv run python -m app.seed --history   add ~200 tickets of sample history over 90 days (app.sample_history)
    uv run python -m app.seed --admin <username>   create an admin account; asks for its password
In production (APP_ENV=prod) only the categories and --admin work: the passwords of the accounts in
config/users.json are public, so those accounts and the demo data are never created there.

1. Copies every bootstrap account from config/users.json into the users table.
2. Adds the default categories.
3. DEMO DATA: gives the imported course tickets (which arrive without titles) a title, description,
   priority, category and, for tickets in progress, an assignee, plus a few comments. Only tickets that
   still have no title are touched, so real edits are never overwritten.
4. Opened dates in the future (the course data file holds dates up to January 2027) become the day the
   ticket was recorded, never later than today, with an entry in the ticket's history.
"""
import getpass
import sys
from datetime import date

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.engine import Connection, Engine

from app.api import security
from app.api.errors import AppError
from app.api.security import as_utc
from app.api.repositories import activity as activity_repo
from app.api.repositories import categories as categories_repo
from app.api.repositories import comments as comments_repo
from app.api.repositories import tickets as tickets_repo
from app.api.repositories import users as users_repo
from app.api.services.auth import provision_bootstrap_account
from app.config import get_settings
from app.database import get_engine
from app.schema import categories, ticket_comments, tickets
from app.settings import read_secret

CATEGORIES = [
    ("Hardware", "Laptops, desktops, printers and other devices"),
    ("Software", "Applications, licences and updates"),
    ("Network", "Wi-Fi, VPN and connectivity"),
    ("Access & Accounts", "Logins, passwords and permissions"),
    ("Billing", "Invoices and payments"),
    ("General", "Anything else"),
]

DEMO_ISSUES = [
    ("Laptop will not power on", "Hardware", "high",
     "The laptop shows no lights after charging overnight. A spare charger did not help."),
    ("Email does not sync on mobile", "Software", "medium",
     "New messages appear on the desktop but not on the phone since this morning."),
    ("VPN disconnects every few minutes", "Network", "high",
     "Remote staff lose the VPN connection roughly every five minutes."),
    ("Password reset link has expired", "Access & Accounts", "low",
     "The reset email arrives late and the link has already expired."),
    ("Invoice shows the wrong amount", "Billing", "medium",
     "Last month's invoice includes a service that was cancelled."),
    ("Printer queue is stuck", "Hardware", "low",
     "Jobs to the second-floor printer stay in the queue and never print."),
    ("Shared drive is read-only", "Access & Accounts", "medium",
     "The team folder became read-only after the weekend maintenance."),
    ("Checkout page returns an error", "Software", "critical",
     "Customers see an error at the last step of checkout; orders are being lost."),
    ("Wi-Fi drops in the meeting rooms", "Network", "medium",
     "Video calls in rooms 3 and 4 freeze when the Wi-Fi drops."),
    ("Request for a new software licence", "General", "low",
     "A new starter needs a licence for the design tool."),
]

DEMO_COMMENTS = [
    ("uma", "This is blocking my work, could someone take a look today?"),
    ("cleo", "Thanks for reporting. I am looking into it now."),
    ("sam", "Found the cause; a fix is being tested."),
]
DEMO_REQUESTER = "uma"
DEMO_AGENTS = ("cleo", "sam")
REQUESTER_EVERY = 5   # every fifth demo ticket is reported by the demo requester


def seed_accounts(engine: Engine) -> list[str]:
    created = []
    for username in security.load_users():
        with engine.connect() as conn:
            exists = users_repo.get_by_username(conn, username) is not None
        if not exists and provision_bootstrap_account(engine, username) is not None:
            created.append(username)
    return created


def create_admin(engine: Engine, username: str, password: str) -> dict:
    """An admin account with a password only its owner knows: the way into a new production database."""
    from app.api.services.users import UserService      # here, not at the top: they load the whole web API
    from app.api.v2.schemas import UserCreate
    data = UserCreate(username=username, full_name="Administrator", role="admin", password=password)
    return UserService(engine).create(**data.model_dump())


def seed_categories(conn: Connection) -> int:
    added = 0
    for name, description in CATEGORIES:
        if not categories_repo.name_in_use(conn, name):
            categories_repo.create(conn, name, description)
            added += 1
    return added


def seed_demo_tickets(conn: Connection) -> tuple[int, int]:
    """Fill in demo details on tickets without a title; add comments where there are none."""
    category_ids = dict(conn.execute(select(categories.c.name, categories.c.category_id)).all())
    people = {name: users_repo.get_by_username(conn, name) for name in (DEMO_REQUESTER, *DEMO_AGENTS)}
    if any(account is None for account in people.values()):
        return 0, 0
    untitled = conn.execute(select(tickets.c.ticket_id, tickets.c.status).where(tickets.c.title.is_(None))
                            .order_by(tickets.c.ticket_id)).all()
    for n, (ticket_id, status) in enumerate(untitled):
        title, category, priority, description = DEMO_ISSUES[n % len(DEMO_ISSUES)]
        values = {"title": title, "description": description, "priority": priority,
                  "category_id": category_ids.get(category)}
        if n % REQUESTER_EVERY == 0:
            values["reporter_id"] = people[DEMO_REQUESTER]["user_id"]
        if status in ("in_progress", "resolved"):
            values["assignee_id"] = people[DEMO_AGENTS[n % len(DEMO_AGENTS)]]["user_id"]
        tickets_repo.update_ticket(conn, ticket_id, values)
        activity_repo.record(conn, ticket_id, None, "seeded", new_value="demo details added")

    commented = set(conn.execute(select(ticket_comments.c.ticket_id).distinct()).scalars())
    reported = conn.execute(select(tickets.c.ticket_id).where(
        tickets.c.reporter_id == people[DEMO_REQUESTER]["user_id"], tickets.c.status == "in_progress")
        .order_by(tickets.c.ticket_id)).scalars().all()
    comments_added = 0
    for ticket_id in reported:
        if ticket_id in commented:
            continue
        for author, body in DEMO_COMMENTS:
            comments_repo.add(conn, ticket_id, people[author]["user_id"], body)
            activity_repo.record(conn, ticket_id, people[author]["user_id"], "commented")
            comments_added += 1
    return len(untitled), comments_added


def fix_future_opened_dates(conn: Connection, today: date | None = None) -> list[tuple[str, date, date]]:
    """Move opened dates after today to the day the ticket was recorded (at most today); (id, old, new) each."""
    today = today or date.today()
    fixed = []
    for ticket_id, opened_on, created_at in conn.execute(
            select(tickets.c.ticket_id, tickets.c.opened_on, tickets.c.created_at)
            .where(tickets.c.opened_on > today).order_by(tickets.c.ticket_id)).all():
        new = min(as_utc(created_at).date(), today)
        tickets_repo.update_ticket(conn, ticket_id, {"opened_on": new})
        activity_repo.record(conn, ticket_id, None, "seeded", field="opened_on", old_value=opened_on.isoformat(),
                             new_value=new.isoformat())
        fixed.append((ticket_id, opened_on, new))
    return fixed


def seed(engine: Engine | None = None, demo: bool = True) -> dict:
    engine = engine or get_engine()
    production = get_settings()["production"]   # the training passwords are public: never there
    demo = demo and not production
    accounts = [] if production else seed_accounts(engine)
    with engine.begin() as conn:                 # one transaction for categories and demo data
        added = seed_categories(conn)
        filled, comments_added = seed_demo_tickets(conn) if demo else (0, 0)
        dates_fixed = fix_future_opened_dates(conn)
    return {"accounts_created": accounts, "categories_added": added, "tickets_filled": filled,
            "comments_added": comments_added, "dates_fixed": dates_fixed}


def add_admin(username: str) -> int:
    password = read_secret("ADMIN_PASSWORD") or getpass.getpass(f"Password for {username}: ")
    try:
        account = create_admin(get_engine(), username, password)
    except ValidationError as err:      # never print the error itself: it would show the password
        print("not created: " + "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in err.errors()))
        return 1
    except AppError as err:
        print(f"not created: {err.message}")
        return 1
    print(f"admin account created: {account['username']}")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--admin":
        return add_admin(argv[1])
    if argv not in ([], ["--no-demo"], ["--fix-dates"], ["--history"]):
        print("usage: uv run python -m app.seed [--no-demo | --fix-dates | --history | --admin <username>]")
        return 2
    production = get_settings()["production"]
    if production and argv == ["--history"]:
        print("not added: sample tickets do not belong in production")
        return 1
    if argv == ["--history"]:
        from app.sample_history import add_sample_history
        with get_engine().begin() as conn:
            added = add_sample_history(conn)
        print(f"sample tickets added: {added}" + ("" if added else " (already there)"))
        return 0
    if argv == ["--fix-dates"]:
        with get_engine().begin() as conn:
            fixed = fix_future_opened_dates(conn)
        for ticket_id, old, new in fixed:
            print(f"{ticket_id}: opened on {old} -> {new}")
        print(f"opened dates corrected: {len(fixed)}")
        return 0
    result = seed(demo=not argv)
    if production:
        print("production: training accounts and demo data are skipped; create an admin with --admin <username>")
    print(f"accounts created: {', '.join(result['accounts_created']) or 'none (all present)'}")
    print(f"categories added: {result['categories_added']}")
    print(f"demo tickets filled in: {result['tickets_filled']}; demo comments added: {result['comments_added']}")
    print(f"future opened dates corrected: {len(result['dates_fixed'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
