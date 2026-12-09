"""Guided tours: target and action registries in a real browser (2026-12-08).

tour.js builds window.TAPTour. This file covers the registry layer (Task 2):
findTarget() resolves a named target to an element, runAction() performs a
named action, and ensureLoaded()/load() manage tours/tours.json. Task 3 adds
the player: start/next/back/stop, the card and spotlight, keys, analytics
events, skipped steps, and the exits (Back, Start Over, home link). Later
tasks add the menu and markers tests to this file.

Run:  pytest -q test_tours_browser.py
"""
import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = pathlib.Path(__file__).parent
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
    yield page
    context.close()


def test_registry_lists_names(page):
    reg = page.evaluate("TAPTour.registry()")
    assert {"none", "search-box", "entry-status", "sources", "confidence-note"} <= set(reg["targets"])
    assert {"open-entry", "type-search", "clear-search", "open-tracker", "scroll-to"} == set(reg["actions"])


def test_open_entry_then_find_sources(page):
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:['prosecution/{ABREGO}']}}, {{}})")
    page.wait_for_timeout(800)
    text = page.evaluate(f"TAPTour.findTarget('sources', {{tracker:'prosecution', id:'{ABREGO}'}}).textContent")
    assert "Sources" in text


def test_type_search_fills_box(page):
    page.evaluate("TAPTour.runAction({name:'type-search', args:['Abrego']}, {})")
    page.wait_for_timeout(1200)
    assert page.input_value("#global-search") == "Abrego"
    assert page.is_visible("#entries")


def test_unknown_target_is_null(page):
    assert page.evaluate("TAPTour.findTarget('nope', {})") is None


def test_static_targets(page):
    assert page.evaluate("TAPTour.findTarget('none', {})") is None
    assert page.evaluate("TAPTour.findTarget('search-box', {}).id") == "search-mode-box"
    assert page.evaluate("TAPTour.findTarget('tracker-tabs', {}).id") == "tracker-menu"
    assert page.evaluate("TAPTour.findTarget('suggest-topic', {}).id") == "suggest-claim-link"


def test_entry_targets_without_open_entry_are_null(page):
    assert page.evaluate("TAPTour.findTarget('entry-status', {})") is None


def test_entry_and_fact_targets(page):
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:[]}}, {{tracker:'prosecution', id:'{ABREGO}'}})")
    page.wait_for_timeout(800)
    ctx = f"{{tracker:'prosecution', id:'{ABREGO}'}}"
    assert page.evaluate(f"TAPTour.findTarget('entry', {ctx}).dataset.entryId") == ABREGO
    assert page.evaluate(f"TAPTour.findTarget('confidence-note', {ctx}) !== null")
    # fact:<field>/<key> goes through TAPGuideHooks.findFact; a missing fact is null.
    assert page.evaluate(f"TAPTour.findTarget('fact:nope/99', {ctx})") is None


def test_open_tracker_switches_view(page):
    sel = "document.querySelector('#tracker-menu-opt-prosecution').getAttribute('aria-selected')"
    page.evaluate("TAPTour.runAction({name:'open-tracker', args:['prosecution']}, {})")
    page.wait_for_timeout(500)
    assert page.evaluate(sel) == "true"
    # Switch away, then confirm it was not selected and the action selects it again.
    page.evaluate("TAPTour.runAction({name:'open-tracker', args:['all']}, {})")
    page.wait_for_timeout(500)
    assert page.evaluate(sel) == "false"
    page.evaluate("TAPTour.runAction({name:'open-tracker', args:['prosecution']}, {})")
    page.wait_for_timeout(500)
    assert page.evaluate(sel) == "true"


def test_second_typing_supersedes_first(page):
    page.evaluate("TAPTour.runAction({name:'type-search', args:['Abrego Garcia']}, {})")
    page.wait_for_timeout(150)
    page.evaluate("TAPTour.runAction({name:'type-search', args:['EPA']}, {})")
    page.wait_for_timeout(1500)
    assert page.input_value("#global-search") == "EPA"


def test_clear_search_cancels_typing(page):
    page.evaluate("TAPTour.runAction({name:'type-search', args:['Abrego Garcia']}, {})")
    page.wait_for_timeout(150)
    page.evaluate("TAPTour.runAction({name:'clear-search', args:[]}, {})")
    page.wait_for_timeout(1500)
    assert page.input_value("#global-search") == ""


def test_open_entry_unknown_returns_quickly(page):
    ms = page.evaluate("""async () => { const t = performance.now();
        await TAPTour.runAction({name:'open-entry', args:['nope/nothing']}, {});
        return performance.now() - t; }""")
    assert ms < 1000


def test_clear_search_and_unknown_action(page):
    page.fill("#global-search", "xyz")
    page.evaluate("TAPTour.runAction({name:'clear-search', args:[]}, {})")
    assert page.input_value("#global-search") == ""
    # Unknown action and null action resolve without throwing.
    page.evaluate("TAPTour.runAction({name:'bogus', args:[]}, {})")
    page.evaluate("TAPTour.runAction(null, {})")


def test_load_injects_data_without_fetching(page):
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    page.evaluate("TAPTour.load({version:1, tours:[], explanations:{}})")
    data = page.evaluate("TAPTour.ensureLoaded()")
    assert data["version"] == 1
    assert not [u for u in requests if "tours.json" in u]


def test_ensure_loaded_missing_file_is_null_and_fetches_once(page):
    requests = []
    # Force a 404 so this stays true once tours/tours.json really exists.
    page.route("**/tours/tours.json", lambda route: (requests.append(route.request.url), route.fulfill(status=404, body="")))
    assert page.evaluate("TAPTour.ensureLoaded()") is None
    assert page.evaluate("TAPTour.ensureLoaded()") is None
    assert len([u for u in requests if "tours/tours.json" in u]) == 1


# ===================================================================
# Task 3: the player (start/next/back/stop, card, spotlight, exits).
# Fixture tours come from tests/fixtures/tours, compiled by build_tours
# and injected with TAPTour.load(), so these tests never depend on the
# real tours/tours.json. basic.md has 3 steps (step 2 types "Abrego
# Garcia"); skip.md has 3 steps whose step 2 targets a missing fact.
# ===================================================================
import json  # noqa: E402
import sys  # noqa: E402

sys.path.insert(0, str(ROOT))
import build_tours  # noqa: E402

FIXTURE_TOURS = json.dumps(build_tours.build(ROOT / "tests" / "fixtures" / "tours"))
BASIC = build_tours.build(ROOT / "tests" / "fixtures" / "tours")["tours"][0]
assert BASIC["slug"] == "basic"

# GoatCounter stub: records each event path in window.__gc.
GC_STUB = "window.goatcounter = {count: o => (window.__gc = window.__gc || []).push(o.path)};"


@pytest.fixture
def phone_page(browser, site_url):
    """The site at phone size (390 x 844), as the page fixture does at desktop size."""
    context = browser.new_context(viewport={"width": 390, "height": 844})
    page = context.new_page()
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    yield page
    context.close()


def _prime(page):
    """Inject the fixture tours and the analytics stub."""
    page.evaluate(f"TAPTour.load({FIXTURE_TOURS})")
    page.evaluate(GC_STUB)


def _start(page, slug="basic", step=0):
    _prime(page)
    ok = page.evaluate(f"TAPTour.start('{slug}', {step})")
    page.wait_for_timeout(800)  # past the 250 ms and 700 ms positioning passes
    return ok


def _count(page):
    return page.text_content("#tour-step-count").strip()


def _settle_typing(page):
    """basic.md step 2 types "Abrego Garcia". The site re-renders on every
    keystroke, so typing takes several seconds here: wait for the box to be
    full, then past the player's 700 ms positioning pass."""
    page.wait_for_function(
        "document.getElementById('global-search').value === 'Abrego Garcia'", timeout=20000)
    page.wait_for_timeout(900)


def test_start_shows_card_and_spotlight(page):
    assert _start(page) is True
    assert page.is_visible("#tour-card")
    assert page.is_visible("#tour-spotlight")
    assert page.text_content("#tour-card-title").strip() == BASIC["steps"][0]["title"]
    assert _count(page) == "Step 1 of 3"
    assert page.get_attribute("#tour-card", "role") == "dialog"
    assert page.get_attribute("#tour-card", "aria-labelledby") == "tour-card-title"
    assert page.get_attribute("#tour-close", "aria-label") == "Close tour"
    assert page.evaluate("document.activeElement.id") == "tour-next"
    assert page.evaluate("document.body.classList.contains('tour-running')")
    assert page.evaluate("TAPTour.state()") == {"running": True, "slug": "basic", "step": 0}


def test_next_back_and_keys(page):
    _start(page)
    page.keyboard.press("ArrowRight")
    _settle_typing(page)
    assert page.evaluate("TAPTour.state().step") == 1
    assert _count(page) == "Step 2 of 3"
    assert page.input_value("#global-search") == "Abrego Garcia"
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(300)
    assert page.evaluate("TAPTour.state().step") == 0
    assert _count(page) == "Step 1 of 3"
    # Arrow keys typed into a text box are left alone.
    page.focus("#global-search")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(300)
    assert page.evaluate("TAPTour.state().step") == 0
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.evaluate("document.body.classList.contains('tour-running')") is False


def test_finish_sends_events(page):
    _start(page)
    page.click("#tour-next")
    _settle_typing(page)
    page.click("#tour-next")
    page.wait_for_timeout(500)
    assert page.text_content("#tour-next").strip() == "Finish"
    page.click("#tour-next")
    page.wait_for_timeout(200)
    assert page.evaluate("window.__gc") == ["tour/basic/start", "tour/basic/finish"]
    assert page.evaluate("TAPTour.state().running") is False
    assert page.query_selector("#tour-card") is None


def test_close_sends_step_number(page):
    _start(page)
    page.click("#tour-next")
    _settle_typing(page)
    page.click("#tour-close")
    page.wait_for_timeout(200)
    assert page.evaluate("window.__gc[window.__gc.length - 1]") == "tour/basic/close-2"
    assert page.evaluate("TAPTour.state().running") is False
    # Close leaves the page as the tour left it.
    assert page.input_value("#global-search") == "Abrego Garcia"


def test_missing_target_step_is_skipped(page):
    _start(page, "skip")
    assert _count(page) == "Step 1 of 3"
    page.click("#tour-next")
    page.wait_for_timeout(800)
    assert _count(page) == "Step 3 of 3"
    assert page.evaluate("TAPTour.state().step") == 2
    page.click("#tour-back")
    page.wait_for_timeout(800)
    assert _count(page) == "Step 1 of 3"
    assert page.evaluate("TAPTour.state().step") == 0


# Where the card and spotlight should sit for the current step, worked out
# from the target's rect the way the player docks (spec 6.3): spotlight =
# target rect plus 6 px padding; card centred under (or over) the target,
# kept 12 px inside the window.
_GEOMETRY = """(name) => {
  const t = TAPTour.findTarget(name, {}).getBoundingClientRect();
  const c = document.getElementById('tour-card').getBoundingClientRect();
  const s = document.getElementById('tour-spotlight').getBoundingClientRect();
  const want = Math.max(12, Math.min(t.left + t.width / 2 - c.width / 2, innerWidth - c.width - 12));
  return {cardLeft: c.left, wantLeft: want, cardTop: c.top, cardBottom: c.bottom,
          tTop: t.top, tBottom: t.bottom, sTop: s.top, sLeft: s.left, tLeft: t.left};
}"""


def _assert_docked(g):
    assert abs(g["cardLeft"] - g["wantLeft"]) <= 2
    assert abs(g["sTop"] - (g["tTop"] - 6)) <= 2 and abs(g["sLeft"] - (g["tLeft"] - 6)) <= 2
    # Below the target (gap 14 px) or above it.
    below = abs(g["cardTop"] - (g["tBottom"] + 14)) <= 2
    above = abs(g["cardBottom"] - (g["tTop"] - 14)) <= 2
    assert below or above


def test_card_follows_target_after_resize(page):
    _start(page)
    _assert_docked(page.evaluate(_GEOMETRY, "top-bar"))
    page.set_viewport_size({"width": 1000, "height": 800})
    page.wait_for_timeout(300)
    g = page.evaluate(_GEOMETRY, "top-bar")
    _assert_docked(g)
    assert g["cardLeft"] < 500  # moved: at 1440 wide it was centred near 720


def test_spotlight_follows_target_on_scroll(page):
    _start(page, "skip", 2)  # step 3 spotlights the search box, which scrolls
    before = page.evaluate("document.getElementById('tour-spotlight').getBoundingClientRect().top")
    page.mouse.wheel(0, 150)
    page.wait_for_timeout(400)
    g = page.evaluate(_GEOMETRY, "search-box")
    assert abs(g["sTop"] - (g["tTop"] - 6)) <= 2
    assert g["sTop"] != before


def test_back_button_closes_tour(page):
    # Open an entry first so there is a history step for Back to undo.
    page.evaluate(f"TAPGuideHooks.openEntry('prosecution', '{ABREGO}')")
    page.wait_for_timeout(600)
    _start(page)
    assert page.evaluate("TAPTour.state().running") is True
    page.go_back()
    page.wait_for_timeout(400)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.query_selector("#tour-card") is None
    assert page.query_selector("#tour-spotlight") is None
    # Leaving the path is not a close: no close-<n> event.
    assert page.evaluate("window.__gc") == ["tour/basic/start"]


def test_start_over_closes_tour(page):
    _start(page)
    # Cards layout hides #start-over-btn (the TAP title is the home link
    # instead), so click it from script; then try the home link for real.
    page.evaluate("document.getElementById('start-over-btn').click()")
    page.wait_for_timeout(200)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.query_selector("#tour-card") is None
    # Step 3 (target none) centres the card, so the title link is clear to click.
    _start(page, "basic", 2)
    page.click("#home-link")
    page.wait_for_timeout(200)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.query_selector("#tour-spotlight") is None


def test_phone_card_does_not_cover_target(phone_page):
    page = phone_page
    _start(page)
    for i in range(2):  # step 1 (top bar), then step 2 (search box)
        if i:
            page.click("#tour-next")
            _settle_typing(page)
        card = page.evaluate("document.getElementById('tour-card').getBoundingClientRect().toJSON()")
        spot = page.evaluate("document.getElementById('tour-spotlight').getBoundingClientRect().toJSON()")
        assert abs(card["bottom"] - 844) <= 1  # a bottom sheet
        assert card["width"] == 390
        assert spot["height"] > 0 and spot["bottom"] <= card["top"]


def test_unknown_slug_returns_false(page):
    _prime(page)
    assert page.evaluate("TAPTour.start('nope')") is False
    assert page.evaluate("TAPTour.state()") == {"running": False, "slug": None, "step": 0}
    assert page.query_selector("#tour-card") is None
