"""Browser tests for the Who view (cards redesign phase 4, 2026-12-02; spec
tap-data/docs/superpowers/specs/2026-12-02-cards-redesign-design.md, "Person
/ agency page"). In cards mode #who/<slug> opens a person or agency page,
laid out like a tracker tab since Joe 2026-12-14: a Where it stands and Sort
row, the count line and their cards (no name heading: Browse by who names
the page). There is no Who's responsible index any more: Browse by who
lists everyone, and a bare #who lands on Records. A card's Who names link
to the pages. Back always returns to where the visitor was. With ?cards=0
a #who hash is ignored. The site is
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
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    return page


def _who_name(page):
    """The name a Who page shows: Browse by who's button (no heading now)."""
    return page.locator("#who-menu-current").inner_text()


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
    label = page.locator('#who-status-filter option[value=""]').inner_text()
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
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    # Drawn from the slim index: no full file has arrived.
    assert page.evaluate("Object.values(fullEntriesLoaded).some(Boolean)") is False
    assert _who_name(page) == "Kristi Noem"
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
    # No "See everyone" link (the index is gone, Joe 2026-12-14): Browse by
    # who above is the way on.
    assert page.locator("#entries a").count() == 0
    assert page.locator("#who-menu").is_visible()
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


def test_bare_who_hash_lands_on_records(browser, site_url):
    """Joe 2026-12-14: no Who's responsible index. A bare #who (an old link)
    loads the normal front page and the hash is cleared."""
    page = _page(browser)
    _load(page, site_url, hash_="#who")
    page.wait_for_selector("#headlines-view .entry-cardmode", timeout=15000)
    assert page.evaluate("activeTracker") == "headlines"
    page.wait_for_function("!location.hash")
    assert page.locator("#entries .who-view").count() == 0
    assert page.locator(".who-grid").count() == 0
    page.context.close()


def test_old_index_history_step_lands_on_records(browser, site_url):
    """A history step saved by the old index ({type: "who", slug: ""})
    restores Records, not an empty Who view."""
    page = _open_who(browser, site_url, "kristi-noem")
    page.evaluate("""() => { history.pushState({ type: "who", slug: "", status: "", side: "people", order: "az", scrollY: 0 }, "", "#who");
      history.pushState({ type: "who", slug: "kristi-noem", status: "", scrollY: 0 }, "", "#who/kristi-noem"); }""")
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.wait_for_selector("#headlines-view .entry-cardmode", timeout=15000)
    assert page.locator("#entries .who-view").count() == 0 or not page.locator("#entries .who-view").is_visible()
    page.context.close()


def test_where_it_stands_dropdown_filters_cards(browser, site_url):
    """Joe 2026-12-14: the round status buttons became the labeled Where it
    stands dropdown, built like Records' (All (N), every stage with its
    count, empty stages disabled; "on" when filtered, with a chip)."""
    page = _open_who(browser, site_url, "kristi-noem")
    sel = page.locator("#who-status-filter")
    opts = page.evaluate("""[...document.querySelectorAll('#who-status-filter option')]
      .map(o => [o.value, o.textContent, o.disabled])""")
    n = _all_count(page)
    assert opts[0] == ["", "All (%d)" % n, False]
    assert len(opts) == 7  # All plus the six stages
    for value, text, disabled in opts[1:]:
        count = int(re.search(r"\((\d+)\)$", text).group(1))
        assert disabled == (count == 0), (value, text)
    assert sum(int(re.search(r"\((\d+)\)$", t).group(1)) for _, t, _ in opts[1:]) <= n
    field = page.locator("#entries .who-controls .dd-field").first
    assert field.get_attribute("data-label") == "Where it stands"
    assert "dd-on" not in field.get_attribute("class")
    assert page.locator("#entries .who-result-count").inner_text().startswith("%d of %d entries shown" % (n, n))
    stage, text = [(v, t) for v, t, d in opts[1:] if not d][1]
    want = int(re.search(r"\((\d+)\)$", text).group(1))
    sel.select_option(stage)
    page.wait_for_function("whoState.status === %r" % stage)
    assert "dd-on" in field.get_attribute("class")
    lines = page.evaluate("[...document.querySelectorAll('#entries .entry-cardmode .card-status')].map(e => e.textContent.replace('Status:', '').trim())")
    assert len(lines) == want and len(_card_ids(page)) == want
    assert all(t == stage for t in lines), lines
    assert page.evaluate("history.state && history.state.status") == stage
    assert page.locator("#entries .who-result-count").inner_text().startswith("%d of %d entries shown" % (want, n))
    # The chip clears the pick and keeps the step in step.
    page.click("#entries .who-result-count .filter-chip")
    page.wait_for_function("whoState.status === ''")
    assert sel.input_value() == ""
    assert page.evaluate("history.state.status") == ""
    assert len(_card_ids(page)) == n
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
    page.wait_for_selector("#entries .who-page #who-status-filter")
    assert page.evaluate("window.__opens") == 0
    assert page.locator("#entries .who-page #who-status-filter").is_visible()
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
    assert _who_name(page) == "Kristi Noem"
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
    # Moved views live in "Browse more views" since 2026-12-16 (Joe).
    menu = "more-menu" if value in ("illegality", "harms", "tracker", "communitytopics") else "tracker-menu"
    page.click(f"#{menu}-btn")
    page.click(f'#{menu} .tracker-menu-opt[data-value="{value}"]')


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
    page.wait_for_selector("#entries .who-page #who-status-filter")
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


@pytest.mark.parametrize("slug", ["joint-task-force-southern-border", "robert-f-kennedy-jr",
                                  "cybersecurity-and-infrastructure-security-agency"])
def test_person_page_fits_a_360px_phone(browser, site_url, slug):
    page = _page(browser, **_PHONE_360)
    _load(page, site_url, hash_="#who/" + slug)
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    page.context.close()


def test_search_from_who_page_returns_there(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem")
    page.fill("#global-search", "court")
    page.wait_for_function("!document.querySelector('#entries .who-page')")
    page.click("#global-search-clear-btn")
    page.wait_for_selector("#entries .who-page #who-status-filter")
    assert _who_name(page) == "Kristi Noem"
    assert page.url.endswith("#who/kristi-noem")
    page.context.close()


def test_related_link_back_returns_to_person_page(browser, site_url):
    page = _open_who(browser, site_url, RELATED_PERSON)
    page.select_option("#who-status-filter", RELATED_STAGE)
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
    page.wait_for_selector("#who-status-filter")
    assert page.url.endswith("#who/" + RELATED_PERSON)
    assert page.input_value("#who-status-filter") == RELATED_STAGE
    assert RELATED_FROM in _card_ids(page)
    page.context.close()


def test_who_page_sort_redraws_only_the_cards(browser, site_url):
    """Deferred minor (2026-12-05): a sort change used to rebuild the whole
    Who page. Now only the cards (and the count and options) are redrawn;
    both dropdowns, the stage pick and keyboard focus stay (the fold-out
    key it once also kept is gone, 2026-12-06)."""
    page = _open_who(browser, site_url, "kristi-noem")
    stage = page.evaluate("[...document.querySelectorAll('#who-status-filter option')].find(o => o.value && !o.disabled).value")
    page.select_option("#who-status-filter", stage)
    page.wait_for_function("whoState.status === %r" % stage)
    want = len(_card_ids(page))
    assert page.locator("#entries .who-page .status-key-toggle").count() == 0  # no fold-out link now
    # Marks on nodes outside the cards: a full rebuild would drop them.
    page.evaluate("document.getElementById('who-status-filter').__kept = 1")
    sel = "#entries .who-page .card-sort-select"
    value = page.evaluate("s => [...document.querySelector(s).options].map(o => o.value).find(v => !v.startsWith(cardSort.key + ':'))", sel)
    key = value.split(":")[0]
    page.focus(sel)
    page.select_option(sel, value)
    page.wait_for_function("cardSort.key === %r" % key)
    assert page.evaluate("document.getElementById('who-status-filter').__kept") == 1
    assert page.input_value("#who-status-filter") == stage
    assert page.locator("#entries .who-page .status-key-toggle").count() == 0
    assert not page.locator("#entries .who-page .status-key:visible").count()
    assert page.input_value(sel) == value
    assert page.locator("#entries .who-page .card-sort-select").count() == 1
    assert page.evaluate("document.activeElement.className") == "card-sort-select"
    lines = page.evaluate("[...document.querySelectorAll('#entries .entry-cardmode .card-status')].map(e => e.textContent.replace('Status:', '').trim())")
    assert len(lines) == want and all(t == stage for t in lines)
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
    rail was taller than the viewport, so its bottom (its last name; See all
    until 2026-12-14) was out of reach until the page ended. It is now capped to the window and scrolls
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
    page.locator("#front-who .who-btn").last.scroll_into_view_if_needed()
    assert page.locator("#front-who .who-btn").last.is_visible()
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
    page.wait_for_selector("#entries .who-page #who-status-filter")
    assert page.url.endswith("#who/" + slug)
    assert _all_count(page) == want
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'")
    page.wait_for_selector("#front-who .who-btn")
    # No "See all" link: the index it opened is gone (Joe 2026-12-14).
    assert page.locator("#front-who a.who-see-all").count() == 0
    assert page.locator('#front-who a[href="#who"]').count() == 0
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
    page.click("#more-menu-btn")
    page.click('#more-menu .tracker-menu-opt[data-value="tracker"]')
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
    assert _who_name(who) == "Kristi Noem"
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
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    assert _who_name(page) == "Pete Hegseth"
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


def test_who_page_controls_line_up_with_cards(browser, site_url):
    page = _open_who(browser, site_url, "kristi-noem", viewport={"width": 1440, "height": 900})
    got = page.evaluate("""() => {
      const card = document.querySelector('#entries .entry-cardmode').getBoundingClientRect().left;
      return ['.who-controls', '.who-result-count', '.who-cards'].map(sel => {
        const l = document.querySelector('#entries .who-page ' + sel).getBoundingClientRect().left;
        return Math.abs(l - card) <= 2 ? null : [sel, l, card];
      }).filter(Boolean);
    }""")
    assert got == [], got
    page.context.close()


# Browse by who menu (Joe 2026-12-14): under Browse by tracker, same look
# and keyboard model. It lists every person, then every agency, A to Z by
# default (Sort and Show switches, Joe 2026-12-15), with counts; a name opens its page. No See everyone / More items.

def test_who_menu_lists_everyone(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    assert page.locator("#who-menu").is_visible()
    assert page.locator("#who-menu-title").inner_text() == "Browse by who"
    assert page.locator("#who-menu-current").inner_text() == "Choose a person or agency"
    page.click("#who-menu-btn")
    assert page.locator("#who-menu-list").is_visible()
    got = page.evaluate("""[...document.querySelectorAll('#who-menu-list li')]
      .map(li => li.getAttribute('role') === 'option' ? li.dataset.value : (li.textContent || '--'))""")
    # Default (Joe 2026-12-16): people only, most entries first.
    want = page.evaluate("""(() => ['People', ...curatedWhoIndex().people.map(i => i.slug)])()""")
    assert got == want
    assert len(got) > 20
    text = page.locator("#who-menu-list").inner_text()
    assert "See everyone" not in text and "More people" not in text and "More agencies" not in text
    n = page.evaluate("curatedWhoIndex().people.length")
    assert page.locator("#who-menu-list .tracker-menu-count").count() == n
    # Same box as the tracker menu: equal width and left edge.
    boxes = page.evaluate("""() => ['tracker-menu-btn', 'who-menu-btn'].map(id => {
      const r = document.getElementById(id).getBoundingClientRect(); return [r.left, r.width]; })""")
    assert boxes[0] == boxes[1], boxes
    page.context.close()


def test_who_menu_name_opens_page_and_names_it(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    slug = page.evaluate("whoSortItems(curatedWhoIndex().people, 'az')[0].slug")
    page.click("#who-menu-btn")
    page.click("#who-menu-opt-" + slug)
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    assert "#who/" + slug in page.url
    assert _who_name(page) == page.evaluate("curatedWhoIndex().bySlug[%r].display" % slug)
    assert page.get_attribute("#who-menu-opt-" + slug, "aria-selected") == "true"
    # Back returns to Records.
    page.go_back()
    page.wait_for_function("activeTracker === 'headlines'", timeout=15000)
    page.context.close()


def test_who_menu_keyboard_opens_a_page(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    # Default order: people, most entries first (Joe 2026-12-16).
    second = page.evaluate("curatedWhoIndex().people[1]")
    page.focus("#who-menu-btn")
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.id") == "who-menu-list"
    # Opening lands on the first name; Down moves to the second.
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    assert page.url.endswith("#who/" + second["slug"])
    assert _who_name(page) == second["display"]
    assert page.evaluate("document.activeElement.id") == "who-menu-btn"
    page.context.close()


def test_who_menu_agency_opens_its_page(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    # People only by default (Joe 2026-12-16): Show Agencies first.
    page.click("#who-menu .who-menu-switch[data-value=agencies]")
    page.click("#who-menu-opt-ice")
    page.wait_for_selector("#entries .who-page #who-status-filter", timeout=15000)
    assert page.url.endswith("#who/ice")
    assert _who_name(page) == "ICE"
    assert page.get_attribute("#who-menu-opt-ice", "aria-selected") == "true"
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


def test_who_page_is_laid_out_like_a_tracker_tab(browser, site_url):
    """Joe 2026-12-14: "just the dropdown and then the tracker list as
    before". No name heading, role, entry count, tracker chips, status
    buttons or See everyone link: Where it stands and Sort side by side,
    the count line, then the cards."""
    page = _open_who(browser, site_url, "ice")
    who = page.locator("#entries .who-page")
    for gone in [":scope > h2", ".who-head", ".who-role", ".who-meta", ".tracker-chip:not(.entry-cardmode *)",
                 ".who-status-btn", ".who-everyone", 'a[href="#who"]']:
        assert who.locator(gone).count() == 0, gone
    labels = page.evaluate("[...document.querySelectorAll('#entries .who-controls .dd-field')].map(f => f.dataset.label)")
    assert labels == ["Where it stands", "Sort"]
    tops = page.evaluate("[...document.querySelectorAll('#entries .who-controls .dd-field')].map(f => Math.round(f.getBoundingClientRect().top))")
    assert tops[0] == tops[1], tops
    order = page.evaluate("[...document.querySelector('#entries .who-page').children].map(c => c.className)")
    assert order == ["controls who-controls", "result-count who-result-count", "who-cards"], order
    page.context.close()


# Sort and Show switches at the top of the open menu (Joe 2026-12-15).
def _menu_values(page):
    return page.evaluate("""[...document.querySelectorAll('#who-menu-list li')]
      .map(li => li.getAttribute('role') === 'option' ? li.dataset.value : (li.textContent || '--'))""")


def test_who_menu_sort_and_show_switches(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    sw = page.locator("#who-menu .who-menu-switch")
    assert sw.count() == 5
    pressed = page.evaluate("""[...document.querySelectorAll('#who-menu .who-menu-switch[aria-pressed=true]')]
      .map(b => b.textContent)""")
    assert pressed == ["Most entries", "People"]
    # The switches are not inside the listbox.
    assert page.locator("#who-menu-list .who-menu-switch").count() == 0
    # A to Z and All: last-name order, both sides; the menu stays open and
    # the button keeps focus.
    page.click("#who-menu .who-menu-switch[data-value=az]")
    page.click("#who-menu .who-menu-switch[data-value=all]")
    assert page.locator("#who-menu-list").is_visible()
    assert page.evaluate("document.activeElement.dataset.value") == "all"
    want = page.evaluate("""(() => { const idx = curatedWhoIndex();
      const az = l => whoSortItems(l, 'az').map(i => i.slug);
      return ['People', ...az(idx.people), '--', 'Agencies', ...az(idx.agencies)]; })()""")
    assert _menu_values(page) == want
    # Back to Most entries: the index's order.
    page.click("#who-menu .who-menu-switch[data-value=count]")
    want = page.evaluate("""(() => { const idx = curatedWhoIndex();
      return ['People', ...idx.people.map(i => i.slug), '--', 'Agencies', ...idx.agencies.map(i => i.slug)]; })()""")
    assert _menu_values(page) == want
    # Agencies only: no People heading, every option an agency.
    page.click("#who-menu .who-menu-switch[data-value=agencies]")
    got = _menu_values(page)
    assert got[0] == "Agencies" and "People" not in got and "--" not in got
    assert got[1:] == page.evaluate("curatedWhoIndex().agencies.map(i => i.slug)")
    # Down from a switch goes into the list; Escape closes to the button.
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.id") == "who-menu-list"
    page.keyboard.press("Escape")
    assert page.locator("#who-menu-list").is_hidden()
    assert page.locator("#who-menu .who-menu-switch").first.is_hidden()
    assert page.evaluate("document.activeElement.id") == "who-menu-btn"
    # The choices last for the visit: reopening keeps Agencies, Most entries.
    page.click("#who-menu-btn")
    assert _menu_values(page)[0] == "Agencies"
    # Escape from a switch closes too; the Tracker menu has no switches.
    page.focus("#who-menu .who-menu-switch[data-value=all]")
    page.keyboard.press("Escape")
    assert page.locator("#who-menu-list").is_hidden()
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu .who-menu-switch").count() == 0
    page.context.close()


def test_who_menu_switch_row_stays_while_names_scroll(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    top = page.evaluate("document.querySelector('#who-menu .who-menu-switch').getBoundingClientRect().top")
    page.evaluate("document.getElementById('who-menu-list').scrollTop = 400")
    assert page.evaluate("document.getElementById('who-menu-list').scrollTop") > 0
    assert page.evaluate("document.querySelector('#who-menu .who-menu-switch').getBoundingClientRect().top") == top
    page.context.close()


# Final review fixes (2026-12-15): an empty side, and clicks on the row's
# dead space.
def test_who_menu_show_empty_side_does_not_throw(browser, site_url):
    page = _page(browser)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _load(page, site_url)
    page.evaluate("""(() => { const orig = curatedWhoIndex;
      window.curatedWhoIndex = () => { const i = orig(); return Object.assign({}, i, { agencies: [] }); }; })()""")
    page.click("#who-menu-btn")
    page.click("#who-menu .who-menu-switch[data-value=agencies]")
    assert errors == []
    assert page.locator("#who-menu-list li").count() == 0
    assert page.evaluate("document.activeElement.dataset.value") == "agencies"
    page.keyboard.press("Escape")
    page.click("#who-menu-btn")
    assert errors == []
    page.context.close()


def test_who_menu_click_on_switch_label_keeps_it_open(browser, site_url):
    page = _page(browser)
    _load(page, site_url)
    page.click("#who-menu-btn")
    page.click("#who-menu .tracker-menu-switch-label >> nth=1")
    assert page.locator("#who-menu-list").is_visible()
    page.context.close()
