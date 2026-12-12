"""Browser tests for Reporting cards in cards mode (2026-12-04; spec
tap-data/docs/superpowers/specs/2026-12-04-reporting-cards-design.md).
With ?cards=1 the Records "Uncurated reporting" feed and the search
"Reporting, uncurated" group draw compact cards that open in place;
without it the old rows are unchanged. Skips if Playwright or Chromium
is missing."""

import functools
import http.server
import pathlib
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


def _reporting(browser, site_url, query="?cards=1", width=1100):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(1000)
    if "cards=1" in query:
        page.click("#tracker-menu-btn")
        page.click('.tracker-menu-opt[data-value="tracker"]')
    else:
        page.click("#records-tab-btn") if page.locator("#records-tab-btn").count() else None
        page.locator("#feed-tab-reporting").click()
    page.wait_for_function("reportingLoaded", timeout=60000)
    page.wait_for_timeout(800)
    return page


def test_reporting_feed_draws_cards_not_rows(browser, site_url):
    page = _reporting(browser, site_url)
    assert page.locator("#headlines-view .reporting-card").count() == 300
    assert page.locator("#headlines-view .headline-entry").count() == 0
    page.close()


def test_card_text_is_clamped_to_five_lines(browser, site_url):
    page = _reporting(browser, site_url)
    clamp = page.eval_on_selector("#headlines-view .reporting-what", "b => getComputedStyle(b).webkitLineClamp")
    assert clamp == "5"
    page.close()


def test_card_opens_and_closes_in_place(browser, site_url):
    page = _reporting(browser, site_url)
    card = page.locator("#headlines-view .reporting-card").first
    btn = card.locator(".reporting-what")
    btn.click()
    assert btn.get_attribute("aria-expanded") == "true"
    assert card.locator(".reporting-open").is_visible()
    # Label renamed "What happened" -> "More" (spec 2026-12-04-reporting-more-tags-design.md).
    assert card.locator(".reporting-open").inner_text().upper().startswith("MORE")
    assert not card.locator(".reporting-rest").is_visible()
    assert btn.evaluate("b => getComputedStyle(b).webkitLineClamp") == "none"
    btn.click()
    assert btn.get_attribute("aria-expanded") == "false"
    assert not card.locator(".reporting-open").is_visible()
    page.close()


def test_source_links_do_not_toggle_the_card(browser, site_url):
    page = _reporting(browser, site_url)
    card = page.locator("#headlines-view .reporting-card").first
    card.locator(".reporting-what").click()
    link = card.locator(".reporting-sources a").first
    if not link.count():
        pytest.skip("first card has no source link")
    link.evaluate("a => a.addEventListener('click', e => e.preventDefault())")
    link.click()
    assert card.locator(".reporting-what").get_attribute("aria-expanded") == "true"
    page.close()


def test_triage_and_copy_link_do_not_toggle_the_card(browser, site_url):
    # Opened-view buttons (2026-12-04, spec 2026-12-04-reporting-card-open-design.md).
    # The clipboard and the triage form are stubbed so nothing is posted.
    page = _reporting(browser, site_url)
    page.evaluate("""() => {
        Object.defineProperty(navigator, "clipboard", {value: {writeText: u => { window.__copied = u; return Promise.resolve(); }}, configurable: true});
        document.getElementById("triage-hidden-form").submit = () => { window.__triaged = true; };
    }""")
    card = page.locator("#headlines-view .reporting-card").first
    item = card.get_attribute("data-entry-id")
    btn = card.locator(".reporting-what")
    btn.click()
    card.locator(".share-link-btn[data-share-tracker]").click()
    page.wait_for_timeout(200)
    assert page.evaluate("window.__copied").endswith("#tracker/" + item)
    assert btn.get_attribute("aria-expanded") == "true"
    card.locator(".triage-btn").click()
    assert page.evaluate("window.__triaged") is True
    assert btn.get_attribute("aria-expanded") == "true"
    page.close()


def test_load_more_appends_cards_and_keeps_open_ones_open(browser, site_url):
    page = _reporting(browser, site_url)
    first = page.locator("#headlines-view .reporting-card").first.locator(".reporting-what")
    first.click()
    page.click("#headlines-load-more-btn")
    page.wait_for_timeout(800)
    assert page.locator("#headlines-view .reporting-card").count() == 600
    assert page.locator("#headlines-view .reporting-card").first.locator(".reporting-what").get_attribute("aria-expanded") == "true"
    page.close()


def test_old_layout_unchanged_without_cards(browser, site_url):
    page = _reporting(browser, site_url, query="?cards=0")
    assert page.locator("#headlines-view .headline-entry").count() > 0
    assert page.locator(".reporting-card").count() == 0
    page.close()


def _search(browser, site_url, term, query="?cards=1"):
    page = browser.new_page(viewport={"width": 1100, "height": 900})
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(800)
    page.fill("#global-search", term)
    page.wait_for_selector('#entries section.search-group[data-group="reporting"]', timeout=60000)
    page.wait_for_timeout(500)
    return page


REPORTING_GROUP = '#entries section.search-group[data-group="reporting"]'


def test_search_group_draws_reporting_cards(browser, site_url):
    page = _search(browser, site_url, "Hadrian")
    assert page.locator(REPORTING_GROUP + " .reporting-card").count() > 0
    assert page.locator(REPORTING_GROUP + " .headline-entry").count() == 0
    page.close()


def test_search_terms_are_highlighted_in_reporting_cards(browser, site_url):
    page = _search(browser, site_url, "Hadrian")
    marks = page.locator(REPORTING_GROUP + " .reporting-what mark")
    assert marks.count() > 0
    assert "hadrian" in marks.first.inner_text().lower()
    page.close()


def test_search_group_old_layout_unchanged(browser, site_url):
    page = _search(browser, site_url, "Hadrian", query="?cards=0")
    assert page.locator(REPORTING_GROUP + " .headline-entry").count() > 0
    assert page.locator(REPORTING_GROUP + " .reporting-card").count() == 0
    page.close()


# Reporting context without a per-card chip (Joe, 2026-12-04, option 2):
# the feed has a pinned "Uncurated reporting" label, the search group heading
# is pinned, and the status filter (curated only) is hidden on the feed.
def test_reporting_feed_label_stays_pinned_and_status_hidden(browser, site_url):
    page = _reporting(browser, site_url, "?cards=1", width=390)
    label = page.locator("#reporting-feed-label")
    # The label's own words; its "?" explanation marker (tour.js, 2026-12-10)
    # sits inside the label so it stays pinned with it, and is left out here.
    own_text = page.evaluate("""() => { const c = document.getElementById('reporting-feed-label').cloneNode(true);
      c.querySelectorAll('.tour-help').forEach(m => m.remove()); return c.textContent; }""")
    assert label.is_visible() and own_text.strip().lower() == "uncurated reporting"
    assert not page.locator("#headlines-status-filter").is_visible()
    page.mouse.wheel(0, 4000)
    page.wait_for_timeout(500)
    box = label.bounding_box()
    assert box and 0 <= box["y"] < 120
    page.locator("#feed-tab-curated").click() if page.locator("#feed-tab-curated").is_visible() else None


def test_reporting_search_heading_is_pinned(browser, site_url):
    page = _reporting(browser, site_url, "?cards=1")
    page.fill("#global-search", "tariffs")
    page.keyboard.press("Enter")
    page.wait_for_timeout(2500)
    heading = page.locator(REPORTING_GROUP + " > .search-group-heading")
    assert heading.evaluate("el => getComputedStyle(el).position") == "sticky"


# Category labels removed (Joe, 2026-12-06): no card label, no category
# dropdown and no "Loosely categorized" note, in either layout, on the feed
# or in search.
@pytest.mark.parametrize("query", ["?cards=1", "?cards=0"])
def test_reporting_has_no_category_labels(browser, site_url, query):
    page = _reporting(browser, site_url, query)
    assert page.locator("#headlines-view .reporting-card, #headlines-view .headline-entry").count() > 0
    assert page.locator(".reporting-tag").count() == 0
    assert page.locator("#headlines-subfilter").count() == 0
    assert page.locator("#reporting-category-note").count() == 0
    page.close()
    page = _search(browser, site_url, "Hadrian", query=query)
    assert page.locator(REPORTING_GROUP + " .reporting-tag").count() == 0
    page.close()
