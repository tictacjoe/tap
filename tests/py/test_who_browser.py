"""Browser tests for the Who view (cards redesign phase 4, 2026-12-02; spec
tap-data/docs/superpowers/specs/2026-12-02-cards-redesign-design.md, "Person
/ agency page"). With ?cards=1, #who opens the full Who's responsible index
and #who/<slug> a person or agency page (header, status buttons, sort row,
their cards); a card's Who names link there. Back always returns to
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

SITE_DIR = pathlib.Path(__file__).parents[2]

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
    # Drawn once the load script has rendered a view (no fixed settle sleep,
    # deferred minor 2026-12-05).
    page.wait_for_function("document.querySelector('#entries > *') || document.querySelector('#headlines-view .entry-cardmode')", timeout=15000)


def _open_who(browser, site_url, slug, **ctx):
    page = _page(browser, **ctx)
    _load(page, site_url, hash_="#who/" + slug)
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    return page


def _settled_scroll_y(page):
    """window.scrollY once it holds still for 5 animation frames (the top
    bar's compact switch can shift the page just after a scroll)."""
    return page.evaluate("""() => new Promise(done => {
      let last = window.scrollY, still = 0;
      const tick = () => {
        if (window.scrollY === last) still++; else { last = window.scrollY; still = 0; }
        if (still >= 5) done(last); else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    })""")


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
    # Poll (up to 5s) until the click's detail fetch is held: the list lives
    # on the Python side, out of wait_for_function's reach.
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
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
    page.wait_for_selector("#entries .who-index h2")
    assert page.locator("#entries .who-index h2").inner_text() == "Who's responsible"
    assert page.locator("#entries .who-index .who-btn").count() > 20
    assert page.url.endswith("#who")
    # Back returns to the missing-name page, not off the site.
    page.go_back()
    page.wait_for_selector("#entries p.who-missing")
    assert page.locator("#entries p.who-missing").count() == 1
    assert page.url.startswith(site_url)
    page.context.close()


@pytest.mark.parametrize("hash_", ["#who/%E0", "#prosecution/%E0", "#%E0/some-id"])
def test_malformed_hash_is_ignored_without_error(browser, site_url, hash_):
    """A bad percent-escape in the link (deferred minor, 2026-12-04) used to
    throw "URI malformed" from openEntryFromHash and stop the load script;
    it must be ignored like any other unusable hash."""
    page = _page(browser)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _load(page, site_url, hash_=hash_)
    assert errors == []
    # The page still finished loading and drew its entries.
    assert page.locator("#entries > *").count() > 0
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
    page.wait_for_function("whoState.side === 'agencies'")
    assert page.locator("#entries button.who-side").nth(1).get_attribute("aria-pressed") == "true"
    kinds = page.evaluate("""[...document.querySelectorAll('#entries .who-btn')]
      .map(a => buildWhoIndex(TRACKERS, headlinesCuratedKeys()).bySlug[a.dataset.slug].kind)""")
    assert kinds and set(kinds) == {"agency"}
    # A name opens its page; Back returns to the index on the Agencies side.
    first = page.locator("#entries .who-btn").first
    slug = first.get_attribute("data-slug")
    first.click()
    page.wait_for_selector("#entries .who-page h2.who-name")
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_selector("#entries .who-index .who-btn")
    assert page.url.endswith("#who")
    assert page.locator("#entries button.who-side").nth(1).get_attribute("aria-pressed") == "true"
    page.context.close()


def _index_rows(page):
    """(sort key, count) for every button on the full index, in page order."""
    return page.evaluate("""(() => { const idx = buildWhoIndex(TRACKERS, headlinesCuratedKeys());
      return [...document.querySelectorAll('#entries .who-btn')]
        .map(a => [String(idx.bySlug[a.dataset.slug].sort), idx.bySlug[a.dataset.slug].count]); })()""")


def test_full_index_sort_switch_a_to_z_and_most_entries(browser, site_url):
    # Joe 2026-12-02 phone check: the full index sorts A to Z or by number of entries.
    page = _page(browser)
    _load(page, site_url, hash_="#who")
    orders = page.locator("#entries button.who-order")
    assert [orders.nth(i).inner_text() for i in range(orders.count())] == ["A to Z", "Most entries"]
    assert orders.nth(0).get_attribute("aria-pressed") == "true"
    a_to_z = _index_rows(page)
    orders.nth(1).click()
    page.wait_for_function("document.querySelectorAll('#entries button.who-order')[1].getAttribute('aria-pressed') === 'true'")
    by_count = _index_rows(page)
    # Same names, now most entries first, ties A to Z.
    assert sorted(by_count) == sorted(a_to_z)
    assert by_count == sorted(by_count, key=lambda r: (-r[1], r[0]))
    assert by_count != a_to_z
    # The order survives switching sides, and applies to agencies too.
    page.locator("#entries button.who-side").nth(1).click()
    page.wait_for_function("document.querySelectorAll('#entries button.who-side')[1].getAttribute('aria-pressed') === 'true'")
    assert page.locator("#entries button.who-order").nth(1).get_attribute("aria-pressed") == "true"
    agencies = _index_rows(page)
    assert agencies == sorted(agencies, key=lambda r: (-r[1], r[0]))
    # Back from a person page keeps the chosen order.
    first = page.locator("#entries .who-btn").first
    slug = first.get_attribute("data-slug")
    first.click()
    page.wait_for_function("location.hash === '#who/' + " + repr(slug))
    page.go_back()
    page.wait_for_function("location.hash === '#who'")
    page.wait_for_selector("#entries button.who-order")
    assert page.locator("#entries button.who-order").nth(1).get_attribute("aria-pressed") == "true"
    page.context.close()


def test_status_buttons_filter_cards(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    stages = page.locator('#entries .who-status-btn:not([data-stage=""])')
    assert stages.count() >= 2
    btn = stages.nth(1)
    stage = btn.get_attribute("data-stage")
    want = int(re.search(r"\((\d+)\)", btn.inner_text()).group(1))
    btn.click()
    page.wait_for_function("whoState.status === %r" % stage)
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
    page.select_option("#headlines-status-filter", FRONT_STAGE)
    page.wait_for_function("headlinesStatusFilter === %r" % FRONT_STAGE)
    page.wait_for_selector("#headlines-view .entry-cardmode .card-resp a.who-link")
    page.evaluate("""() => { window.__opens = 0; const o = openEntryCard;
      openEntryCard = c => { window.__opens++; return o(c); }; }""")
    link = page.locator("#headlines-view .entry-cardmode .card-resp a.who-link").nth(15)
    link.scroll_into_view_if_needed()
    y = _settled_scroll_y(page)
    assert y > 200
    slug = link.get_attribute("data-slug")
    assert link.get_attribute("href") == "#who/" + slug
    link.click()
    page.wait_for_selector("#entries .who-page h2.who-name")
    assert page.evaluate("window.__opens") == 0
    assert page.locator("#entries .who-page h2.who-name").is_visible()
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    # Scroll is restored a frame after the redraw.
    page.wait_for_function("Math.abs(window.scrollY - %d) <= 2" % y, timeout=5000)
    assert page.evaluate("headlinesStatusFilter") == FRONT_STAGE
    assert abs(page.evaluate("window.scrollY") - y) <= 2
    assert "#who" not in page.url and page.url.startswith(site_url)
    page.context.close()


def test_responsible_link_from_a_person_page_backs_to_it(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    other = page.locator('#entries .entry-cardmode .card-resp a.who-link:not([data-slug="kristi-noem"])').first
    slug = other.get_attribute("data-slug")
    other.click()
    page.wait_for_function("whoState.slug === %r" % slug)
    assert page.url.endswith("#who/" + slug)
    page.go_back()
    page.wait_for_function("whoState.slug === 'kristi-noem'")
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    assert page.url.endswith("#who/kristi-noem")
    page.context.close()


_LEAVE_TO = {
    # how -> activeTracker after leaving. The tracker menu (nav cleanup,
    # 2026-12-03) replaced the browse chips and the Records button under
    # ?cards=1, so a Who page is left through its choices.
    "menu-tracker": "govservices",
    "start-over": "headlines",  # the TAP title (#home-link) since 2026-12-03
    "menu-all": "headlines",
    "menu-harms": "harms",
}


def _leave_who(page, how):
    if how == "start-over":
        page.click("#home-link")
        return
    value = {"menu-tracker": "govservices", "menu-all": "all", "menu-harms": "harms"}[how]
    page.click("#tracker-menu-btn")
    page.click(f'.tracker-menu-opt[data-value="{value}"]')


@pytest.mark.parametrize("how", list(_LEAVE_TO))
def test_leaving_who_clears_hash(browser, site_url, how):
    page = _open_who(browser, site_url, "kristi-noem")
    _leave_who(page, how)
    page.wait_for_function("activeTracker === %r" % _LEAVE_TO[how])
    assert "#who" not in page.url
    assert page.locator("#entries .who-page").count() == 0 or not page.locator("#entries .who-page").is_visible()
    page.context.close()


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
    page.wait_for_selector("#entries .who-page h2.who-name")
    assert page.url.endswith("#who/" + slug)
    view = _LEAVE_TO[how]
    _leave_who(page, how)
    page.wait_for_function("activeTracker === %r" % view)
    assert "#who" not in page.url
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.go_forward()
    page.wait_for_function("activeTracker === %r" % view)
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
        page.wait_for_function("whoState.side === %r" % side)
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
    page.wait_for_function("!document.querySelector('#entries .who-page')")
    page.click("#global-search-clear-btn")
    page.wait_for_selector("#entries .who-page h2.who-name")
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    assert page.url.endswith("#who/kristi-noem")
    page.context.close()


def test_related_link_back_returns_to_person_page(browser, site_url):
    page = _open_who(browser, site_url, RELATED_PERSON)
    page.click('#entries .who-status-btn[data-stage="%s"]' % RELATED_STAGE)
    page.wait_for_function("whoState.status === %r" % RELATED_STAGE)
    page.evaluate("ensureFullEntries()")
    page.wait_for_function("fullEntriesLoaded.govservices === true", timeout=60000)
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % RELATED_FROM)
    card.locator(".card-head").click()
    page.wait_for_selector('#entries .entry-cardmode.open[data-entry-id="%s"] .related-entry-link[data-id="%s"]'
                           % (RELATED_FROM, RELATED_TO), state="attached", timeout=20000)
    link = card.locator('.related-entry-link[data-id="%s"]' % RELATED_TO).first
    link.evaluate("a => { for (let d = a.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }")
    link.click()
    page.wait_for_function("activeTracker === 'prosecution'")
    assert "#who" not in page.url
    page.go_back()
    page.wait_for_function("activeTracker === 'who'")
    page.wait_for_selector('#entries .who-status-btn[aria-pressed="true"]')
    assert page.url.endswith("#who/" + RELATED_PERSON)
    assert page.locator('#entries .who-status-btn[data-stage="%s"]' % RELATED_STAGE).get_attribute("aria-pressed") == "true"
    assert RELATED_FROM in _card_ids(page)
    page.context.close()


def test_who_page_sort_redraws_only_the_cards(browser, site_url):
    """Deferred minor (2026-12-05): a sort change used to rebuild the whole
    Who page and redraw the header. Now only the sort bar and the cards are
    redrawn; the status pick and keyboard focus stay (the fold-out key it
    once also kept is gone, 2026-12-06)."""
    page = _open_who(browser, site_url, "kristi-noem")
    stage = page.locator('#entries .who-status-btn:not([data-stage=""])').first.get_attribute("data-stage")
    page.click('#entries .who-status-btn[data-stage="%s"]' % stage)
    page.wait_for_function("whoState.status === %r" % stage)
    want = len(_card_ids(page))
    assert page.locator("#entries .who-page .status-key-toggle").count() == 0  # no fold-out link now
    # Marks on nodes outside the cards: a full rebuild would drop them.
    page.evaluate("document.querySelector('#entries .who-head').__kept = 1")
    sel = "#entries .who-page .card-sort-select"
    value = page.evaluate("s => [...document.querySelector(s).options].map(o => o.value).find(v => !v.startsWith(cardSort.key + ':'))", sel)
    key = value.split(":")[0]
    page.focus(sel)
    page.select_option(sel, value)
    page.wait_for_function("cardSort.key === %r" % key)
    assert page.evaluate("document.querySelector('#entries .who-head').__kept") == 1
    assert page.locator("#entries .who-page .status-key-toggle").count() == 0
    assert not page.locator("#entries .who-page .status-key:visible").count()
    assert page.input_value(sel) == value
    assert page.locator("#entries .who-page .card-sort-select").count() == 1
    assert page.evaluate("document.activeElement.className") == "card-sort-select"
    lines = page.evaluate("[...document.querySelectorAll('#entries .entry-cardmode .card-status')].map(e => e.textContent.replace('Status:', '').trim())")
    assert len(lines) == want and all(t == stage for t in lines)
    page.context.close()


def test_index_side_and_order_live_in_the_history_step(browser, site_url):
    """Deferred minor (2026-12-05): People/Agencies and the sort were kept
    only in memory, shared with the front Who block. Each index step now
    holds its own, so Forward shows the step as it was left."""
    page = _front(browser, site_url)
    page.click("#front-who a.who-see-all")
    page.wait_for_selector("#entries .who-index .who-btn")
    page.click('#entries button.who-side[data-side="agencies"]')
    page.click('#entries button.who-order[data-order="count"]')
    assert page.evaluate("[history.state.side, history.state.order]") == ["agencies", "count"]
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.wait_for_selector("#front-who .who-btn")
    # The front block shares whoState.side: switching it there changes memory.
    page.click('#front-who button.who-side[data-side="people"]')
    page.wait_for_function("whoState.side === 'people'")
    page.go_forward()
    page.wait_for_selector("#entries .who-index .who-btn")
    assert page.get_attribute('#entries button.who-side[data-side="agencies"]', "aria-pressed") == "true"
    assert page.get_attribute('#entries button.who-order[data-order="count"]', "aria-pressed") == "true"
    page.context.close()


def test_who_hash_ignored_without_flag(browser, site_url):
    page = _page(browser)
    _load(page, site_url, query="?cards=0", hash_="#who/kristi-noem")
    assert page.evaluate("activeTracker") == "headlines"
    assert page.locator(".who-page").count() == 0
    assert page.locator("#headlines-wrap").is_visible()
    page.context.close()


# ---- Front page lookup blocks on Records (Task 5) ----
# "Who's responsible" (top 8 per side, counted like the Who view: every
# curated entry, no since-2025 cut) and "Browse by status" (counts over the
# Records base: curated, since Jan 2025, tracker filter applied, before the
# status filter) sit above the Records feed tabs with ?cards=1.

FRONT_STAGE = "In court"  # present in every curated tracker's data


def _front(browser, site_url, **ctx):
    # The front Who block is off by default (Joe 2026-12-03); &frontwho=1 shows it.
    page = _page(browser, **ctx)
    _load(page, site_url, query="?cards=1&frontwho=1")
    page.wait_for_selector("#front-who .who-btn", timeout=15000)
    return page


def _records_total(page):
    text = page.locator("#headlines-count").inner_text()
    m = re.search(r"of (\d+) records", text) or re.search(r"^(\d+) record", text)
    return int(m.group(1))


def test_front_page_order_on_phone(browser, site_url):
    page = _front(browser, site_url, viewport={"width": 390, "height": 844})
    page.wait_for_selector("#headlines-view .entry-cardmode")
    ys = page.evaluate("""['#global-search', '#front-who', '#headlines-status-filter', '#headlines-view .entry-cardmode']
      .map(s => document.querySelector(s).getBoundingClientRect().top)""")
    assert ys == sorted(ys) and len(set(ys)) == 4, ys
    # Phone width: the same everything placeholder fits.
    assert page.get_attribute("#global-search", "placeholder") == "Search text"
    assert "search-large" in page.get_attribute("#search-mode-box", "class")
    page.context.close()


# The search placeholder is shown whole (not cut off mid-word) from a 360px
# phone up; the clear button is hidden while the box is empty to make room.
_PLACEHOLDER_FIT = """() => {
  const i = document.getElementById('global-search'), cs = getComputedStyle(i);
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.font = cs.fontSize + ' ' + cs.fontFamily;
  return { text: ctx.measureText(i.placeholder).width,
           box: i.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight),
           clear: getComputedStyle(document.getElementById('global-search-clear-btn')).display };
}"""


@pytest.mark.parametrize("width", [360, 390, 600, 601, 1280])
def test_search_placeholder_fits(browser, site_url, width):
    page = _page(browser, viewport={"width": width, "height": 800})
    _load(page, site_url)
    fit = page.evaluate(_PLACEHOLDER_FIT)
    assert fit["text"] <= fit["box"], fit
    assert fit["clear"] == "none"
    page.fill("#global-search", "EPA")
    assert page.locator("#global-search-clear-btn").is_visible()
    page.context.close()


def _btn_reads(page):
    return page.locator("#tracker-menu-btn").inner_text().strip()


@pytest.mark.parametrize("width", [901, 1000, 1100])
def test_who_rail_narrow_desktop(browser, site_url, width):
    """901-1100px: the rail sits left of the cards with nothing overflowing,
    and stays put (sticky) while the Records column scrolls."""
    page = _front(browser, site_url, viewport={"width": width, "height": 700})
    page.wait_for_selector("#headlines-view .entry-cardmode")
    rail = page.locator("#front-who").bounding_box()
    card = page.locator("#headlines-view .entry-cardmode").first.bounding_box()
    assert rail["width"] > 100 and rail["x"] + rail["width"] <= card["x"], (rail, card)
    assert card["x"] + card["width"] <= width
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    assert page.evaluate("getComputedStyle(document.getElementById('front-who')).position") == "sticky"
    # Scroll so the rail's top has passed the viewport top: sticky holds it at its offset.
    top0 = page.evaluate("document.getElementById('front-who').getBoundingClientRect().top + scrollY")
    page.evaluate("window.scrollTo(0, %d)" % (top0 + 400))
    assert _settled_scroll_y(page) > top0
    stuck = page.evaluate("""() => { const f = document.getElementById('front-who');
      return [f.getBoundingClientRect().top, parseFloat(getComputedStyle(f).top) || 0]; }""")
    assert abs(stuck[0] - stuck[1]) < 2, stuck
    page.context.close()


def test_who_rail_fits_short_window(browser, site_url):
    """Deferred minor (phase4-roles): on a short desktop window the sticky
    rail was taller than the viewport, so its bottom (See all) was out of
    reach until the page ended. It is now capped to the window and scrolls
    on its own."""
    page = _front(browser, site_url, viewport={"width": 1280, "height": 420})
    page.wait_for_selector("#front-who .who-btn")
    fit = page.evaluate("""() => { const f = document.getElementById('front-who');
      const cs = getComputedStyle(f);
      return {h: f.getBoundingClientRect().height, top: parseFloat(cs.top) || 0,
              vh: innerHeight, overflow: cs.overflowY,
              scrolls: f.scrollHeight > f.clientHeight}; }""")
    assert fit["h"] + fit["top"] <= fit["vh"], fit
    assert fit["overflow"] == "auto" and fit["scrolls"], fit
    page.locator("#front-who a.who-see-all").scroll_into_view_if_needed()
    assert page.locator("#front-who a.who-see-all").is_visible()
    page.context.close()


def test_front_cards_rows_follow_the_markup(browser, site_url):
    """Deferred minor (phase4-roles): the grid's row count was hard-coded to
    the 7 Records children, so an eighth would fall outside the rail's span.
    setFrontCardsRows counts the children instead."""
    page = _front(browser, site_url, viewport={"width": 1280, "height": 800})
    page.wait_for_selector("#front-who .who-btn")
    spans = page.evaluate("""() => { const w = document.getElementById('headlines-wrap');
      w.appendChild(document.createElement('div'));
      setFrontCardsRows(w);
      return {rows: w.style.gridTemplateRows, children: w.children.length,
              end: getComputedStyle(document.getElementById('front-who')).gridRowEnd}; }""")
    # Explicit rows: one auto row per Records child (all but the rail), then
    # the 1fr filler, so the rail's 1 / -1 span covers every child. (Computed
    # gridTemplateRows would also count implicit rows, so it can't tell.)
    assert spans["rows"] == "repeat(%d, auto) 1fr" % (spans["children"] - 1), spans
    assert spans["end"] == "-1", spans
    page.context.close()


def test_who_role_whitespace_only_is_empty(browser, site_url):
    """Deferred minor (phase4-roles): a whitespace-only role rendered an
    empty role line; whoRole trims it."""
    page = _front(browser, site_url)
    assert page.evaluate("""() => { RESPONSIBLE_NAMES = {x: {role: '   '}, y: {role: ' AG '}};
      return [whoRole('x'), whoRole('y')]; }""") == ["", "AG"]
    page.context.close()


def test_who_top8_and_switch(browser, site_url):
    page = _front(browser, site_url)
    assert page.locator("#front-who h2").inner_text() == "Who's responsible"
    btns = page.locator("#front-who .who-btn")
    assert btns.count() == 8
    people = page.evaluate("buildWhoIndex(TRACKERS, headlinesCuratedKeys()).people.slice(0, 8).map(i => [i.slug, i.count])")
    shown = page.evaluate("""[...document.querySelectorAll('#front-who .who-btn')]
      .map(a => [a.dataset.slug, +a.querySelector('.who-count').textContent])""")
    assert shown == people
    assert shown[0][1] == max(c for _, c in shown)
    # Agencies side.
    page.click('#front-who button.who-side[data-side="agencies"]')
    page.wait_for_function("""document.querySelector('#front-who button.who-side[data-side="agencies"]')
      .getAttribute('aria-pressed') === 'true'""")
    kinds = page.evaluate("""[...document.querySelectorAll('#front-who .who-btn')]
      .map(a => buildWhoIndex(TRACKERS, headlinesCuratedKeys()).bySlug[a.dataset.slug].kind)""")
    assert len(kinds) == 8 and set(kinds) == {"agency"}
    page.click('#front-who button.who-side[data-side="people"]')
    page.wait_for_function("""document.querySelector('#front-who button.who-side[data-side="people"]')
      .getAttribute('aria-pressed') === 'true'""")
    # A front button's count equals that page's "All" count.
    first = page.locator("#front-who .who-btn").first
    slug = first.get_attribute("data-slug")
    want = int(first.locator(".who-count").inner_text())
    first.click()
    page.wait_for_selector("#entries .who-page h2.who-name")
    assert page.url.endswith("#who/" + slug)
    assert _all_count(page) == want
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.wait_for_selector("#front-who .who-btn")
    # See all opens the full index.
    see_all = page.locator("#front-who a.who-see-all")
    assert see_all.get_attribute("href") == "#who"
    see_all.click()
    page.wait_for_selector("#entries .who-index .who-btn")
    assert page.url.endswith("#who")
    assert page.locator("#entries .who-index .who-btn").count() > 8
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.context.close()


def test_front_who_sort_switch(browser, site_url):
    # Joe 2026-12-03: the front block gets the same A to Z / Most entries
    # switch. It starts on Most entries (the top 8 by count); A to Z shows
    # the same 8 names alphabetically.
    page = _front(browser, site_url)
    orders = page.locator("#front-who button.who-order")
    assert [orders.nth(i).inner_text() for i in range(orders.count())] == ["A to Z", "Most entries"]
    assert orders.nth(1).get_attribute("aria-pressed") == "true"
    top8 = page.evaluate("buildWhoIndex(TRACKERS, headlinesCuratedKeys()).people.slice(0, 8)"
                         ".map(i => [String(i.sort), i.display, i.slug])")
    shown = lambda: page.evaluate("[...document.querySelectorAll('#front-who .who-btn')].map(a => a.dataset.slug)")
    assert shown() == [s for _, _, s in top8]
    orders.nth(0).click()
    page.wait_for_function("""document.querySelector('#front-who button.who-order[data-order="az"]')
      .getAttribute('aria-pressed') === 'true'""")
    assert shown() == [s for _, _, s in sorted(top8)]
    # The order survives a side switch and a Records re-render (tracker filter).
    page.click('#front-who button.who-side[data-side="agencies"]')
    page.wait_for_function("""document.querySelector('#front-who button.who-side[data-side="agencies"]')
      .getAttribute('aria-pressed') === 'true'""")
    agencies = page.evaluate("buildWhoIndex(TRACKERS, headlinesCuratedKeys()).agencies.slice(0, 8)"
                             ".map(i => [String(i.sort), i.display, i.slug])")
    assert shown() == [s for _, _, s in sorted(agencies)]
    assert page.locator('#front-who button.who-order[data-order="az"]').get_attribute("aria-pressed") == "true"
    page.context.close()


def test_status_dropdown_sets_records_filter(browser, site_url):
    # Front status pills removed (Joe 2026-12-06): the controls-row dropdown,
    # labelled "Where it stands", filters Records in cards mode.
    page = _front(browser, site_url)
    assert page.locator("#front-status").count() == 0
    sel = page.locator("#headlines-status-filter")
    assert sel.is_visible()
    assert re.match(r"^All \(\d+\)$", sel.locator("option").first.inner_text())
    sel.select_option(FRONT_STAGE)
    page.wait_for_function("headlinesStatusFilter === %r" % FRONT_STAGE)
    lines = page.evaluate("[...document.querySelectorAll('#headlines-view .entry-cardmode .card-status')].map(e => e.textContent.replace('Status:', '').trim())")
    assert lines and all(t == FRONT_STAGE for t in lines), set(lines)
    sel.select_option("")
    page.wait_for_function("headlinesStatusFilter === ''")
    page.context.close()


def test_status_filter_hidden_on_reporting_feed(browser, site_url):
    # The status filter is curated only (Joe, 2026-12-04): hidden on the
    # Uncurated reporting feed, back when the curated feed returns.
    page = _front(browser, site_url)
    page.click("#tracker-menu-btn")
    page.click('.tracker-menu-opt[data-value="tracker"]')
    page.wait_for_function("headlinesFeed === 'reporting'")
    assert not page.locator("#headlines-status-filter").is_visible()
    page.click("#tracker-menu-btn")
    page.click('.tracker-menu-opt[data-value="all"]')
    page.wait_for_function("headlinesFeed === 'curated'")
    assert page.locator("#headlines-status-filter").is_visible()
    page.context.close()


def test_status_counts_cover_all_curated_trackers(browser, site_url):
    # Cards mode has no Records tracker filter (the tracker menu opens each
    # tracker instead), so a status count spans every curated tracker.
    page = _front(browser, site_url)
    assert page.evaluate("headlinesTrackerFilter") == ""
    want = page.evaluate("""buildHeadlineItems().filter(i => headlinesCuratedKeys().includes(i.tracker) &&
      extractFirstDate(i.date) >= 20250101 && i.statusStage === %r).length""" % FRONT_STAGE)
    assert want > 0
    page.select_option("#headlines-status-filter", FRONT_STAGE)
    page.wait_for_function("headlinesStatusFilter === %r" % FRONT_STAGE)
    assert _records_total(page) == want
    assert page.locator("#front-who .who-btn").count() == 8
    page.context.close()


def test_front_page_fits_360px(browser, site_url):
    page = _front(browser, site_url, **_PHONE_360)
    fit = page.evaluate("""() => {
      const w = document.documentElement.clientWidth;
      const counts = [...document.querySelectorAll('#front-who .who-count, #headlines-status-filter')]
        .map(e => e.getBoundingClientRect());
      return { scroll: document.documentElement.scrollWidth, n: counts.length,
               outside: counts.filter(r => r.left < 0 || r.right > w).length };
    }""")
    assert fit["n"] == 9 and fit["scroll"] <= 360 and fit["outside"] == 0, fit
    page.context.close()


def test_desktop_who_rail_left_of_records(browser, site_url):
    page = _front(browser, site_url)
    page.wait_for_selector("#headlines-view .entry-cardmode")
    rail = page.locator("#front-who").bounding_box()
    card = page.locator("#headlines-view .entry-cardmode").first.bounding_box()
    assert rail["x"] + rail["width"] <= card["x"], (rail, card)
    assert page.evaluate("document.documentElement.scrollWidth") <= 1440
    page.context.close()


def test_front_who_block_off_by_default(browser, site_url):
    # Joe 2026-12-03: the block is turned off on the cards front page for now.
    page = _page(browser, viewport={"width": 390, "height": 844})
    _load(page, site_url)
    page.wait_for_selector("#headlines-status-filter", state="visible")
    assert not page.locator("#front-who").is_visible()
    assert page.evaluate("document.getElementById('front-who').innerHTML.trim()") == ""
    ys = page.evaluate("""['#global-search', '#headlines-status-filter', '#headlines-view']
      .map(s => document.querySelector(s).getBoundingClientRect().top)""")
    assert ys == sorted(ys) and len(set(ys)) == 3, ys
    # No empty left rail on desktop: the grid is only for the Who rail.
    assert "front-cards" not in (page.get_attribute("#headlines-wrap", "class") or "")
    page.context.close()
    # The Who pages still work.
    who = _open_who(browser, site_url, "kristi-noem")
    assert who.locator("#entries .who-page h2.who-name").inner_text() == "Kristi Noem"
    who.context.close()


def test_no_front_blocks_without_flag(browser, site_url):
    page = _page(browser)
    _load(page, site_url, query="?cards=0")
    assert page.locator("#headlines-wrap").is_visible()
    assert not page.locator("#front-who").is_visible()
    assert page.locator("#front-status").count() == 0
    assert page.evaluate("document.getElementById('front-who').innerHTML.trim()") == ""
    assert page.get_attribute("#global-search", "placeholder") == "Search text"
    page.context.close()


def test_search_exact_name_offers_page_link(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.fill("#global-search", "Pete Hegseth")
    page.wait_for_selector("#entries p.who-go a.who-link", timeout=60000)
    link = page.locator("#entries p.who-go a.who-link")
    assert link.inner_text() == "Go to Pete Hegseth’s page"
    link.click()
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "Pete Hegseth"
    page.go_back()
    page.wait_for_selector("#entries p.who-go", timeout=15000)
    assert page.input_value("#global-search") == "Pete Hegseth"
    assert page.locator("#entries .who-page").count() == 0
    page.context.close()


def test_who_go_not_in_regex_mode(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#search-advanced-btn")
    page.check("#global-regex")
    page.fill("#global-search", "Pete Hegseth")
    page.wait_for_selector("#entries .search-group", timeout=60000)
    assert page.locator("#entries p.who-go").count() == 0
    page.uncheck("#global-regex")
    page.wait_for_selector("#entries p.who-go a.who-link", timeout=15000)
    page.context.close()


def test_who_go_kept_while_reporting_loads(browser, site_url):
    """Zero matches before Reporting arrives: the not-ready message replaces
    the results, but the Who link stays above it."""
    page = _page(browser)
    _load(page, site_url)
    # A real search first, so the full entries it waits for are in.
    page.fill("#global-search", "Pete Hegseth")
    page.wait_for_selector("#entries p.who-go", timeout=60000)
    out = page.evaluate("""() => { const real = reportingLoaded; reportingLoaded = false;
      try {
        // Force zero matches for an exact name: no curated entry passes.
        const realMatch = matchesTerm; matchesTerm = () => false;
        try { renderGlobalResults('Pete Hegseth', false, false, false); }
        finally { matchesTerm = realMatch; }
      } finally { reportingLoaded = real; }
      const c = document.getElementById('entries');
      return [!!c.querySelector('p.who-go a.who-link'), c.firstElementChild && c.firstElementChild.className]; }""")
    assert out == [True, "who-go"], out
    page.context.close()


def test_search_finds_entry_by_responsible_only(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    # An entry whose responsible display is not in its other visible text.
    pick = page.evaluate("""() => {
      for (const key of headlinesCuratedKeys()) {
        const cfg = TRACKERS[key];
        for (const e of cfg.data) {
          const base = visibleSearchText(e, cfg).toLowerCase();
          for (const r of (e.responsible || [])) {
            if (r && r.kind === "person" && r.display && r.display.length > 8 &&
                !base.includes(r.display.toLowerCase())) return { id: e.id, term: r.display };
          }
        }
      }
      return null;
    }""")
    assert pick
    page.fill("#global-search", pick["term"])
    page.wait_for_function(
        "id => !!document.querySelector('#entries .entry-cardmode[data-entry-id=\"' + id + '\"]')",
        arg=pick["id"], timeout=60000)
    page.context.close()
    # Without the flag the same search does not return that entry.
    page = _page(browser)
    _load(page, site_url, query="?cards=0")
    page.fill("#global-search", pick["term"])
    page.wait_for_function("document.querySelector('#count') && document.querySelector('#count').textContent !== ''", timeout=60000)
    assert page.locator('#entries [data-entry-id="%s"]' % pick["id"]).count() == 0
    page.context.close()


def test_who_page_cards_capped(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem", viewport={"width": 1440, "height": 900})
    got = page.evaluate("""() => ({
      w: document.querySelector('#entries .entry-cardmode').getBoundingClientRect().width,
      cap: parseFloat(getComputedStyle(document.documentElement).fontSize) * 46 + 1 })""")
    assert got["w"] <= got["cap"], got
    page.context.close()


def test_who_page_header_lines_up_with_cards(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem", viewport={"width": 1440, "height": 900})
    got = page.evaluate("""() => {
      const card = document.querySelector('#entries .entry-cardmode').getBoundingClientRect().left;
      return ['.who-head', '.who-status-slot', '.card-sort-bar'].map(sel => {
        const l = document.querySelector('#entries .who-page ' + sel).getBoundingClientRect().left;
        return Math.abs(l - card) <= 2 ? null : [sel, l, card];
      }).filter(Boolean);
    }""")
    assert got == [], got
    page.context.close()


# Browse by who menu (Joe 2026-12-14): under Browse by tracker, same look
# and keyboard model; names open their page, "See everyone" and the "More"
# items open the index. A Who page has a "See everyone" link of its own.

def test_who_menu_shown_with_top_names(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    assert page.locator("#who-menu").is_visible()
    assert page.locator("#who-menu-title").inner_text() == "Browse by who"
    assert page.locator("#who-menu-current").inner_text() == "Choose a person or agency"
    page.click("#who-menu-btn")
    assert page.locator("#who-menu-list").is_visible()
    opts = page.locator("#who-menu-list [role=option]")
    first = opts.first.inner_text()
    assert first.startswith("See everyone (")
    n_people = page.evaluate("Math.min(curatedWhoIndex().people.length, WHO_MENU_PEOPLE)")
    assert page.locator("#who-menu-list .tracker-menu-count").count() >= n_people
    # Same box as the tracker menu: equal width and left edge.
    boxes = page.evaluate("""() => ['tracker-menu-btn', 'who-menu-btn'].map(id => {
      const r = document.getElementById(id).getBoundingClientRect(); return [r.left, r.width]; })""")
    assert boxes[0] == boxes[1], boxes
    page.context.close()


def test_who_menu_name_opens_page_and_names_it(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    slug = page.evaluate("curatedWhoIndex().people[0].slug")
    page.click("#who-menu-btn")
    page.click("#who-menu-opt-" + slug)
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    assert "#who/" + slug in page.url
    assert page.locator("#who-menu-current").inner_text() == page.locator("#entries .who-page h2.who-name").inner_text()
    assert page.get_attribute("#who-menu-opt-" + slug, "aria-selected") == "true"
    # Back returns to Records.
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'", timeout=15000)
    page.context.close()


def test_who_menu_keyboard_see_everyone(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.focus("#who-menu-btn")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.id") == "who-menu-list"
    page.keyboard.press("Enter")
    page.wait_for_selector("#entries .who-index", timeout=15000)
    assert page.url.endswith("#who")
    assert page.locator("#who-menu-current").inner_text() == "Everyone"
    assert page.evaluate("document.activeElement.id") == "who-menu-btn"
    page.context.close()


def test_who_menu_more_agencies_opens_agency_index(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    page.click("#who-menu-opt-_agencies")
    page.wait_for_selector("#entries .who-index", timeout=15000)
    assert page.get_attribute('#entries .who-side[data-side="agencies"]', "aria-pressed") == "true"
    assert page.get_attribute('#entries .who-order[data-order="count"]', "aria-pressed") == "true"
    # From the index, More people switches side in place.
    page.click("#who-menu-btn")
    page.click("#who-menu-opt-_people")
    page.wait_for_function("""document.querySelector('#entries .who-side[data-side="people"]')
      && document.querySelector('#entries .who-side[data-side="people"]').getAttribute('aria-pressed') === 'true'""", timeout=15000)
    page.context.close()


def test_who_menu_closes_on_outside_tap_and_tracker_menu(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    assert page.locator("#who-menu-list").is_visible()
    page.mouse.click(5, 400)
    assert page.locator("#who-menu-list").is_hidden()
    # Opening one menu closes the other.
    page.click("#who-menu-btn")
    page.click("#tracker-menu-btn")
    assert page.locator("#who-menu-list").is_hidden()
    assert page.locator("#tracker-menu-list").is_visible()
    page.context.close()


def test_who_menu_hidden_without_cards(browser, site_url):
    page = _page(browser)
    page.goto(site_url + "/index.html?cards=0", wait_until="networkidle")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    assert page.locator("#who-menu").is_hidden()
    page.context.close()


def test_who_page_see_everyone_link(browser, site_url):
    page = _open_who(browser, site_url, "ice")
    link = page.locator("#entries .who-page .who-everyone a")
    assert link.inner_text() == "See everyone"
    assert link.get_attribute("href") == "#who"
    link.click()
    page.wait_for_selector("#entries .who-index", timeout=15000)
    # An agency's link opens the index on the Agencies side.
    assert page.get_attribute('#entries .who-side[data-side="agencies"]', "aria-pressed") == "true"
    page.go_back()
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    assert page.locator("#entries .who-page h2.who-name").inner_text() == "ICE"
    page.context.close()
