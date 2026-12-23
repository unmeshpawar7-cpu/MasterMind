"""The browser UI is served by the API with a strict Content-Security-Policy, and its modules all exist."""
import re
from pathlib import Path

from app.api.main import WEB_DIR

IMPORT = re.compile(r'^import .* from "(\.[^"]+)";', re.MULTILINE)


def test_root_serves_the_support_portal_and_links_into_the_ui(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 200 and "<script" not in r.text.lower() and 'href="/app/#/login"' in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_ui_page_and_policy(client):
    r = client.get("/app/")
    assert r.status_code == 200 and '<script type="module" src="js/app.js">' in r.text
    policy = r.headers["content-security-policy"]
    assert "script-src 'self'" in policy and "frame-ancestors 'none'" in policy and "unsafe" not in policy
    for asset in ("css/theme.css", "css/styles.css", "js/app.js", "favicon.svg"):
        assert client.get(f"/app/{asset}").status_code == 200


def test_one_theme_serves_the_portal_the_app_and_the_chat(client):
    """The landing page and the app once used different colours: the brand now lives in theme.css alone."""
    for page in ("/", "/help", "/app/"):
        html = client.get(page).text
        assert html.index("css/theme.css") < html.index("css/portal.css" if page != "/app/" else "css/styles.css"), page
    for sheet in ("styles.css", "portal.css", "mastermind.css"):
        text = (WEB_DIR / "css" / sheet).read_text(encoding="utf-8").lower()
        for colour in ("#2563eb", "#1d4ed8", "#0f1e3d", "#047857", "#087f8c", "#00a651", "#5229ce"):
            assert colour not in text, f"{sheet} sets {colour}: take brand colours from theme.css"


def test_browsers_revalidate_the_ui_so_releases_never_mix(client):
    for path in ("/app/", "/app/js/app.js", "/app/js/ui.js", "/app/js/views/dashboard.js", "/app/css/styles.css"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache", path
        assert r.headers.get("etag"), path
        assert client.get(path, headers={"If-None-Match": r.headers["etag"]}).status_code == 304, path
    assert client.get("/health").headers.get("cache-control") != "no-cache"


def test_every_imported_module_exists():
    modules = list((WEB_DIR / "js").rglob("*.js"))
    assert len(modules) >= 10
    for module in modules:
        for target in IMPORT.findall(module.read_text(encoding="utf-8")):
            assert (module.parent / target).resolve().is_file(), f"{module.name} imports missing {target}"


def test_ui_never_writes_html_from_data():
    for module in (WEB_DIR / "js").rglob("*.js"):
        text = module.read_text(encoding="utf-8")
        assert "innerHTML" not in text and "insertAdjacentHTML" not in text and "eval(" not in text, module.name


def test_index_has_no_inline_script_or_style():
    html = Path(WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert "<style" not in html and "style=" not in html
    assert all("src=" in tag for tag in re.findall(r"<script[^>]*>", html))


def test_every_stylesheet_closes_each_block():
    """One missing closing brace once left the rest of styles.css inside a phone-only @media block."""
    for sheet in sorted((WEB_DIR / "css").glob("*.css")):
        text = re.sub(r"/\*.*?\*/", "", sheet.read_text(encoding="utf-8"), flags=re.S)
        depth = 0
        for char in text:
            depth += (char == "{") - (char == "}")
            assert depth >= 0, f"{sheet.name}: a }} closes a block that was never opened"
        assert depth == 0, f"{sheet.name}: {depth} block(s) never closed"
