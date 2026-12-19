"""Minimal mode in a real browser (tap-data spec
docs/superpowers/specs/2026-12-19-minimal-mode-design.md sec-4.3).

While data/site_meta.json carries "minimal_mode", the page shows a notice
and hides every public intake control (Ask TAP buttons, Triage this,
Request an update) on every device, owner mode included. The Ask TAP tab
and its answers stay. Tour steps and "?" markers on hidden buttons go too.
site_meta.json is served by a route here, so the real file is untouched.

Run:  pytest -q tests/py/test_minimal_mode_browser.py
"""
import functools
import http.server
import json
import pathlib
import threading

import pytest

from test_reporting_cards_browser import _TRIAGE_FIXTURE

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = pathlib.Path(__file__).parents[2]
ABREGO = "abrego-garcia-vindictive-prosecution-2025-2026"
NOTICE = "Curated tracker updates are paused since Dec 19, 2026. Reporting still updates."
META_ON = {"updated": "2026-12-20", "minimal_mode": {"since": "2026-12-19"}}
META_OFF = {"updated": "2026-12-20"}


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


def _brief_check_body(tagged=True):
    """The real prosecution.json with brief_check set on the ABREGO entry
    (tagged) or removed from it (untagged), so no test depends on whether
    the live data carries a marker."""
    entries = json.loads((ROOT / "data" / "prosecution.json").read_text())
    for e in entries:
        if e.get("id") == ABREGO:
            if tagged:
                e["brief_check"] = "2026-12-23"
            else:
                e.pop("brief_check", None)
    return json.dumps(entries)


def _page(browser, site_url, meta, owner=False, query="", prosecution_patch=False,
          viewport=None):
    context = browser.new_context(viewport=viewport or {"width": 1440, "height": 900})
    if prosecution_patch:
        body = _brief_check_body(tagged=prosecution_patch != "untagged")
        context.route("**/data/prosecution.json",
                      lambda route: route.fulfill(status=200, content_type="application/json", body=body))
    context.route("**/data/site_meta.json",
                  lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(meta)))
    if owner:
        context.add_init_script("localStorage.setItem('tap-owner', '1')")
    # The Reporting fixture from the Reporting cards tests (one promoted, one
    # declined, one never-triaged post).
    context.route("**/data/tracker.json",
                  lambda route: route.fulfill(status=200, content_type="application/json", body=_TRIAGE_FIXTURE))
    page = context.new_page()
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(1200)
    return context, page


def _open_curated(page):
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:['prosecution/{ABREGO}']}}, {{}})")
    page.wait_for_timeout(800)


def _open_reporting(page):
    """Opens the fixture's never-triaged Reporting card (it has a Triage
    button when the mode is off) and returns it."""
    page.click("#more-menu-btn")
    page.click('#more-menu .tracker-menu-opt[data-value="tracker"]')
    page.wait_for_function("reportingLoaded", timeout=60000)
    page.wait_for_timeout(500)
    card = page.locator('#headlines-view .reporting-card[data-entry-id="tri-never"]')
    card.locator(".reporting-what").click()
    page.wait_for_timeout(300)
    return card


def test_notice_shown_and_ask_buttons_hidden(browser, site_url):
    context, page = _page(browser, site_url, META_ON)
    notice = page.locator("#minimal-mode-notice")
    assert notice.is_visible()
    assert notice.text_content().strip() == NOTICE
    assert not page.locator("#suggest-claim-link").is_visible()
    assert page.locator('.tour-help[data-help="suggest-topic"]:visible').count() == 0
    context.close()


def test_request_update_hidden_but_last_verified_stays(browser, site_url):
    context, page = _page(browser, site_url, META_ON)
    _open_curated(page)
    entry = page.locator("#entries .entry.open")
    assert entry.locator(".request-update-btn").count() == 1
    assert not entry.locator(".request-update-btn").is_visible()
    assert entry.locator(".update-request-row .field-value").first.is_visible()
    assert "Last updated and verified" in entry.locator(".update-request-row").first.text_content()
    assert entry.locator('.tour-help[data-help="request-update"]:visible').count() == 0
    context.close()


@pytest.mark.parametrize("owner", [False, True])
def test_triage_hidden_on_every_device(browser, site_url, owner):
    context, page = _page(browser, site_url, META_ON, owner=owner, query="?cards=1")
    card = _open_reporting(page)
    assert card.locator(".triage-btn:visible").count() == 0
    context.close()


def test_ask_tap_view_keeps_answers_but_hides_ask_row(browser, site_url):
    context, page = _page(browser, site_url, META_ON)
    page.evaluate("TAPTour.runAction({name:'open-tracker', args:['communitytopics']}, {})")
    page.wait_for_timeout(800)
    assert page.locator("#asktap-intro").is_visible()
    assert not page.locator("#asktap-ask-btn").is_visible()
    assert not page.locator(".asktap-ask-row").is_visible()
    assert page.locator("#entries .entry").count() > 0
    context.close()


def test_tour_targets_on_hidden_buttons_are_missing(browser, site_url):
    # A missing target makes the tour player skip the step (tour.js goTo).
    context, page = _page(browser, site_url, META_ON)
    assert page.evaluate("TAPTour.findTarget('suggest-topic', {})") is None
    _open_curated(page)
    assert page.evaluate(f"TAPTour.findTarget('request-update', {{tracker:'prosecution', id:'{ABREGO}'}})") is None
    context.close()


def test_mode_off_shows_everything(browser, site_url):
    context, page = _page(browser, site_url, META_OFF)
    assert not page.locator("#minimal-mode-notice").is_visible()
    assert page.locator("#suggest-claim-link").is_visible()
    assert page.evaluate("TAPTour.findTarget('suggest-topic', {}).id") == "suggest-claim-link"
    _open_curated(page)
    assert page.locator("#entries .entry.open .request-update-btn").is_visible()
    context.close()


def test_mode_off_shows_triage(browser, site_url):
    # Guards the hidden-triage test above against passing vacuously.
    context, page = _page(browser, site_url, META_OFF, query="?cards=1")
    card = _open_reporting(page)
    assert card.locator(".triage-btn:visible").count() == 1
    context.close()


# --- Brief-check tag (tap-data spec docs/superpowers/specs/2026-12-19-brief-check-tag-design.md) ---

def test_brief_check_tag_shows_with_mode_on(browser, site_url):
    context, page = _page(browser, site_url, META_ON, prosecution_patch=True)
    _open_curated(page)
    tag = page.locator("#entries .entry.open .update-request-row .brief-check-tag")
    assert tag.is_visible()
    assert tag.text_content() == " · brief check"
    context.close()


def test_brief_check_tag_shows_with_mode_off(browser, site_url):
    context, page = _page(browser, site_url, META_OFF, prosecution_patch=True)
    _open_curated(page)
    tag = page.locator("#entries .entry.open .update-request-row .brief-check-tag")
    assert tag.is_visible()
    assert tag.text_content() == " · brief check"
    context.close()


def test_no_tag_without_brief_check(browser, site_url):
    context, page = _page(browser, site_url, META_OFF, prosecution_patch="untagged")
    _open_curated(page)
    assert page.locator("#entries .entry.open .update-request-row").count() >= 1
    assert page.locator(".brief-check-tag").count() == 0
    context.close()


def test_brief_check_tag_fits_phone_width(browser, site_url):
    context, page = _page(browser, site_url, META_ON, prosecution_patch=True,
                          viewport={"width": 390, "height": 844})
    _open_curated(page)
    assert page.locator("#entries .entry.open .brief-check-tag").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    context.close()


def test_brief_check_tag_is_no_louder_than_its_line(browser, site_url):
    # Spec sec-2 anti-goal: the tag must not read as a status, so it keeps
    # the freshness line's own color (italics alone set it apart).
    context, page = _page(browser, site_url, META_OFF, prosecution_patch=True)
    _open_curated(page)
    colors = page.evaluate("""() => {
      const tag = document.querySelector('#entries .entry.open .brief-check-tag');
      return [getComputedStyle(tag).color, getComputedStyle(tag.parentElement).color];
    }""")
    assert colors[0] == colors[1]
    context.close()


def test_search_finds_the_brief_check_tag(browser, site_url):
    # The tag is visible, so global search finds it (visibleSearchText).
    context, page = _page(browser, site_url, META_OFF, prosecution_patch=True)
    page.fill("#global-search", '"brief check"')
    curated = '#entries section.search-group[data-group="curated"]'
    page.wait_for_selector(curated, timeout=20000)
    page.wait_for_timeout(500)
    assert "Abrego" in page.locator(curated).inner_text()
    context.close()


def test_brief_check_tap_opens_its_explanation_on_a_phone(browser, site_url):
    # Phones show no hover titles, so a tap on the tag opens the same text
    # as a line under the date; a second tap closes it.
    context, page = _page(browser, site_url, META_OFF, prosecution_patch=True,
                          viewport={"width": 390, "height": 844})
    _open_curated(page)
    btn = page.locator("#entries .entry.open .brief-check-btn")
    note = page.locator("#entries .entry.open .brief-check-note")
    assert not note.is_visible()
    btn.click()
    assert note.is_visible()
    assert btn.get_attribute("aria-expanded") == "true"
    assert note.text_content() == ("Rechecked briefly while full updates were paused; "
                                   "a full recheck is queued.")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    btn.click()
    assert not note.is_visible()
    assert btn.get_attribute("aria-expanded") == "false"
    context.close()
