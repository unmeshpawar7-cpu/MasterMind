"""The public support portal at / and /help: plain HTML and CSS rendered on the server, with no JavaScript.

It reads the public overview (active categories, resolution targets, whether registration is open) and links into
the web app at /app/ to sign in, raise a ticket and follow tickets. Help search is an ordinary GET form.
"""
import logging
import re
from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.api.deps import Public

router = APIRouter(include_in_schema=False)
logger = logging.getLogger("app.portal")

CREATE_TICKET = "/app/#/tickets/new"
PRIORITY_ORDER = (("critical", "Critical"), ("high", "High"), ("medium", "Medium"), ("low", "Low"))
STOP_WORDS = frozenset("a an and are can do does for get how i in is it me my of on or the to what when where which who "
                       "why will with you your".split())

ICONS = {
    "ticket": ["M2 9a3 3 0 0 0 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2z",
               "M13 5v2", "M13 11v2", "M13 17v2"],
    "search": ["M11 3a8 8 0 1 0 0 16 8 8 0 1 0 0-16z", "m21 21-4.3-4.3"],
    "plus": ["M12 5v14", "M5 12h14"],
    "arrow": ["M5 12h14", "m12 5 7 7-7 7"],
    "chevron": ["m9 18 6-6-6-6"],
    "headset": ["M3 14v-3a9 9 0 0 1 18 0v3", "M21 16a2 2 0 0 1-2 2h-1v-6h1a2 2 0 0 1 2 2z",
                "M3 16a2 2 0 0 0 2 2h1v-6H5a2 2 0 0 0-2 2z"],
    "chat": ["M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
    "book": ["M4 19.5A2.5 2.5 0 0 1 6.5 17H20", "M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"],
    "clock": ["M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20z", "M12 6v6l4 2"],
    "monitor": ["M2 3h20v14H2z", "M8 21h8", "M12 17v4"],
    "users": ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 3a4 4 0 1 0 0 8 4 4 0 1 0 0-8z",
              "M22 21v-2a4 4 0 0 0-3-3.87", "M16 3.13a4 4 0 0 1 0 7.75"],
    "network": ["M16 16h6v6h-6z", "M2 16h6v6H2z", "M9 2h6v6H9z", "M5 16v-3a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v3", "M12 12V8"],
    "settings": ["M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38"
                 "a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 "
                 "2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 "
                 "1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74"
                 "v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25"
                 "a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z", "M12 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6z"],
}

# The four portal services. A card presets the ticket form's category only when exactly one active category fits.
SERVICES = (
    ("IT Support", "Hardware and software issues.", "monitor", re.compile(r"hardware|software", re.I)),
    ("Access Request", "Access and permissions.", "users", re.compile(r"access|account|permission", re.I)),
    ("Network Issues", "Internet and connectivity.", "network", re.compile(r"network|internet|connect", re.I)),
    ("Other Services", "General support requests.", "settings", re.compile(r"general|other", re.I)),
)


def icon(name: str, size: int = 20) -> str:
    paths = "".join(f'<path d="{d}"/>' for d in ICONS[name])
    return (f'<svg class="icon" viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{paths}</svg>')


def service_href(pattern: re.Pattern, categories: list[dict]) -> str:
    fits = [c for c in categories if pattern.search(c["name"])]
    return f"{CREATE_TICKET}?category={fits[0]['category_id']}" if len(fits) == 1 else CREATE_TICKET


def format_target(hours: float) -> str:
    if hours >= 48 and hours % 24 == 0:
        return f"{hours / 24:g} days"
    return f"{hours:g} {'hour' if hours == 1 else 'hours'}"


def load_overview(public) -> dict | None:
    """The public overview, or None when the database can't be reached (the page still renders)."""
    try:
        return public.overview()
    except Exception:  # noqa: BLE001 - any failure means "status unavailable", never a broken page
        logger.exception("portal: the public overview could not be loaded")
        return None


# ------------------------------------------------------------------------------------------------ page frame
def page(title: str, active: str, overview: dict | None, main: str) -> HTMLResponse:
    def nav_link(key: str, href: str, label: str) -> str:
        current = ' class="active" aria-current="page"' if key == active else ""
        return f'<a href="{href}"{current}>{label}</a>'

    online = overview is not None
    status = (f'<p class="pt-status" data-state="{"online" if online else "offline"}">'
              f'<span class="pt-status-dot" aria-hidden="true"></span>'
              f'{"Online Support" if online else "Support status unavailable"}</p>')
    register = ('<a class="pt-btn pt-btn-teal" href="/app/#/register">Register</a>'
                if online and overview["registration_open"] else "")
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<link rel="icon" href="/app/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/app/css/theme.css">
<link rel="stylesheet" href="/app/css/portal.css">
</head>
<body class="portal">
<a class="skip-link" href="#main">Skip to content</a>
<header class="pt-header">
  <div class="pt-top"><div class="pt-inner pt-top-inner">
    <a class="pt-brand" href="/"><span class="pt-logo" aria-hidden="true">{icon("ticket", 26)}</span>
      <span class="pt-brand-text"><span class="pt-name">TICKET</span> <span class="pt-sub">Management &amp; Support Portal</span></span></a>
    {status}
    <div class="pt-account"><a class="pt-account-link" href="/app/#/login">Sign in</a>{register}</div>
  </div></div>
  <nav class="pt-nav" aria-label="Portal"><div class="pt-inner pt-nav-inner">
    {nav_link("home", "/", "Home")}{nav_link("services", "/#services", "Services")}{nav_link("tickets", "/app/#/tickets", "My Tickets")}{nav_link("help", "/help", "Help &amp; Support")}
  </div></nav>
</header>
<main id="main">
{main}
</main>
<footer class="pt-footer"><div class="pt-inner pt-footer-inner">
  <p class="pt-footer-name">TICKET Management System</p>
  <p>&copy; 2026 All Rights Reserved.</p>
  <p class="pt-footer-credit">Designed &amp; developed by <strong>Master Mind</strong></p>
</div></footer>
</body>
</html>
"""
    return HTMLResponse(body)


def search_form(value: str = "", required: bool = False) -> str:
    return f"""<form class="pt-search" role="search" action="/help" method="get">
      <label class="visually-hidden" for="pt-search">Search help</label>
      <div class="pt-search-row">
        <span class="pt-search-icon" aria-hidden="true">{icon("search")}</span>
        <input id="pt-search" type="search" name="q" value="{escape(value)}" maxlength="100" autocomplete="off"
          placeholder="Search for help, services or issues..."{" required" if required else ""}>
        <button type="submit" class="pt-btn pt-btn-green pt-search-btn">Search</button>
      </div>
    </form>"""


def welcome(heading_id: str, heading: str, sub: str, form: str, extra_class: str = "") -> str:
    return f"""<section class="pt-welcome {extra_class}" aria-labelledby="{heading_id}"><div class="pt-inner pt-welcome-inner">
  <h1 id="{heading_id}">{heading}</h1>
  <p class="pt-welcome-sub">{sub}</p>
  {form}
</div></section>"""


# ------------------------------------------------------------------------------------------------ home page
def quick_link(href: str, icon_name: str, label: str, sub: str) -> str:
    return (f'<li><a class="pt-quick-link" href="{href}"><span class="pt-icon-circle pt-icon-sm" aria-hidden="true">'
            f'{icon(icon_name)}</span><span class="pt-quick-text"><span class="pt-quick-label">{label}</span>'
            f'<span class="pt-quick-sub">{sub}</span></span><span class="pt-chevron" aria-hidden="true">{icon("chevron")}</span></a></li>')


@router.get("/", response_class=HTMLResponse)
def home(public: Public) -> HTMLResponse:
    overview = load_overview(public)
    categories = overview["categories"] if overview else []
    cards = "".join(
        f'<a class="pt-service" href="{service_href(pattern, categories)}">'
        f'<span class="pt-icon-circle" aria-hidden="true">{icon(icon_name, 24)}</span>'
        f'<span class="pt-service-text"><h3>{title}</h3><span class="pt-service-desc">{text}</span></span></a>'
        for title, text, icon_name, pattern in SERVICES)
    main = welcome("pt-welcome-title", "How can we help you today?",
                   "Raise a ticket, find solutions, and get support for your queries.", search_form(required=True)) + f"""
<div class="pt-inner pt-main">
  <div class="pt-col">
    <section id="centre" class="pt-section" aria-labelledby="centre-title">
      <h2 id="centre-title">Welcome to the Support Centre</h2>
      <p class="pt-lead">Everything you need to manage your support requests in one place.</p>
      <div class="pt-assist">
        <span class="pt-icon-circle pt-icon-green" aria-hidden="true">{icon("headset", 26)}</span>
        <div class="pt-assist-text"><h3>Need assistance?</h3><p>Submit a new support request.</p></div>
        <a class="pt-btn pt-btn-green pt-btn-lg" href="{CREATE_TICKET}">{icon("plus")}Create New Ticket</a>
      </div>
    </section>
    <section id="services" class="pt-section" aria-labelledby="services-title">
      <h2 id="services-title">Explore Our Services</h2>
      <div class="pt-services">{cards}</div>
    </section>
  </div>
  <div class="pt-col pt-col-side">
    <section class="pt-card pt-quick" aria-labelledby="quick-title">
      <h2 id="quick-title">Quick Access</h2>
      <ul class="pt-quick-list">
        {quick_link("/app/#/tickets", "ticket", "Track My Tickets", "See the status of your requests")}
        {quick_link("/help#faq", "book", "FAQs &amp; Information", "Answers to common questions")}
        {quick_link("/help", "headset", "Help &amp; Support", "Search help or contact the team")}
      </ul>
    </section>
    <section class="pt-more" aria-labelledby="more-title">
      <span class="pt-icon-circle pt-icon-white" aria-hidden="true">{icon("chat", 24)}</span>
      <h2 id="more-title">Need more help?</h2>
      <p>Our support team is available to help you with your questions and technical issues.</p>
      <a class="pt-more-link" href="/help#contact">Contact Help &amp; Support{icon("arrow", 18)}</a>
    </section>
  </div>
</div>"""
    return page("TICKET · Management & Support Portal", "home", overview, main)


# ------------------------------------------------------------------------------------------------ help page
def articles(overview: dict | None) -> list[dict]:
    """Help articles about how this application works; the live ones read the overview."""
    items = [
        {"question": "How do I raise a new ticket?", "keywords": "create new request report problem issue submit raise",
         "answer": "Select Create New Ticket and sign in if you're asked to. Give the ticket a short title, describe the "
                   "problem, choose a priority and a category, then select Create ticket. You get a ticket number such "
                   "as T-1001 straight away."},
        {"question": "How do I track my tickets?", "keywords": "track status follow my tickets progress update number",
         "answer": "Open My Tickets after signing in. Requesters see the tickets they raised; support agents see every "
                   "ticket. Open a ticket to see its status, comments and full history, with the time of every change."},
        {"question": "What do the ticket statuses mean?", "keywords": "status open progress pending resolved closed meaning",
         "answer": "Open: received and waiting for a support agent. In progress: someone is working on it. Pending: "
                   "waiting for information or for someone else. Resolved: fixed. Closed: finished, and no longer edited."},
        {"question": "Which priority should I choose?", "keywords": "priority critical high medium low urgent important",
         "answer": "Critical: a service is down or many people are blocked. High: important work is blocked with no "
                   "workaround. Medium: a problem that has a workaround. Low: questions and small requests."},
        {"question": "How do I add more information to a ticket?",
         "keywords": "comment reply update add information message conversation",
         "answer": "Open the ticket from My Tickets and add a comment. Comments stay in the ticket's conversation, with "
                   "who wrote them and when."},
        {"question": "What should I include in a ticket?", "keywords": "details describe information good error message",
         "answer": "What you were trying to do, what happened instead, any error message word for word, when it started "
                   "and what you've already tried. Clear details help the support team fix it first time."},
        {"question": "Who can see my tickets?", "keywords": "privacy visible see access who security",
         "answer": "You and the support team. Requesters only ever see their own tickets; viewers can read every ticket "
                   "but can't change anything."},
        {"question": "I can't sign in. What should I do?", "keywords": "login sign password locked blocked account forgot reset",
         "answer": "Check your username and password. After several failed attempts, signing in is blocked for up to 15 "
                   "minutes. If you've forgotten your password, ask an administrator to set a new one; once you're "
                   "signed in, you can change it on your Profile page."},
    ]
    if overview is None:
        return items
    targets = overview["sla_target_hours"]
    items.insert(3, {"question": "How quickly will my ticket be resolved?",
                     "keywords": "sla response time resolve resolution deadline target long fast quickly",
                     "answer": "It depends on the priority. These are the targets to resolve a ticket, counted from the "
                               "moment it's raised:",
                     "items": [f"{label}: {format_target(targets[key])}" for key, label in PRIORITY_ORDER if key in targets]})
    if overview["categories"]:
        items.insert(4, {"question": "Which category should I choose?", "keywords": "category service type which choose",
                         "answer": "Pick the one closest to your problem, so the ticket reaches the right people first time:",
                         "items": [f"{c['name']}: {c['description']}" if c.get("description") else c["name"]
                                   for c in overview["categories"]]})
    items.append({"question": "How do I get an account?", "keywords": "register account sign up new user create",
                  "answer": ("Select Register, then enter your full name, email address, a username and a password. You "
                             "can raise tickets as soon as you're signed in.") if overview["registration_open"]
                  else "Self-registration is switched off. Ask an administrator to create your account."})
    return items


def query_words(text: str) -> list[str]:
    """Significant words of a query; a query of only common words still searches for them."""
    words = [w for w in re.split(r"[^\w-]+", text.lower()) if w]
    significant = [w for w in words if len(w) > 1 and w not in STOP_WORDS]
    return significant or words


def search(items: list[dict], text: str) -> list[dict]:
    """Articles that match, most relevant first: a word scores 3 in the question, 2 in the keywords, 1 in the answer."""
    words = query_words(text)
    if not words:
        return items

    def score(item: dict) -> int:
        fields = ((item["question"], 3), (item["keywords"], 2), (" ".join([item["answer"], *item.get("items", [])]), 1))
        return sum(next((weight for field, weight in fields if word in field.lower()), 0) for word in words)

    scored = [(score(item), index, item) for index, item in enumerate(items)]
    return [item for points, _, item in sorted(scored, key=lambda s: (-s[0], s[1])) if points > 0]


def article_html(item: dict, open_: bool) -> str:
    extra = "".join(f"<li>{escape(line)}</li>" for line in item.get("items", []))
    return (f'<details class="pt-faq-item"{" open" if open_ else ""}><summary><span>{escape(item["question"])}</span>'
            f'<span class="pt-faq-sign" aria-hidden="true"></span></summary><div class="pt-faq-body">'
            f'<p>{escape(item["answer"])}</p>{f"<ul>{extra}</ul>" if extra else ""}</div></details>')


@router.get("/help", response_class=HTMLResponse)
def help_page(public: Public, q: str = "") -> HTMLResponse:
    overview = load_overview(public)
    text = " ".join(q.split())[:100]
    items = articles(overview)
    found = search(items, text) if text else items
    raise_href = service_href(SERVICES[3][3], overview["categories"] if overview else [])
    shown = escape(text)
    if not text:
        result = f"{len(items)} help articles"
    elif found:
        result = f"{len(found)} {'article matches' if len(found) == 1 else 'articles match'} “{shown}”"
    else:
        result = f"No help articles match “{shown}”"
    open_all = bool(text) and len(found) <= 3
    listing = "".join(article_html(item, open_all) for item in found)
    empty = "" if found else f"""<div class="pt-empty">
        <p class="pt-empty-title">No help articles match “{shown}”.</p>
        <p>Try other words, or raise a ticket and the support team will help.</p>
        <div class="pt-empty-actions"><a class="pt-btn pt-btn-green" href="{raise_href}">{icon("plus", 18)}Create New Ticket</a>
          <a class="pt-btn pt-btn-outline" href="/help">Clear search</a></div></div>"""
    if overview:
        targets = overview["sla_target_hours"]
        target_block = '<ul class="pt-targets">' + "".join(
            f"<li><span>{label}</span><strong>{format_target(targets[key])}</strong></li>"
            for key, label in PRIORITY_ORDER if key in targets) + "</ul>"
    else:
        target_block = '<p class="pt-muted">The targets can\'t be loaded right now.</p>'
    notice = "" if overview else ('<div class="pt-notice" role="alert">Some help information couldn\'t be loaded right now. '
                                  '<a class="pt-btn pt-btn-outline" href="/help">Try again</a></div>')
    main = welcome("help-title", "Help &amp; Support", "Search the help articles, read the FAQs or contact the support team.",
                   search_form(text), "pt-welcome-help") + f"""
<div class="pt-inner pt-help-main">
  {notice}
  <section id="faq" class="pt-section" aria-labelledby="faq-title">
    <h2 id="faq-title">FAQs &amp; Information</h2>
    <p class="pt-result">{result}</p>
    {f'<div class="pt-faq">{listing}</div>' if listing else ""}{empty}
  </section>
  <section id="contact" class="pt-section" aria-labelledby="contact-title">
    <h2 id="contact-title">Contact Help &amp; Support</h2>
    <p class="pt-lead">The support team works through tickets, so every request has an owner and a full history.</p>
    <div class="pt-contact-grid">
      <div class="pt-card pt-contact-card">
        <span class="pt-icon-circle" aria-hidden="true">{icon("headset", 22)}</span>
        <h3>Raise a support ticket</h3>
        <p>Describe the problem and the support team picks it up. You get a ticket number to follow.</p>
        <a class="pt-btn pt-btn-green" href="{raise_href}">{icon("plus", 18)}Create New Ticket</a>
      </div>
      <div class="pt-card pt-contact-card">
        <span class="pt-icon-circle" aria-hidden="true">{icon("ticket", 22)}</span>
        <h3>Follow your tickets</h3>
        <p>See every status change and reply to the support team in your ticket's comments.</p>
        <a class="pt-more-link" href="/app/#/tickets">Go to My Tickets{icon("arrow", 18)}</a>
      </div>
      <div class="pt-card pt-contact-card">
        <span class="pt-icon-circle" aria-hidden="true">{icon("clock", 22)}</span>
        <h3>Resolution targets</h3>
        <p>Counted from the moment a ticket is raised.</p>
        {target_block}
      </div>
    </div>
  </section>
</div>"""
    return page("Help & Support · TICKET", "help", overview, main)
