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
    yield page
    context.close()


def test_registry_lists_names(page):
    reg = page.evaluate("TAPTour.registry()")
    assert {"none", "search-box", "entry-status", "sources", "confidence-note"} <= set(reg["targets"])
    assert {"open-entry", "type-search", "clear-search", "open-tracker", "scroll-to",
            "set-filter", "set-sort", "group-by", "open-who"} == set(reg["actions"])


def test_open_entry_then_find_sources(page):
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:['prosecution/{ABREGO}']}}, {{}})")
    page.wait_for_timeout(800)
    text = page.evaluate(f"TAPTour.findTarget('sources', {{tracker:'prosecution', id:'{ABREGO}'}}).textContent")
    assert "Sources" in text


def test_type_search_fills_box(page):
    # Count the 'input' events the site's search hears: type-search shows the
    # letters one by one but fires a single event at the end, because the
    # site re-renders the whole list on each one.
    page.evaluate("""() => { window.__inputs = 0;
        document.getElementById('global-search').addEventListener('input', () => window.__inputs++); }""")
    page.evaluate("TAPTour.runAction({name:'type-search', args:['Abrego']}, {})")  # awaits the action
    assert page.input_value("#global-search") == "Abrego"
    assert page.evaluate("window.__inputs") == 1
    # The results are filtered as soon as the action resolves.
    found = page.evaluate("""() => { const es = [...document.querySelectorAll('#entries .entry')];
        return {n: es.length, abrego: es.filter(e => /abrego/i.test(e.textContent)).length}; }""")
    assert found["n"] > 0 and found["abrego"] * 2 > found["n"]
    assert page.is_visible("#entries")


def test_cancelled_typing_fires_no_input(page):
    page.evaluate("""() => { window.__inputs = 0;
        document.getElementById('global-search').addEventListener('input', () => window.__inputs++); }""")
    # 'void' drops the promise, so evaluate returns at once: cancel mid-way.
    page.evaluate("void TAPTour.runAction({name:'type-search', args:['Abrego Garcia']}, {})")
    page.wait_for_timeout(200)
    page.evaluate("TAPTour.cancelTyping()")
    page.wait_for_timeout(1200)
    assert page.evaluate("window.__inputs") == 0
    assert page.input_value("#global-search") != "Abrego Garcia"


def test_unknown_target_is_null(page):
    assert page.evaluate("TAPTour.findTarget('nope', {})") is None


def test_static_targets(page):
    assert page.evaluate("TAPTour.findTarget('none', {})") is None
    assert page.evaluate("TAPTour.findTarget('search-box', {}).id") == "search-mode-box"
    assert page.evaluate("TAPTour.findTarget('tracker-tabs', {}).id") == "tracker-menu"
    # Browse more views (Joe 2026-12-16): the "More ways in" step points here.
    assert page.evaluate("TAPTour.findTarget('more-menu', {}).id") == "more-menu"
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


# Wave 2 entry-level targets (2026-12-08). Each row: the entry to open, the
# target name, and text the spotlit element must contain. The entries are the
# wave 2 showcase entries; if one is retired, pick another that has the part.
HHS_PURGE = "hhs-early-2025-workforce-purge-hiv-office-elimination"
CJA = "cja-defender-services-funding-shortfall-2025"
SNAP_CLAIM = "snap-benefits-losses-nationwide-2026"
WAVE2_TARGETS = [
    ("prosecution", ABREGO, "key-events", "Timeline"),
    ("prosecution", ABREGO, "full-story", "Read the full story"),
    ("prosecution", ABREGO, "last-verified", "Last updated and verified"),
    ("prosecution", ABREGO, "broader-pattern", "Broader Pattern"),
    ("prosecution", ABREGO, "anticipated-defense", "Anticipated Defense"),
    ("govservices", HHS_PURGE, "estimated-impact", "Estimated impact"),
    ("govservices", HHS_PURGE, "by-the-numbers", "By the numbers"),
    ("govservices", CJA, "updates", ""),
    ("communitytopics", SNAP_CLAIM, "verdict", "Confirmed"),
]


@pytest.mark.parametrize("tracker,eid,name,text", WAVE2_TARGETS, ids=[r[2] for r in WAVE2_TARGETS])
def test_wave2_entry_targets(page, tracker, eid, name, text):
    ctx = f"{{tracker:'{tracker}', id:'{eid}'}}"
    # Not open yet: an entry-level target finds nothing.
    assert page.evaluate(f"TAPTour.findTarget('{name}', {{}})") is None
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:[]}}, {ctx})")
    page.wait_for_timeout(800)
    found = page.evaluate(f"(() => {{ const el = TAPTour.findTarget('{name}', {ctx}); return el ? el.textContent : null; }})()")
    assert found is not None, name
    assert text.lower() in found.lower()
    # The spotlit element sits inside the entry card.
    assert page.evaluate(f"TAPTour.findTarget('entry', {ctx}).contains(TAPTour.findTarget('{name}', {ctx}))")


def test_wave2_labelled_targets_pick_the_right_card(page):
    """Broader Pattern and Anticipated Defense share the pattern-card class:
    each name must find its own card, not the other."""
    ctx = f"{{tracker:'prosecution', id:'{ABREGO}'}}"
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:[]}}, {ctx})")
    page.wait_for_timeout(800)
    bp = page.evaluate(f"TAPTour.findTarget('broader-pattern', {ctx}).textContent")
    ad = page.evaluate(f"TAPTour.findTarget('anticipated-defense', {ctx}).textContent")
    assert "Anticipated Defense" not in bp
    assert "Broader Pattern" not in ad


def test_scroll_to_opens_a_folded_card(page):
    """scroll-to on a folded card (Anticipated Defense) opens it, so the step
    shows the defense text and not just the heading."""
    ctx = f"{{tracker:'prosecution', id:'{ABREGO}', target:'anticipated-defense'}}"
    page.evaluate(f"TAPTour.runAction({{name:'open-entry', args:[]}}, {ctx})")
    page.wait_for_timeout(800)
    page.evaluate(f"TAPTour.runAction({{name:'scroll-to', args:[]}}, {ctx})")
    page.wait_for_timeout(300)
    assert page.evaluate(f"TAPTour.findTarget('anticipated-defense', {ctx}).querySelector('details').open")
    assert "tap's rebuttal" in page.evaluate(f"TAPTour.findTarget('anticipated-defense', {ctx}).innerText").lower()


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


# ------------------------------------------------- wave 3 (2026-12-09)
# Page-level targets and the list actions the finding/using tours drive.

def _act(page, name, arg=None, ctx="{}"):
    args = f"['{arg}']" if arg is not None else "[]"
    page.evaluate(f"TAPTour.runAction({{name:'{name}', args:{args}}}, {ctx})")
    page.wait_for_timeout(600)


def _text(page, name, ctx="{}"):
    return page.evaluate(f"(() => {{ const el = TAPTour.findTarget('{name}', {ctx}); "
                         f"return el ? el.innerText : null; }})()")


# (view set-up JS, target, text the target must contain)
WAVE3_PAGE_TARGETS = [
    ("", "updated-date", "Updated"),
    ("", "subscribe", "Subscribe"),
    ("", "filters", "WHERE IT STANDS"),
    ("", "sort", "SORT"),
    ("", "result-count", "records"),
    ("setTrackerChoice('prosecution')", "filters", "WHERE IT STANDS"),
    ("setTrackerChoice('prosecution')", "view-mode", "VIEW"),
    ("setTrackerChoice('prosecution')", "result-count", "entries shown"),
    ("setTrackerChoice('harms')", "filters", "KIND"),
    ("setTrackerChoice('harms')", "sort", "SORT"),
    ("setTrackerChoice('harms')", "result-count", "harms"),
    ("setTrackerChoice('harms')", "harms-tiers", "LIFE AND HEALTH"),
    ("setTrackerChoice('tracker')", "reporting-label", "Uncurated reporting"),
    ("TAPGuideHooks.openWho('pam-bondi')", "where-it-stands", "WHERE IT STANDS"),
    ("TAPGuideHooks.openWho('pam-bondi')", "filters", "All ("),
    ("TAPGuideHooks.openWho('pam-bondi')", "result-count", "entries shown"),
    ("TAPGuideHooks.openWho('pam-bondi')", "first-result", "Pam Bondi"),
    ("TAPGuideHooks.openWho('pam-bondi')", "sort", "SORT"),
]


@pytest.mark.parametrize("setup,name,text", WAVE3_PAGE_TARGETS,
                         ids=[f"{r[1]}@{r[0][:30] or 'home'}" for r in WAVE3_PAGE_TARGETS])
def test_wave3_page_targets(page, setup, name, text):
    if setup:
        page.evaluate(setup)
        page.wait_for_timeout(1500)
    found = _text(page, name)
    assert found is not None, name
    assert text.lower() in found.lower()


def test_first_result_is_a_visible_card(page):
    for setup in ["", "setTrackerChoice('prosecution')", "setTrackerChoice('harms')",
                  "TAPGuideHooks.openWho('pam-bondi')"]:
        if setup:
            page.evaluate(setup)
            page.wait_for_timeout(1500)
        ok = page.evaluate("(() => { const el = TAPTour.findTarget('first-result', {});"
                           " return !!el && el.classList.contains('entry') && el.getClientRects().length > 0; })()")
        assert ok, setup or "home"


def test_set_filter_on_a_tracker(page):
    _act(page, "open-tracker", "prosecution")
    _act(page, "set-filter", "Court ruled")
    assert page.input_value("#filter") == "Court ruled"
    shown = page.evaluate("[...document.querySelectorAll('#entries .entry')].filter(e => e.getClientRects().length).length")
    total = page.evaluate("[...document.querySelector('#filter').options].find(o => o.value === 'Court ruled').textContent")
    assert f"({shown})" in total
    _act(page, "set-filter", "all")
    assert page.input_value("#filter") == ""


def test_set_filter_on_harms_picks_the_right_dropdown(page):
    _act(page, "open-tracker", "harms")
    certs = page.evaluate("[...document.querySelectorAll('#harms-certainty option')].map(o => o.value)")
    want = [v for v in certs if v][0]
    _act(page, "set-filter", want)
    assert page.input_value("#harms-certainty") == want
    assert page.input_value("#harms-kind") == ""


def test_set_filter_on_a_who_page(page):
    _act(page, "open-who", "pam-bondi")
    _act(page, "set-filter", "Court ruled")
    assert page.input_value("#who-status-filter") == "Court ruled"
    assert page.evaluate("whoState.status") == "Court ruled"
    _act(page, "set-filter", "all")
    assert page.input_value("#who-status-filter") == ""


def test_set_sort(page):
    _act(page, "open-tracker", "prosecution")
    _act(page, "set-sort", "status:asc")
    assert page.evaluate("TAPTour.findTarget('sort', {}).querySelector('select').value") == "status:asc"
    _act(page, "open-tracker", "harms")
    _act(page, "set-sort", "updated:desc")
    assert page.evaluate("TAPTour.findTarget('sort', {}).querySelector('select').value") == "updated:desc"


def test_group_by(page):
    _act(page, "open-tracker", "prosecution")
    _act(page, "group-by", "individual")
    assert page.input_value("#group-mode") == "individual"
    _act(page, "group-by", "entries")
    assert page.input_value("#group-mode") == ""


def test_open_who(page):
    _act(page, "open-who", "pam-bondi")
    page.wait_for_timeout(600)
    assert page.evaluate("whoState.slug") == "pam-bondi"
    assert page.locator("#who-menu-current").inner_text() == "Pam Bondi"
    # No slug: nothing (the Who's responsible index is gone, 2026-12-14).
    _act(page, "open-who", "")
    assert page.evaluate("whoState.slug") == "pam-bondi"
    assert page.evaluate("!document.querySelector('.who-grid')")
    assert page.evaluate("TAPGuideHooks.openWho('')") is False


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


def test_ensure_loaded_missing_file_is_null_and_retries(browser, site_url):
    # Since Task 5 the page itself fetches tours.json once it is idle (for the
    # "?" markers), so the 404 route must be in place before the page loads.
    # A failure resolves to null and is NOT cached (final review I4): calls
    # made while one fetch is in flight share it, and the next call after a
    # failure fetches again.
    requests = []
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.route("**/tours/tours.json", lambda route: (requests.append(route.request.url), route.fulfill(status=404, body="")))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(2500)  # past the 1.5 s idle fallback
    assert len(requests) == 1    # the idle-time fetch
    # Two calls at once: both null, one shared request.
    assert page.evaluate("Promise.all([TAPTour.ensureLoaded(), TAPTour.ensureLoaded()])") == [None, None]
    assert len(requests) == 2
    # A later call retries.
    assert page.evaluate("TAPTour.ensureLoaded()") is None
    assert len(requests) == 3
    context.close()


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
    """basic.md step 2 types "Abrego Garcia" (about 1 s: 60 ms a letter,
    then one search re-render). Wait for the box to be full and the card to
    leave its busy state (the step is rendered), then past the player's
    700 ms positioning pass."""
    page.wait_for_function(
        "document.getElementById('global-search').value === 'Abrego Garcia'", timeout=20000)
    page.wait_for_function(
        "!document.querySelector('#tour-card.tour-busy')", timeout=20000)
    page.wait_for_timeout(800)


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


def _start_with_next(page):
    """The fixture tours with skip.md made visible, so basic is followed by
    skip in menu order; then basic is walked to its last step."""
    data = json.loads(FIXTURE_TOURS)
    for t in data["tours"]:
        t["hidden"] = False
    page.evaluate(f"TAPTour.load({json.dumps(data)})")
    page.evaluate(GC_STUB)
    page.evaluate("TAPTour.start('basic', 0)")
    page.wait_for_timeout(800)
    page.click("#tour-next")
    _settle_typing(page)
    page.click("#tour-next")
    page.wait_for_timeout(500)


def test_last_step_offers_next_tour(page):
    _start_with_next(page)
    assert page.text_content("#tour-next").strip() == "Next tour: Skip fixture tour"
    assert page.is_visible("#tour-quit")
    page.click("#tour-next")
    page.wait_for_timeout(800)
    assert page.evaluate("TAPTour.state()") == {"running": True, "slug": "skip", "step": 0}
    assert _count(page) == "Step 1 of 3"
    assert page.evaluate("window.__gc") == [
        "tour/basic/start", "tour/basic/finish", "tour/skip/start"]


def test_quit_on_last_step_finishes(page):
    _start_with_next(page)
    page.click("#tour-quit")
    page.wait_for_timeout(200)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.query_selector("#tour-card") is None
    assert page.evaluate("window.__gc") == ["tour/basic/start", "tour/basic/finish"]


def test_quit_hidden_before_last_step(page):
    _start(page)
    assert not page.is_visible("#tour-quit")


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
    # Record every title and body the card shows from here on: the skipped
    # step ("Missing") must never appear, not even for a moment.
    page.evaluate("""() => {
        window.__titles = [];
        const card = document.getElementById('tour-card');
        new MutationObserver(() => window.__titles.push(
            document.getElementById('tour-card-title').textContent + ' | ' +
            document.getElementById('tour-card-body').textContent))
          .observe(card, {childList: true, characterData: true, subtree: true});
    }""")
    page.click("#tour-next")
    page.wait_for_timeout(800)
    assert _count(page) == "Step 3 of 3"
    assert page.evaluate("TAPTour.state().step") == 2
    page.click("#tour-back")
    page.wait_for_timeout(800)
    assert _count(page) == "Step 1 of 3"
    assert page.evaluate("TAPTour.state().step") == 0
    seen = page.evaluate("window.__titles")
    assert seen and not [t for t in seen if "Missing" in t or "does not exist" in t]


# Where the card and spotlight should sit for a small target, worked out
# from the target's rect the way the player docks (spec 6.3): spotlight =
# target rect plus 6 px padding (PAD); card stacked 14 px (GAP) below or
# above the target, centred on it and kept 12 px (EDGE) inside the window,
# then slid sideways off the TAP home link (#home-link, an exit) if it
# would sit on it. Keep these numbers in step with tour.js.
_GEOMETRY = """(name) => {
  const t = TAPTour.findTarget(name, {}).getBoundingClientRect();
  const c = document.getElementById('tour-card').getBoundingClientRect();
  const s = document.getElementById('tour-spotlight').getBoundingClientRect();
  let want = Math.max(12, Math.min(t.left + t.width / 2 - c.width / 2, innerWidth - c.width - 12));
  const home = document.getElementById('home-link');
  const h = home && home.getBoundingClientRect();
  const hit = (l, r, top, b) => h && h.width && l < h.right && r > h.left && top < h.bottom && b > h.top;
  if (hit(want, want + c.width, c.top, c.bottom)) {
    want = h.right + 14 + c.width <= innerWidth - 12 ? h.right + 14 : h.left - 14 - c.width;
  }
  return {cardLeft: c.left, cardRight: c.right, wantLeft: want, cardTop: c.top, cardBottom: c.bottom,
          tTop: t.top, tBottom: t.bottom, tLeft: t.left, tRight: t.right, sTop: s.top, sLeft: s.left,
          home: h ? {left: h.left, right: h.right, top: h.top, bottom: h.bottom} : null};
}"""


def _intersects(a, b):
    return a["left"] < b["right"] and a["right"] > b["left"] and a["top"] < b["bottom"] and a["bottom"] > b["top"]


def _assert_docked(g):
    assert abs(g["cardLeft"] - g["wantLeft"]) <= 2
    assert abs(g["sTop"] - (g["tTop"] - 6)) <= 2 and abs(g["sLeft"] - (g["tLeft"] - 6)) <= 2
    # Below the target (gap 14 px) or above it.
    below = abs(g["cardTop"] - (g["tBottom"] + 14)) <= 2
    above = abs(g["cardBottom"] - (g["tTop"] - 14)) <= 2
    assert below or above
    card = {"left": g["cardLeft"], "right": g["cardRight"], "top": g["cardTop"], "bottom": g["cardBottom"]}
    target = {"left": g["tLeft"], "right": g["tRight"], "top": g["tTop"], "bottom": g["tBottom"]}
    assert not _intersects(card, target)
    if g["home"]:
        assert not _intersects(card, g["home"])  # the exit link stays clear


def test_card_follows_target_after_resize(page):
    _start(page)
    first = page.evaluate(_GEOMETRY, "top-bar")
    _assert_docked(first)
    page.set_viewport_size({"width": 1000, "height": 800})
    page.wait_for_timeout(300)
    g = page.evaluate(_GEOMETRY, "top-bar")
    _assert_docked(g)
    # It really moved: 1440 -> 1000 wide shifts the centred top bar by 220 px.
    assert abs(g["cardLeft"] - first["cardLeft"]) > 100


def test_spotlight_follows_target_on_scroll(page):
    _start(page, "skip", 2)  # step 3 spotlights the search box, which scrolls
    before = page.evaluate("document.getElementById('tour-spotlight').getBoundingClientRect().top")
    page.mouse.wheel(0, 150)
    page.wait_for_timeout(400)
    g = page.evaluate(_GEOMETRY, "search-box")
    assert abs(g["sTop"] - (g["tTop"] - 6)) <= 2
    assert g["sTop"] != before


# A tour made in the test (no fixture file): step 1 opens the Abrego entry
# and spotlights the whole card (about 590 x 960 px, taller than the
# window); step 2 spotlights its Sources box, a small target inside it.
TALL_TOUR = json.dumps({"version": 1, "explanations": {}, "tours": [{
    "slug": "tall", "title": "Tall", "goal": "g", "group": "start", "order": 9,
    "hidden": True, "entry": {"tracker": "prosecution", "id": ABREGO},
    "steps": [
        {"title": "Entry", "target": "entry", "action": {"name": "open-entry", "args": []}, "html": "<p>Entry.</p>"},
        {"title": "Sources", "target": "sources", "action": {"name": "scroll-to", "args": []}, "html": "<p>Sources.</p>"},
    ]}]})

_RECTS = """(name) => {
  const ctx = {tracker: 'prosecution', id: '%s'};
  const j = e => { const r = e.getBoundingClientRect(); return {left: r.left, right: r.right, top: r.top, bottom: r.bottom}; };
  return {t: j(TAPTour.findTarget(name, ctx)), c: j(document.getElementById('tour-card')),
          bar: j(document.getElementById('top-bar')), h: innerHeight};
}""" % ABREGO


@pytest.mark.parametrize("width,height", [(1440, 900), (1000, 800)])
def test_tall_target_card_keeps_heading_clear(browser, site_url, width, height):
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    try:
        page.goto(site_url + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.evaluate(f"TAPTour.load({TALL_TOUR})")
        assert page.evaluate("TAPTour.start('tall')") is True
        page.wait_for_timeout(900)
        g = page.evaluate(_RECTS, "entry")
        t, c = g["t"], g["c"]
        assert t["bottom"] - t["top"] > g["h"]  # really taller than the window
        # The entry's top (its heading) is in view, below the sticky top bar...
        assert g["bar"]["bottom"] - 1 <= t["top"] <= g["h"] - 120
        # ...and the card never covers its top 120 px.
        heading = dict(t, bottom=t["top"] + 120)
        assert not _intersects(c, heading)
        if width == 1440:
            # Room at the side: docked beside, touching the target nowhere.
            assert not _intersects(c, t)
        # Step 2, a small target that fits: no overlap at all.
        page.click("#tour-next")
        page.wait_for_timeout(900)
        g = page.evaluate(_RECTS, "sources")
        assert not _intersects(g["c"], g["t"])
        assert 0 <= g["t"]["top"] and g["t"]["bottom"] <= g["h"]
    finally:
        context.close()


# One step, a small target deep in the page: the Abrego entry's Sources box.
SMALL_TOUR = json.dumps({"version": 1, "explanations": {}, "tours": [{
    "slug": "small", "title": "Small", "goal": "g", "group": "start", "order": 9,
    "hidden": True, "entry": {"tracker": "prosecution", "id": ABREGO},
    "steps": [
        {"title": "Sources", "target": "sources", "action": {"name": "open-entry", "args": []}, "html": "<p>S.</p>"},
        {"title": "End", "target": "none", "action": None, "html": "<p>E.</p>"},
    ]}]})


@pytest.mark.parametrize("width,height", [(1440, 900), (1000, 800)])
def test_card_stays_on_screen_when_target_scrolled(browser, site_url, width, height):
    """The visitor scrolls a small target part-way off screen (the scroll
    pass never scrolls back): the card stays wholly in the window, its Next
    button stays clickable, and it doesn't sit on the target's visible part."""
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    try:
        page.goto(site_url + "/index.html", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.evaluate(f"TAPTour.load({SMALL_TOUR})")
        assert page.evaluate("TAPTour.start('small')") is True
        page.wait_for_timeout(900)
        # Two spots: the target's top 15 px above the window's bottom edge,
        # and its top 10 px under the sticky top bar.
        for where in ["innerHeight - 15", "document.getElementById('top-bar').getBoundingClientRect().bottom - 10"]:
            page.evaluate(f"""() => {{
                const r = TAPTour.findTarget('sources', {{id: '{ABREGO}'}}).getBoundingClientRect();
                window.scrollBy({{top: r.top - ({where}), behavior: 'instant'}}); }}""")
            page.wait_for_timeout(300)
            g = page.evaluate(_RECTS, "sources")
            c, t = g["c"], g["t"]
            assert c["top"] >= 0 and c["bottom"] <= height, (where, c)
            assert c["left"] >= 0 and c["right"] <= width, (where, c)
            visible = dict(t, top=max(t["top"], g["bar"]["bottom"]), bottom=min(t["bottom"], height))
            assert not _intersects(c, visible), (where, c, t)
            page.click("#tour-next", trial=True)  # actionable: visible, unobscured
    finally:
        context.close()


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
    # Step 1 docks the card under the top bar; it must leave the TAP title
    # (the home link, an exit) uncovered, so a real click reaches it.
    _start(page)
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
        name = "search-box" if i else "top-bar"
        card = page.evaluate("document.getElementById('tour-card').getBoundingClientRect().toJSON()")
        target = page.evaluate(f"TAPTour.findTarget('{name}', {{}}).getBoundingClientRect().toJSON()")
        assert abs(card["bottom"] - 844) <= 1  # a bottom sheet
        assert card["width"] == 390
        # The target itself (not the spotlight, which place() cuts at the
        # sheet) sits wholly above the sheet. Both targets fit the band
        # between top bar and sheet; a target taller than that band can't,
        # and then only its top part shows (see placePhone in tour.js).
        assert target["height"] > 0 and target["top"] >= 0
        assert target["bottom"] <= card["top"]


def test_unknown_slug_returns_false(page):
    _prime(page)
    assert page.evaluate("TAPTour.start('nope')") is False
    assert page.evaluate("TAPTour.state()") == {"running": False, "slug": None, "step": 0}
    assert page.query_selector("#tour-card") is None


# ===================================================================
# Task 4: the Take the Tour button, the menu, and the ?tour= URL.
# The menu tests route tours/tours.json to the fixture data so they do not
# depend on the real tours; the "json missing" test routes it to a 404.
# ===================================================================
def _serve_fixture(page_or_context):
    """Answer requests for tours/tours.json with the fixture tours."""
    page_or_context.route("**/tours/tours.json", lambda route: route.fulfill(
        status=200, content_type="application/json", body=FIXTURE_TOURS))


def _fresh(browser, site_url, query="", serve=True, viewport=None):
    """A new page on the site with tours.json served from the fixtures."""
    context = browser.new_context(viewport=viewport or {"width": 1440, "height": 900})
    page = context.new_page()
    if serve:
        _serve_fixture(page)
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(1200)
    return page


@pytest.fixture
def menu_page(browser, site_url):
    page = _fresh(browser, site_url)
    yield page
    page.context.close()


def test_button_in_top_bar(page):
    btn = page.locator("#take-tour-btn")
    assert btn.is_visible()
    assert btn.inner_text().strip() == "Take a Tour"
    assert page.get_attribute("#take-tour-btn", "aria-haspopup") == "dialog"
    assert page.locator("#demo-tour-btn").count() == 0
    assert "TapDemoTour" not in page.content()


def test_menu_lists_groups(menu_page):
    page = menu_page
    page.click("#take-tour-btn")
    menu = page.locator("#tour-menu")
    menu.wait_for(state="visible")
    assert page.get_attribute("#tour-menu", "role") == "dialog"
    assert page.get_attribute("#tour-menu", "aria-label") == "Take a tour"
    assert "Take a tour" in menu.inner_text()
    first = page.locator("#tour-menu .tour-menu-row").first
    first.wait_for()                                  # the list is filled in once tours.json arrives
    assert "start here" in first.inner_text()
    assert "★" in first.inner_text()
    assert "Basic fixture tour" in first.inner_text()
    assert "~1 min" in first.inner_text()      # 3 steps -> max(1, round(0.75)) = 1
    assert "Skip fixture tour" not in menu.inner_text()  # hidden: yes
    # The pinned tour is not repeated, and its group, now empty, is not shown.
    assert page.locator("#tour-menu details").count() == 0


def test_menu_click_starts_tour(menu_page):
    page = menu_page
    page.click("#take-tour-btn")
    page.locator("#tour-menu .tour-menu-row").first.click()
    page.wait_for_function("TAPTour.state().running")
    assert page.evaluate("TAPTour.state().slug") == "basic"
    assert page.locator("#tour-menu").is_hidden()


def test_menu_closes_on_escape_x_outside(menu_page):
    page = menu_page
    # Escape closes and returns focus to the button.
    page.click("#take-tour-btn")
    page.locator("#tour-menu").wait_for(state="visible")  # the opening click did not close it
    page.keyboard.press("Escape")
    assert page.locator("#tour-menu").is_hidden()
    assert page.evaluate("document.activeElement.id") == "take-tour-btn"
    # The X button.
    page.click("#take-tour-btn")
    page.click("#tour-menu-close")
    assert page.locator("#tour-menu").is_hidden()
    assert page.evaluate("document.activeElement.id") == "take-tour-btn"
    # A click elsewhere on the page.
    page.click("#take-tour-btn")
    page.mouse.click(5, 600)
    assert page.locator("#tour-menu").is_hidden()
    # The button toggles it.
    page.click("#take-tour-btn")
    page.click("#take-tour-btn")
    assert page.locator("#tour-menu").is_hidden()


def test_menu_groups_when_no_getting_started(browser, site_url):
    """With no getting-started tour, the first 'start' tour is pinned; other
    tours sit in collapsed <details> in the constraints' group order."""
    data = json.loads(FIXTURE_TOURS)
    extra = dict(data["tours"][0], slug="finder", title="Finder tour", group="finding", order=1)
    data["tours"].append(extra)
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.route("**/tours/tours.json", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(data)))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.click("#take-tour-btn")
    page.locator("#tour-menu .tour-menu-row").first.wait_for()  # list filled
    det = page.locator("#tour-menu details")
    assert det.count() == 1
    assert det.first.get_attribute("open") is None
    assert "Finding things" in det.first.locator("summary").inner_text()
    assert "Finder tour" in det.first.text_content()  # collapsed: not in inner_text
    context.close()


def test_menu_shows_tracker_by_tracker_group(browser, site_url):
    """Wave 5: the 'Tracker by tracker' group sits after 'Finding things'
    and before 'Using what you find'."""
    data = json.loads(FIXTURE_TOURS)
    base = data["tours"][0]
    for slug, group in [("finder", "finding"), ("tracky", "trackers"), ("user", "using")]:
        data["tours"].append(dict(base, slug=slug, title=slug + " tour", group=group, order=1))
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.route("**/tours/tours.json", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(data)))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.click("#take-tour-btn")
    page.locator("#tour-menu .tour-menu-row").first.wait_for()  # list filled
    labels = page.locator("#tour-menu details summary").all_inner_texts()
    joined = " | ".join(labels)
    assert "Tracker by tracker" in joined
    i_find = next(i for i, t in enumerate(labels) if "Finding things" in t)
    i_trk = next(i for i, t in enumerate(labels) if "Tracker by tracker" in t)
    i_use = next(i for i, t in enumerate(labels) if "Using what you find" in t)
    assert i_find < i_trk < i_use
    context.close()


def test_menu_when_json_missing(browser, site_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.route("**/tours/tours.json", lambda route: route.fulfill(status=404, body=""))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.click("#take-tour-btn")
    page.locator("#tour-menu").wait_for(state="visible")
    assert "Tours are unavailable right now." in page.inner_text("#tour-menu")
    assert errors == []
    context.close()


def test_menu_fits_phone(browser, site_url):
    page = _fresh(browser, site_url, viewport={"width": 390, "height": 844})
    page.click("#take-tour-btn")
    page.locator("#tour-menu").wait_for(state="visible")
    rect = page.evaluate("(() => { const r = document.getElementById('tour-menu').getBoundingClientRect();"
                         " return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })()")
    assert rect["l"] >= 0 and rect["r"] <= 390 and rect["b"] <= 844 and rect["t"] >= 0
    # Its own scroll: overflow-y is auto/scroll, so a tall list scrolls inside it.
    assert page.evaluate("getComputedStyle(document.getElementById('tour-menu')).overflowY") in ("auto", "scroll")
    page.context.close()


def test_url_tour_slug_starts(browser, site_url):
    page = _fresh(browser, site_url, "?tour=basic")
    page.wait_for_function("TAPTour.state().running", timeout=20000)
    assert page.evaluate("TAPTour.state().slug") == "basic"
    page.context.close()


def test_url_hidden_slug_starts(browser, site_url):
    page = _fresh(browser, site_url, "?tour=skip")
    page.wait_for_function("TAPTour.state().running", timeout=20000)
    assert page.evaluate("TAPTour.state().slug") == "skip"
    page.context.close()


def test_url_unknown_slug_opens_menu(browser, site_url):
    page = _fresh(browser, site_url, "?tour=nope")
    page.locator("#tour-menu").wait_for(state="visible", timeout=20000)
    assert page.evaluate("TAPTour.state().running") is False
    page.context.close()


def test_url_menu_opens_menu(browser, site_url):
    page = _fresh(browser, site_url, "?tour=menu")
    page.locator("#tour-menu").wait_for(state="visible", timeout=20000)
    page.context.close()


def test_url_tour_1_without_getting_started_opens_menu(browser, site_url):
    page = _fresh(browser, site_url, "?tour=1")   # fixtures have no getting-started
    page.locator("#tour-menu").wait_for(state="visible", timeout=20000)
    page.context.close()


def test_cards_0_hides_button(browser, site_url):
    page = _fresh(browser, site_url, "?cards=0&tour=basic")
    assert page.locator("#take-tour-btn").is_hidden()
    page.wait_for_timeout(1500)
    assert page.evaluate("TAPTour.state().running") is False
    page.context.close()


# ===================================================================
# Task 5: "?" explanation markers (spec 6.6). Markers need the
# explanations, so these tests inject the fixture data with
# TAPTour.load() and call TAPTour.refreshMarkers() instead of waiting
# for the idle-time load. Fixture explanations: entry-status (tour:
# basic), search-box, confidence-note, sources, tracker-tabs.
# ===================================================================
def _markers(page, name=None):
    sel = ".tour-help" + (f'[data-help="{name}"]' if name else "")
    return page.locator(sel).count()


def _open_abrego(page):
    page.evaluate(f"TAPGuideHooks.openEntry('prosecution', '{ABREGO}')")
    page.wait_for_selector("#entries .entry.open .opened-status", timeout=10000)
    page.evaluate("TAPTour.refreshMarkers()")
    page.wait_for_timeout(300)


def _prime_markers(page):
    page.evaluate(f"TAPTour.load({FIXTURE_TOURS})")
    page.evaluate("TAPTour.refreshMarkers()")


def test_search_box_marker_present(page):
    _prime_markers(page)
    assert _markers(page, "search-box") == 1
    # Inside the search box, and a real button with the spec's label.
    m = page.locator('#search-mode-box .tour-help[data-help="search-box"]')
    assert m.count() == 1
    assert m.inner_text().strip() == "?"
    assert m.get_attribute("aria-label") == "What's this: search-box"


def test_tracker_marker_present_and_survives_menu_redraw(page):
    _prime_markers(page)
    assert _markers(page, "tracker-tabs") == 1
    # The site redraws #tracker-menu from scratch (innerHTML = ""): the
    # marker is re-added, once.
    page.evaluate("document.getElementById('tracker-menu').innerHTML = ''")
    page.wait_for_timeout(500)
    assert _markers(page, "tracker-tabs") == 1


def test_who_menu_marker_present_and_survives_redraw(page):
    """Browse by who (2026-12-14) gets its own "?" marker, from the live
    tours/tours.json explanation, on its heading line."""
    page.wait_for_selector("#who-menu-btn", timeout=30000)
    live = (ROOT / "tours" / "tours.json").read_text()
    page.evaluate(f"TAPTour.load({live})")
    page.evaluate("TAPTour.refreshMarkers()")
    assert page.locator('#who-menu > .tour-help[data-help="who-menu"]').count() == 1
    m = page.locator('.tour-help[data-help="who-menu"]')
    assert m.get_attribute("aria-label") == "What's this: Browse by who"
    # Not inside the heading (it names the button).
    assert page.locator("#who-menu-title .tour-help").count() == 0
    page.evaluate("renderWhoMenu()")
    page.wait_for_timeout(500)
    assert _markers(page, "who-menu") == 1
    m.click()
    pop = page.locator("#tour-help-pop")
    assert pop.is_visible()
    assert "A to Z by last name" in pop.inner_text()
    assert "See everyone" not in pop.inner_text()


def test_more_menu_marker_present_and_survives_redraw(page):
    """Browse more views (2026-12-16) gets its own "?" marker, from the
    live tours/tours.json explanation, on its heading line, like Browse by
    who."""
    page.wait_for_selector("#more-menu-btn", timeout=30000)
    live = (ROOT / "tours" / "tours.json").read_text()
    page.evaluate(f"TAPTour.load({live})")
    page.evaluate("TAPTour.refreshMarkers()")
    assert page.locator('#more-menu > .tour-help[data-help="more-menu"]').count() == 1
    m = page.locator('.tour-help[data-help="more-menu"]')
    assert m.get_attribute("aria-label") == "What's this: Browse more views"
    # Not inside the heading (it names the button).
    assert page.locator("#more-menu-title .tour-help").count() == 0
    # Floated onto the heading's line, like the other two menus.
    assert m.evaluate("el => getComputedStyle(el).float") == "right"
    page.evaluate("renderMoreMenu()")
    page.wait_for_timeout(500)
    assert _markers(page, "more-menu") == 1
    m.click()
    pop = page.locator("#tour-help-pop")
    assert pop.is_visible()
    assert "Possible illegality" in pop.inner_text()


def test_entry_markers_only_in_open_entry(page):
    _prime_markers(page)
    for name in ("entry-status", "confidence-note", "sources"):
        assert _markers(page, name) == 0
    _open_abrego(page)
    for name in ("entry-status", "confidence-note", "sources"):
        assert page.locator(f'#entries .entry.open .tour-help[data-help="{name}"]').count() == 1


def test_list_cards_have_no_markers(page):
    _prime_markers(page)
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(800)
    page.evaluate("TAPTour.refreshMarkers()")
    assert page.locator("#entries .entry:not(.open) .tour-help").count() == 0


def test_marker_opens_and_closes_popover(page):
    _prime_markers(page)
    page.click('.tour-help[data-help="search-box"]')
    pop = page.locator("#tour-help-pop")
    assert pop.is_visible()
    assert pop.get_attribute("role") == "dialog"
    assert "search-box" in pop.inner_text()
    assert "Type a name or topic here." in pop.inner_text()
    assert pop.locator("button.tour-help-go").count() == 0  # tour: none -> no button
    page.keyboard.press("Escape")
    assert not pop.is_visible()
    # An outside click closes it too, and a second click on the marker toggles.
    page.click('.tour-help[data-help="search-box"]')
    assert pop.is_visible()
    page.click('.tour-help[data-help="search-box"]')
    assert not pop.is_visible()
    page.click('.tour-help[data-help="search-box"]')
    page.mouse.click(5, 400)
    assert not pop.is_visible()


def test_marker_click_does_not_trigger_target(page):
    # The sources marker sits inside a <summary>: clicking it must not toggle
    # the card; the tracker marker must not open the tracker list.
    _prime_markers(page)
    _open_abrego(page)
    before = page.evaluate("document.querySelector('#entries .entry.open details.field-toggle')?.open ?? null")
    page.click('#entries .entry.open .tour-help[data-help="sources"]')
    after = page.evaluate("document.querySelector('#entries .entry.open details.field-toggle')?.open ?? null")
    assert before == after
    page.keyboard.press("Escape")
    page.click('.tour-help[data-help="tracker-tabs"]')
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "false"


def test_popover_tour_link_starts_tour(page):
    _prime_markers(page)
    _open_abrego(page)
    page.click('#entries .entry.open .tour-help[data-help="entry-status"]')
    page.click("#tour-help-pop button.tour-help-go")
    page.wait_for_timeout(800)
    assert page.evaluate("TAPTour.state().slug") == "basic"
    assert not page.is_visible("#tour-help-pop")


def test_markers_hidden_during_tour(page):
    _prime_markers(page)
    assert page.is_visible('.tour-help[data-help="search-box"]')
    page.evaluate("TAPTour.start('basic', 0)")
    page.wait_for_timeout(800)
    assert not page.is_visible('.tour-help[data-help="search-box"]')


def test_no_duplicate_markers_after_rerender(page):
    _prime_markers(page)
    _open_abrego(page)
    page.evaluate(f"TAPGuideHooks.openEntry('prosecution', '{ABREGO}')")  # already open: re-render
    page.evaluate("TAPTour.refreshMarkers(); TAPTour.refreshMarkers()")
    # Close it by opening another view, then reopen.
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(600)
    _open_abrego(page)
    for name in ("search-box", "entry-status", "confidence-note", "sources"):
        assert _markers(page, name) == 1, name


def test_popover_and_menu_close_each_other(page):
    _prime_markers(page)
    page.click('.tour-help[data-help="search-box"]')
    assert page.is_visible("#tour-help-pop")
    page.click("#take-tour-btn")
    page.wait_for_timeout(300)
    assert page.is_visible("#tour-menu") and not page.is_visible("#tour-help-pop")
    page.click('.tour-help[data-help="search-box"]')
    assert page.is_visible("#tour-help-pop") and not page.is_visible("#tour-menu")


def test_escape_closes_popover_but_not_tour(page):
    _prime_markers(page)
    page.click('.tour-help[data-help="search-box"]')
    page.evaluate("TAPTour.start('basic', 0)")  # starting a tour closes the popover
    page.wait_for_timeout(800)
    assert not page.is_visible("#tour-help-pop")
    assert page.evaluate("TAPTour.state().slug") == "basic"


def test_marker_not_read_by_site_text_logic(page):
    # The accordion-fold names (index.html reads .field-label text) must not
    # include the "?".
    _prime_markers(page)
    _open_abrego(page)
    text = page.evaluate("document.querySelector('#entries .entry.open .opened-fold')?.textContent || ''")
    assert "?" not in text


def test_phone_popover_is_bottom_sheet(phone_page):
    _prime_markers(phone_page)
    phone_page.click('.tour-help[data-help="search-box"]')
    box = phone_page.locator("#tour-help-pop").bounding_box()
    assert box["y"] + box["height"] >= 844 - 2 and box["x"] <= 1 and box["width"] >= 388


def test_cards_0_has_no_markers(browser, site_url):
    page = _fresh(browser, site_url, "?cards=0")
    page.evaluate(f"TAPTour.load({FIXTURE_TOURS})")
    page.evaluate("TAPTour.refreshMarkers && TAPTour.refreshMarkers()")
    page.wait_for_timeout(300)
    assert page.locator(".tour-help").count() == 0
    page.context.close()


# ===================================================================
# Final-review fixes (2026-12-08).
# ===================================================================
# Geometry of a field-group marker: its parent, its label's text, and
# whether it sits on the label's line. `name` is a target name.
_FIELD_MARKER = """(name) => {
  const m = document.querySelector('#entries .entry.open .tour-help[data-help="' + name + '"]');
  if (!m) return null;
  const group = m.closest('.field-group');
  const label = group && group.querySelector('.field-label, summary');
  const mr = m.getBoundingClientRect(), lr = label.getBoundingClientRect();
  const mid = (mr.top + mr.bottom) / 2;
  return {
    parentIsGroup: m.parentNode === group,
    inLabel: !!m.closest('.field-label, summary'),
    labelText: label.textContent.trim(),
    onLabelLine: mid >= lr.top && mid <= lr.bottom,
    rightOfLabelStart: mr.left > lr.left,
  };
}"""


@pytest.mark.parametrize("name,label", [("sources", "Sources"), ("confidence-note", "Confidence")])
def test_field_group_marker_is_beside_label_not_inside(page, name, label):
    # I1: a "?" inside <summary class="field-label"> made the summary read
    # "Sources?" and nested a button in an interactive element. The marker
    # is now a sibling in the .field-group, floated to the label's line.
    _prime_markers(page)
    _open_abrego(page)
    g = page.evaluate(_FIELD_MARKER, name)
    assert g is not None, f"no {name} marker"
    assert g["parentIsGroup"] and not g["inLabel"], g
    assert "?" not in g["labelText"] and g["labelText"].startswith(label), g
    assert g["onLabelLine"] and g["rightOfLabelStart"], g


def test_field_group_marker_adds_no_height(page):
    # I1: no layout shift: the Sources and Confidence cards are as tall with
    # their marker as without it.
    _open_abrego(page)
    heights = """() => ['.exhibit-list', '.confidence-box'].map(s => {
      const el = document.querySelector('#entries .entry.open ' + s);
      return Math.round(el.closest('.field-group').getBoundingClientRect().height); })"""
    before = page.evaluate(heights)
    _prime_markers(page)
    page.wait_for_timeout(300)
    assert page.locator('#entries .entry.open .tour-help[data-help="sources"]').count() == 1
    assert page.evaluate(heights) == before


def test_scroll_to_opens_sources_with_marker_present(page):
    # The marker is now the field group's first child: scroll-to must still
    # find and open the group's own <details> (openHidingDetails).
    _prime_markers(page)
    _open_abrego(page)
    ctx = f"{{tracker:'prosecution', id:'{ABREGO}'}}"
    page.evaluate(f"TAPTour.runAction({{name:'scroll-to'}}, Object.assign({ctx}, {{target:'sources'}}))")
    assert page.evaluate(f"TAPTour.findTarget('sources', {ctx}).querySelector('details').open") is True


def test_take_tour_button_during_tour_closes_tour_and_opens_menu(menu_page):
    # I3: the menu (z 9000) used to open UNDER the running tour (z 10000),
    # and Escape then closed the tour, not the menu.
    page = menu_page
    page.evaluate(GC_STUB)
    page.evaluate("TAPTour.start('basic', 0)")
    page.wait_for_timeout(800)
    page.click("#take-tour-btn")
    page.locator("#tour-menu .tour-menu-row").first.wait_for()
    assert page.evaluate("TAPTour.state().running") is False
    assert page.locator("#tour-card").count() == 0
    assert "tour/basic/close-1" in page.evaluate("window.__gc || []")
    page.keyboard.press("Escape")
    assert page.locator("#tour-menu").is_hidden()


def test_failed_load_is_retried_next_time(browser, site_url):
    # I4: one failed fetch (here a 404 for the idle-time load) must not
    # disable tours for the rest of the visit: the next openMenu() retries.
    calls = []

    def handler(route):
        calls.append(route.request.url)
        if len(calls) == 1:
            route.fulfill(status=404, body="")
        else:
            route.fulfill(status=200, content_type="application/json", body=FIXTURE_TOURS)

    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    page.route("**/tours/tours.json", handler)
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(2500)  # past the 1.5 s idle fallback: the 404 has happened
    assert len(calls) == 1
    page.click("#take-tour-btn")
    page.locator("#tour-menu .tour-menu-row").first.wait_for(timeout=5000)
    assert "Basic fixture tour" in page.inner_text("#tour-menu")
    assert len(calls) == 2
    # The retry also brought the explanations: the markers appear.
    page.wait_for_timeout(300)
    assert page.locator('.tour-help[data-help="search-box"]').count() == 1
    context.close()


# ---- More "?" markers (2026-12-10, Joe): Where it stands, Sort, Estimated
# impact, Request an update, Ask TAP, Uncurated reporting.

HHS = "hhs-early-2025-workforce-purge-hiv-office-elimination"


def _open_tracker(page, value):
    page.evaluate(f"TAPTour.runAction({{name:'open-tracker', args:['{value}']}}, {{}})")
    page.wait_for_timeout(800)
    page.evaluate("TAPTour.refreshMarkers()")
    page.wait_for_timeout(300)


_FIELD_BOX = """name => {
  const m = document.querySelector('.tour-help[data-help="' + name + '"]');
  if (!m) return null;
  const f = m.parentNode, s = f.querySelector('select');
  const fr = f.getBoundingClientRect(), mr = m.getBoundingClientRect();
  return { inField: f.classList.contains('dd-field'), shown: !!s && s.getClientRects().length > 0,
           inHead: !!m.closest('.dd-head'), withinField: mr.top >= fr.top - 6 && mr.right <= fr.right + 1,
           aboveSelect: mr.bottom <= s.getBoundingClientRect().top + 2 };
}"""


@pytest.mark.parametrize("name", ["where-it-stands", "sort"])
def test_dropdown_markers_sit_on_field_label_line(page, name):
    _open_tracker(page, "govservices")
    _prime_markers(page)
    assert _markers(page, name) == 1
    g = page.evaluate(_FIELD_BOX, name)
    assert g and g["inField"] and g["shown"] and not g["inHead"], g
    assert g["withinField"] and g["aboveSelect"], g


@pytest.mark.parametrize("name", ["where-it-stands", "sort"])
def test_dropdown_markers_on_a_who_page(page, name):
    """Joe 2026-12-14: a Who page's Where it stands is a dropdown like a
    tracker's, so it gets the same "?" marker, and the marker survives a
    stage pick (the options are redrawn, the field is not)."""
    _act(page, "open-who", "pam-bondi")
    _prime_markers(page)
    page.wait_for_timeout(300)
    assert _markers(page, name) == 1
    g = page.evaluate(_FIELD_BOX, name)
    assert g and g["inField"] and g["shown"] and not g["inHead"], g
    assert page.evaluate("document.querySelector('.tour-help[data-help=\"%s\"]').closest('.who-controls') !== null" % name)
    _act(page, "set-filter", "Court ruled")
    page.wait_for_timeout(300)
    assert _markers(page, name) == 1


def test_dropdown_markers_add_no_height(page):
    _open_tracker(page, "govservices")
    h = "() => Math.round(document.getElementById('tab-controls').getBoundingClientRect().height)"
    before = page.evaluate(h)
    _prime_markers(page)
    page.wait_for_timeout(300)
    assert _markers(page, "sort") == 1
    assert page.evaluate(h) == before


def test_dropdown_marker_survives_tracker_switch(page):
    _prime_markers(page)
    _open_tracker(page, "govservices")
    _open_tracker(page, "deregulation")
    page.wait_for_timeout(500)
    assert _markers(page, "where-it-stands") == 1
    assert _markers(page, "sort") == 1


def test_suggest_topic_marker_beside_button(page):
    _prime_markers(page)
    assert _markers(page, "suggest-topic") == 1
    beside = page.evaluate("""() => {
      const b = document.getElementById('suggest-claim-link');
      const m = document.querySelector('.tour-help[data-help="suggest-topic"]');
      return m.previousSibling === b && !b.contains(m); }""")
    assert beside
    page.click('.tour-help[data-help="suggest-topic"]')
    assert page.locator("#tour-help-pop").is_visible()
    assert page.locator("#suggest-backdrop").is_hidden()


def test_request_update_marker_beside_button_and_click_safe(page):
    _prime_markers(page)
    assert _markers(page, "request-update") == 0
    _open_abrego(page)
    sel = '#entries .entry.open .tour-help[data-help="request-update"]'
    assert page.locator(sel).count() == 1
    beside = page.evaluate("""() => {
      const m = document.querySelector('#entries .entry.open .tour-help[data-help="request-update"]');
      const b = m.previousElementSibling;
      return !!b && b.classList.contains('request-update-btn') && !b.contains(m); }""")
    assert beside
    page.locator(sel).scroll_into_view_if_needed()
    page.click(sel)
    assert page.locator("#tour-help-pop").is_visible()
    assert not page.evaluate("document.querySelector('#entries .entry.open .request-update-btn').disabled")


def test_estimated_impact_marker_on_card(page):
    _prime_markers(page)
    page.evaluate(f"TAPGuideHooks.openEntry('govservices', '{HHS}')")
    page.wait_for_selector("#entries .entry.open", timeout=10000)
    page.evaluate("TAPTour.refreshMarkers()")
    page.wait_for_timeout(300)
    g = page.evaluate("""() => {
      const m = document.querySelector('#entries .entry.open .tour-help[data-help="estimated-impact"]');
      if (!m) return null;
      const head = m.parentNode.querySelector('summary, .field-label');
      return { group: m.parentNode.classList.contains('field-group'), inLabel: !!m.closest('summary, .field-label'),
               label: head && head.textContent.trim() }; }""")
    assert g and g["group"] and not g["inLabel"], g
    assert g["label"].startswith("Estimated impact") and "?" not in g["label"], g


def test_reporting_label_marker_only_when_shown(page):
    _prime_markers(page)
    assert _markers(page, "reporting-label") == 0
    _open_tracker(page, "tracker")
    assert _markers(page, "reporting-label") == 1
    # Inside the pinned label, so it stays on screen with it as the feed
    # scrolls (a sibling scrolled away: 2026-12-10 screenshot check).
    page.mouse.wheel(0, 4000)
    page.wait_for_timeout(500)
    g = page.evaluate("""() => {
      const l = document.getElementById('reporting-feed-label');
      const m = document.querySelector('.tour-help[data-help="reporting-label"]');
      const lr = l.getBoundingClientRect(), mr = m.getBoundingClientRect(), mid = (mr.top + mr.bottom) / 2;
      return { inside: m.parentNode === l, onLine: mid >= lr.top && mid <= lr.bottom,
               onScreen: mr.top >= 0 && mr.bottom <= innerHeight, scrolled: scrollY > 0 }; }""")
    assert g["inside"] and g["onLine"] and g["onScreen"] and g["scrolled"], g
    # Gone again once the Reporting label is hidden.
    _open_tracker(page, "govservices")
    page.wait_for_timeout(400)
    assert _markers(page, "reporting-label") == 0


# ---- Four more "?" markers (2026-12-10, Joe): the Harms view's Kind and
# Certainty, the Status key, and the Possible illegality view.

@pytest.mark.parametrize("name", ["harm-kind", "harm-certainty"])
def test_harms_dropdown_markers_on_field_label_line(page, name):
    _prime_markers(page)
    assert _markers(page, name) == 0
    _open_tracker(page, "harms")
    assert _markers(page, name) == 1
    g = page.evaluate(_FIELD_BOX, name)
    assert g and g["inField"] and g["shown"] and not g["inHead"], g
    assert g["withinField"] and g["aboveSelect"], g


def test_harms_markers_survive_filter_redraw(page):
    _prime_markers(page)
    _open_tracker(page, "harms")
    page.select_option("#harms-certainty", "documented")
    page.wait_for_timeout(500)
    assert _markers(page, "harm-kind") == 1
    assert _markers(page, "harm-certainty") == 1
    # Gone once the Harms view is left.
    _open_tracker(page, "govservices")
    page.wait_for_timeout(400)
    assert _markers(page, "harm-kind") == 0
    assert _markers(page, "harm-certainty") == 0


def test_status_marker_on_view_field_with_group_by_status(page):
    # Cards layout: no Status key, so the marker sits on the View dropdown's
    # label line, and only where "Group by status" shows (Cabinet-Level).
    _prime_markers(page)
    _open_tracker(page, "govservices")
    assert _markers(page, "status-key") == 0
    _open_tracker(page, "prosecution")
    assert _markers(page, "status-key") == 1
    g = page.evaluate(_FIELD_BOX, "status-key")
    assert g and g["inField"] and g["shown"] and not g["inHead"], g
    assert g["withinField"] and g["aboveSelect"], g
    assert page.evaluate("document.querySelector('.tour-help[data-help=\"status-key\"]').parentNode.contains(document.getElementById('group-mode'))")
    page.click('.tour-help[data-help="status-key"]')
    assert page.locator("#tour-help-pop").is_visible()


def test_status_marker_survives_grouping(page):
    _prime_markers(page)
    _open_tracker(page, "prosecution")
    page.check("#status-group-toggle")
    page.wait_for_timeout(500)
    assert _markers(page, "status-key") == 1


def test_illegality_view_marker_beside_heading(page):
    _prime_markers(page)
    assert _markers(page, "illegality-view") == 0
    _open_tracker(page, "illegality")
    assert _markers(page, "illegality-view") == 1
    g = page.evaluate("""() => {
      const t = document.querySelector('#entries .ill-view .ill-title');
      const m = document.querySelector('.tour-help[data-help="illegality-view"]');
      const tr = t.getBoundingClientRect(), mr = m.getBoundingClientRect(), mid = (mr.top + mr.bottom) / 2;
      return { next: m.nextElementSibling === t, text: t.textContent.trim(),
               onLine: mid >= tr.top && mid <= tr.bottom, right: mr.left > tr.left + tr.width / 2 }; }""")
    assert g["next"] and g["onLine"] and g["right"], g
    assert g["text"] == "Possible illegality (all trackers)", g
    page.click('.tour-help[data-help="illegality-view"]')
    assert page.locator("#tour-help-pop").is_visible()


def test_where_it_stands_marker_on_cabinet_level(page):
    # Cabinet-Level filters by stage with its main #filter, relabeled.
    _prime_markers(page)
    _open_tracker(page, "prosecution")
    assert _markers(page, "where-it-stands") == 1
    g = page.evaluate(_FIELD_BOX, "where-it-stands")
    assert g and g["inField"] and g["shown"] and not g["inHead"], g
    assert g["withinField"] and g["aboveSelect"], g
    assert page.evaluate("document.querySelector('.tour-help[data-help=\"where-it-stands\"]').parentNode.contains(document.getElementById('filter'))")
