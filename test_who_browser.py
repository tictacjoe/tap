"""Browser tests for the Who view (cards redesign phase 4, 2026-12-02; spec
tap-data/docs/superpowers/specs/2026-12-02-cards-redesign-design.md, "Person
/ agency page"). With ?cards=1, #who opens the full Who's responsible index
and #who/<slug> a person or agency page (header, status buttons, sort row,
their cards); a card's Responsible names link there. Back always returns to
where the visitor was. Without the flag a #who hash is ignored. The site is
served from this repo's own directory on a free port. Skips if Playwright or
Chromium is missing."""

import functools
import http.server
import pathlib
import re
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parent

# The full (non-index) data files: holding these keeps the page on the slim
# index (test_lazy_detail_browser.py does the same).
FULL_FILES = ["prosecution.json", "deregulation.json", "government-services.json", "trumpfamily.json", "dai.json"]

# A DHS and ICE entry naming two people (data/index/dai.json).
TWO_PEOPLE_ENTRY = "abrego-garcia-ice-redetention-third-country-removal-2025-2026"
TWO_PEOPLE = ["kristi-noem", "todd-lyons"]

# A Government Service Redirection entry (responsible: Rodney Scott, status
# Unchallenged) whose story links to a Cabinet-Level Accountability entry
# (the same pair test_cards_browser.py uses).
RELATED_FROM = "cbp-mail-rule-personal-prescription-imports-2026"
RELATED_TO = "trump-mfn-drug-pricing-claims-2026"
RELATED_PERSON = "rodney-scott"
RELATED_STAGE = "Unchallenged"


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


def _page(browser, **ctx):
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 900}}))
    return context.new_page()


def _load(page, site_url, query="?cards=1", hash_=""):
    page.goto(site_url + "/index.html" + query + hash_, wait_until="networkidle")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    page.wait_for_timeout(800)


def _open_who(browser, site_url, slug, **ctx):
    page = _page(browser, **ctx)
    _load(page, site_url, hash_="#who/" + slug)
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    return page


def _all_count(page):
    label = page.locator('#entries .who-status-btn[data-stage=""]').inner_text()
    return int(re.search(r"\((\d+)\)", label).group(1))


def _card_ids(page):
    return page.evaluate("[...document.querySelectorAll('#entries .entry-cardmode')].map(c => c.dataset.entryId)")


def test_who_is_not_a_tracker_key(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    assert page.evaluate("'who' in TRACKERS") is False
    assert page.evaluate("WHO_VIEW") == "who"
    page.context.close()


def test_deep_link_opens_person_page(browser, site_url):
    page = _page(browser)
    held = []

    def is_full(url):
        path = url.split("?", 1)[0]
        return any(path.endswith("/data/" + f) for f in FULL_FILES)
    page.route(is_full, lambda route: held.append(route))
    page.goto(site_url + "/index.html?cards=1#who/kristi-noem")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    # Drawn from the slim index: no full file has arrived.
    assert page.evaluate("Object.values(fullEntriesLoaded).some(Boolean)") is False
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    n = _all_count(page)
    assert n > 0 and len(_card_ids(page)) == n
    assert "#who/kristi-noem" in page.url
    # The page is not a tracker tab: its controls and Records are hidden.
    assert not page.locator("#tab-controls").is_visible()
    assert not page.locator("#headlines-wrap").is_visible()
    # A card still opens once its details arrive.
    page.locator("#entries .entry-cardmode .card-head").first.click()
    page.wait_for_timeout(300)
    while held:
        held.pop(0).continue_()
    page.wait_for_selector("#entries .entry-cardmode.open .opened-sections", timeout=20000)
    page.context.close()


def test_unknown_slug_shows_message(browser, site_url):
    page = _page(browser)
    _load(page, site_url, hash_="#who/nobody-here")
    msg = page.locator("#entries p.who-missing")
    assert msg.inner_text() == "No one by that name on TAP."
    link = page.locator('#entries a.who-link[href="#who"]')
    assert link.inner_text() == "See everyone"
    link.click()
    page.wait_for_timeout(500)
    assert page.locator("#entries .who-index h2").inner_text() == "Who's responsible"
    assert page.locator("#entries .who-index .who-btn").count() > 20
    assert page.url.endswith("#who")
    # Back returns to the missing-name page, not off the site.
    page.go_back()
    page.wait_for_timeout(500)
    assert page.locator("#entries p.who-missing").count() == 1
    assert page.url.startswith(site_url)
    page.context.close()


def test_full_index_lists_a_to_z_with_people_agencies_switch(browser, site_url):
    page = _page(browser)
    _load(page, site_url, hash_="#who")
    sides = page.locator("#entries button.who-side")
    assert sides.count() == 2
    assert sides.nth(0).get_attribute("aria-pressed") == "true"
    names = page.evaluate("[...document.querySelectorAll('#entries .who-btn')].map(a => a.dataset.slug)")
    assert "kristi-noem" in names
    # A to Z by the sort key (the full index is for lookup, not ranking).
    sorts = page.evaluate("""(() => { const idx = buildWhoIndex(TRACKERS, headlinesCuratedKeys());
      return [...document.querySelectorAll('#entries .who-btn')].map(a => String(idx.bySlug[a.dataset.slug].sort)); })()""")
    assert sorts == page.evaluate("s => s.slice().sort((a, b) => a.localeCompare(b))", sorts)
    assert len(names) == page.evaluate("buildWhoIndex(TRACKERS, headlinesCuratedKeys()).people.length")
    sides.nth(1).click()
    page.wait_for_timeout(300)
    assert page.locator("#entries button.who-side").nth(1).get_attribute("aria-pressed") == "true"
    kinds = page.evaluate("""[...document.querySelectorAll('#entries .who-btn')]
      .map(a => buildWhoIndex(TRACKERS, headlinesCuratedKeys()).bySlug[a.dataset.slug].kind)""")
    assert kinds and set(kinds) == {"agency"}
    # A name opens its page; Back returns to the index on the Agencies side.
    first = page.locator("#entries .who-btn").first
    slug = first.get_attribute("data-slug")
    first.click()
    page.wait_for_timeout(500)
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_timeout(500)
    assert page.url.endswith("#who")
    assert page.locator("#entries button.who-side").nth(1).get_attribute("aria-pressed") == "true"
    page.context.close()


def test_status_buttons_filter_cards(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    stages = page.locator('#entries .who-status-btn:not([data-stage=""])')
    assert stages.count() >= 2
    btn = stages.nth(1)
    stage = btn.get_attribute("data-stage")
    want = int(re.search(r"\((\d+)\)", btn.inner_text()).group(1))
    btn.click()
    page.wait_for_timeout(300)
    assert page.locator('#entries .who-status-btn[data-stage="%s"]' % stage).get_attribute("aria-pressed") == "true"
    lines = page.evaluate("[...document.querySelectorAll('#entries .entry-cardmode .card-status')].map(e => e.textContent.replace('Status:', '').trim())")
    assert len(lines) == want and len(_card_ids(page)) == want
    assert all(t == stage for t in lines), lines
    assert page.evaluate("history.state && history.state.status") == stage
    page.context.close()


def test_multi_responsible_entry_on_both_pages(browser, site_url):
    for slug in TWO_PEOPLE:
        page = _open_who(browser, site_url, slug)
        assert TWO_PEOPLE_ENTRY in _card_ids(page), slug
        page.context.close()


def test_responsible_line_links_to_page_and_back_restores_records(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.wait_for_selector("#headlines-view .entry-cardmode")
    page.select_option("#headlines-tracker-filter", "dai")
    page.wait_for_timeout(500)
    page.evaluate("""() => { window.__opens = 0; const o = openEntryCard;
      openEntryCard = c => { window.__opens++; return o(c); }; }""")
    link = page.locator("#headlines-view .entry-cardmode .card-resp a.who-link").nth(15)
    link.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    y = page.evaluate("window.scrollY")
    assert y > 200
    slug = link.get_attribute("data-slug")
    assert link.get_attribute("href") == "#who/" + slug
    link.click()
    page.wait_for_timeout(600)
    assert page.evaluate("window.__opens") == 0
    assert page.locator("#entries .who-page h2.who-name").is_visible()
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "headlines"
    assert page.input_value("#headlines-tracker-filter") == "dai"
    assert abs(page.evaluate("window.scrollY") - y) <= 2
    assert "#who" not in page.url and page.url.startswith(site_url)
    page.context.close()


def test_responsible_link_from_a_person_page_backs_to_it(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    other = page.locator('#entries .entry-cardmode .card-resp a.who-link:not([data-slug="kristi-noem"])').first
    slug = other.get_attribute("data-slug")
    other.click()
    page.wait_for_timeout(500)
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_timeout(600)
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    assert page.url.endswith("#who/kristi-noem")
    page.context.close()


@pytest.mark.parametrize("how", ["chip", "start-over", "records", "harms"])
def test_leaving_who_clears_hash(browser, site_url, how):
    page = _open_who(browser, site_url, "kristi-noem")
    sel = {
        "chip": '.browse-chip[data-tracker="govservices"]',
        "start-over": "#start-over-btn",
        "records": "#records-tab-row button",
        "harms": '.browse-chip[data-view="harms"]',
    }[how]
    page.click(sel)
    page.wait_for_timeout(500)
    assert "#who" not in page.url
    assert page.locator("#entries .who-page").count() == 0 or not page.locator("#entries .who-page").is_visible()
    page.context.close()


_LEAVE_TO = {
    # how -> (selector, activeTracker after leaving)
    "chip": ('.browse-chip[data-tracker="govservices"]', "govservices"),
    "start-over": ("#start-over-btn", "headlines"),
    "records": ("#records-tab-row button", "headlines"),
    "harms": ('.browse-chip[data-view="harms"]', "harms"),
}


@pytest.mark.parametrize("how", list(_LEAVE_TO))
def test_leaving_who_then_back_and_forward_shows_the_view_left_to(browser, site_url, how):
    """Review fix: leaving pushes no step, so the Who step itself must come
    to hold the view left to. Back then Forward lands there, never on the
    Who page under a URL without #who."""
    page = _page(browser)
    _load(page, site_url)
    page.wait_for_selector("#headlines-view .entry-cardmode")
    link = page.locator("#headlines-view .entry-cardmode .card-resp a.who-link").first
    slug = link.get_attribute("data-slug")
    link.click()
    page.wait_for_timeout(500)
    assert page.url.endswith("#who/" + slug)
    sel, view = _LEAVE_TO[how]
    page.click(sel)
    page.wait_for_timeout(600)
    assert page.evaluate("activeTracker") == view
    assert "#who" not in page.url
    page.go_back()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == "headlines"
    page.go_forward()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == view
    assert "#who" not in page.url and page.url.startswith(site_url)
    assert page.locator("#entries .who-view").count() == 0 or not page.locator("#entries .who-view").is_visible()
    page.context.close()


_PHONE_360 = {"viewport": {"width": 360, "height": 780}}
_FITS_360 = """() => {
  const w = document.documentElement.clientWidth;
  const counts = [...document.querySelectorAll('#entries .who-count')].map(e => e.getBoundingClientRect());
  return { scroll: document.documentElement.scrollWidth, w,
           outside: counts.filter(r => r.left < 0 || r.right > w).length, n: counts.length };
}"""


def test_full_index_fits_a_360px_phone(browser, site_url):
    page = _page(browser, **_PHONE_360)
    _load(page, site_url, hash_="#who")
    for side in ("people", "agencies"):
        page.click('#entries button.who-side[data-side="%s"]' % side)
        page.wait_for_timeout(300)
        fit = page.evaluate(_FITS_360)
        assert fit["n"] > 0, side
        assert fit["scroll"] <= 360 and fit["outside"] == 0, (side, fit)
    page.context.close()


@pytest.mark.parametrize("slug", ["joint-task-force-southern-border", "robert-f-kennedy-jr",
                                  "cybersecurity-and-infrastructure-security-agency"])
def test_person_page_fits_a_360px_phone(browser, site_url, slug):
    page = _page(browser, **_PHONE_360)
    _load(page, site_url, hash_="#who/" + slug)
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.context.close()


def test_search_from_who_page_returns_there(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    page.fill("#global-search", "court")
    page.wait_for_timeout(600)
    assert page.locator("#entries .who-page").count() == 0
    page.click("#global-search-clear-btn")
    page.wait_for_timeout(600)
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    assert page.url.endswith("#who/kristi-noem")
    page.context.close()


def test_related_link_back_returns_to_person_page(browser, site_url):
    page = _open_who(browser, site_url, RELATED_PERSON)
    page.click('#entries .who-status-btn[data-stage="%s"]' % RELATED_STAGE)
    page.wait_for_timeout(300)
    page.evaluate("ensureFullEntries()")
    page.wait_for_function("fullEntriesLoaded.govservices === true", timeout=60000)
    page.wait_for_timeout(500)
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % RELATED_FROM)
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    link = card.locator('.related-entry-link[data-id="%s"]' % RELATED_TO).first
    link.evaluate("a => { for (let d = a.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }")
    link.click()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "prosecution"
    assert "#who" not in page.url
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "who"
    assert page.url.endswith("#who/" + RELATED_PERSON)
    assert page.locator('#entries .who-status-btn[data-stage="%s"]' % RELATED_STAGE).get_attribute("aria-pressed") == "true"
    assert RELATED_FROM in _card_ids(page)
    page.context.close()


def test_who_hash_ignored_without_flag(browser, site_url):
    page = _page(browser)
    _load(page, site_url, query="", hash_="#who/kristi-noem")
    assert page.evaluate("activeTracker") == "headlines"
    assert page.locator(".who-page").count() == 0
    assert page.locator("#headlines-wrap").is_visible()
    page.context.close()
