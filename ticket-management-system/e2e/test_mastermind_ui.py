"""MasterMind AI on the live scratch server."""
from conftest import sign_in
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect


def test_create_shortcut_and_typed_navigation(page):
    sign_in(page, "uma")
    page.locator(".mm-launch").click()
    page.get_by_role("button", name="Create a ticket", exact=True).click()
    expect(page.get_by_label("Title", exact=True)).to_be_visible()
    expect(page.locator(".mm-panel")).to_be_hidden()
    page.get_by_label("Title", exact=True).fill("Unsaved laptop issue")
    page.locator(".mm-launch").click()
    page.locator(".mm-form textarea").fill("Create a ticket")
    page.locator(".mm-send").click()
    expect(page.locator(".mm-panel")).to_be_hidden()
    expect(page.get_by_label("Title", exact=True)).to_have_value("Unsaved laptop issue")
    page.goto("/app/#/dashboard")
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".mm-launch").click()
    page.locator(".mm-form textarea").fill("Can you create a ticket?")
    page.locator(".mm-send").click()
    expect(page.locator(".mm-panel")).to_be_hidden()
    expect(page.get_by_label("Title", exact=True)).to_be_visible()


def test_chat_preview_and_history(page):
    sign_in(page, "uma")
    page.locator(".mm-launch").click()
    page.locator(".mm-form textarea").fill("Create a ticket for VPN fails for everyone")
    page.locator(".mm-send").click()
    expect(page.locator(".mm-buttons")).to_contain_text("Confirm")
    page.locator(".mm-buttons .mm-action").click()
    expect(page.locator(".mm-log")).to_contain_text("was created")
    page.locator(".mm-form textarea").fill("summarize that ticket")
    page.locator(".mm-send").click()
    expect(page.locator(".mm-ticket")).to_contain_text("VPN fails")
    page.get_by_role("button", name="New chat", exact=True).click()
    expect(page.locator(".mm-msg")).to_have_count(0)
    page.get_by_role("button", name="Chat history").click()
    page.locator(".mm-history button").last.click()
    expect(page.locator(".mm-ticket")).to_contain_text("VPN fails")
    page.get_by_role("button", name="Minimize").click()
    page.locator(".sign-out").click()
    expect(page.locator(".mm-launch")).to_have_count(0)
    sign_in(page, "admin")
    page.locator(".mm-launch").click()
    expect(page.locator(".mm-msg")).to_have_count(0)


def test_mobile_widget(page):
    page.set_viewport_size({"width": 360, "height": 740})
    page.emulate_media(color_scheme="dark", reduced_motion="reduce")
    sign_in(page, "admin")
    page.locator(".mm-launch").click()
    page.get_by_role("button", name="Explore dashboard").click()
    expect(page.locator(".mm-log")).to_contain_text("visible tickets")
    assert page.locator(".mm-panel").evaluate("(el) => el.scrollWidth <= el.clientWidth")
    assert not Axe().run(page, context=".mm").response["violations"]
    page.keyboard.press("Escape")
    expect(page.locator(".mm-launch")).to_be_visible()


def test_embedded_assistant_tools(page):
    sign_in(page, "admin")
    page.locator(".mm-launch").click()
    page.locator(".mm-suggestions").get_by_text("Ask assistant").click()
    tool = page.locator(".mm-tool")
    tool.get_by_label("Your question").fill("Show me T-101")
    tool.get_by_role("button", name="Ask", exact=True).click()
    expect(tool.locator(".answer-text")).to_contain_text("T-101", timeout=15000)
    expect(tool.locator(".meta")).to_contain_text("get_record")
    page.get_by_role("button", name="New chat", exact=True).click()
    page.locator(".mm-suggestions").get_by_text("SLA risk").click()
    expect(tool.get_by_label("Estimated hours")).to_be_visible()
    ids = page.evaluate("() => [...document.querySelectorAll('[id]')].map((el) => el.id)")
    assert len(ids) == len(set(ids)), "the chat's form copies must not repeat an id"
    assert tool.evaluate("(el) => el.scrollWidth <= el.clientWidth")
