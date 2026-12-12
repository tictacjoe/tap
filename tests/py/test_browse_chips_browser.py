"""Browser tests for the browse rows under the search box.

History: a row of solid-color tracker chips (2026-11-19) replaced the old
"browse by tracker" button and dialog; since 2026-12-02 (Joe, mockup D) the
chips are a contents table -- a "Trackers" box (the five curated trackers
plus Claim-checks, OEA retired 2026-11-19) and an "Across all trackers" box
(Harms, Possible illegality, Uncurated reporting). Each row is still a
button.browse-chip with data-tracker or data-view, opening its tracker or
view in one click; rows show an entry count once data has loaded, and hover
titles carry the tracker's full name and count.

The server holds back tracker.json (the ~14MB Reporting file) so the page
can be checked mid-load, the way a slow connection sees it. Skips if
Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import re
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]
TRACKER_DELAY_S = 3


class _SlowTracker(http.server.SimpleHTTPRequestHandler):
    """Serves the site, but delays data/tracker.json so loading stays in progress."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path.split("?")[0].endswith("/data/tracker.json"):
            time.sleep(TRACKER_DELAY_S)
        super().do_GET()


@pytest.fixture(scope="module")
def site_url():
    handler = functools.partial(_SlowTracker, directory=str(SITE_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # Chromium not installed
            pytest.skip(f"Chromium unavailable: {exc}")
        yield b
        b.close()


def _open(browser, site_url, width=1280, wait_loaded=True):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.goto(site_url + "/index.html?cards=0", wait_until="domcontentloaded")
    if wait_loaded:
        page.wait_for_function("curatedLoaded === true", timeout=60000)
    return page


def _expected_tracker_order(page):
    # Same order as the old chips (2026-11-21): DHS and ICE, then Trump Family,
    # after the other curated trackers; Claim-checks last.
    return page.evaluate(
        "(() => { const ks = visibleTrackerKeys(TRACKERS).filter(k => k !== 'tracker');"
        " const second = ['dai', 'trumpfamily'];"
        " return ks.filter(k => !second.includes(k) && k !== 'communitytopics')"
        ".concat(second.filter(k => ks.includes(k)), ks.filter(k => k === 'communitytopics')); })()"
    )


def _box_keys(page):
    return page.locator("#browse-chips .browse-box").evaluate_all(
        "bs => bs.map(b => [...b.querySelectorAll('.browse-chip')].map(e => e.dataset.view || e.dataset.tracker))")


def test_two_boxes_in_order(site_url, browser):
    # 2026-12-02 (Joe, mockup D): two contents-table boxes replace the chip
    # groups -- "Trackers", then "Across all trackers" (Harms, Possible
    # illegality, Uncurated reporting).
    page = _open(browser, site_url)
    heads = [t.strip().upper() for t in page.locator("#browse-chips .browse-box-head").all_inner_texts()]
    assert heads == ["TRACKERS", "ACROSS ALL TRACKERS"]
    boxes = _box_keys(page)
    assert len(boxes) == 2
    assert boxes[0] == _expected_tracker_order(page)
    assert len(boxes[0]) == 6  # OEA retired 2026-11-19
    assert boxes[0][-1] == "communitytopics"
    assert boxes[1] == ["harms", "illegality", "tracker"]
    assert page.locator("#browse-chips .browse-chip").count() == 9
    assert page.locator("#browse-instead").count() == 0
    assert page.locator("#browse-backdrop").count() == 0
    page.close()


def test_row_parts_and_counts(site_url, browser):
    # Each row: swatch, name, count (trackers + Reporting), arrow.
    page = _open(browser, site_url)
    rows = page.locator("#browse-chips .browse-box").first.locator(".browse-chip").evaluate_all(
        "els => els.map(e => [e.querySelector('.browse-name').textContent.trim(),"
        " HEADLINE_TRACKER_MEDIUM[e.dataset.tracker],"
        " e.querySelector('.browse-count').textContent.trim(),"
        " TRACKERS[e.dataset.tracker].data.length + ' entries',"
        " !!e.querySelector('.browse-swatch'), !!e.querySelector('.browse-arrow')])")
    assert len(rows) == 6
    for name, want_name, count, want_count, swatch, arrow in rows:
        assert name == want_name
        assert count == want_count
        assert swatch and arrow
    names = [t.strip() for t in page.locator("#browse-chips .browse-box").nth(1).locator(".browse-name").all_inner_texts()]
    assert names == ["Harms", "Possible illegality", "Uncurated reporting"]
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    rep = page.evaluate(
        "[document.querySelector('.browse-chip[data-tracker=\"tracker\"] .browse-count').textContent.trim(),"
        " TRACKERS.tracker.data.length + ' entries']")
    assert rep[0] == rep[1], rep
    page.close()


def test_claimchecks_swatch_color(site_url, browser):
    # Color lives in the swatch now; rows are not color-filled.
    page = _open(browser, site_url)
    row = page.locator('.browse-chip[data-tracker="communitytopics"]')
    assert row.locator(".browse-swatch").evaluate("e => getComputedStyle(e).backgroundColor") == "rgb(79, 91, 102)"
    assert row.evaluate("e => getComputedStyle(e).backgroundColor") in ("rgba(0, 0, 0, 0)", "rgb(247, 248, 242)")
    page.close()


def test_phone_width_no_scroll(site_url, browser):
    page = _open(browser, site_url, width=375)
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    over = page.locator(".browse-chip").evaluate_all(
        "els => els.filter(e => { const c = e.querySelector('.browse-arrow');"
        " return c.getBoundingClientRect().right > e.getBoundingClientRect().right + 0.5; })"
        ".map(e => e.dataset.view || e.dataset.tracker)")
    assert over == [], over
    page.close()


def test_chip_click_opens_tracker(site_url, browser):
    page = _open(browser, site_url)
    page.click('.browse-chip[data-tracker="prosecution"]')
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.evaluate("document.getElementById('tabs').value") == "prosecution"
    page.close()


def test_titles_fill_after_load(site_url, browser):
    # Hold one curated file so the "while loading" window is observable now that Reporting no
    # longer slows the boot down.
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    held = []
    # The boot reads the slim index (data/index/<file>), so that is the file held.
    page.route("**/data/index/deregulation.json", lambda r: held.append(r))
    page.goto(site_url + "/index.html?cards=0", wait_until="domcontentloaded")
    page.wait_for_selector("#browse-chips .browse-chip", state="attached", timeout=10000)
    during = page.locator(".browse-chip[data-tracker]").evaluate_all("els => els.map(e => e.title)")
    assert during and all(not re.search(r"\d", t) for t in during), during
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    held[0].continue_()
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    pairs = page.locator(".browse-chip[data-tracker]").evaluate_all(
        "els => els.filter(e => e.dataset.tracker !== 'tracker')"
        ".map(e => [e.title, TRACKERS[e.dataset.tracker].data.length])"
    )
    for title, n in pairs:
        m = re.search(r"\((\d+) entries\)$", title)
        assert m, title
        assert int(m.group(1)) == n
    # Reporting's chip says "(loading…)" until its data arrives, then gains its real count.
    rep_title = page.locator('.browse-chip[data-tracker="tracker"]').get_attribute("title")
    assert rep_title.endswith("(loading…)") or re.search(r"\(\d+ entries\)$", rep_title), rep_title
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    rep = page.evaluate(
        "[document.querySelector('.browse-chip[data-tracker=\"tracker\"]').title, TRACKERS.tracker.data.length]")
    m = re.search(r"\((\d+) entries\)$", rep[0])
    assert m and int(m.group(1)) == rep[1], rep
    page.close()


def test_hidden_during_search(site_url, browser):
    page = _open(browser, site_url)
    assert page.locator("#browse-chips").is_visible()
    page.fill("#global-search", "court")
    page.wait_for_timeout(300)
    assert not page.locator("#browse-chips").is_visible()
    page.fill("#global-search", "")
    page.wait_for_timeout(300)
    assert page.locator("#browse-chips").is_visible()
    page.close()


def test_chips_are_readable_and_tappable(site_url, browser):
    # Rows are easy to tap (>= 24px) and their visible text is readable.
    # html is font-size 80%, so rem values render smaller than they read;
    # measure the rendered text spans, not the button (2026-12-02 review).
    page = _open(browser, site_url, width=375)
    rows = page.locator(".browse-chip").evaluate_all(
        "els => els.map(e => [e.getBoundingClientRect().height,"
        " parseFloat(getComputedStyle(e.querySelector('.browse-name')).fontSize),"
        " e.querySelector('.browse-count') ? parseFloat(getComputedStyle(e.querySelector('.browse-count')).fontSize) : null])"
    )
    for height_px, name_px, count_px in rows:
        assert height_px >= 24, height_px
        assert 13 <= name_px <= 16, name_px
        assert count_px is None or count_px >= 11.4, count_px
    page.close()


def test_count_contrast_and_spoken_unit(site_url, browser):
    # Count uses --ink-soft (#52564F), not the too-faint --ink-faint, and
    # screen readers hear "95 entries", not a bare number (2026-12-02 review).
    page = _open(browser, site_url)
    row = page.locator('.browse-chip[data-tracker="deregulation"]')
    assert row.locator(".browse-count").evaluate("e => getComputedStyle(e).color") == "rgb(82, 86, 79)"
    n = page.evaluate("TRACKERS.deregulation.data.length")
    assert row.locator(".browse-count").text_content().strip() == f"{n} entries"
    # The unit is not shown on screen: rendered at 1px or less.
    assert row.locator(".browse-count .sr-only").evaluate("e => e.getBoundingClientRect().width") <= 1
    page.close()


def test_reporting_hidden_leaves_two_views(site_url, browser):
    page = _open(browser, site_url)
    page.evaluate("TRACKERS.tracker.hidden = true; renderBrowseChips()")
    assert _box_keys(page)[1] == ["harms", "illegality"]
    page.close()


def test_failed_tracker_shows_no_zero(site_url, browser):
    # A tracker whose file fails to load shows no count (not a misleading
    # "0") and its title says unavailable (2026-12-02 review).
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.route("**/data/index/deregulation.json", lambda r: r.abort())
    page.route("**/data/deregulation.json", lambda r: r.abort())
    page.goto(site_url + "/index.html?cards=0", wait_until="domcontentloaded")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    row = page.locator('.browse-chip[data-tracker="deregulation"]')
    assert row.locator(".browse-count").count() == 0
    assert row.get_attribute("title").endswith("(unavailable)")
    page.close()


def test_hover_tint_only_on_hover_devices(site_url, browser):
    # The brass hover tint must sit inside @media (hover: hover) so a tapped
    # row on a phone doesn't stay tinted (2026-12-02 review).
    page = _open(browser, site_url)
    bare = page.evaluate(r"""() => [...document.styleSheets].flatMap(sh => {
        try { return [...sh.cssRules]; } catch (e) { return []; } })
      .filter(r => r.selectorText && /\.browse-chip:hover/.test(r.selectorText))
      .map(r => r.selectorText)""")
    assert bare == [], bare
    page.close()


def test_uncurated_reporting_chip(site_url, browser):
    # 2026-11-21 (Joe): an "Uncurated reporting" chip; since 2026-12-02 the
    # last row of the "Across all trackers" box. It opens Records'
    # one-line Reporting feed (Joe, 2026-11-21, not the card view), and the
    # database dropdown's matching option reads the same and does the same.
    page = _open(browser, site_url)
    chip = page.locator('#browse-chips .browse-chip[data-tracker="tracker"]')
    assert chip.count() == 1
    assert chip.locator(".browse-name").inner_text().strip() == "Uncurated reporting"
    # Reporting arrives after first paint; its title only gains the count once loaded.
    page.wait_for_function("reportingLoaded === true", timeout=60000)
    assert re.search(r"\((\d+) entries\)$", chip.get_attribute("title"))
    # 2026-12-02 (mockup D): last row of the "Across all trackers" box.
    last = page.locator("#browse-chips .browse-box").nth(1).locator(".browse-chip").last
    assert last.get_attribute("data-tracker") == "tracker"
    chip.click()
    assert page.evaluate("activeTracker") == "headlines"
    assert page.evaluate("headlinesFeed") == "reporting"
    assert page.locator("#feed-tab-reporting").get_attribute("aria-selected") == "true"
    assert page.locator("#headlines-view .headline-trail-btn").first.inner_text().strip() == "source"
    assert page.evaluate("document.getElementById('tabs').value") == "tracker"
    # The dropdown option goes to the same one-line feed from a curated tracker.
    page.click('.browse-chip[data-tracker="prosecution"]')
    page.evaluate("const s = document.getElementById('tabs'); s.value = 'tracker'; s.onchange()")
    assert page.evaluate("activeTracker") == "headlines"
    assert page.evaluate("headlinesFeed") == "reporting"
    text = page.evaluate("document.querySelector('#tabs option[value=\"tracker\"]').textContent")
    assert re.fullmatch(r"Uncurated reporting \(\d+\)", text), text
    page.close()
