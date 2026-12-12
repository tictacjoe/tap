"""TAP Guide hooks in a real browser (2026-12-08).

window.TAPGuideHooks lets the guide (tap-data guide/) open entries and Who
pages and find fact elements by their data-fact markers. The hooks add no UI:
the page must look the same with or without them.
"""
import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = pathlib.Path(__file__).parents[2]
ABREGO = "abrego-garcia-vindictive-prosecution-2025-2026"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site_url():
    handler = functools.partial(_Quiet, directory=str(ROOT))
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


@pytest.fixture
def page(browser, site_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.evaluate("window.__views = []; TAPGuideHooks.onViewChange(v => window.__views.push(v))")
    yield page
    context.close()


def _open_abrego(page):
    ok = page.evaluate(f"TAPGuideHooks.openEntry('prosecution', '{ABREGO}')")
    page.wait_for_timeout(600)
    return ok


def test_open_entry_opens_the_card(page):
    assert _open_abrego(page) is True
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.evaluate(f"TAPGuideHooks.entryElement('{ABREGO}').classList.contains('open')")


def test_open_entry_unknown_tracker_is_false(page):
    assert page.evaluate("TAPGuideHooks.openEntry('nope', 'x')") is False


def test_find_fact_key_event(page):
    _open_abrego(page)
    text = page.evaluate(f"TAPGuideHooks.findFact('{ABREGO}', 'key_events/3').textContent")
    assert "Supreme Court order" in text


def test_find_fact_missing_is_null(page):
    _open_abrego(page)
    assert page.evaluate(f"TAPGuideHooks.findFact('{ABREGO}', 'key_events/999')") is None
    assert page.evaluate("TAPGuideHooks.findFact('no-such-entry', 'glance/what')") is None


def test_back_returns_to_prior_view(page):
    before = page.evaluate("activeTracker")
    _open_abrego(page)
    page.go_back()
    page.wait_for_timeout(600)
    assert page.evaluate("activeTracker") == before


def test_on_view_change_fires_on_open_and_back(page):
    _open_abrego(page)
    page.go_back()
    page.wait_for_timeout(600)
    views = page.evaluate("window.__views")
    assert views[0] == {"type": "entry", "tracker": "prosecution", "id": ABREGO, "slug": None}
    assert len(views) == 2
    # Back lands on the view the page started on, not on the entry again.
    assert views[1] != views[0]


def test_open_who(page):
    assert page.evaluate("TAPGuideHooks.openWho('pam-bondi')") is True
    page.wait_for_timeout(600)
    assert page.evaluate("activeTracker === WHO_VIEW")
    assert page.evaluate("window.__views")[-1] == {"type": "who", "tracker": None, "id": None, "slug": "pam-bondi"}


def test_page_renders_identically_without_the_guide(page):
    # No guide UI exists on the plain site.
    assert page.evaluate("document.querySelectorAll('[class*=\"guide\"], [id*=\"guide\"]').length") == 0
    _open_abrego(page)
    # The same elements, measured with and without their data-fact attributes.
    page.evaluate("window.__els = [...document.querySelectorAll('#entries .entry, #entries [data-fact]')]")
    assert page.evaluate("window.__els.filter(e => e.hasAttribute('data-fact')).length") > 0
    # Page coordinates, after the open's smooth scroll has settled.
    page.wait_for_timeout(1500)
    boxes = """window.__els.map(e => { const r = e.getBoundingClientRect();
               return [r.left + scrollX, r.top + scrollY, r.width, r.height].join(","); })"""
    with_markers = page.evaluate(boxes)
    page.evaluate("document.querySelectorAll('[data-fact]').forEach(e => e.removeAttribute('data-fact'))")
    assert page.evaluate(boxes) == with_markers
