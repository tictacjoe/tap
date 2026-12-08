"""Browser tests for the colored tracker menu (nav cleanup, 2026-12-03; spec
tap-data/docs/superpowers/specs/2026-12-03-nav-cleanup-design.md). With
?cards=1 a button-plus-list menu under the search box replaces the browse
boxes (#browse-chips) and the database dropdown (#tabs); without the flag
the old layout is unchanged. The site is served from this repo's own
directory on a free port. Skips if Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import re
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parent

# Same reference the page uses for each curated tracker key's swatch color.
_COLOR_OF = """(v) => {
  const probe = document.createElement('span');
  probe.style.background = v;
  document.body.appendChild(probe);
  const c = getComputedStyle(probe).backgroundColor;
  probe.remove();
  return c;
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


def _btn_text(page):
    return page.locator("#tracker-menu-btn").inner_text().strip()


def _pick(page, value):
    page.click("#tracker-menu-btn")
    page.click(f'.tracker-menu-opt[data-value="{value}"]')
    page.wait_for_timeout(400)


def test_menu_sits_under_search(browser, site_url):
    page, errors = _page(browser, site_url)
    assert page.locator("#tracker-menu").is_visible()
    box = page.evaluate("""() => {
      const r = id => document.getElementById(id).getBoundingClientRect();
      return { menu: r('tracker-menu').top, search: r('search-mode-box').bottom,
               wrap: r('headlines-wrap').top };
    }""")
    assert box["search"] < box["menu"] < box["wrap"], box
    assert not page.locator("#tabs").is_visible()
    assert not page.locator("#records-tab-row").is_visible()
    visible_chips = page.evaluate(
        "[...document.querySelectorAll('#browse-chips *')].filter(e => e.getClientRects().length).length")
    assert visible_chips == 0
    assert errors == []
    page.context.close()


def test_menu_swatches(browser, site_url):
    page, errors = _page(browser, site_url)
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    opts = page.evaluate("""() => [...document.querySelectorAll('.tracker-menu-opt')].map(o => {
      const sw = o.querySelector('.tracker-menu-swatch');
      const prev = o.previousElementSibling;
      return { value: o.dataset.value, swatch: sw ? getComputedStyle(sw).backgroundColor : null,
               prevDivider: !!prev && prev.matches('li.tracker-menu-divider[role="presentation"][aria-hidden="true"]') };
    })""")
    curated = page.evaluate("visibleTrackerKeys(TRACKERS).filter(k => k !== 'tracker')")
    ink = page.evaluate(_COLOR_OF, "var(--ink)")
    by_value = {o["value"]: o for o in opts}
    assert by_value["all"]["swatch"] is None
    for key in curated:
        assert by_value[key]["swatch"] == page.evaluate(_COLOR_OF, f"var(--trk-{key})"), key
    assert by_value["harms"]["swatch"] == ink
    assert by_value["illegality"]["swatch"] == ink
    assert by_value["tracker"]["swatch"] == page.evaluate(_COLOR_OF, "var(--ink-faint)")
    assert page.locator(".tracker-menu-divider").count() == 2
    assert by_value["all"]["prevDivider"] is True
    assert by_value["tracker"]["prevDivider"] is True
    assert by_value["harms"]["prevDivider"] is False
    assert errors == []
    page.context.close()


def test_menu_button_reads_view(browser, site_url):
    """Review Focus 2. A menu pick keeps the old dropdown's behavior and adds
    no history step, so Back is exercised through views that do push one:
    a Who link from Records and an entry link from Harms."""
    page, errors = _page(browser, site_url)
    assert _btn_text(page).startswith("All trackers")
    _pick(page, "deregulation")
    assert _btn_text(page).startswith("Corporate Deregulation")
    _pick(page, "all")
    assert _btn_text(page).startswith("All trackers")
    # Records -> Who page (pushes a step) -> Back restores Records.
    page.wait_for_selector("#headlines-view .entry-cardmode .card-resp a.who-link")
    page.locator("#headlines-view .entry-cardmode .card-resp a.who-link").first.click()
    page.wait_for_timeout(600)
    assert _btn_text(page) == "Choose a tracker"
    page.go_back()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == "headlines"
    assert _btn_text(page).startswith("All trackers")
    # Harms -> entry in its tracker (pushes steps) -> Back restores Harms.
    _pick(page, "harms")
    link = page.locator(".harm-card .card-what").first
    key = link.get_attribute("data-tracker-key")
    link.click()
    page.wait_for_timeout(800)
    assert _btn_text(page).startswith(page.evaluate(f"TRACKERS['{key}'].label"))
    page.go_back()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == "harms"
    assert _btn_text(page).startswith("Harms (all trackers)")
    page.go_forward()
    page.wait_for_timeout(800)
    assert _btn_text(page).startswith(page.evaluate(f"TRACKERS['{key}'].label"))
    assert errors == []
    page.context.close()


def test_menu_keyboard(browser, site_url):
    page, errors = _page(browser, site_url)
    first_curated = page.evaluate("visibleTrackerKeys(TRACKERS).filter(k => k !== 'tracker')[0]")
    page.focus("#tracker-menu-btn")
    page.keyboard.press("Enter")
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "true"
    assert page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-all"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.wait_for_timeout(400)
    assert page.evaluate("activeTracker") == first_curated
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "false"
    # Reopen, Escape closes and puts focus back on the button.
    page.focus("#tracker-menu-btn")
    page.keyboard.press("Enter")
    assert page.locator("#tracker-menu-list").is_visible()
    page.keyboard.press("Escape")
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.evaluate("document.activeElement.id") == "tracker-menu-btn"
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "false"
    # A click outside closes it.
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.mouse.click(5, 5)
    page.wait_for_timeout(100)
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.evaluate("activeTracker") == first_curated
    assert errors == []
    page.context.close()


def test_each_choice_lands(browser, site_url):
    page, errors = _page(browser, site_url)
    page.click("#tracker-menu-btn")
    values = page.eval_on_selector_all(".tracker-menu-opt", "os => os.map(o => o.dataset.value)")
    page.keyboard.press("Escape")
    assert len(values) == 10, values
    for value in values:
        _pick(page, value)
        if value == "all":
            assert page.locator("#headlines-wrap").is_visible()
            assert page.evaluate("[activeTracker, headlinesFeed]") == ["headlines", "curated"]
            assert page.locator("#headlines-view .entry-cardmode").count() > 0
        elif value == "harms":
            assert page.locator("#entries h2.harms-title").is_visible()
        elif value == "illegality":
            assert page.locator("#ill-label").is_visible()
        elif value == "tracker":
            assert page.evaluate("[activeTracker, headlinesFeed]") == ["headlines", "reporting"]
        else:
            assert page.locator("#tab-controls").is_visible(), value
            assert page.evaluate("activeTracker") == value
        assert page.get_attribute(f'.tracker-menu-opt[data-value="{value}"]', "aria-selected") == "true"
    assert errors == []
    page.context.close()


def test_pick_during_search_keeps_word(browser, site_url):
    """Review Focus 1. One search box (2026-12-07): a tracker pick keeps the
    word and narrows to that tracker."""
    page, errors = _page(browser, site_url)
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(600)
    assert page.locator("#tracker-menu").is_visible()
    assert _btn_text(page).startswith("All trackers")
    _pick(page, "deregulation")
    assert page.input_value("#global-search") == "EPA"
    assert page.evaluate("activeTracker") == "deregulation"
    assert _btn_text(page).startswith("Corporate Deregulation")
    assert page.locator("#tab-controls").is_visible()
    assert errors == []
    page.context.close()


def test_who_page_menu(browser, site_url):
    page, errors = _page(browser, site_url, hash_="#who/kristi-noem")
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    assert page.locator("#tracker-menu").is_visible()
    assert _btn_text(page) == "Choose a tracker"
    assert page.locator('.tracker-menu-opt[aria-selected="true"]').count() == 0
    assert errors == []
    page.context.close()


def test_reporting_loading_text(browser, site_url):
    """Review Focus 3. Reporting's file is held until the menu has been
    checked, so the loading text is seen deterministically."""
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    held = []
    page.route("**/data/tracker.json", lambda route: held.append(route))
    page.goto(site_url + "/index.html?cards=1", wait_until="load")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    page.wait_for_timeout(500)
    opt = '.tracker-menu-opt[data-value="tracker"]'
    assert page.evaluate("reportingLoaded") is False
    loading = page.evaluate("reportingOptionText()")
    assert page.locator(opt).text_content().strip() == loading
    assert not re.search(r"\(\d+\)", loading)
    # Open the list while Reporting arrives: the text updates in place.
    page.click("#tracker-menu-btn")
    for _ in range(100):  # ~10s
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
    assert page.locator("#tracker-menu-list").is_visible()
    context.close()


def test_menu_phone(browser, site_url):
    """Review Focus 4."""
    page, errors = _page(browser, site_url, viewport={"width": 390, "height": 800},
                         device_scale_factor=3, is_mobile=True, has_touch=True)
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    got = page.evaluate("""() => {
      const l = document.getElementById('tracker-menu-list');
      const r = l.getBoundingClientRect();
      const b = document.getElementById('tracker-menu-btn').getBoundingClientRect();
      return { scroll: document.documentElement.scrollWidth, bottom: r.bottom, left: r.left,
               right: r.right, width: r.width, btnWidth: b.width,
               scrollable: l.scrollHeight > l.clientHeight };
    }""")
    assert got["scroll"] <= 390, got
    assert got["left"] >= 0 and got["right"] <= 390, got
    assert got["bottom"] <= 800 or got["scrollable"], got
    assert abs(got["width"] - got["btnWidth"]) <= 1, got
    assert errors == []
    page.context.close()


def test_old_layout_keeps_select(browser, site_url):
    page, errors = _page(browser, site_url, query="?cards=0")
    assert page.evaluate("document.getElementById('tabs').tagName") == "SELECT"
    assert page.locator("#tabs option").first.text_content() == "— choose a database —"
    assert not page.locator("#tracker-menu").is_visible()
    assert page.locator("#tracker-menu-btn").count() == 0
    assert errors == []
    page.context.close()


def test_select_database_tab_reporting_opens_its_card_view(browser, site_url):
    """The demo tour's Reporting step calls selectDatabaseTab("tracker") and
    then uses #count and #sort-order, so in cards mode it must land on the
    Reporting tracker's card view (a menu pick opens the Records feed)."""
    page, errors = _page(browser, site_url)
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(400)
    page.evaluate("selectDatabaseTab('tracker')")
    page.wait_for_timeout(600)
    assert page.input_value("#global-search") == ""
    assert page.evaluate("activeTracker") == "tracker"
    assert page.locator("#count").is_visible()
    assert page.get_attribute("#tracker-menu-btn", "data-value") == "tracker"
    assert page.get_attribute('.tracker-menu-opt[data-value="tracker"]', "aria-selected") == "true"
    assert _btn_text(page) == page.evaluate("reportingOptionText()")
    assert errors == []
    page.context.close()


def test_records_no_duplicates(browser, site_url):
    """Records has no pill, feed tabs or tracker dropdown in cards mode: the
    tracker menu replaces them. The status dropdown stays in the controls
    row, as on the tracker tabs (front status pills removed, Joe 2026-12-06);
    it filters, and comes back on returning from Uncurated reporting to All
    trackers."""
    page, errors = _page(browser, site_url)
    gone = ["#records-tab-row button", "#feed-tab-curated", "#feed-tab-reporting",
            "#headlines-tracker-filter"]
    for sel in gone:
        for i in range(page.locator(sel).count()):
            assert not page.locator(sel).nth(i).is_visible(), sel
    assert page.locator("#front-status").count() == 0
    status = page.locator("#headlines-status-filter")
    assert status.is_visible()
    stage = page.evaluate("STATUS_STAGES[0].name")
    status.select_option(stage)
    page.wait_for_function("(s) => headlinesStatusFilter === s", arg=stage)
    status.select_option("")
    page.wait_for_function("headlinesStatusFilter === ''")

    _pick(page, "tracker")
    assert page.evaluate("[activeTracker, headlinesFeed]") == ["headlines", "reporting"]
    assert page.locator("#headlines-view .entry-cardmode:not(.reporting-card)").count() == 0
    assert page.locator("#headlines-view").inner_text().strip() != ""
    # The status filter is hidden on Uncurated reporting (Joe, 2026-12-04):
    # statuses are curated only.
    assert not page.locator("#headlines-status-filter").is_visible()
    for sel in gone:
        for i in range(page.locator(sel).count()):
            assert not page.locator(sel).nth(i).is_visible(), sel

    _pick(page, "all")
    assert page.evaluate("[activeTracker, headlinesFeed]") == ["headlines", "curated"]
    assert page.locator("#headlines-view .entry-cardmode").count() > 0
    assert page.locator("#headlines-status-filter").is_visible()
    assert errors == []
    page.context.close()


def test_title_goes_home(browser, site_url):
    """Cards mode: the TAP title is the home link and Start Over is gone;
    the old layout keeps the Start Over button and has no home link."""
    page, errors = _page(browser, site_url)
    assert not page.locator("#start-over-btn").is_visible()
    _pick(page, "deregulation")
    page.fill("#global-search", "EPA")
    page.wait_for_timeout(600)
    page.click("#home-link")
    page.wait_for_timeout(400)
    assert page.input_value("#global-search") == ""
    assert page.evaluate("activeTracker") == "headlines"
    assert _btn_text(page).startswith("All trackers")
    assert page.url.endswith("?cards=1")
    assert errors == []
    page.context.close()

    page, errors = _page(browser, site_url, query="?cards=0")
    assert page.locator("#start-over-btn").is_visible()
    assert page.locator("#home-link").count() == 0
    assert errors == []
    page.context.close()


# The visible Sort dropdown's sort keys (2026-12-06: a dropdown, not pills).
_SORT_KEYS = """() => { const s = [...document.querySelectorAll('.card-sort-select')].find(x => x.offsetParent !== null);
    return s ? [...new Set([...s.options].map(o => o.value.split(':')[0]))] : []; }"""


def test_single_tracker_no_chip(browser, site_url):
    """A tracker's own list has no tracker chip and no Tracker sort;
    mixed views (All trackers, search results) keep both."""
    page, errors = _page(browser, site_url)
    _pick(page, "deregulation")
    assert page.locator(".entry-cardmode").count() > 0
    assert page.locator(".entry-cardmode .card-chip:visible").count() == 0
    assert "tracker" not in page.evaluate(_SORT_KEYS)
    assert "updated" in page.evaluate(_SORT_KEYS)
    _pick(page, "all")
    assert page.locator(".entry-cardmode .card-chip:visible").count() > 0
    assert "tracker" in page.evaluate(_SORT_KEYS)
    # Tracker sort active in a mixed view falls back to the default on entering a tracker.
    page.select_option(".card-sort-select:visible", "tracker:asc")
    _pick(page, "deregulation")
    assert page.evaluate("cardSort.key") == "updated"
    _pick(page, "all")
    assert page.locator(".entry-cardmode .card-chip:visible").count() > 0
    # Back into a tracker from All: chip and Tracker sort go again.
    _pick(page, "prosecution")
    assert page.locator(".entry-cardmode").count() > 0
    assert page.locator(".entry-cardmode .card-chip:visible").count() == 0
    assert "tracker" not in page.evaluate(_SORT_KEYS)
    _pick(page, "all")
    page.fill("#global-search", "EPA")
    page.wait_for_function("document.getElementById('count').textContent.includes('\"EPA\"')")
    assert page.locator(".entry-cardmode .card-chip:visible").count() > 0
    assert errors == []
    page.context.close()


def _check_no_key(page):
    """No 'where it stands' link and no visible key box (dropped 2026-12-06:
    the dropdown rows and the Who button titles carry the meanings)."""
    assert page.locator(".status-key-toggle").count() == 0
    assert page.locator(".status-key:visible").count() == 0


def test_status_key_folded(browser, site_url):
    """Cards mode: no status key link on Records or on a tracker, and the
    tracker's stage dropdown rows carry the meanings instead."""
    page, errors = _page(browser, site_url)
    _check_no_key(page)
    _pick(page, "deregulation")
    _check_no_key(page)
    assert page.locator("#status-filter option").nth(3).inner_text().startswith("In court: lawsuit or appeal pending (")
    assert errors == []
    page.context.close()


def test_status_key_on_who_page_and_search(browser, site_url):
    """A Who person page and search results show no key link either; the
    Who status buttons carry the meaning as a title instead."""
    page, errors = _page(browser, site_url, hash_="#who/kristi-noem")
    page.wait_for_selector(".who-page .entry-cardmode")
    _check_no_key(page)
    assert page.locator(".who-status-btn >> nth=1").get_attribute("title")
    # A status button redraws the cards; still no key link.
    page.click(".who-status-btn >> nth=1")
    _check_no_key(page)
    page.context.close()
    page, errors2 = _page(browser, site_url)
    page.fill("#global-search", "EPA")
    page.wait_for_selector(".entry-cardmode .card-status-term")
    _check_no_key(page)
    assert errors + errors2 == []
    page.context.close()


def test_card_status_has_definition_title(browser, site_url):
    """A card's Status text carries 'name: definition' as its title."""
    page, errors = _page(browser, site_url)
    _pick(page, "deregulation")
    terms = page.locator(".entry-cardmode .card-status-term")
    assert terms.count() > 0
    title = terms.first.get_attribute("title")
    assert re.match(r"^[^:]+: .+\.$", title)
    assert terms.first.inner_text().strip() == title.split(":")[0]
    assert errors == []
    page.context.close()


# Page text with the entries' own data removed: curated entries and Reporting
# posts are quoted content (one says "disaster database") and are not UI copy.
UI_TEXT_JS = """() => {
  const clone = document.body.cloneNode(true);
  clone.querySelectorAll("script, style, noscript, .headline-row, .headline-entry, .entry, .entry-cardmode, .entry-card")
    .forEach(e => e.remove());
  return clone.innerText || clone.textContent;
}"""


def _ui_text(page):
    # cloneNode drops layout, so innerText of a detached clone is textContent-like
    return page.evaluate(UI_TEXT_JS).lower()


def test_no_database_wording(browser, site_url):
    """Cards mode says 'tracker', never 'database', in its own copy on Records,
    on a tracker and in a search; the search line reads 'across N trackers'."""
    page, errors = _page(browser, site_url)
    assert "database" not in _ui_text(page)
    _pick(page, "deregulation")
    assert "database" not in _ui_text(page)
    _pick(page, "all")  # one search box: a tracker narrows itself; All trackers searches everything
    page.fill("#global-search", "EPA")
    page.wait_for_function("reportingLoaded === true || reportingFailed === true", timeout=60000)
    page.wait_for_timeout(800)
    assert "database" not in _ui_text(page)
    line = re.search(r"result\(s\) across[^\n]*", page.inner_text("body"))
    assert line, "no search summary line"
    assert re.search(r"across \d+ trackers", line.group(0))
    assert errors == []
    page.context.close()


def test_menu_open_activates_current(browser, site_url):
    """Opening the list makes the current choice the active option (none
    current, as on a Who page: the first option)."""
    page, errors = _page(browser, site_url)
    _pick(page, "deregulation")
    page.click("#tracker-menu-btn")
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-deregulation"
    assert page.locator(".tracker-menu-opt.active").get_attribute("data-value") == "deregulation"
    page.keyboard.press("Escape")
    # Down on the closed button opens without moving past the current choice.
    page.focus("#tracker-menu-btn")
    page.keyboard.press("ArrowDown")
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-deregulation"
    page.keyboard.press("Escape")
    page.context.close()

    page, errors2 = _page(browser, site_url, hash_="#who/kristi-noem")
    page.wait_for_selector("#entries .who-page h2.who-name", timeout=15000)
    page.click("#tracker-menu-btn")
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-illegality"
    assert errors == [] and errors2 == []
    page.context.close()


# Safari (macOS and iOS) does not focus a <button> on mousedown: its default
# action only blurs whatever had focus, so focusout fires with relatedTarget
# null before the click. This listener reproduces that default action in
# Chromium, unless a handler already prevented it.
_SAFARI_MOUSEDOWN = """() => document.addEventListener("mousedown", (e) => {
  if (e.defaultPrevented) return;
  e.preventDefault();             // no Chromium focus move to the button
  if (document.activeElement) document.activeElement.blur();  // relatedTarget null
})"""


def test_menu_safari_click_on_open_button_closes(browser, site_url):
    """I1: with the list open, a click on the button closes it even when the
    browser blurs the list (relatedTarget null) during that click."""
    page, errors = _page(browser, site_url)
    page.evaluate(_SAFARI_MOUSEDOWN)
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.click("#tracker-menu-btn")
    page.wait_for_timeout(100)
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "false"
    # A plain blur with nothing else going on (Tab away) still closes it.
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.evaluate("document.getElementById('tracker-menu-list').blur()")
    assert not page.locator("#tracker-menu-list").is_visible()
    assert errors == []
    page.context.close()


def test_menu_pointerdown_outside_closes(browser, site_url):
    """I1: iOS may not blur on a tap on non-focusable content, so a
    pointerdown outside the menu closes the list by itself; one inside
    does not."""
    page, errors = _page(browser, site_url)
    page.click("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.dispatch_event('.tracker-menu-opt[data-value="harms"]', "pointerdown")
    assert page.locator("#tracker-menu-list").is_visible()
    assert page.evaluate("document.activeElement.id") == "tracker-menu-list"
    page.dispatch_event("header.masthead", "pointerdown")
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "false"
    assert page.evaluate("activeTracker") == "headlines"
    # Still works after the menu has been redrawn by a pick.
    _pick(page, "deregulation")
    page.click("#tracker-menu-btn")
    page.dispatch_event("header.masthead", "pointerdown")
    assert not page.locator("#tracker-menu-list").is_visible()
    assert errors == []
    page.context.close()


def test_status_key_gone_in_harms_and_illegality(browser, site_url):
    """Nothing of the status key shows in Harms or Possible illegality (it
    shows nowhere in cards mode now; a tracker's stage dropdown does not
    follow the visitor there either)."""
    for view in ("harms", "illegality"):
        page, errors = _page(browser, site_url)
        _pick(page, "deregulation")
        _pick(page, view)
        assert page.locator(".status-key-toggle:visible").count() == 0, view
        assert not page.locator("#status-key-tab").is_visible(), view
        assert not page.locator("#status-filter").is_visible(), view
        assert errors == []
        page.context.close()


def test_home_link_modified_click(browser, site_url):
    """A Ctrl/Cmd/Shift/Alt or middle click on the TAP title is left to the
    browser (new tab or window); a plain click goes home in place."""
    page, errors = _page(browser, site_url)
    _pick(page, "deregulation")
    got = page.evaluate("""() => {
      const out = [];
      const spy = (e) => { out.push(e.defaultPrevented); e.preventDefault(); };
      window.addEventListener("click", spy);
      const a = document.getElementById("home-link");
      for (const init of [{ ctrlKey: true }, { metaKey: true }, { shiftKey: true }, { altKey: true }, { button: 1 }])
        a.dispatchEvent(new MouseEvent("click", Object.assign({ bubbles: true, cancelable: true }, init)));
      window.removeEventListener("click", spy);
      return { prevented: out, view: activeTracker };
    }""")
    assert got == {"prevented": [False] * 5, "view": "deregulation"}, got
    page.click("#home-link")
    page.wait_for_timeout(300)
    assert page.evaluate("activeTracker") == "headlines"
    assert errors == []
    page.context.close()


# --- Deferred coverage (2026-12-05, deferred-minors T2/T4/T7) ---

def test_menu_space_and_arrow_up(browser, site_url):
    """ArrowUp on the closed button opens the list on the current choice;
    ArrowUp moves up and stops at the top; Space chooses."""
    page, errors = _page(browser, site_url)
    second = page.evaluate("visibleTrackerKeys(TRACKERS).filter(k => k !== 'tracker')[1]")
    page.focus("#tracker-menu-btn")
    page.keyboard.press("ArrowUp")
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "true"
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-all"
    page.keyboard.press("ArrowUp")  # skips the divider
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-harms"
    page.keyboard.press("ArrowUp")
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-illegality"
    page.keyboard.press("ArrowUp")  # already at the top
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == "tracker-menu-opt-illegality"
    for _ in range(5):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowUp")
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == f"tracker-menu-opt-{second}"
    page.keyboard.press(" ")
    page.wait_for_function("(k) => activeTracker === k", arg=second)
    assert not page.locator("#tracker-menu-list").is_visible()
    assert page.evaluate("document.activeElement.id") == "tracker-menu-btn"
    # Space on the closed button opens the list too (native button click).
    page.keyboard.press(" ")
    assert page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == f"tracker-menu-opt-{second}"
    assert errors == []
    page.context.close()


def test_menu_phone_tap(browser, site_url):
    """A real touch tap opens the list and a tap on a choice lands."""
    page, errors = _page(browser, site_url, viewport={"width": 390, "height": 800},
                         device_scale_factor=3, is_mobile=True, has_touch=True)
    page.tap("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.tap('.tracker-menu-opt[data-value="harms"]')
    page.wait_for_selector("#entries h2.harms-title")
    assert _btn_text(page).startswith("Harms (all trackers)")
    # A tap outside an open list closes it (top corner: the list covers
    # the content just below the button).
    page.tap("#tracker-menu-btn")
    assert page.locator("#tracker-menu-list").is_visible()
    page.evaluate("window.scrollTo(0, 0)")
    page.touchscreen.tap(5, 5)
    assert not page.locator("#tracker-menu-list").is_visible()
    assert errors == []
    page.context.close()


def test_reporting_deep_link_selects_reporting(browser, site_url):
    """#tracker/<id> lands on the Reporting tracker; the menu reads
    Uncurated reporting with that choice selected."""
    page, errors = _page(browser, site_url)
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    item = page.evaluate("TRACKERS.tracker.data[0].id")
    page.context.close()
    page, errors = _page(browser, site_url, hash_=f"#tracker/{item}")
    page.wait_for_function("activeTracker === 'tracker' && reportingLoaded === true", timeout=60000)
    assert page.get_attribute("#tracker-menu-btn", "data-value") == "tracker"
    assert page.get_attribute('.tracker-menu-opt[data-value="tracker"]', "aria-selected") == "true"
    assert _btn_text(page) == page.evaluate("reportingOptionText()")
    assert errors == []
    page.context.close()


def test_menu_button_label_updates_when_reporting_arrives(browser, site_url):
    """On Uncurated reporting while its file loads, the button's own label
    (not only the list option) gains the count once the file arrives. (The
    Reporting view then redraws, menu included, so the button element is
    not kept; open-list-closes-on-redraw is its own deferred item.)"""
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    held = []
    page.route("**/data/tracker.json", lambda route: held.append(route))
    page.goto(site_url + "/index.html?cards=1", wait_until="load")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    _pick(page, "tracker")
    assert page.get_attribute("#tracker-menu-btn", "data-value") == "tracker"
    loading = _btn_text(page)
    assert loading == page.evaluate("reportingOptionText()")
    assert not re.search(r"\(\d+\)", loading)
    for _ in range(100):  # ~10s
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "data/tracker.json was never requested within ~10s"
    while held:
        held.pop(0).continue_()
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    page.wait_for_function("/\\(\\d+\\)/.test(document.getElementById('tracker-menu-current').textContent)")
    assert _btn_text(page) == page.evaluate("reportingOptionText()")
    assert page.get_attribute("#tracker-menu-btn", "data-value") == "tracker"
    context.close()


def test_home_link_keyboard(browser, site_url):
    """Enter on the focused TAP title link goes home without leaving the page."""
    page, errors = _page(browser, site_url)
    _pick(page, "deregulation")
    page.fill("#global-search", "EPA")
    page.wait_for_function("scopedSearchActive() && /shown/.test(document.getElementById('count').textContent)")
    page.evaluate("window.__samePage = true")
    page.focus("#home-link")
    page.keyboard.press("Enter")
    page.wait_for_function("activeTracker === 'headlines'")
    assert page.input_value("#global-search") == ""
    assert _btn_text(page).startswith("All trackers")
    assert page.evaluate("window.__samePage") is True  # no reload
    assert page.url.endswith("?cards=1")
    assert errors == []
    page.context.close()


def test_tour_titles_and_teardown(browser, site_url):
    """Cards mode: the tour's search and filter steps say tracker, not
    database; Escape ends the tour and its teardown goes home via #home-link."""
    page, errors = _page(browser, site_url)
    page.evaluate("TapDemoTour.start(1)")
    assert page.locator("#demo-card").is_visible()
    assert page.locator("#demo-title").inner_text() == "Real-Time Cross-Tracker Search"
    page.wait_for_function("document.getElementById('global-search').value === 'EPA'")
    page.evaluate("TapDemoTour.start(3)")
    assert page.locator("#demo-title").inner_text() == "Filter & Sort Any Tracker"
    page.wait_for_function("activeTracker === 'deregulation'")
    page.wait_for_timeout(900)  # let the step's own timed filter/sort steps finish
    page.keyboard.press("Escape")
    page.wait_for_function("activeTracker === 'headlines'")
    assert not page.locator("#demo-card").is_visible()
    assert page.input_value("#global-search") == ""
    assert _btn_text(page).startswith("All trackers")
    assert page.url.endswith("?cards=1")
    assert errors == []
    page.context.close()


def test_tour_titles_old_layout(browser, site_url):
    page, errors = _page(browser, site_url, query="?cards=0")
    page.evaluate("TapDemoTour.start(1)")
    assert page.locator("#demo-title").inner_text() == "Real-Time Cross-Database Search"
    page.wait_for_function("document.getElementById('global-search').value === 'EPA'")
    page.evaluate("TapDemoTour.stop()")
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("query,tail", [("?cards=1", "Other trackers are unaffected."),
                                        ("?cards=0", "Other databases are unaffected.")])
def test_load_error_banner_wording(browser, site_url, query, tail):
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = context.new_page()
    page.route("**/data/tracker.json", lambda route: route.fulfill(status=404, body=""))
    page.goto(site_url + "/index.html" + query, wait_until="load")
    # Seen on the Records front page, where every visit starts.
    banner = page.locator(".load-error-banner", has_text="Could not load")
    banner.wait_for(state="visible", timeout=60000)
    text = banner.inner_text()
    assert text.startswith("Could not load: tracker.json"), text
    assert text.endswith(tail), text
    context.close()


def test_menu_stays_open_across_redraw(browser, site_url):
    """A redraw (Reporting arriving, any renderDispatch) while the list is
    open keeps it open, on the same active option, with focus in it."""
    page, errors = _page(browser, site_url)
    page.click("#tracker-menu-btn")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    want = page.get_attribute("#tracker-menu-list", "aria-activedescendant")
    page.evaluate("renderTrackerMenu()")
    assert page.locator("#tracker-menu-list").is_visible()
    assert page.get_attribute("#tracker-menu-btn", "aria-expanded") == "true"
    assert page.get_attribute("#tracker-menu-list", "aria-activedescendant") == want
    assert page.evaluate("document.activeElement.id") == "tracker-menu-list"
    # Still works after the redraw: Enter chooses that option.
    page.keyboard.press("Enter")
    assert page.locator("#tracker-menu-list").is_hidden()
    # A closed list stays closed through a redraw.
    page.evaluate("renderTrackerMenu()")
    assert page.locator("#tracker-menu-list").is_hidden()
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("query", ["?cards=1", "?cards=0"])
def test_tour_reporting_step_sorts_by_activity(browser, site_url, query):
    """12-06 review minor: the tour's Reporting step picks "Most recent
    activity" in #sort-order; the dropdown must still be there and shown."""
    page, errors = _page(browser, site_url, query=query)
    page.evaluate("TapDemoTour.start(7)")
    assert page.locator("#demo-title").inner_text() == "Reporting"
    page.wait_for_function("activeTracker === 'tracker' && document.getElementById('sort-order').value === 'activity'",
                           timeout=60000)
    assert page.locator("#sort-order").is_visible()
    page.evaluate("TapDemoTour.stop()")
    assert errors == []
    page.context.close()
