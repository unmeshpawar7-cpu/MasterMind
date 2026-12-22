"""The landing page: live figures from the API, section links, the track form and the signed-in redirect."""
import re

import httpx
from playwright.sync_api import expect

from conftest import sign_in


def overview(base_url: str) -> dict:
    return httpx.get(f"{base_url}/api/v2/public/overview").json()


def test_figures_services_and_targets_come_from_the_api(page, base_url):
    data = overview(base_url)
    page.goto("/app/")
    expect(page.get_by_role("heading", level=1)).to_contain_text("Raise it.")
    figures = page.locator(".lp-stat-value")
    for i, value in enumerate([data["tickets"]["total"], data["tickets"]["resolved"], data["tickets"]["unresolved"],
                               len(data["categories"])]):
        expect(figures.nth(i)).to_have_text(f"{value:,}")
    expect(page.locator(".lp-service h3")).to_have_text([c["name"] for c in data["categories"]])
    expect(page.locator(".lp-sla-time")).to_have_count(4)
    expect(page.locator(".lp-sla-time").first).to_have_text(f"{data['sla_target_hours']['critical']:g} h")


def test_section_links_scroll_in_place_and_focus_the_heading(page):
    page.goto("/app/")
    expect(page.locator(".lp-stat-value").first).not_to_have_text("0")
    page.locator("#nav").get_by_role("link", name="FAQ").click()
    expect(page).to_have_url(re.compile(r"#/home\?section=faq$"))
    expect(page.locator("#lp-faq-title")).to_be_focused()
    page.locator(".lp-faq-item summary").first.click()
    expect(page.locator(".lp-faq-item").first).to_have_attribute("open", "")


def test_track_form_checks_the_number_then_asks_visitors_to_sign_in(page):
    page.goto("/app/")
    track = page.get_by_role("button", name="Track")
    track.click()
    expect(page.locator("#lp-track-error")).to_have_text("Enter a ticket number, for example T-1001.")
    page.get_by_label("Ticket number").fill("ABC")
    track.click()
    expect(page.locator("#lp-track-error")).to_have_text("Ticket numbers look like T-1001.")
    expect(page.get_by_label("Ticket number")).to_have_attribute("aria-invalid", "true")
    page.get_by_label("Ticket number").fill("1001")
    track.click()
    expect(page).to_have_url(re.compile(r"#/login\?next=%23%2Ftickets%2FT-1001$"))


def test_signed_in_home_goes_to_the_dashboard_and_a_category_link_presets_the_form(page, base_url):
    sign_in(page, "uma")
    page.goto("/app/")
    expect(page).to_have_url(re.compile(r"#/dashboard$"))
    page.goto("/app/#/home")
    expect(page.locator(".lp-eyebrow")).to_contain_text("Welcome back")
    first = overview(base_url)["categories"][0]
    page.get_by_role("link", name=f"Raise a ticket about {first['name']}").click()
    expect(page).to_have_url(re.compile(rf"#/tickets/new\?category={first['category_id']}$"))
    expect(page.locator("select[name=category_id]")).to_have_value(str(first["category_id"]))


def test_landing_fits_a_phone_without_sideways_scrolling(page):
    page.set_viewport_size({"width": 360, "height": 780})
    page.goto("/app/")
    expect(page.locator(".lp-stat-value").first).not_to_have_text("0")
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
