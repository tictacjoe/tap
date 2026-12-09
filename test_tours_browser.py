"""Guided tours: target and action registries in a real browser (2026-12-08).

tour.js builds window.TAPTour. This file covers the registry layer (Task 2):
findTarget() resolves a named target to an element, runAction() performs a
named action, and ensureLoaded()/load() manage tours/tours.json. Later tasks
add the player, menu and markers tests to this file.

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
