"""Browser tests for the Copy text button on an opened entry's full-story card
(Joe 2026-12-19: copy the story out to read aloud in another app). The site
is served from this repo's own directory on a free port. navigator.clipboard
is swapped for a fake that records what it is handed, so no clipboard
permission is needed. Skips if Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

# Records every clipboard write in window.__copied.
_FAKE_CLIPBOARD = """(() => {
    window.__copied = [];
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
        writeText: text => { window.__copied.push(text); return Promise.resolve(); },
    }});
})();"""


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


def _open_card(browser, site_url, key="govservices", viewport=None):
    """Cards are the default layout: open the tab's first card."""
    context = browser.new_context(viewport=viewport or {"width": 1280, "height": 900})
    context.add_init_script(_FAKE_CLIPBOARD)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.evaluate(f"goToTrackerHome('{key}')")
    page.wait_for_timeout(800)
    page.evaluate(f"ensureFullEntries(TRACKERS['{key}'].trackerKey || TRACKERS['{key}'].kind)")
    page.wait_for_timeout(800)
    card = page.locator("#entries .entry-cardmode").first
    # openEntryCard, not a click on .card-head: a click there can land on
    # the Who link and leave the tab.
    page.evaluate("openEntryCard(document.querySelector('#entries .entry-cardmode'))")
    page.wait_for_timeout(600)
    # The story card sits in a collapsed "What happened" fold: open it, as a
    # reader would, so the button shows.
    card.locator(".opened-story > details.opened-fold > summary").click()
    page.wait_for_timeout(200)
    return page, card, errors


@pytest.mark.parametrize("key", ["govservices", "prosecution", "deregulation"])
def test_copy_text_copies_story_paragraphs(browser, site_url, key):
    page, card, errors = _open_card(browser, site_url, key)
    btn = card.locator(".opened-story .story-copy-btn")
    assert btn.is_visible()
    expected = card.evaluate("""c => [...c.querySelectorAll('.opened-story p')]
        .map(p => p.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean).join('\\n\\n')""")
    assert expected
    btn.click()
    page.wait_for_timeout(200)
    copied = page.evaluate("window.__copied")
    assert copied == [expected]
    assert "Copy text" not in copied[0]
    assert "Read the full story" not in copied[0]
    assert btn.text_content() == "Copied!"
    assert errors == []


def test_copy_click_keeps_card_open(browser, site_url):
    page, card, _ = _open_card(browser, site_url)
    card.locator(".opened-story .story-copy-btn").click()
    page.wait_for_timeout(200)
    assert card.locator(".opened-story").is_visible()


def test_copy_button_fits_phone_width(browser, site_url):
    page, card, _ = _open_card(browser, site_url, viewport={"width": 390, "height": 844})
    assert card.locator(".opened-story .story-copy-btn").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
