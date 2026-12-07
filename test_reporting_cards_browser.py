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


# Reporting category dropdown back on (Joe, 2026-12-04): the Records
# Reporting feed shows a category filter of the five neutral labels (2026-12-05).
@pytest.mark.parametrize("query", ["?cards=1", "?cards=0"])
def test_reporting_feed_has_category_filter(browser, site_url, query):
    page = _reporting(browser, site_url, query)
    sub = page.locator("#headlines-subfilter")
    assert sub.is_visible()
    labels = sub.locator("option").all_inner_texts()
    if query == "?cards=1":  # cards: every option carries its count
        labels = [l.rsplit(" (", 1)[0] for l in labels]
    assert labels[1:6] == ["Agencies and Economy", "Rights and Justice", "Power and Ethics",
                           "Checks and Balances", "Foreign Affairs and Security"]
    assert "Pressure on Press and Speech" not in labels and "Media Suppression" not in labels
    before = page.evaluate("document.getElementById('headlines-count').textContent")
    sub.select_option("Power and Ethics")
    page.wait_for_timeout(500)
    after = page.evaluate("document.getElementById('headlines-count').textContent")
    assert before != after
    if query == "?cards=1":
        tags = page.locator("#headlines-view .reporting-tag").all_inner_texts()
        assert tags and set(tags) == {"Power and Ethics"}


# Note by the Uncurated reporting feed (Joe, 2026-12-04): where categories come from.
def test_reporting_feed_shows_category_note(browser, site_url):
    page = _reporting(browser, site_url, "?cards=0")
    note = page.locator("#reporting-category-note")
    assert note.is_visible()
    assert note.inner_text().strip() == "Loosely categorized, to help browsing."
    page.locator("#feed-tab-curated").click()
    page.wait_for_timeout(300)
    assert not note.is_visible()


# Reporting context without a per-card chip (Joe, 2026-12-04, option 2):
# the feed has a pinned "Uncurated reporting" label, the search group heading
# is pinned, and the status filter (curated only) is hidden on the feed.
def test_reporting_feed_label_stays_pinned_and_status_hidden(browser, site_url):
    page = _reporting(browser, site_url, "?cards=1", width=390)
    label = page.locator("#reporting-feed-label")
    assert label.is_visible() and label.inner_text().strip().lower() == "uncurated reporting"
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


# Category labels preview switch (Joe, 2026-12-05): &tags=0 with ?cards=1
# hides the card labels, the category dropdown and the "Loosely
# categorized" note, on the feed and in search. Without it they show.
def test_tags_off_hides_labels_dropdown_and_note(browser, site_url):
    page = _reporting(browser, site_url, "?cards=1&tags=0")
    assert page.locator("#headlines-view .reporting-card").count() > 0
    assert page.locator("#headlines-view .reporting-tag").count() > 0  # still in the markup
    assert not page.locator("#headlines-view .reporting-tag").first.is_visible()
    assert not page.locator("#headlines-subfilter").is_visible()
    assert not page.locator("#reporting-category-note").is_visible()
    page.close()
    page = _search(browser, site_url, "Hadrian", query="?cards=1&tags=0")
    tags = page.locator(REPORTING_GROUP + " .reporting-tag")
    assert tags.count() == 0 or not tags.first.is_visible()
    page.close()


def test_tags_on_by_default(browser, site_url):
    page = _reporting(browser, site_url, "?cards=1")
    assert page.locator("#headlines-view .reporting-tag").first.is_visible()
    assert page.locator("#headlines-subfilter").is_visible()
    assert page.locator("#reporting-category-note").is_visible()
    page.close()
