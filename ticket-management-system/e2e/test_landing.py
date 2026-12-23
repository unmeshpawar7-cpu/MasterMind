"""The public support portal at / and /help: plain server HTML that works with JavaScript switched off."""
import re

import httpx
import pytest
from playwright.sync_api import expect

from conftest import PASSWORDS, sign_in

SERVICES = ["IT Support", "Access Request", "Network Issues", "Other Services"]


def overview(base_url: str) -> dict:
    return httpx.get(f"{base_url}/api/v2/public/overview").json()


def target_text(hours: float) -> str:
    """The same wording as format_target() in app/api/portal.py."""
    if hours >= 48 and hours % 24 == 0:
        return f"{hours / 24:g} days"
    return f"{hours:g} {'hour' if hours == 1 else 'hours'}"


@pytest.fixture
def no_js(browser, base_url):
    """A page with JavaScript switched off: the portal must still work."""
    context = browser.new_context(base_url=base_url, java_script_enabled=False, viewport={"width": 1366, "height": 900})
    yield context.new_page()
    context.close()


def test_home_shows_every_section_with_javascript_off(no_js):
    no_js.goto("/")
    expect(no_js.locator(".pt-name")).to_have_text("TICKET")
    expect(no_js.locator(".pt-sub")).to_have_text("Management & Support Portal")
    expect(no_js.locator(".pt-status")).to_have_text("Online Support")
    expect(no_js.get_by_role("navigation", name="Portal").get_by_role("link")).to_have_text(
        ["Home", "Services", "My Tickets", "Help & Support"])
    expect(no_js.get_by_role("heading", level=1)).to_have_text("How can we help you today?")
    for heading in ("Welcome to the Support Centre", "Explore Our Services", "Quick Access", "Need more help?"):
        expect(no_js.get_by_role("heading", level=2, name=heading)).to_be_visible()
    expect(no_js.locator(".pt-service h3")).to_have_text(SERVICES)
    expect(no_js.locator(".pt-quick-label")).to_have_text(["Track My Tickets", "FAQs & Information", "Help & Support"])
    expect(no_js.get_by_role("contentinfo")).to_contain_text("© 2026 All Rights Reserved.")
    no_js.get_by_role("navigation", name="Portal").get_by_role("link", name="Services").click()
    expect(no_js).to_have_url(re.compile(r"/#services$"))


def test_search_works_with_javascript_off(no_js):
    no_js.goto("/")
    search = no_js.get_by_label("Search help")
    no_js.get_by_role("button", name="Search").click()  # an empty search is blocked by the required field
    expect(no_js).to_have_url(re.compile(r"/$"))
    search.fill("forgot password")
    search.press("Enter")
    expect(no_js).to_have_url(re.compile(r"/help\?q=forgot\+password$"))
    expect(no_js.locator(".pt-result")).to_have_text(re.compile(r"^\d+ articles? match(es)? “forgot password”$"))
    first = no_js.locator(".pt-faq-item").first
    expect(first).to_contain_text("I can't sign in")
    expect(first).to_have_attribute("open", "")
    no_js.get_by_label("Search help").fill("zzqx")
    no_js.get_by_role("button", name="Search").click()
    expect(no_js.locator(".pt-result")).to_have_text("No help articles match “zzqx”")
    no_js.get_by_role("link", name="Clear search").click()
    expect(no_js).to_have_url(re.compile(r"/help$"))
    expect(no_js.locator(".pt-result")).to_have_text(f"{no_js.locator('.pt-faq-item').count()} help articles")


def test_contact_link_opens_help_with_the_live_targets(no_js, base_url):
    targets = overview(base_url)["sla_target_hours"]
    no_js.goto("/")
    no_js.get_by_role("link", name="Contact Help & Support").click()
    expect(no_js).to_have_url(re.compile(r"/help#contact$"))
    expect(no_js.locator(".pt-targets strong")).to_have_text(
        [target_text(targets[p]) for p in ("critical", "high", "medium", "low")])


def test_create_new_ticket_signs_in_then_opens_the_form(page):
    page.goto("/")
    page.get_by_role("link", name="Create New Ticket").click()
    expect(page).to_have_url(re.compile(r"/app/#/login\?next=%23%2Ftickets%2Fnew$"))
    page.get_by_label("Username").fill("uma")
    page.get_by_label("Password").fill(PASSWORDS["uma"])
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(re.compile(r"#/tickets/new$"))
    expect(page.locator("select[name=category_id]")).to_be_visible()


def test_a_service_card_opens_the_form_with_its_category(page, base_url):
    network = next(c["category_id"] for c in overview(base_url)["categories"] if c["name"] == "Network")
    sign_in(page, "uma")
    page.goto("/")
    page.get_by_role("link", name=re.compile(r"^Network Issues")).click()
    expect(page).to_have_url(re.compile(rf"#/tickets/new\?category={network}$"))
    expect(page.locator("select[name=category_id]")).to_have_value(str(network))


def test_my_tickets_and_the_apps_old_home_links_lead_to_the_right_place(page):
    page.goto("/")
    page.get_by_role("navigation", name="Portal").get_by_role("link", name="My Tickets").click()
    expect(page).to_have_url(re.compile(r"/app/#/login\?next=%23%2Ftickets$"))
    page.locator("#nav").get_by_role("link", name="Help & Support").click()
    expect(page).to_have_url(re.compile(r"/help$"))
    page.goto("/app/")
    expect(page).to_have_url(re.compile(r"127\.0\.0\.1:\d+/$"))
    page.goto("/app/#/home?section=faq")
    expect(page).to_have_url(re.compile(r"/help#faq$"))


def test_portal_fits_a_phone_with_services_in_two_columns(page):
    page.set_viewport_size({"width": 360, "height": 780})
    for route in ("/", "/help"):
        page.goto(route)
        expect(page.locator(".pt-status")).to_have_text("Online Support")
        assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth"), route
    page.goto("/")
    first, second = (page.locator(".pt-service").nth(i).bounding_box() for i in range(2))
    assert first["y"] == second["y"] and second["x"] > first["x"]


@pytest.mark.parametrize("width,height", [(1366, 768), (1887, 900)])
def test_sign_in_is_one_simple_form_that_leads_into_the_app(page, width, height):
    page.set_viewport_size({"width": width, "height": height})
    page.goto("/")
    page.locator(".pt-header").get_by_role("link", name="Sign in").click()
    expect(page).to_have_url(re.compile(r"/app/#/login$"))
    expect(page.locator("main img")).to_have_count(0)
    card = page.locator(".auth-wrap").bounding_box()
    button = page.get_by_role("button", name="Sign in").bounding_box()
    assert card["width"] <= 460 and button["y"] + button["height"] <= height, (card, button)
    expect(page.locator(".auth-backdrop")).to_have_attribute("aria-hidden", "true")     # the animation is decoration
    page.get_by_label("Username").fill("uma")
    page.get_by_label("Password").fill("not-her-password-1")
    page.get_by_role("button", name="Sign in").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.locator(".auth-card")).to_have_class(re.compile(r"\bshake\b"))
    page.get_by_label("Username").fill("uma")
    page.get_by_label("Password").fill(PASSWORDS["uma"])
    page.get_by_role("button", name="Sign in").click()
    expect(page).to_have_url(re.compile(r"#/dashboard$"))
    expect(page.locator(".kpi").first).to_be_visible()
