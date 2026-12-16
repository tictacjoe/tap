"""One search box (spec tap-data docs/superpowers/specs/2026-12-07-one-search-box-design.md).

In the cards layout the big search box (#global-search) is the only search box.
The Tracker menu decides what it searches: a scoped view (one curated tracker,
Ask TAP, Possible illegality) narrows itself and the count line says how
many matches are elsewhere; every other view searches everything.
"""

import functools
import http.server
import pathlib
import re
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep pytest output pristine
        pass


@pytest.fixture(scope="module")
def site_url():
    handler = functools.partial(_QuietHandler, directory=str(pathlib.Path(__file__).parents[2]))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch()
        except Exception as exc:  # Chromium build not installed
            pytest.skip(f"Chromium not available for Playwright: {exc}")
        yield chromium
        chromium.close()


def _open(browser, url, width=1280, height=900, phone=False):
    context = browser.new_context(viewport={"width": width, "height": height},
                                  is_mobile=phone, has_touch=phone)
    page = context.new_page()
    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(1200)
    return context, page


# Every visible tracker's full entries (search reads body text) and Reporting.
_ALL_LOADED = """async () => {
  await Promise.all(visibleTrackerKeys(TRACKERS).filter(k => FULL_ENTRY_FILES[k]).map(k => ensureFullEntries(k)));
  for (let i = 0; i < 100 && !reportingLoaded; i++) await new Promise(r => setTimeout(r, 100));
  return reportingLoaded;
}"""

SCOPED_KEYS = ["deregulation", "prosecution", "govservices", "trumpfamily", "dai", "communitytopics"]


def test_matchers_agree(site_url, browser):
    """A tracker's own search matches exactly the entries all-tracker search
    finds in that tracker (same text, same regex setting), so the count line's
    "N more in other trackers" adds up."""
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        cases = [("Noem", False), ("EPA", False), ("Supreme Court", False), ("Noem|Homan", True)]
        for term, regex in cases:
            got = page.evaluate("""([term, regex, keys]) => {
              const all = curatedSearchMatches(term, regex);
              const both = all.curated.concat(all.claim);
              const out = {};
              keys.filter(k => TRACKERS[k] && !TRACKERS[k].hidden).forEach(k => {
                const cfg = TRACKERS[k];
                const mine = cfg.data.filter(e => trackerEntryMatches(e, cfg, { term, filter: "", status: "", regex })).length;
                const theirs = both.filter(m => m.cfg === cfg).length;
                out[k] = [mine, theirs];
              });
              return out;
            }""", [term, regex, SCOPED_KEYS])
            for key, (mine, theirs) in got.items():
                assert mine == theirs, f"{term!r} regex={regex} in {key}: tracker search {mine}, all-tracker {theirs}"
            assert sum(t for _, t in got.values()) > 0, f"{term!r} matched nothing anywhere; pick another term"
    finally:
        context.close()


# ---- Task 3: scoped search in tracker views ----

def _pick(page, value):
    # Moved views live in "Browse more views" since 2026-12-16 (Joe).
    menu = "more-menu" if value in ("illegality", "harms", "tracker", "communitytopics") else "tracker-menu"
    page.click(f"#{menu}-btn")
    page.click(f'#{menu} .tracker-menu-opt[data-value="{value}"]')
    page.wait_for_timeout(500)


def _type(page, text):
    page.fill("#global-search", text)
    page.wait_for_timeout(900)


def _menu_text(page):
    return page.locator("#tracker-menu-btn").inner_text().strip()


def _more_text(page):
    return page.locator("#more-menu-btn").inner_text().strip()


def _count(page):
    return page.locator("#count").inner_text().strip()


_VISIBLE_INPUTS = """() => [...document.querySelectorAll('input[type=text],input[type=search]')]
  .filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'
               && !e.closest('form') && !e.closest('.suggest-modal'))
  .map(e => e.id)"""

LABELS = {"deregulation": "Corporate Deregulation", "prosecution": "Cabinet-Level Accountability",
          "govservices": "Government Service Redirection", "trumpfamily": "Trump Family",
          "dai": "DHS and ICE", "communitytopics": "Ask TAP"}


@pytest.mark.parametrize("phone", [False, True], ids=["desktop", "phone"])
def test_one_box_in_tracker(site_url, browser, phone):
    context, page = _open(browser, site_url, *((390, 844) if phone else (1280, 900)), phone=phone)
    try:
        for key, label in LABELS.items():
            _pick(page, key)
            assert page.evaluate(_VISIBLE_INPUTS) == ["global-search"], key
            want = "Search " + label
            if phone and len(want) > 21:
                want = "Search this tracker"
            assert page.get_attribute("#global-search", "placeholder") == want
        _pick(page, "all")
        assert page.get_attribute("#global-search", "placeholder") == "Search text"
    finally:
        context.close()


def test_scoped_keeps_place(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        # A Where it stands pick that "Noem" entries have, made before typing.
        stage = page.evaluate("""() => TRACKERS.dai.data.find(e =>
            trackerEntryMatches(e, TRACKERS.dai, { term: "Noem", filter: "", status: "", regex: false }) && e.status_stage).status_stage""")
        page.select_option("#status-filter", stage)
        page.wait_for_timeout(400)
        _type(page, "Noem")
        assert _menu_text(page).startswith("DHS and ICE")
        assert page.locator("#status-filter").is_visible()
        assert page.locator("#status-filter").input_value() == stage
        assert re.match(r"^\d+ of \d+ (entries|matches) shown", _count(page)), _count(page)
        n = page.locator("#entries .entry-cardmode").count()
        assert n > 0
        hay = page.evaluate("""() => [...document.querySelectorAll('#entries .entry-cardmode')].map(c => c.dataset.entryId)""")
        ok = page.evaluate("""(ids) => ids.every(id => { const e = TRACKERS.dai.data.find(x => x.id === id);
            return e && trackerEntryMatches(e, TRACKERS.dai, { term: "Noem", filter: "", status: "", regex: false }); })""", hay)
        assert ok
    finally:
        context.close()


def test_count_adds_up(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        _type(page, "Noem")
        text = _count(page)
        m = re.match(r"^(\d+) of \d+ entries shown\s*·?\s*(\d+) more in other trackers", text)
        assert m, text
        here, more = int(m.group(1)), int(m.group(2))
        _pick(page, "all")
        assert page.input_value("#global-search") == "Noem"
        g = re.match(r"^(\d+) result\(s\) across", _count(page))
        assert g, _count(page)
        assert int(g.group(1)) == here + more
    finally:
        context.close()


def test_filtered_to_zero_says_filters(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        # A tracker, a word it has, and a Domain/Category value with entries
        # but none matching the word.
        found = page.evaluate("""() => {
          for (const key of ["deregulation", "govservices", "prosecution", "dai"]) {
            const cfg = TRACKERS[key], field = effectiveFilterField(cfg);
            const values = [...new Set(cfg.data.map(e => filterBaseValue(e[field])).filter(Boolean))];
            for (const term of ["EPA", "Noem", "Hegseth", "Musk"]) {
              const m = (f) => cfg.data.filter(e => trackerEntryMatches(e, cfg, { term, filter: f, status: "", regex: false })).length;
              if (!m("")) continue;
              const v = values.find(v => m(v) === 0);
              if (v) return { key, term, value: v };
            }
          }
          return null;
        }""")
        assert found, "need a tracker domain with no matches for one of the words"
        _pick(page, found["key"])
        page.select_option("#filter", found["value"])
        page.wait_for_timeout(400)
        _type(page, found["term"])
        assert _count(page).startswith("No matches with these filters ("), _count(page)
    finally:
        context.close()


def test_menu_pick_keeps_word(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        _type(page, "Noem")
        _pick(page, "prosecution")
        assert page.input_value("#global-search") == "Noem"
        assert _menu_text(page).startswith("Cabinet-Level Accountability")
        assert re.match(r"^(\d+ of \d+ (entries|matches) shown|No matches in )", _count(page)), _count(page)
        _pick(page, "harms")
        assert page.input_value("#global-search") == ""
        assert _more_text(page).startswith("Harms")
    finally:
        context.close()


def _regex_on(page):
    page.click("#search-advanced-btn")
    page.check("#global-regex")
    page.wait_for_timeout(300)


def test_invalid_regex_scoped(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        _pick(page, "deregulation")
        _regex_on(page)
        _type(page, "(")
        assert page.locator("#regex-error").inner_text().strip() != ""
        assert page.locator("#entries .entry-cardmode").count() == 0
        assert _count(page) == ""
    finally:
        context.close()


def test_oneliners_hidden_in_scoped_view(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.click("#search-advanced-btn")
        assert page.locator("#global-oneliner").is_visible()
        _pick(page, "dai")
        assert not page.locator("#global-oneliner").is_visible()
        assert page.locator("#global-regex").is_visible()
    finally:
        context.close()


def test_advanced_count_skips_hidden_oneliners(site_url, browser):
    # Deferred minor 3 (2026-12-07): a 1-liners setting left on is hidden in
    # a scoped view, so the Advanced label must not count it there.
    context, page = _open(browser, site_url)
    try:
        page.click("#search-advanced-btn")
        page.check("#global-oneliner")
        assert page.locator("#search-advanced-btn").inner_text().startswith("Advanced (1)")
        _pick(page, "dai")
        assert page.locator("#search-advanced-btn").inner_text().startswith("Advanced ▾")
        page.check("#global-regex")
        assert page.locator("#search-advanced-btn").inner_text().startswith("Advanced (1)")
        page.evaluate("showAllTrackers()")
        assert page.locator("#search-advanced-btn").inner_text().startswith("Advanced (2)")
    finally:
        context.close()


def test_tour_reporting_step_drops_hidden_word(site_url, browser):
    # Deferred minor 2 (2026-12-07): the demo tour's Reporting step empties the
    # box, so a word typed earlier in a scoped tracker must not keep filtering
    # the Reporting card view out of sight.
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        page.evaluate("selectDatabaseTab('tracker')")
        page.wait_for_timeout(400)
        clean = _count(page)
        _pick(page, "dai")
        _type(page, "Noem")
        page.evaluate("selectDatabaseTab('tracker')")
        page.wait_for_timeout(400)
        assert page.locator("#global-search").input_value() == ""
        assert page.evaluate("searchTerm") == ""
        assert _count(page) == clean
    finally:
        context.close()


def test_who_go_in_scoped_view(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        _type(page, "Kristi Noem")
        link = page.locator("#entries .who-go a")
        assert link.count() == 1
        assert link.inner_text().strip() == "Go to Kristi Noem’s page"
    finally:
        context.close()


def test_elsewhere_clause_waits_for_data(site_url, browser):
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    try:
        page = context.new_page()

        def slow(route):
            page.wait_for_timeout(3000)
            route.continue_()
        page.route("**/data/tracker.json", slow)
        page.goto(site_url)
        page.wait_for_selector("#tracker-menu-btn")
        page.wait_for_timeout(800)
        _pick(page, "dai")
        _type(page, "Noem")
        assert "checking other trackers…" in _count(page), _count(page)
        page.locator("#entries .entry-cardmode .card-head .card-what").first.click()
        page.wait_for_function("() => /in Reporting/.test(document.getElementById('count').textContent)", timeout=10000)
        assert page.locator("#entries .entry-cardmode.open").count() == 1
    finally:
        context.close()


def test_old_layout_unchanged(site_url, browser):
    context, page = _open(browser, site_url + "?cards=0")
    try:
        page.evaluate("""() => { const s = document.getElementById('tabs'); s.value = 'deregulation';
                                 s.dispatchEvent(new Event('change', {bubbles: true})); }""")
        page.wait_for_timeout(600)
        assert page.locator("#search").is_visible()
        _type(page, "EPA")
        assert re.match(r"^\d+ result\(s\) across", _count(page)), _count(page)
    finally:
        context.close()


# ---- Task 4: Possible illegality uses the one box ----

_ILL_ROWS_FOR = """([term, regex]) => filterIllegalityRows(illegalityAllRows, { term, regex }).length"""


def test_illegality_one_box(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "illegality")
        assert page.locator("#ill-search").count() == 0
        assert page.evaluate(_VISIBLE_INPUTS) == ["global-search"]
        assert page.get_attribute("#global-search", "placeholder") == "Search Possible illegality"
        _type(page, "Hegseth")
        assert _more_text(page).startswith("Possible illegality")
        rows = page.locator("#entries .ill-row").count()
        assert rows > 0
        assert rows == page.evaluate(_ILL_ROWS_FOR, ["Hegseth", False])
        for sel in ("#ill-label", "#ill-status", "#ill-tracker", "#ill-law"):
            assert page.locator(sel).is_visible(), sel
        link = page.locator("#entries .ill-results .search-elsewhere")
        assert link.count() == 1
        # Reporting matches are named too (deferred minor 1, Joe 2026-12-07).
        rep = page.evaluate("searchReportingMatches('Hegseth').length")
        assert rep > 0
        assert re.match(r"^\d+ across all trackers, plus %d in Reporting →$" % rep, link.inner_text().strip()), link.inner_text()
    finally:
        context.close()


def test_illegality_regex(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "illegality")
        _regex_on(page)
        _type(page, "Hegseth")
        one = page.locator("#entries .ill-row").count()
        _type(page, "Hegseth|Noem")
        both = page.locator("#entries .ill-row").count()
        assert both > one > 0
    finally:
        context.close()


def test_illegality_law_name_no_false_count(site_url, browser):
    """Possible illegality also searches law names, which all-tracker search
    does not read: never show an "across all trackers" number no bigger than
    the rows already shown (Joe 2026-12-07)."""
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "illegality")
        # A law name the view finds in more entries than all-tracker search does.
        name = page.evaluate("""() => {
          const names = [...new Set(illegalityAllRows.flatMap(r => r.violations.map(v => v.name)).filter(Boolean))];
          return names.find(n => { const rows = filterIllegalityRows(illegalityAllRows, { term: n }).length;
            const all = curatedSearchMatches(n, false); const n2 = all.curated.length + all.claim.length; return rows > 0 && n2 > 0 && n2 <= rows; }) || null;
        }""")
        assert name, "need a law name all-tracker search undercounts"
        _type(page, name)
        rows = page.locator("#entries .ill-row").count()
        assert rows > 0
        # No all-tracker number; Reporting matches, never on this view, are still named.
        link = page.locator("#entries .ill-results .search-elsewhere")
        rep = page.evaluate("(n) => searchReportingMatches(n).length", name)
        if rep:
            assert link.inner_text().strip() == "%d in Reporting →" % rep, (name, link.inner_text())
        else:
            assert link.count() == 0, name
    finally:
        context.close()


# ---- Task 5: widen, history and Back ----

def test_back_after_widen_restores_scope(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        stage = page.evaluate("""() => TRACKERS.dai.data.find(e =>
            trackerEntryMatches(e, TRACKERS.dai, { term: "Noem", filter: "", status: "", regex: false }) && e.status_stage).status_stage""")
        page.select_option("#status-filter", stage)
        page.wait_for_timeout(300)
        _type(page, "Noem")
        scoped_count = _count(page)
        page.click("#count .search-elsewhere")
        page.wait_for_timeout(800)
        assert _menu_text(page).startswith("All trackers")
        assert page.input_value("#global-search") == "Noem"
        assert re.match(r"^\d+ result\(s\) across", _count(page)), _count(page)
        page.go_back()
        page.wait_for_timeout(1000)
        assert page.evaluate("activeTracker") == "dai"
        assert page.input_value("#global-search") == "Noem"
        assert page.input_value("#status-filter") == stage
        assert _count(page) == scoped_count
        page.go_forward()
        page.wait_for_timeout(1000)
        assert _menu_text(page).startswith("All trackers")
        assert re.match(r"^\d+ result\(s\) across", _count(page)), _count(page)
    finally:
        context.close()



def test_widen_open_card_back_twice_phone(site_url, browser):
    """Deferred minor 4 (2026-12-07): on a phone an opened result card is a
    full-screen history step, so widen -> open -> Back closes the card on the
    all-tracker results, and a second Back returns to the scoped tracker."""
    context, page = _open(browser, site_url, width=390, height=844, phone=True)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "dai")
        _type(page, "Noem")
        scoped_count = _count(page)
        page.click("#count .search-elsewhere")
        page.wait_for_timeout(800)
        widened = _count(page)
        assert re.match(r"^\d+ result\(s\) across", widened), widened
        card = page.locator('#entries section[data-group="curated"] .entry-cardmode').first
        card.locator(".card-what").first.click()
        page.wait_for_timeout(800)
        assert page.locator("#entries .entry-cardmode.open").count() == 1
        page.go_back()
        page.wait_for_timeout(1000)
        assert page.locator("#entries .entry-cardmode.open").count() == 0
        assert page.input_value("#global-search") == "Noem"
        assert _count(page) == widened
        page.go_back()
        page.wait_for_timeout(1000)
        assert page.evaluate("activeTracker") == "dai"
        assert page.input_value("#global-search") == "Noem"
        assert _count(page) == scoped_count
    finally:
        context.close()


def test_elsewhere_clause_waits_for_full_entries(site_url, browser):
    """Deferred minor 4 (2026-12-07): until another tracker's full entries
    arrive (search reads their body text) the clause says it is checking,
    never a count short of that tracker's matches."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    try:
        page = context.new_page()

        def slow(route):
            page.wait_for_timeout(3000)
            route.continue_()
        page.route("**/data/deregulation.json", slow)
        page.goto(site_url)
        page.wait_for_selector("#tracker-menu-btn")
        page.wait_for_timeout(800)
        page.evaluate("ensureFullEntries('dai')")
        _pick(page, "dai")
        _type(page, "Noem")
        assert "checking other trackers…" in _count(page), _count(page)
        page.wait_for_function("() => !/checking other trackers/.test(document.getElementById('count').textContent)", timeout=15000)
        page.evaluate(_ALL_LOADED)
        page.wait_for_timeout(600)
        other = page.evaluate("""() => { const f = curatedSearchMatches('Noem', false);
            return f.curated.concat(f.claim).filter(m => m.cfg !== TRACKERS.dai).length; }""")
        assert ("%d more in other trackers" % other) in _count(page), (other, _count(page))
    finally:
        context.close()

def test_menu_all_trackers_is_widen(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "deregulation")
        _type(page, "EPA")
        _pick(page, "all")
        assert re.match(r"^\d+ result\(s\) across", _count(page)), _count(page)
        page.go_back()
        page.wait_for_timeout(1000)
        assert page.evaluate("activeTracker") == "deregulation"
        assert page.input_value("#global-search") == "EPA"
    finally:
        context.close()


def test_also_in_link_scopes(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "prosecution")
        page.select_option("#group-mode", "individual")
        page.wait_for_timeout(600)
        link = page.locator("#entries .also-in-cross").first
        target, official = link.get_attribute("data-tracker"), link.get_attribute("data-official")
        link.click()
        page.wait_for_timeout(1000)
        assert page.evaluate("activeTracker") == target
        assert page.input_value("#global-search") == official
        assert re.match(r"^(\d+ of \d+ (entries|matches) shown|No matches in )", _count(page)), _count(page)
    finally:
        context.close()


# ---- Task 6: the Reporting group grows in place ----

def test_reporting_group_grows_in_place(site_url, browser):
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _type(page, "Noem")
        group = '#entries section[data-group="reporting"]'
        total = page.evaluate("searchReportingMatches('Noem').length")
        assert total > 100, total
        cards = page.locator(group + " .reporting-card")
        assert cards.count() == 50
        first = cards.first
        first.locator(".reporting-what").click()
        assert first.locator(".reporting-what").get_attribute("aria-expanded") == "true"
        btn = page.locator(group + " button.search-group-show-all")
        assert btn.inner_text() == "Show 50 more uncurated reports"
        btn.click()
        page.wait_for_timeout(500)
        assert page.locator(group + " .reporting-card").count() == 100
        assert page.locator(group + " .reporting-card").first.locator(".reporting-what").get_attribute("aria-expanded") == "true"
        assert _menu_text(page).startswith("All trackers")
        assert page.input_value("#global-search") == "Noem"
        # Clicking until the end shows every match and drops the button.
        for _ in range(total // 50 + 1):
            if not page.locator(group + " button.search-group-show-all").count():
                break
            page.locator(group + " button.search-group-show-all").click()
            page.wait_for_timeout(150)
        assert page.locator(group + " .reporting-card").count() == total
        assert page.locator(group + " button.search-group-show-all").count() == 0
    finally:
        context.close()


# ---- Final review fixes ----

def test_back_from_illegality_row_keeps_word(site_url, browser):
    """Review issue 1: a row opened from a Possible illegality search, then
    Back, brings back the word and the narrowed rows (as main did)."""
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "illegality")
        _type(page, "Hegseth")
        rows = page.locator("#entries .ill-row").count()
        assert rows > 0
        page.locator("#entries .ill-row .ill-entry-link").first.click()
        page.wait_for_timeout(1000)
        assert page.evaluate("activeTracker") != "illegality"
        page.go_back()
        page.wait_for_timeout(1200)
        assert page.evaluate("activeTracker") == "illegality"
        assert page.input_value("#global-search") == "Hegseth"
        assert page.locator("#entries .ill-row").count() == rows
    finally:
        context.close()


def test_elsewhere_clause_deferred(site_url, browser):
    """Review issue 2: a keystroke in a scoped view draws the list and count
    without running the all-tracker search; the clause fills in shortly after,
    once, for the last word typed."""
    context, page = _open(browser, site_url)
    try:
        page.evaluate(_ALL_LOADED)
        _pick(page, "govservices")
        calls = page.evaluate("""() => { const real = curatedSearchMatches; window.__osbCalls = [];
          curatedSearchMatches = (t, r) => { window.__osbCalls.push(t); return real(t, r); };
          const box = document.getElementById('global-search');
          for (const w of ['N', 'No', 'Noe', 'Noem']) { box.value = w; box.dispatchEvent(new Event('input')); }
          return window.__osbCalls.length; }""")
        assert calls == 0, "the all-tracker search ran during typing"
        assert "checking other trackers…" in _count(page), _count(page)
        page.wait_for_function("/more in other trackers|in other trackers|in Reporting/.test(document.getElementById('count').textContent)", timeout=5000)
        assert page.evaluate("window.__osbCalls") == ["Noem"]
    finally:
        context.close()


def test_elsewhere_clause_says_when_data_failed(site_url, browser):
    """Review issue 3: a failed load is said, not counted as fewer matches."""
    for blocked, want in [("**/data/tracker.json", "(Reporting unavailable)"),
                          ("**/data/prosecution.json", "couldn't check other trackers")]:
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        try:
            page = context.new_page()
            page.route(blocked, lambda route: route.abort())
            page.goto(site_url, wait_until="networkidle")
            page.wait_for_timeout(1200)
            _pick(page, "dai")
            _type(page, "Noem")
            page.wait_for_function("(w) => document.getElementById('count').textContent.includes(w)", arg=want, timeout=8000)
        finally:
            context.close()
