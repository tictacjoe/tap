"""Cards as the default layout (cards cutover, 2026-12-06; spec tap-data/docs/
superpowers/specs/2026-12-06-cards-cutover-design.md). No query string means
cards; ?cards=0 shows the old rows. Server/browser fixtures copied from
test_harms_cards_browser.py; skips without Playwright/Chromium."""

import json
import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parent



class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site_url():
    handler = functools.partial(_Quiet, directory=str(SITE_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Exception as exc:
            pytest.skip(f"Chromium not available for Playwright: {exc}")
        yield instance
        instance.close()


def _open(browser, site_url, url_tail, **ctx):
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 900}}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html" + url_tail, wait_until="networkidle")
    return page, errors


def _has_class(page, name):
    return page.evaluate(f"document.documentElement.classList.contains('{name}')")


def test_no_query_is_cards(browser, site_url):
    page, errors = _open(browser, site_url, "")
    assert _has_class(page, "cards-mode")
    assert page.locator("#tracker-menu-btn").is_visible()
    assert errors == []
    page.context.close()


def test_cards_zero_is_old_layout(browser, site_url):
    page, errors = _open(browser, site_url, "?cards=0")
    assert not _has_class(page, "cards-mode")
    # The old Records landing hides #tabs; its sign is the browse chips and no card tracker menu.
    assert page.locator("#browse-chips .browse-chip").first.is_visible()
    assert not page.locator("#tracker-menu-btn").is_visible()
    assert errors == []
    page.context.close()


def test_tags_zero_without_cards_param(browser, site_url):
    page, errors = _open(browser, site_url, "?tags=0")
    assert _has_class(page, "tags-off")
    assert errors == []
    page.context.close()


def test_deep_link_opens_cards_entry(browser, site_url):
    # An entry link shared without any query string (Review Focus 2).
    entry_id = json.loads((SITE_DIR / "data" / "index" / "prosecution.json").read_text(encoding="utf-8"))[0]["id"]
    page, errors = _open(browser, site_url, f"#prosecution/{entry_id}")
    page.locator(".entry-cardmode").first.wait_for(state="visible", timeout=30000)
    assert _has_class(page, "cards-mode")
    assert errors == []
    page.context.close()


_NO_KEY = """() => ({
  toggles: document.querySelectorAll('.status-key-toggle').length,
  keys: [...document.querySelectorAll('.status-key')].filter(e => e.offsetParent !== null).length,
})"""


def test_no_status_key_link_in_cards(browser, site_url):
    # The fold-out is gone from every cards view: DAI, Records, a Who page
    # and a search (the dropdown rows and the Who button titles say it now).
    page, errors = _open(browser, site_url, "")
    page.evaluate("switchToTracker('dai')")
    page.wait_for_selector("#entries .entry-cardmode")
    assert page.evaluate(_NO_KEY) == {"toggles": 0, "keys": 0}

    page.evaluate("showAllTrackers()")
    page.wait_for_selector("#headlines-view .entry-cardmode")
    assert page.evaluate(_NO_KEY) == {"toggles": 0, "keys": 0}

    page.context.close()

    page, errors = _open(browser, site_url, "#who/kristi-noem")
    page.wait_for_selector(".who-status-btn")
    assert page.evaluate(_NO_KEY) == {"toggles": 0, "keys": 0}
    page.context.close()

    page, errors2 = _open(browser, site_url, "")
    page.fill("#global-search", "tariff")
    page.wait_for_selector("#entries .entry-cardmode")
    assert page.evaluate(_NO_KEY) == {"toggles": 0, "keys": 0}
    errors += errors2
    assert errors == []
    page.context.close()
