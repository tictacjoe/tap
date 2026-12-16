"""Browser tests for "Browse more views" (#more-menu, Joe 2026-12-16; spec
tap-data/docs/superpowers/specs/2026-12-16-browse-more-views-menu-design.md):
Possible illegality, Harms, Uncurated reporting and Ask TAP, moved out of
"Browse by type of action" into a third menu under "Browse by who". Served
from this repo's own directory on a free port. Skips if Playwright or
Chromium is missing."""

import functools
import http.server
import pathlib
import re
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]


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


def _load(page, site_url, query="?cards=1"):
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(1200)


def _page(browser, site_url, query="?cards=1", hash_="", **ctx):
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 1000}}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _load(page, site_url, query + hash_)
    return page, errors


def _text(page, sel):
    return page.locator(sel).inner_text().strip()


def _pick_more(page, value):
    page.click("#more-menu-btn")
    page.click(f'#more-menu .tracker-menu-opt[data-value="{value}"]')
    page.wait_for_timeout(400)


def test_order_under_who(browser, site_url):
    page, errors = _page(browser, site_url)
    page.wait_for_selector("#who-menu-btn", timeout=15000)
    who = page.locator("#who-menu").bounding_box()
    more = page.locator("#more-menu").bounding_box()
    assert more["y"] >= who["y"] + who["height"], (who, more)
    assert _text(page, "#more-menu-title") == "Browse more views"
    assert _text(page, "#more-menu-btn") == "Choose a view"
    assert page.get_attribute("#more-menu-list", "aria-label") == "More views"
    assert errors == []
    page.context.close()


def test_items(browser, site_url):
    page, errors = _page(browser, site_url)
    more = page.eval_on_selector_all("#more-menu .tracker-menu-opt", "os => os.map(o => o.dataset.value)")
    assert more == ["illegality", "harms", "tracker", "communitytopics"], more
    types = page.eval_on_selector_all("#tracker-menu .tracker-menu-opt", "os => os.map(o => o.dataset.value)")
    assert types[0] == "all", types
    assert not set(more) & set(types), types
    assert page.locator("#tracker-menu [role=separator], #tracker-menu .tracker-menu-divider").count() == 0
    assert errors == []
    page.context.close()


def test_pick_harms(browser, site_url):
    page, errors = _page(browser, site_url)
    _pick_more(page, "harms")
    page.wait_for_selector("#entries h2.harms-title")
    assert _text(page, "#more-menu-btn") == "Harms (all trackers)"
    assert _text(page, "#tracker-menu-btn") == "Choose a tracker"
    page.click("#tracker-menu-btn")
    page.click('#tracker-menu .tracker-menu-opt[data-value="deregulation"]')
    page.wait_for_timeout(400)
    assert page.evaluate("activeTracker") == "deregulation"
    assert _text(page, "#more-menu-btn") == "Choose a view"
    assert errors == []
    page.context.close()


def test_each_more_choice_lands(browser, site_url):
    page, errors = _page(browser, site_url)
    for value in ["illegality", "harms", "tracker", "communitytopics"]:
        _pick_more(page, value)
        if value == "harms":
            assert page.locator("#entries h2.harms-title").is_visible()
        elif value == "illegality":
            assert page.locator("#ill-label").is_visible()
        elif value == "tracker":
            assert page.evaluate("[activeTracker, headlinesFeed]") == ["headlines", "reporting"]
        else:
            assert page.evaluate("activeTracker") == "communitytopics"
        assert page.get_attribute(f'#more-menu .tracker-menu-opt[data-value="{value}"]', "aria-selected") == "true"
        assert page.get_attribute("#more-menu-btn", "data-value") == value
        assert _text(page, "#tracker-menu-btn") == "Choose a tracker"
    assert errors == []
    page.context.close()


def test_search_prompts(browser, site_url):
    page, errors = _page(browser, site_url)
    _pick_more(page, "harms")
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(600)
    assert _text(page, "#tracker-menu-btn") == "All trackers"
    assert _text(page, "#more-menu-btn") == "Choose a view"
    assert errors == []
    page.context.close()


def test_who_page_prompts(browser, site_url):
    page, errors = _page(browser, site_url)
    page.click("#who-menu-btn")
    page.locator("#who-menu .tracker-menu-opt").first.click()
    page.wait_for_selector("#entries .who-page", timeout=15000)
    assert _text(page, "#tracker-menu-btn") == "Choose a tracker"
    assert _text(page, "#more-menu-btn") == "Choose a view"
    assert page.locator('#more-menu .tracker-menu-opt[aria-selected="true"]').count() == 0
    assert errors == []
    page.context.close()


def test_reporting_deep_link_selects_reporting(browser, site_url):
    page, errors = _page(browser, site_url)
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    item = page.evaluate("TRACKERS.tracker.data[0].id")
    page.context.close()
    page, errors = _page(browser, site_url, hash_=f"#tracker/{item}")
    page.wait_for_function("activeTracker === 'tracker' && reportingLoaded === true", timeout=60000)
    assert page.get_attribute("#more-menu-btn", "data-value") == "tracker"
    assert _text(page, "#more-menu-btn") == page.evaluate("reportingOptionText()")
    assert _text(page, "#tracker-menu-btn") == "Choose a tracker"
    assert errors == []
    page.context.close()


def test_reporting_arrives_while_open(browser, site_url):
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    held = []
    page.route("**/data/tracker.json", lambda route: held.append(route))
    page.goto(site_url + "/index.html?cards=1", wait_until="load")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    page.wait_for_timeout(500)
    opt = '#more-menu .tracker-menu-opt[data-value="tracker"]'
    assert not re.search(r"\(\d+\)", page.locator(opt).text_content())
    page.click("#more-menu-btn")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "data/tracker.json was never requested within ~10s"
    while held:
        held.pop(0).continue_()
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    page.wait_for_timeout(300)
    loaded = page.locator(opt).text_content().strip()
    assert loaded == page.evaluate("reportingOptionText()")
    assert re.search(r"\(\d+\)", loaded)
    assert page.locator("#more-menu-list").is_visible()
    assert errors == []
    context.close()


def test_keyboard(browser, site_url):
    page, errors = _page(browser, site_url)
    page.focus("#more-menu-btn")
    page.keyboard.press("Enter")
    assert page.get_attribute("#more-menu-btn", "aria-expanded") == "true"
    assert page.get_attribute("#more-menu-list", "aria-activedescendant") == "more-menu-opt-illegality"
    page.keyboard.press("ArrowDown")
    assert page.get_attribute("#more-menu-list", "aria-activedescendant") == "more-menu-opt-harms"
    page.keyboard.press("Enter")
    page.wait_for_function("activeTracker === 'harms'")
    assert not page.locator("#more-menu-list").is_visible()
    assert page.evaluate("document.activeElement.id") == "more-menu-btn"
    page.keyboard.press("Enter")
    assert page.locator("#more-menu-list").is_visible()
    page.keyboard.press("Escape")
    assert not page.locator("#more-menu-list").is_visible()
    assert page.evaluate("document.activeElement.id") == "more-menu-btn"
    assert errors == []
    page.context.close()


def test_phone(browser, site_url):
    page, errors = _page(browser, site_url, viewport={"width": 390, "height": 844},
                         device_scale_factor=3, is_mobile=True, has_touch=True)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.tap("#more-menu-btn")
    assert page.locator("#more-menu-list").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    page.tap('#more-menu .tracker-menu-opt[data-value="communitytopics"]')
    page.wait_for_function("activeTracker === 'communitytopics'")
    assert _text(page, "#more-menu-btn").startswith("Ask TAP")
    assert errors == []
    page.context.close()


def test_old_layout_has_no_more_menu(browser, site_url):
    page, errors = _page(browser, site_url, query="?cards=0")
    assert not page.locator("#more-menu").is_visible()
    assert errors == []
    page.context.close()
