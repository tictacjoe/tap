"""Browser tests for the Ask TAP cards (2026-12-09; spec tap-data
docs/superpowers/specs/2026-12-09-claimchecks-cards-design.md). In the card
layout, Ask TAP draw the curated card shape -- slate left bar, date
line, headline button, Claim / Verdict / Also in lines -- on their tracker
page and in the Ask TAP search group, and open like a curated card;
?cards=0 keeps the old card. The site is served from this repo's own
directory on a free port. Skips if Playwright or Chromium is missing."""

import functools
import http.server
import json
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]
ENTRIES = json.loads((SITE_DIR / "data" / "community-topics.json").read_text(encoding="utf-8"))

_SELECT_VIEW = """(value) => {
    const select = document.getElementById('tabs');
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
}"""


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


def _open_tab(browser, site_url, query="", width=1280):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(site_url + "/index.html" + query, wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.evaluate(_SELECT_VIEW, "communitytopics")
    page.wait_for_timeout(900)
    return page


def test_tab_draws_one_claimcheck_card_per_entry(browser, site_url):
    page = _open_tab(browser, site_url)
    cards = page.locator("#entries .entry.entry-cardmode.claimcheck-card")
    assert cards.count() == len(ENTRIES)
    # No old-card parts: badge, coverage chip, Copy link on the closed card.
    assert page.locator("#entries .claimcheck-card .entry-head .domain-tag").count() == 0
    assert page.locator("#entries .claimcheck-card .entry-head .coverage-tag").count() == 0
    assert page.locator("#entries .claimcheck-card .entry-head .share-link-btn").count() == 0
    # The slate tracker bar, like the curated cards' colored bars.
    left = page.evaluate("getComputedStyle(document.querySelector('#entries .claimcheck-card')).borderLeftWidth")
    assert left == "6px"
    # Same centered column as curated cards on desktop.
    width = page.evaluate("document.querySelector('#entries .claimcheck-card').getBoundingClientRect().width")
    assert width <= 46 * 16 + 1
    page.close()


def test_card_lines_follow_the_data(browser, site_url):
    page = _open_tab(browser, site_url)
    first_id = page.locator("#entries .claimcheck-card").first.get_attribute("data-entry-id")
    entry = next(e for e in ENTRIES if e["id"] == first_id)
    card = page.locator(f'#entries .claimcheck-card[data-entry-id="{first_id}"]')
    assert card.locator(".card-what").inner_text().strip() == entry["topic"]
    assert card.locator(".card-date").inner_text().startswith("Submitted ")
    assert "Verdict:" in card.locator(".card-verdict").inner_text()
    if entry.get("submitted_claim"):
        assert entry["submitted_claim"] in card.locator(".card-claim").inner_text()
    page.close()


def test_card_opens_with_tools_summary_sources_and_back(browser, site_url):
    page = _open_tab(browser, site_url)
    card = page.locator("#entries .claimcheck-card").first
    card.locator(".card-what").click()
    page.wait_for_timeout(600)
    assert "open" in card.get_attribute("class")
    assert card.locator(".card-what").get_attribute("aria-expanded") == "true"
    detail = card.locator(".entry-detail")
    assert detail.locator(".entry-row-tools .share-link-btn").count() == 1
    assert detail.locator(".claimcheck-summary").count() == 1
    assert detail.locator(".back-home-link").count() == 1
    labels = [t.strip() for t in detail.locator(".field-label").all_inner_texts()]
    assert "Sources" in [l.title() for l in labels]
    for gone in ("As submitted", "Verdict", "Submitted"):
        assert gone.lower() not in [l.lower() for l in labels]
    # A second click on the headline closes it.
    card.locator(".card-what").click()
    page.wait_for_timeout(300)
    assert "open" not in card.get_attribute("class")
    page.close()


def test_also_in_link_jumps_without_opening_the_card(browser, site_url):
    page = _open_tab(browser, site_url)
    link = page.locator("#entries .claimcheck-card .card-also a.related-entry-link").first
    card_id = page.evaluate("""() => document.querySelector('#entries .claimcheck-card .card-also a').closest('.claimcheck-card').dataset.entryId""")
    target = link.get_attribute("data-id")
    link.click()
    page.wait_for_timeout(1500)
    # Left Ask TAP: the linked curated entry is on screen and open.
    assert page.locator(f'#entries .claimcheck-card[data-entry-id="{card_id}"].open').count() == 0
    assert page.locator(f'#entries .entry-cardmode[data-entry-id="{target}"]').count() == 1
    page.close()


def test_search_group_draws_claimcheck_cards(browser, site_url):
    # From the front page the box searches every tracker.
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.fill("#global-search", "tariff")
    page.wait_for_timeout(2500)
    group = page.locator('#entries section.search-group[data-group="claimchecks"]')
    assert group.count() == 1
    assert group.locator(".claimcheck-card").count() > 0
    assert group.locator(".entry:not(.claimcheck-card)").count() == 0
    page.close()


def test_phone_opens_full_screen(browser, site_url):
    page = _open_tab(browser, site_url, width=390)
    card = page.locator("#entries .claimcheck-card").first
    card.locator(".card-what").click()
    page.wait_for_timeout(700)
    assert "card-fullscreen" in card.get_attribute("class")
    assert card.locator(".card-back").is_visible()
    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
    assert not overflow
    card.locator(".card-back").click()
    page.wait_for_timeout(500)
    assert "card-fullscreen" not in card.get_attribute("class")
    page.close()


def test_old_layout_keeps_old_cards(browser, site_url):
    page = _open_tab(browser, site_url, query="?cards=0")
    assert page.locator("#entries .claimcheck-card").count() == 0
    assert page.locator("#entries .entry").count() == len(ENTRIES)
    page.close()


def test_asktap_view_has_its_own_ask_button(browser, site_url):
    # 2026-12-16 (Joe): the Ask TAP view carries its own Ask TAP button with
    # a prompt line saying what it's for; it opens the top-bar form.
    page = _open_tab(browser, site_url)
    btn = page.locator("#asktap-intro #asktap-ask-btn")
    assert btn.is_visible()
    assert btn.inner_text().strip().lower() == "ask tap"
    prompt = page.locator("#asktap-intro .asktap-ask-prompt").inner_text()
    assert "question" in prompt
    btn.click()
    assert page.locator("#suggest-backdrop").is_visible()
    page.close()


def test_asktap_intro_and_button_hidden_after_leaving(browser, site_url):
    # 2026-12-16 bug (Joe): the intro stayed up on home, Harms and
    # Illegality after a visit to Ask TAP; only tracker lists reset it.
    page = _open_tab(browser, site_url)
    for view in ("", "harms", "illegality", "deregulation"):
        page.evaluate(_SELECT_VIEW, "communitytopics")
        page.wait_for_timeout(500)
        assert page.locator("#asktap-intro").is_visible()
        page.evaluate(_SELECT_VIEW, view)
        page.wait_for_timeout(700)
        assert not page.locator("#asktap-intro").is_visible(), view
        assert not page.locator("#asktap-ask-btn").is_visible(), view
    page.close()


def test_asktap_ask_button_fits_on_a_phone(browser, site_url):
    page = _open_tab(browser, site_url, width=375)
    box = page.locator("#asktap-ask-btn").bounding_box()
    assert box is not None and box["x"] >= 0 and box["x"] + box["width"] <= 375
    page.close()


def test_asktap_subtitle_is_centered(browser, site_url):
    # Joe 2026-12-17: the "Questions and claims readers sent in" line is centered.
    page = _open_tab(browser, site_url)
    align = page.eval_on_selector(".asktap-subtitle", "e => getComputedStyle(e).textAlign")
    assert align == "center"
    page.close()
