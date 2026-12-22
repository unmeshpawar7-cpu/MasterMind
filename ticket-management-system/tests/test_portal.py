"""The public support portal at / and /help: plain server HTML with no JavaScript, filled from the database."""
import re

import pytest
from sqlalchemy import update

from app.api.portal import format_target
from app.schema import categories

SERVICES = ["IT Support", "Access Request", "Network Issues", "Other Services"]


@pytest.fixture
def no_dotenv(monkeypatch):
    """Check the defaults, not one machine's .env."""
    import app.config
    monkeypatch.setattr(app.config, "load_dotenv", lambda *args, **kwargs: None)
    for name in ("APP_ENV", "ALLOW_REGISTRATION"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def summaries(html: str) -> list[str]:
    return re.findall(r"<summary><span>(.*?)</span>", html)


def test_home_is_plain_html_with_every_portal_section(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "<script" not in page.lower() and ' style="' not in page
    assert "script-src 'self'" in r.headers["content-security-policy"]
    nav = re.search(r'<nav class="pt-nav" aria-label="Portal">(.*?)</nav>', page, re.S).group(1)
    assert re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', nav) == [
        ("/", "Home"), ("/#services", "Services"), ("/app/#/tickets", "My Tickets"), ("/help", "Help &amp; Support")]
    for text in ('<span class="pt-name">TICKET</span>', "Management &amp; Support Portal", "Online Support",
                 "How can we help you today?", "Raise a ticket, find solutions, and get support for your queries.",
                 'placeholder="Search for help, services or issues..."', "Welcome to the Support Centre",
                 "Everything you need to manage your support requests in one place.", "Need assistance?",
                 "Submit a new support request.", "Explore Our Services", "Quick Access", "Track My Tickets",
                 "FAQs &amp; Information", "Need more help?", 'href="/help#contact">Contact Help &amp; Support',
                 "TICKET Management System", "&copy; 2026 All Rights Reserved."):
        assert text in page, text
    assert re.search(r'href="/app/#/tickets/new">.*?Create New Ticket</a>', page)
    assert re.findall(r'<h3>([^<]+)</h3><span class="pt-service-desc">', page) == SERVICES
    assert client.get("/app/css/portal.css").status_code == 200


def test_a_service_card_presets_a_category_only_when_one_fits(client, engine):
    hrefs = lambda: re.findall(r'class="pt-service" href="([^"]+)"', client.get("/").text)  # noqa: E731
    ids = {c["name"]: c["category_id"] for c in client.get("/api/v2/public/overview").json()["categories"]}
    assert hrefs() == ["/app/#/tickets/new",  # Hardware and Software both fit IT Support
                       f"/app/#/tickets/new?category={ids['Access & Accounts']}",
                       f"/app/#/tickets/new?category={ids['Network']}",
                       f"/app/#/tickets/new?category={ids['General']}"]
    with engine.begin() as conn:
        conn.execute(update(categories).where(categories.c.name == "General").values(is_active=False))
    assert hrefs()[3] == "/app/#/tickets/new"


def test_help_search_ranks_the_most_relevant_article_first_and_opens_it(client):
    page = client.get("/help", params={"q": "  forgot   password "}).text
    assert re.search(r'<p class="pt-result">\d+ articles? match(es)? “forgot password”</p>', page)
    assert summaries(page)[0] == "I can&#x27;t sign in. What should I do?"
    assert page.count("<details") == page.count("<details class=\"pt-faq-item\" open>") <= 3
    assert 'value="forgot password"' in page


def test_help_search_escapes_the_query_and_offers_a_ticket_when_nothing_matches(client):
    page = client.get("/help", params={"q": "<script>alert(1)</script>zzqx"}).text
    assert "<script" not in page.lower() and "&lt;script&gt;" in page
    assert "No help articles match" in page and "<details" not in page
    assert re.search(r'class="pt-empty">.*?Create New Ticket</a>.*?href="/help">Clear search</a>', page, re.S)


def test_help_lists_every_article_with_the_live_targets_and_categories(client):
    overview = client.get("/api/v2/public/overview").json()
    page = client.get("/help").text
    count = page.count("<details")
    assert f'<p class="pt-result">{count} help articles</p>' in page and count >= 10
    targets = overview["sla_target_hours"]
    assert re.findall(r"<li><span>(\w+)</span><strong>([^<]+)</strong></li>", page) == [
        (label, format_target(targets[key])) for key, label in
        (("critical", "Critical"), ("high", "High"), ("medium", "Medium"), ("low", "Low"))]
    for category in overview["categories"]:
        assert category["name"].replace("&", "&amp;") in page
    assert "<script" not in page.lower()


def test_closed_registration_hides_register_and_says_so(client, no_dotenv):
    assert "/app/#/register" in client.get("/").text
    no_dotenv.setenv("ALLOW_REGISTRATION", "false")
    assert "/app/#/register" not in client.get("/").text
    assert "Self-registration is switched off" in client.get("/help").text


def test_a_database_failure_still_renders_the_portal(client, monkeypatch):
    def broken(self):
        raise RuntimeError("database down")
    monkeypatch.setattr("app.api.services.public.PublicService.overview", broken)
    home = client.get("/")
    assert home.status_code == 200 and "Support status unavailable" in home.text and "Online Support" not in home.text
    assert set(re.findall(r'class="pt-service" href="([^"]+)"', home.text)) == {"/app/#/tickets/new"}
    help_page = client.get("/help")
    assert help_page.status_code == 200 and "couldn't be loaded right now" in help_page.text and "The targets can't be loaded right now." in help_page.text


def test_the_portal_pages_stay_out_of_the_api_schema(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/" not in paths and "/help" not in paths


@pytest.mark.parametrize("hours, text", [(1, "1 hour"), (4, "4 hours"), (36, "36 hours"), (72, "3 days"), (0.5, "0.5 hours")])
def test_targets_read_naturally(hours, text):
    assert format_target(hours) == text
