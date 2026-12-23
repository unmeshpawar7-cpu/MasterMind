"""The web UI in a real browser: figures match the API, filters, roles, every screen, phone width, accessibility."""
import re

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect

from conftest import api_get, sign_in


def kpi_value(page, label: str) -> int:
    card = page.locator(".kpi", has=page.locator(".kpi-label", has_text=re.compile(f"^{label}$")))
    return int(card.locator(".kpi-value").inner_text().replace(",", ""))


def test_dashboard_figures_and_filters_match_the_api(page, base_url):
    sign_in(page, "admin")
    expect(page.get_by_text("Hello, Ada Admin")).to_be_visible()
    everything = api_get(base_url, "admin", "/api/v2/dashboard?range=30d")      # the page's default period
    assert kpi_value(page, "Total tickets") == everything["counts"]["total"]
    assert kpi_value(page, "In progress") == everything["by_status"]["in_progress"]

    total = page.get_by_label("Ticket counts").locator(".kpi").first.locator(".kpi-value")
    page.get_by_label("Status", exact=True).select_option("resolved")
    resolved = api_get(base_url, "admin", "/api/v2/dashboard?range=30d&status=resolved")
    expect(total).to_have_text(f"{resolved['counts']['total']:,}")
    page.get_by_label("Priority", exact=True).select_option("high")
    both = api_get(base_url, "admin", "/api/v2/dashboard?range=30d&status=resolved&priority=high")
    expect(total).to_have_text(f"{both['counts']['total']:,}")


def test_the_assistant_lives_only_in_the_chat(page):
    sign_in(page, "admin")
    expect(page.locator("nav").get_by_role("link", name="Assistant", exact=True)).to_have_count(0)
    page.goto("/app/#/assistant")
    expect(page).to_have_url(re.compile(r"#/dashboard$"))
    page.locator(".mm-launch").click()
    expect(page.locator(".mm-suggestions").get_by_text("Ask assistant")).to_be_visible()


def test_a_requester_sees_only_their_own_work(page, base_url):
    sign_in(page, "uma")
    mine = api_get(base_url, "uma", "/api/v2/dashboard?range=30d")
    assert mine["scope"] == "mine" and kpi_value(page, "My tickets") == mine["counts"]["total"]
    nav = page.locator("nav")
    for hidden in ("Users", "Pipeline", "Assistant"):
        expect(nav.get_by_role("link", name=hidden, exact=True)).to_have_count(0)
    page.goto("/app/#/admin/users")
    expect(page.get_by_role("alert")).to_have_text("You do not have access to this page.")


def test_a_requester_raises_a_ticket_and_finds_it(page):
    sign_in(page, "uma")
    page.goto("/app/#/tickets/new")
    page.get_by_label("Title").fill("Printer on floor 3 is offline")
    page.get_by_label("Description").fill("Nothing prints since this morning.")
    page.get_by_role("button", name=re.compile("Create|Save|Raise", re.I)).click()
    expect(page.get_by_text("Printer on floor 3 is offline").first).to_be_visible()
    expect(page).to_have_url(re.compile(r"#/tickets/T-\d+$"))


SCREENS = ["/dashboard", "/tickets", "/tickets/new", "/tickets/{id}", "/tickets/{id}/edit", "/assistant", "/profile",
           "/admin", "/admin/users", "/admin/pipeline"]


def first_ticket(base_url: str) -> str:
    return api_get(base_url, "admin", "/api/v2/tickets?page_size=1")["items"][0]["ticket_id"]


@pytest.mark.parametrize("route", SCREENS)
def test_every_admin_screen_loads_cleanly(page, base_url, route):
    sign_in(page, "admin")
    page.goto(f"/app/#{route.format(id=first_ticket(base_url))}")
    expect(page.locator("main h1").first).to_be_visible()
    expect(page.locator(".error-state")).to_have_count(0)


def test_phone_width_has_no_sideways_scrolling(page):
    page.set_viewport_size({"width": 390, "height": 844})
    sign_in(page, "admin")
    for route in ("/dashboard", "/tickets", "/admin/pipeline"):
        page.goto(f"/app/#{route}")
        expect(page.locator("main h1").first).to_be_visible()
        assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth"), route


@pytest.mark.parametrize("route", ["/", "/help", "/login", "/register", *SCREENS])
def test_no_accessibility_problems(page, base_url, route):
    """axe-core's WCAG rules, every impact level (minor included), on every screen."""
    if route not in ("/", "/help", "/login", "/register"):
        sign_in(page, "admin")
        route = route.format(id=first_ticket(base_url))
    page.goto(route if route in ("/", "/help") else f"/app/#{route}")  # the portal is server HTML outside /app
    expect(page.locator("main h1, main form").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    found = [(v["id"], v["impact"], v["help"], [n["target"] for n in v["nodes"]][:3])
             for v in Axe().run(page).response["violations"]]
    assert not found, found
