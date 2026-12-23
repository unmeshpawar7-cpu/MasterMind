"""The dashboard in a real browser: every number opens exactly what it counts, two API calls, the date range and
filters in the URL, chips, SLA and my work, refreshing in place, night mode per user, phones, accessibility, and the
earlier fixes (unresolved wording, readable resolve times, the resolved-or-closed card, the opened-date check)."""
import re
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlencode

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect

from conftest import api_get, sign_in


def kpi(page, label: str):
    return page.locator(".kpi", has=page.locator(".kpi-label", has_text=re.compile(f"^{re.escape(label)}$")))


def number(locator) -> int:
    return int(locator.inner_text().replace(",", ""))


def list_total(base_url: str, username: str, href: str) -> int:
    """The total the ticket list shows for a dashboard link (the list sends its URL query to the API)."""
    query = dict(parse_qsl(href.split("?", 1)[1] if "?" in href else ""), limit="1")
    return api_get(base_url, username, f"/api/v2/tickets?{urlencode(query)}")["total"]


def loaded(page) -> None:
    expect(page.locator("[data-part=analytics] .chart-card").first).to_be_visible()
    expect(page.locator(".skeleton")).to_have_count(0)


def on_ticket_list(page) -> None:
    """After a dashboard link: wait until the ticket list has replaced the dashboard (both have a Priority filter)."""
    expect(page.get_by_role("heading", name="Tickets", exact=True)).to_be_visible()
    expect(page.locator("[data-part=analytics]")).to_have_count(0)


@pytest.mark.parametrize("username", ["admin", "vera", "uma"])
@pytest.mark.parametrize("filters", ["", "status=in_progress", "priority=high,critical", "range=7d&status=resolved&priority=critical",
                                     "range=all&category_id=none", "range=today"])
def test_every_number_on_the_page_opens_exactly_what_it_counts(page, base_url, username, filters):
    sign_in(page, username)
    page.goto(f"/app/#/dashboard{'?' + filters if filters else ''}")
    loaded(page)
    expect(page.get_by_label("Ticket counts").locator(".kpi")).to_have_count(8)
    links = page.eval_on_selector_all("[data-count][data-href]", "ns => ns.map(n => [n.dataset.href, Number(n.dataset.count)])")
    assert len(links) >= 5        # my work, the cards and SLA; charts, sparklines and arrows add more where there is data
    seen: dict[str, set[int]] = {}
    for href, count in links:
        seen.setdefault(href, set()).add(count)
    for href, counts in seen.items():
        assert counts == {list_total(base_url, username, href)}, (href, counts)
    for card in page.get_by_label("Ticket counts").locator(".kpi").all():         # an unlinked card counts nothing
        if card.locator(".kpi-link[href]").count() == 0:
            assert number(card.locator(".kpi-value")) == 0


def test_bars_and_points_open_their_lists(page, base_url):
    sign_in(page, "admin")
    loaded(page)
    bar = page.locator(".hbar-row.selectable[data-href]").first
    count = int(bar.get_attribute("data-count"))
    bar.click()
    page.wait_for_url(re.compile(r"#/tickets\?"))
    assert list_total(base_url, "admin", page.url) == count
    expect(page.locator(".pager")).to_contain_text(f"of {count}")
    page.go_back()
    loaded(page)
    point = page.locator(".line-dot[data-href]").last
    count = int(point.get_attribute("data-count"))
    point.click(force=True)
    page.wait_for_url(re.compile(r"#/tickets\?"))
    expect(page.locator(".pager, .empty").first).to_be_visible()
    assert list_total(base_url, "admin", page.url) == count


def test_the_page_loads_with_two_quick_api_calls(page):
    sign_in(page, "cleo")
    calls = []
    page.on("requestfinished", lambda r: "/api/" in r.url and calls.append((r.url, r.timing["responseEnd"])))
    page.reload()
    loaded(page)
    page.wait_for_load_state("networkidle")
    paths = sorted(url.split("/api/v2", 1)[1].split("?")[0] for url, _ in calls)
    assert paths == ["/dashboard", "/dashboard/analytics"], calls
    assert all(ms < 1000 for _, ms in calls), calls        # the 200 ms budget itself is checked server-side in tests/


def test_high_priority_card_opens_high_and_critical_unresolved_tickets(page, base_url):
    sign_in(page, "admin")
    loaded(page)
    counts = api_get(base_url, "admin", "/api/v2/dashboard?range=30d")["counts"]
    kpi(page, "High priority, unresolved").locator(".kpi-link").click()
    on_ticket_list(page)
    expect(page.get_by_label("Priority", exact=True)).to_have_value("high,critical")
    expect(page.get_by_label("Unresolved only")).to_be_checked()
    expect(page.get_by_label("Filters from the dashboard")).to_contain_text("Created:")
    expect(page.locator(".pager")).to_contain_text(f"of {counts['high_priority_open']}")
    priorities = page.locator("tbody td[data-label='Priority']").all_inner_texts()
    assert priorities and set(priorities) <= {"High", "Critical"}


def test_unresolved_and_open_are_different_figures(page, base_url):
    sign_in(page, "admin")
    loaded(page)
    data = api_get(base_url, "admin", "/api/v2/dashboard?range=30d")
    counts = page.get_by_label("Ticket counts")
    expect(counts.locator(".kpi").first).to_contain_text(f"{data['counts']['open']} unresolved")
    assert number(kpi(page, "Open").locator(".kpi-value")) == data["by_status"]["new"]
    expect(counts).not_to_contain_text("still open")
    expect(page.get_by_role("heading", name="Unresolved tickets by age")).to_be_visible()


def test_filters_and_range_live_in_the_url_and_show_as_chips(page, base_url):
    sign_in(page, "admin")
    page.goto("/app/#/dashboard?status=in_progress&priority=high")
    loaded(page)
    chips, counts = page.get_by_label("Active filters"), page.get_by_label("Ticket counts")
    expect(chips.get_by_role("button")).to_have_count(2)
    expect(counts).to_contain_text("of filtered tickets")
    expect(counts).not_to_contain_text("of all tickets")

    chips.get_by_role("button", name="Remove filter Status: In progress").click()
    expect(chips.get_by_role("button")).to_have_count(1)
    expect(page.get_by_label("Status", exact=True)).to_have_value("")
    assert "status=" not in page.url and "priority=high" in page.url
    chips.get_by_role("button", name="Remove filter Priority: High").click()
    expect(chips.get_by_role("button")).to_have_count(0)
    expect(counts).to_contain_text("of all tickets")

    page.get_by_role("button", name="7 days").click()
    expect(page.get_by_role("button", name="7 days")).to_have_attribute("aria-pressed", "true")
    assert "range=7d" in page.url
    page.get_by_label("Customer", exact=True).select_option(index=1)
    loaded(page)
    shared = page.url
    page.goto("/app/#/tickets")
    page.goto(shared)                                             # a shared link opens the same view
    loaded(page)
    expect(page.get_by_role("button", name="7 days")).to_have_attribute("aria-pressed", "true")
    expect(chips).to_contain_text("Customer:")


def test_a_custom_range_is_checked_before_it_is_used(page):
    sign_in(page, "admin")
    loaded(page)
    page.get_by_role("button", name="Custom").click()
    form = page.get_by_role("form", name="Custom date range")
    form.get_by_label("From").fill("2026-12-10")
    form.get_by_label("To").fill("2026-12-01")
    form.get_by_role("button", name="Apply").click()
    expect(form.get_by_role("alert")).to_have_text("The start must be on or before the end.")
    assert "range=custom" not in page.url
    start = (date.today() - timedelta(days=3)).isoformat()
    form.get_by_label("From").fill(start)
    form.get_by_label("To").fill(date.today().isoformat())
    form.get_by_role("button", name="Apply").click()
    loaded(page)
    assert f"range=custom&from={start}" in page.url
    expect(page.locator(".period-note")).to_contain_text("Arrows compare with the previous 4 days")


def test_sla_and_my_work_link_to_their_lists(page, base_url):
    sign_in(page, "cleo")
    loaded(page)
    sla = page.locator(".sla-card")
    for state in ("Breached", "At risk", "On track"):
        expect(sla.locator(".sla-badge", has_text=state)).to_be_visible()
    expect(sla).to_contain_text("Targets: Critical 4 h · High 8 h · Medium 24 h · Low 72 h")
    expect(sla.get_by_role("link", name="Edit targets")).to_have_count(0)            # admins only
    work = page.get_by_role("region", name="My work")
    for label in ("Assigned to me", "Overdue", "Waiting on me"):
        expect(work.get_by_role("link", name=label)).to_be_visible()
    work.get_by_role("link", name="Assigned to me").click()
    on_ticket_list(page)
    expect(page.get_by_label("Assignee", exact=True)).to_have_value("me")


def test_admins_edit_sla_targets_from_the_dashboard(page, base_url):
    sign_in(page, "admin")
    loaded(page)
    page.locator(".sla-card").get_by_role("link", name="Edit targets").click()
    field = page.get_by_label("Critical (hours)")
    expect(field).to_be_focused()
    field.fill("0")
    page.get_by_role("button", name="Save targets").click()
    expect(page.get_by_text("Use from 0.1 to 8760 hours (a year).")).to_be_visible()
    field.fill("3")
    page.get_by_role("button", name="Save targets").click()
    expect(page.get_by_text("SLA targets saved")).to_be_visible()
    page.goto("/app/#/dashboard")
    expect(page.locator(".sla-card")).to_contain_text("Critical 3 h")
    page.goto("/app/#/admin?section=sla")
    page.get_by_label("Critical (hours)").fill("4")                 # back to the default for the other tests
    page.get_by_role("button", name="Save targets").click()
    expect(page.get_by_text("SLA targets saved")).to_be_visible()


def test_refresh_updates_in_place_and_says_when(page):
    page.clock.install()
    sign_in(page, "admin")
    loaded(page)
    expect(page.locator(".dash-updated")).to_have_text(re.compile(r"^Last updated \d"))
    page.locator(".hbar-row.selectable").first.focus()
    key = page.evaluate("[document.activeElement.dataset.href, document.activeElement.className]")
    height = page.evaluate("document.documentElement.scrollHeight")
    page.clock.fast_forward(61_000)                                  # the minute timer fires, as it would on its own
    expect(page.locator(".skeleton")).to_have_count(0)               # no skeletons on a refresh
    page.wait_for_load_state("networkidle")
    assert page.evaluate("[document.activeElement.dataset.href, document.activeElement.className]") == key
    assert abs(page.evaluate("document.documentElement.scrollHeight") - height) < 4


def test_a_failed_call_shows_retry(page):
    sign_in(page, "admin")
    loaded(page)
    page.route("**/api/v2/dashboard/analytics*", lambda route: route.fulfill(status=409, json={"error": {"code": "down", "message": "Analytics are down"}}))
    page.get_by_role("button", name="90 days").click()
    alert = page.locator("[data-part=analytics] [role=alert]")
    expect(alert).to_contain_text("Analytics are down")
    expect(page.get_by_label("Ticket counts")).to_be_visible()      # the summary still shows
    page.unroute("**/api/v2/dashboard/analytics*")
    alert.get_by_role("button", name="Try again").click()
    loaded(page)


def test_an_empty_period_says_so(page):
    sign_in(page, "admin")
    page.goto("/app/#/dashboard?range=custom&from=2025-01-01&to=2025-01-02")
    loaded(page)
    expect(page.get_by_text("No tickets were created in")).to_be_visible()
    expect(page.locator("[data-part=analytics]")).to_contain_text("Nothing was created or resolved")


def test_night_mode_is_remembered_per_user(page):
    switch = page.locator("#theme-switch")
    theme = lambda: page.evaluate("document.documentElement.dataset.theme")    # noqa: E731
    sign_in(page, "cleo")
    if theme() != "dark":
        switch.click()
    assert theme() == "dark"
    page.get_by_role("button", name="Sign out").click()
    sign_in(page, "uma")
    if theme() != "light":
        switch.click()
    assert theme() == "light"
    page.get_by_role("button", name="Sign out").click()
    sign_in(page, "cleo")
    assert theme() == "dark"
    page.reload()
    loaded(page)
    assert theme() == "dark"
    found = [(v["id"], [n["target"] for n in v["nodes"]][:3]) for v in Axe().run(page).response["violations"]]
    assert not found, found                                         # night mode passes the same checks
    switch.click()
    assert theme() == "light"


@pytest.mark.parametrize("width", [360, 768, 1920])
def test_no_sideways_scrolling_from_phones_to_wide_screens(page, width):
    page.set_viewport_size({"width": width, "height": 900})
    sign_in(page, "admin")
    loaded(page)
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth"), width


def test_charts_have_names_and_text_summaries(page):
    sign_in(page, "admin")
    loaded(page)
    plots = page.locator(".line-plot svg[role=img]")
    expect(plots).to_have_count(2)
    for plot in plots.all():
        assert len(plot.get_attribute("aria-label") or "") > 30
    expect(page.locator(".chart-summary").first).to_contain_text("created and")
    table = page.locator("details.chart-data").first
    table.locator("summary").click()
    expect(table.locator("tbody tr").first).to_be_visible()
    assert table.locator("a[data-count]").count() > 0


def test_resolve_times_read_naturally(page, base_url):
    sign_in(page, "admin")
    shown = page.evaluate("""async () => {
        const { formatDuration } = await import("/app/js/ui.js");
        return [20, 120, 3600, 12600, 86400, 187200, null].map(formatDuration);
    }""")
    assert shown == ["< 1 min", "2 min", "1 h", "3.5 h", "1 d", "2 d 4 h", "—"]


def test_resolved_or_closed_counts_every_ticket_and_explains_imports(page, base_url):
    sign_in(page, "admin")
    loaded(page)
    by_status = api_get(base_url, "admin", "/api/v2/dashboard?range=30d")["by_status"]
    resolution = api_get(base_url, "admin", "/api/v2/dashboard/analytics?range=30d")["resolution"]
    card = kpi(page, "Resolved or closed")
    expect(card.locator(".kpi-value")).to_have_text(f"{by_status['resolved'] + by_status['closed']:,}")
    expect(card).to_contain_text(f"{resolution['done_without_history']} imported already resolved")
    assert "no record of when" in card.get_attribute("title")


def test_the_form_refuses_an_opened_date_in_the_future(page, base_url):
    sign_in(page, "cleo")
    page.goto("/app/#/tickets/new")
    page.get_by_label("Title").fill("Projector will not start")
    opened = page.get_by_label("Opened on")
    assert opened.get_attribute("max") == date.today().isoformat()
    opened.fill((date.today() + timedelta(days=2)).isoformat())
    page.get_by_role("button", name="Create ticket").click()
    expect(page.get_by_text("The opened date cannot be in the future.")).to_be_visible()
    assert page.url.endswith("#/tickets/new")


def test_zero_warnings_stay_quiet_and_arrows_need_an_earlier_period(page, base_url):
    sign_in(page, "admin")
    page.goto("/app/#/dashboard?range=all")
    loaded(page)
    data = api_get(base_url, "admin", "/api/v2/dashboard?range=all")
    expect(page.locator(".kpi-trend")).to_have_count(0)                     # all time: nothing earlier to compare
    states = {s["key"]: s["value"] for s in data["sla"]["states"]}
    for key, value in states.items():
        card = page.locator(f"[data-sla={key}]")
        if key != "on_track":
            expect(card).to_have_class(re.compile("tone-quiet" if value == 0 else "tone-(red|amber)"))
    for card in page.locator(".tone-quiet").all():
        assert card.locator(".kpi-value, .work-value, .sla-value").first.inner_text() == "0"
    expect(page.locator(".activity-table")).not_to_contain_text("corrected the opened date")

