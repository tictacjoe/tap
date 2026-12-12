"""Browser tests for the card list (cards redesign phase 2, 2026-12-02;
spec tap-data/docs/superpowers/specs/2026-12-02-cards-redesign-design.md).
With ?cards=1 the curated tracker tabs, the Records "TAP entries" feed and
search results draw cards with a Sort dropdown (Started, Updated, Status,
Tracker, Who, each both ways; one dropdown since 2026-12-06, in the controls
row beside the filters); without it the old layout is unchanged. The
site is served from this repo's own directory on a free port. Skips if
Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

# Sort keys of the drawn cards, in screen order, computed with the site's own
# rowSortKey() on the entry behind each card (data-entry-id). Cards may mix
# trackers (Records, search), so each card's tracker comes from its chip.
_CARD_KEYS = """([sel, key]) => [...document.querySelectorAll(sel + ' .entry-cardmode')].map(c => {
  const trk = Object.keys(TRACKERS).find(k => (TRACKERS[k].trackerKey || TRACKERS[k].kind) === c.dataset.tracker);
  const cfg = TRACKERS[trk];
  const e = cfg.data.find(x => x.id === c.dataset.entryId);
  return rowSortKey(e, cfg, key);
})"""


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


def _open_tab(browser, site_url, key="govservices", query="?cards=1", **ctx):
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 900}}))
    page = context.new_page()
    _load(page, site_url, query)
    page.evaluate(f"goToTrackerHome('{key}')")
    page.wait_for_timeout(800)
    return page


# Where each list's Sort dropdown sits: the controls row on a tracker tab and
# on Records, a row of its own in a search result group.
def _sort_select(sel="#entries"):
    if sel == "#entries":
        return "#tab-controls .card-sort-select"
    if sel == "#headlines-view":
        return "#headlines-controls .card-sort-select"
    return sel + " .card-sort-select"


def _sort(page, key, sel="#entries", direction=None):
    """Pick a sort in the dropdown; without a direction, the sort's first one
    (its first option)."""
    box = _sort_select(sel)
    if direction is None:
        values = page.eval_on_selector_all(box + " option", "os => os.map(o => o.value)")
        value = next(v for v in values if v.startswith(key + ":"))
    else:
        value = f"{key}:{direction}"
    page.select_option(box, value)
    page.wait_for_timeout(300)


def _sort_value(page, sel="#entries"):
    return page.input_value(_sort_select(sel))


def _keys(page, key, sel="#entries"):
    return page.evaluate(_CARD_KEYS, [sel, key])


def _ordered(keys, direction):
    """Non-missing keys in order for the direction, missing ones all last."""
    present = [k for k in keys if k is not None]
    missing_tail = keys[len(present):]
    if any(k is not None for k in missing_tail):
        return False
    return present == sorted(present, reverse=(direction == "desc"))


def _bar_labels(page, sel="#entries"):
    """The dropdown's option texts."""
    return [t.strip() for t in page.eval_on_selector_all(_sort_select(sel) + " option", "os => os.map(o => o.textContent)")]


# --- Task 4: sort row, tracker tabs -------------------------------------------

def test_sort_dropdown_lists_each_sort_both_ways(browser, site_url):
    # Inside one tracker the Tracker sort is omitted (nav cleanup, 2026-12-04):
    # four sorts here; mixed views keep all five. Each sort's first direction
    # comes first; Updated, newest first is chosen.
    page = _open_tab(browser, site_url)
    assert _bar_labels(page) == [
        "Started: newest first", "Started: oldest first",
        "Updated: newest first", "Updated: oldest first",
        "Status: reversed first", "Status: not yet challenged first",
        "Who: A to Z", "Who: Z to A",
    ]
    assert _sort_value(page) == "updated:desc"
    # No sort buttons anywhere, and the dropdown is in the filters' row.
    assert page.locator(".card-sort, .card-sort-bar").count() == 0
    assert page.locator("#entries .card-sort-select").count() == 0
    page.context.close()


def test_default_sort_is_updated_newest_first(browser, site_url):
    page = _open_tab(browser, site_url)
    keys = _keys(page, "updated")
    assert len(keys) > 10
    assert _ordered(keys, "desc")
    page.context.close()


def test_choosing_the_other_direction_reverses(browser, site_url):
    page = _open_tab(browser, site_url)
    _sort(page, "updated", direction="asc")
    assert _sort_value(page) == "updated:asc"
    assert _ordered(_keys(page, "updated"), "asc")
    page.context.close()


@pytest.mark.parametrize("key,first", [("started", "desc"), ("status", "asc"), ("responsible", "asc")])
def test_each_sort_orders_the_cards(browser, site_url, key, first):
    page = _open_tab(browser, site_url)
    _sort(page, key)
    keys = _keys(page, key)
    assert _ordered(keys, first), keys[:10]
    assert _sort_value(page) == f"{key}:{first}"
    page.context.close()


def test_active_sort_value_is_highlighted_on_cards(browser, site_url):
    page = _open_tab(browser, site_url)
    _sort(page, "status")
    marks = page.locator("#entries .entry-cardmode .card-status mark.card-hl")
    assert marks.count() > 0
    assert page.locator("#entries .entry-cardmode .card-resp mark.card-hl").count() == 0
    page.context.close()


def test_card_opens_in_place(browser, site_url):
    page = _open_tab(browser, site_url)
    card = page.locator("#entries .entry-cardmode").first
    card.locator(".card-head").click()
    page.wait_for_timeout(600)
    assert "open" in (card.get_attribute("class") or "")
    assert card.locator(".entry-detail").inner_text().strip() != ""
    page.context.close()


def test_sort_dropdown_fits_a_360px_phone(browser, site_url):
    page = _open_tab(browser, site_url, viewport={"width": 360, "height": 740},
                     device_scale_factor=3, is_mobile=True, has_touch=True)
    _sort(page, "responsible")
    assert _sort_value(page) == "responsible:asc"
    fit = page.evaluate("""() => {
      const s = document.querySelector('#tab-controls .card-sort-select');
      const b = s.getBoundingClientRect();
      return { right: b.right, left: b.left, inner: window.innerWidth,
               scroll: document.documentElement.scrollWidth };
    }""")
    assert fit["left"] >= 0 and fit["right"] <= 360, fit
    assert fit["inner"] == 360 and fit["scroll"] <= 360, fit
    page.context.close()


_CAP = "parseFloat(getComputedStyle(document.documentElement).fontSize) * 46 + 1"


def test_desktop_card_is_the_phone_card(browser, site_url):
    page = _open_tab(browser, site_url)
    got = page.evaluate("""() => {
      const card = [...document.querySelectorAll('#entries .entry-cardmode')]
        .find(c => c.querySelector('.card-resp b'));
      const head = card.querySelector('.card-head');
      return {
        display: getComputedStyle(head).display,
        who: card.querySelector('.card-resp b').getBoundingClientRect().width > 0
             && card.querySelector('.card-resp b').textContent.trim(),
        started: card.querySelector('.card-col-started')?.getBoundingClientRect().width || 0,
        entryLabels: document.querySelectorAll('#entries .card-sort-entry').length,
      };
    }""")
    assert got["display"] == "block", got
    assert got["who"] == "Who:", got
    assert got["started"] == 0, got
    assert got["entryLabels"] == 0, got
    page.context.close()


@pytest.mark.parametrize("width", [901, 1440])
def test_desktop_card_column_is_46rem_and_centered(browser, site_url, width):
    page = _open_tab(browser, site_url, viewport={"width": width, "height": 900})
    got = page.evaluate("""() => {
      const cap = """ + _CAP + """;
      const box = document.querySelector('#entries');
      const cs = getComputedStyle(box), r = box.getBoundingClientRect();
      const mid = r.left + parseFloat(cs.paddingLeft) + (r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)) / 2;
      const card = document.querySelector('#entries .entry-cardmode').getBoundingClientRect();
      return { cap, w: card.width, off: Math.abs(card.left + card.width / 2 - mid),
               above: ['#tab-controls', '#count'].map(sel => {
                 const b = document.querySelector(sel).getBoundingClientRect();
                 return b.width <= cap && Math.abs(b.left - card.left) <= 2 ? null : [sel, b.left, b.width];
               }).filter(Boolean),
               scroll: document.documentElement.scrollWidth, inner: innerWidth };
    }""")
    assert got["w"] <= got["cap"], got
    assert got["off"] <= 2, got
    assert got["above"] == [], got
    assert got["scroll"] <= got["inner"], got
    page.context.close()


def test_records_column_is_46rem_and_centered(browser, site_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    _load(page, site_url)
    page.wait_for_selector("#headlines-view .entry-cardmode", timeout=15000)
    got = page.evaluate("""() => {
      const cap = """ + _CAP + """;
      const wrap = document.querySelector('#headlines-wrap');
      const cs = getComputedStyle(wrap), r = wrap.getBoundingClientRect();
      const mid = r.left + parseFloat(cs.paddingLeft) + (r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)) / 2;
      return ['#headlines-view .entry-cardmode', '#headlines-controls'].map(sel => {
        const b = document.querySelector(sel).getBoundingClientRect();
        return { sel, ok: b.width <= cap && Math.abs(b.left + b.width / 2 - mid) <= 2, w: b.width, cap };
      });
    }""")
    assert all(g["ok"] for g in got), got
    context.close()


def test_desktop_opened_card_fits(browser, site_url):
    page = _open_tab(browser, site_url)
    page.locator("#entries .entry-cardmode button.card-what").first.click()
    page.wait_for_timeout(400)
    got = page.evaluate("""() => {
      const card = document.querySelector('#entries .entry-cardmode');
      const right = card.getBoundingClientRect().right;
      const over = [...card.querySelectorAll('*')].filter(e => {
        const b = e.getBoundingClientRect();
        return b.width > 0 && b.right > right + 1;
      }).map(e => e.className).slice(0, 5);
      return { full: card.classList.contains('card-fullscreen'), over,
               opened: !!card.querySelector('.opened-fold') };
    }""")
    assert not got["full"] and got["opened"], got
    assert got["over"] == [], got
    page.context.close()


def test_old_layout_without_the_flag(browser, site_url):
    page = _open_tab(browser, site_url, query="?cards=0")
    assert page.locator("#entries .entry-cardmode").count() == 0
    assert page.locator(".card-sort-select").count() == 0
    assert page.locator("#entries .entry-row-header").count() == 1
    page.context.close()


def test_reporting_tab_keeps_its_rows_under_the_flag(browser, site_url):
    page = _open_tab(browser, site_url, key="tracker")
    page.wait_for_timeout(1500)
    assert page.locator("#entries .entry-cardmode").count() == 0
    # The curated tabs' sort dropdown leaves the controls row on Reporting.
    assert page.locator("#tab-controls .card-sort-select").count() == 0
    page.context.close()


# --- Task 5: Records "TAP entries" feed ---------------------------------------

def _open_records(browser, site_url, query="?cards=1"):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    _load(page, site_url, query)
    page.wait_for_selector("#headlines-view .entry-cardmode, #headlines-view .headline-entry", timeout=15000)
    return page


def test_records_feed_is_cards_with_the_sort_dropdown(browser, site_url):
    page = _open_records(browser, site_url)
    # The Sort dropdown is in the controls row; the list starts with cards.
    assert page.locator("#headlines-controls .card-sort-select").count() == 1
    first = page.evaluate("() => [...document.getElementById('headlines-view').children].map(c => c.className).filter(c => c !== 'result-count').slice(0, 1)")
    assert "entry-cardmode" in first[0]
    assert page.locator("#headlines-view .headline-entry").count() == 0
    assert not page.locator("#headlines-sort").is_visible()
    assert _ordered(_keys(page, "updated", "#headlines-view"), "desc")
    page.context.close()


def _load_all(page):
    while page.locator("#headlines-load-more-btn").is_visible():
        page.click("#headlines-load-more-btn")
        page.wait_for_timeout(200)


def test_records_tracker_sort_groups_trackers_a_to_z(browser, site_url):
    page = _open_records(browser, site_url)
    _sort(page, "tracker", "#headlines-view")
    _load_all(page)
    keys = _keys(page, "tracker", "#headlines-view")
    assert len(set(keys)) > 1
    assert _ordered(keys, "asc"), keys[:5]
    page.context.close()


def test_records_status_filter_still_filters_cards(browser, site_url):
    page = _open_records(browser, site_url)
    # Cards mode: the controls-row status dropdown, as on the tracker tabs.
    sel = page.locator("#headlines-status-filter")
    if not sel.is_visible():
        pytest.skip("status filter not live")
    sel.select_option("In court")
    page.wait_for_timeout(500)
    lines = page.locator("#headlines-view .entry-cardmode .card-status").all_inner_texts()
    assert lines and all(t.replace("Status:", "").strip() == "In court" for t in lines)
    page.context.close()


def test_records_keeps_pre_2025_exclusion(browser, site_url):
    # Records' own rule (renderHeadlinesView): the first ISO date anywhere in
    # the adapted item's date, so "2023 ... 2025-03" stays in the feed.
    page = _open_records(browser, site_url)
    _load_all(page)
    firsts = page.evaluate("""() => [...document.querySelectorAll('#headlines-view .entry-cardmode')].map(c => {
      const e = TRACKERS[c.dataset.tracker].data.find(x => x.id === c.dataset.entryId);
      return extractFirstDate(ROW_ADAPTERS[c.dataset.tracker](e).date);
    })""")
    assert firsts and min(firsts) >= 20250101, min(firsts)
    page.context.close()


def test_records_load_more_appends_cards(browser, site_url):
    page = _open_records(browser, site_url)
    if not page.locator("#headlines-load-more-btn").is_visible():
        pytest.skip("everything fits on one page")
    before = page.locator("#headlines-view .entry-cardmode").count()
    page.click("#headlines-load-more-btn")
    page.wait_for_timeout(400)
    assert page.locator("#headlines-view .entry-cardmode").count() > before
    assert page.locator("#headlines-controls .card-sort-select").count() == 1
    assert _ordered(_keys(page, "updated", "#headlines-view"), "desc")
    page.context.close()


def test_records_uncurated_feed_has_no_curated_cards(browser, site_url):
    # Reporting items are Reporting cards since 2026-12-04 (was: rows);
    # still no curated cards; the sort dropdown is the Reporting one (Date, Title).
    page = _open_records(browser, site_url)
    page.click("#tracker-menu-btn")
    page.click('.tracker-menu-opt[data-value="tracker"]')
    page.wait_for_timeout(2500)
    assert page.locator("#headlines-view .entry-cardmode:not(.reporting-card)").count() == 0
    assert _bar_labels(page, "#headlines-view") == [
        "Date: newest first", "Date: oldest first", "Title: A to Z", "Title: Z to A"]
    page.context.close()


def test_card_sort_survives_tab_switch_and_query(browser, site_url):
    page = _open_records(browser, site_url)
    _sort(page, "responsible", "#headlines-view")
    page.evaluate("goToTrackerHome('govservices')")
    page.wait_for_timeout(800)
    assert _sort_value(page) == "responsible:asc"
    assert "cards=1" in page.evaluate("location.search")
    page.context.close()


def test_old_records_without_the_flag(browser, site_url):
    page = _open_records(browser, site_url, query="?cards=0")
    assert page.locator("#headlines-view .entry-cardmode").count() == 0
    assert page.locator("#headlines-view .headline-entry").count() > 0
    page.context.close()


# --- Task 6: search results -------------------------------------------------------

_CURATED = '#entries section.search-group[data-group="curated"]'


def _search(page, term):
    page.fill("#global-search", term)
    page.wait_for_selector(_CURATED + " .entry-cardmode, " + _CURATED + " .entry, " + _CURATED + " .oneliner-row",
                           timeout=20000)
    page.wait_for_timeout(300)


def test_search_results_are_cards_with_highlight(browser, site_url):
    page = _open_records(browser, site_url)
    _search(page, "Noem")
    assert page.locator(_CURATED + " .card-sort-select").count() == 1
    assert page.locator(_CURATED + " .entry-cardmode").count() > 0
    assert page.locator(_CURATED + " .entry-cardmode mark.hl").count() > 0
    page.context.close()


def test_search_sort_by_responsible(browser, site_url):
    page = _open_records(browser, site_url)
    _search(page, "Noem")
    _sort(page, "responsible", _CURATED)
    keys = _keys(page, "responsible", _CURATED)
    assert len(keys) > 1 and _ordered(keys, "asc"), keys[:8]
    assert page.locator("#global-search").input_value() == "Noem"
    page.context.close()


def test_search_default_sort_is_updated_not_impact(browser, site_url):
    page = _open_records(browser, site_url)
    _search(page, "Noem")
    keys = _keys(page, "updated", _CURATED)
    assert len(keys) > 1 and _ordered(keys, "desc")
    page.context.close()


def test_search_claimchecks_and_reporting_groups_get_no_curated_cards(browser, site_url):
    # The Reporting group draws Reporting cards since 2026-12-04, and the
    # Claim-checks group Claim-checks cards since 2026-12-09; still no
    # curated cards or sort dropdown outside the curated group.
    page = _open_records(browser, site_url)
    _search(page, "tariff")
    page.wait_for_timeout(1500)
    others = '#entries section.search-group:not([data-group="curated"])'
    assert page.locator(others).count() > 0
    assert page.locator(others + " .entry-cardmode:not(.reporting-card):not(.claimcheck-card)").count() == 0
    assert page.locator(others + " .card-sort-select").count() == 0
    page.context.close()


def test_search_without_the_flag_keeps_old_results(browser, site_url):
    page = _open_records(browser, site_url, query="?cards=0")
    page.fill("#global-search", "Noem")
    page.wait_for_timeout(2500)
    assert page.locator("#entries .entry-cardmode").count() == 0
    assert page.locator(".card-sort-select").count() == 0
    page.context.close()


# --- Final review fixes: keyboard ---------------------------------------------------

@pytest.mark.parametrize("key", ["Enter", " "])
def test_card_opens_from_the_keyboard(browser, site_url, key):
    page = _open_tab(browser, site_url)
    # The headline is the card's real button (2026-12-03): the head itself is
    # no longer role=button, so its Who links are not nested in a button.
    head = page.locator("#entries .entry-cardmode .card-head").first
    toggle = head.locator("button.card-what")
    assert head.get_attribute("role") is None
    assert toggle.get_attribute("aria-expanded") == "false"
    toggle.focus()
    page.keyboard.press(key)
    page.wait_for_timeout(600)
    card = page.locator("#entries .entry-cardmode").first
    assert "open" in (card.get_attribute("class") or "")
    assert toggle.get_attribute("aria-expanded") == "true"
    page.keyboard.press(key)
    page.wait_for_timeout(300)
    assert "open" not in (card.get_attribute("class") or "")
    assert toggle.get_attribute("aria-expanded") == "false"
    page.context.close()


def test_who_links_are_not_inside_a_button(browser, site_url):
    page = _open_tab(browser, site_url)
    assert page.locator("#entries .card-head a.who-link").count() > 0
    assert page.locator("#entries .card-head[role='button']").count() == 0
    assert page.locator("#entries .card-head button a, #entries .card-head [role='button'] a").count() == 0
    # Clicking a Who link opens the Who page, not the card.
    card = page.locator("#entries .entry-cardmode:has(.card-head a.who-link)").first
    card.locator(".card-head a.who-link").first.click()
    page.wait_for_timeout(600)
    assert page.evaluate("location.hash").startswith("#who/")
    page.context.close()


def test_records_sort_keeps_focus_after_visiting_a_tab(browser, site_url):
    page = _open_records(browser, site_url)
    page.evaluate("goToTrackerHome('govservices')")
    page.wait_for_timeout(800)
    page.evaluate("activeTracker = 'headlines'; renderDispatch()")
    page.wait_for_timeout(800)
    page.locator("#headlines-controls .card-sort-select").focus()
    page.select_option("#headlines-controls .card-sort-select", "status:asc")
    page.wait_for_timeout(400)
    focused = page.evaluate("""() => {
      const a = document.activeElement;
      return [a.className, a.value, !!a.closest('#headlines-controls')];
    }""")
    assert focused == ["card-sort-select", "status:asc", True]
    page.context.close()


# --- Phase 3 task 2: the opened entry -----------------------------------------------

def _open_first_card(page, sel="#entries .entry-cardmode"):
    card = page.locator(sel).first
    card.locator(".card-head").click()
    page.wait_for_timeout(600)
    return card


def test_opened_entry_order_on_desktop(browser, site_url):
    page = _open_tab(browser, site_url)
    card = _open_first_card(page)
    ys = card.evaluate("""c => {
      const d = c.querySelector('.entry-detail');
      const y = s => { const e = d.querySelector(s); return e ? e.getBoundingClientRect().top : null; };
      return [y('.opened-who'), y('.opened-harm'), y('.opened-status'), y('.opened-top .field-summary'),
              y('.opened-timeline'), y('.opened-sections')];
    }""")
    assert all(v is not None for v in ys), ys
    assert ys == sorted(ys) and len(set(ys)) == len(ys), ys
    # F5: no chip or headline in the opened block; the card head shows them.
    assert card.locator(".entry-detail .tracker-chip, .opened-title").count() == 0
    page.context.close()


def test_cla_at_issue_lines(browser, site_url):
    # F22: Cabinet-Level cards carry an At issue line (short form on the
    # card head, full text in the opened top block, between Harms and
    # Status); the opened sections no longer hold an At issue box.
    page = _open_tab(browser, site_url, key="prosecution")
    card = page.locator("#entries .entry-cardmode:has(.card-issue)").first
    short = card.locator(".card-head .card-issue").inner_text()
    assert short.startswith("At issue:") and " -- " not in short and " \u2014 " not in short, short
    card.locator(".card-head").click()
    page.wait_for_timeout(600)
    ys = card.evaluate("""c => {
      const d = c.querySelector('.entry-detail');
      const y = s => { const e = d.querySelector(s); return e ? e.getBoundingClientRect().top : null; };
      return [y('.opened-who'), y('.opened-harm'), y('.opened-issue'), y('.opened-status')];
    }""")
    assert all(v is not None for v in ys) and ys == sorted(ys), ys
    full = card.locator(".opened-top .opened-issue").inner_text()
    assert len(full) >= len(short), (short, full)
    assert "At issue" not in card.locator(".opened-sections").inner_text()
    page.context.close()


def test_sections_are_folded_and_open_on_click(browser, site_url):
    page = _open_tab(browser, site_url)
    card = _open_first_card(page)
    states = card.evaluate("c => [...c.querySelectorAll('.opened-sections details')].map(d => d.open)")
    assert states and not any(states), states
    src = card.locator(".opened-sections details.field-toggle:has(.exhibit-list)").first
    src.locator("summary").first.click()
    page.wait_for_timeout(200)
    assert src.evaluate("d => d.open") is True
    page.context.close()


def test_search_hit_inside_a_fold_opens_it(browser, site_url):
    page = _open_tab(browser, site_url)
    # A word that sits only in one GSR entry's full story.
    pick = page.evaluate("""() => {
      const cfg = TRACKERS.govservices;
      for (const e of cfg.data) {
        if (!e.what_changed || !(e.key_events || []).length) continue;
        const rest = JSON.stringify(Object.assign({}, e, {what_changed: ''})).toLowerCase();
        const w = (e.what_changed.match(/[A-Za-z]{9,}/g) || []).find(w => !rest.includes(w.toLowerCase())
          && cfg.data.filter(x => JSON.stringify(x).toLowerCase().includes(w.toLowerCase())).length === 1);
        if (w) return {id: e.id, word: w};
      }
      return null;
    }""")
    assert pick, "no unique story word found"
    page.fill("#global-search", pick["word"])
    sel = '#entries .entry-cardmode[data-entry-id="%s"]' % pick["id"]
    page.wait_for_selector(sel, timeout=20000)
    page.wait_for_timeout(300)
    page.locator(sel + " .card-head").click()
    page.wait_for_timeout(600)
    ok = page.evaluate("""s => [...document.querySelectorAll(s + ' .opened-sections mark')]
      .every(m => { let d = m.closest('details'); while (d) { if (!d.open) return false; d = d.parentElement.closest('details'); } return true; })
      && document.querySelectorAll(s + ' .opened-sections mark').length > 0""", sel)
    assert ok
    page.context.close()


def test_timeline_tap_opens_folded_sources(browser, site_url):
    page = _open_tab(browser, site_url)
    card = page.locator("#entries .entry-cardmode:has(.card-head)").first
    # First card that has a timeline.
    cards = page.locator("#entries .entry-cardmode")
    for i in range(cards.count()):
        c = cards.nth(i)
        c.locator(".card-head").click()
        page.wait_for_timeout(400)
        if c.locator(".key-event-link").count():
            card = c
            break
    link = card.locator(".key-event-link").first
    link.click()
    page.wait_for_timeout(300)
    src = card.locator(".opened-sections details.field-toggle:has(.exhibit-list)").first
    assert src.evaluate("d => d.open") is True
    assert card.locator("li.source-flash").count() >= 1
    page.context.close()


def test_lazy_detail_is_folded_too(browser, site_url):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    held = []
    files = ["prosecution.json", "deregulation.json", "government-services.json", "trumpfamily.json", "dai.json"]

    def is_full(url):
        path = url.split("?", 1)[0]
        return any(path.endswith("/data/" + f) for f in files)
    page.route(is_full, lambda route: held.append(route))
    page.goto(site_url + "/index.html?cards=1")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    page.evaluate("goToTrackerHome('govservices')")
    page.wait_for_selector("#entries .entry-cardmode")
    page.locator("#entries .entry-cardmode .card-head").first.click()
    page.wait_for_timeout(300)
    assert page.locator("#entries .entry-cardmode .opened-sections").count() == 0
    while held:
        held.pop(0).continue_()
    page.wait_for_function("fullEntriesLoaded.govservices === true", timeout=60000)
    page.wait_for_selector("#entries .entry-cardmode .opened-sections", timeout=10000)
    assert page.locator("#entries .opened-sections details[open]").count() == 0
    context.close()


def test_old_layout_detail_unchanged(browser, site_url):
    page = _open_tab(browser, site_url, query="?cards=0")
    heads = page.locator("#entries .entry .entry-head")
    inside = None
    for i in range(min(heads.count(), 30)):
        heads.nth(i).click()
        page.wait_for_timeout(300)
        if page.locator("#entries .entry.open .key-events").count():
            inside = page.evaluate("""() => [...document.querySelectorAll('#entries .entry.open .key-events')]
              .every(r => !!r.closest('.entry-main-card'))""")
            break
    assert inside is True
    assert page.locator("#entries .opened-top").count() == 0
    assert page.locator("#entries .opened-sections").count() == 0
    page.context.close()


def test_opened_sections_are_one_column_in_order_on_desktop(browser, site_url):
    page = _open_tab(browser, site_url, key="dai")
    # An entry with Harm and Illegality cards.
    eid = page.evaluate("""() => {
      const cfg = TRACKERS.dai;
      const e = cfg.data.find(x => glanceActive(x, cfg) && (ILLEGALITY_DATA.entries[x.id] || []).length);
      return e ? e.id : null;
    }""")
    assert eid, "no dai entry with harm and illegality"
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid)
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    info = card.evaluate("""c => [...c.querySelectorAll('.opened-sections .field-group')]
      .filter(g => g.offsetParent !== null && !g.parentElement.closest('.field-group'))
      .map(g => { const r = g.getBoundingClientRect();
        const l = (g.querySelector('.field-label, summary') || {}).textContent || '';
        return [g.classList.contains('opened-story') ? 'story' : l.trim().split('\\n')[0], Math.round(r.left), r.top]; })""")
    names = [i[0] for i in info]
    assert len({i[1] for i in info}) == 1, info
    assert [i[2] for i in info] == sorted(i[2] for i in info), info
    # F7: no Harm to card; the top block's Harms line carries it.
    assert "Harm to" not in names, names
    order = [n for n in names if n in ("story", "Possible illegality", "Sources")]
    assert order == ["story", "Possible illegality", "Sources"], names
    page.context.close()


# --- Phase 3 task 3: phone full screen and Back -------------------------------------

PHONE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 3,
         "is_mobile": True, "has_touch": True}


def _phone_tab(browser, site_url, **kw):
    return _open_tab(browser, site_url, **kw, **PHONE)


def _tap_card(page, nth=5):
    """Scroll the list down to card nth (0-based), tap its head, return it."""
    card = page.locator("#entries .entry-cardmode").nth(nth)
    card.scroll_into_view_if_needed()
    page.mouse.wheel(0, 120)
    page.wait_for_timeout(300)
    # Tap near the head's top-left (the date line), not its center: the
    # center can land on a "Who:" official link, which navigates to
    # #who/<name> instead of opening the card (side-batch-HW, 2026-12-05:
    # the copyright card sorted first and its center hit "Todd Blanche").
    card.locator(".card-head").click(position={"x": 8, "y": 8})
    page.wait_for_timeout(700)
    return card


def _full_screen_state(page):
    return page.evaluate("""() => {
      const c = document.querySelector('.entry-cardmode.card-fullscreen');
      const r = c && c.getBoundingClientRect();
      const back = c && c.querySelector(':scope > button.card-back');
      return {
        open: !!c,
        covers: !!r && r.top <= 0 && r.left <= 0 && r.right >= innerWidth && r.bottom >= innerHeight,
        back: !!back && back.offsetParent !== null && back.textContent.trim(),
        body: document.body.classList.contains('card-fullscreen-open'),
        inner: innerWidth,
        scroll: document.documentElement.scrollWidth,
        cardScroll: c ? c.scrollWidth - c.clientWidth : 0,
      };
    }""")


def test_phone_opens_full_screen(browser, site_url):
    page = _phone_tab(browser, site_url)
    _tap_card(page)
    st = _full_screen_state(page)
    assert st["open"] and st["covers"] and st["body"], st
    assert st["back"] == "← Back to list", st
    assert st["inner"] == 390 and st["scroll"] <= 390 and st["cardScroll"] <= 0, st
    # The back button has focus; the hidden card head does not show.
    assert page.evaluate("document.activeElement.classList.contains('card-back')")
    assert not page.locator(".card-fullscreen > .card-head").is_visible()
    assert page.evaluate("history.state && history.state.type") == "cardfull"
    page.context.close()


def test_back_button_returns_to_the_same_scroll(browser, site_url):
    page = _phone_tab(browser, site_url)
    card = page.locator("#entries .entry-cardmode").nth(5)
    card.scroll_into_view_if_needed()
    page.mouse.wheel(0, 120)
    page.wait_for_timeout(300)
    page.evaluate("document.getElementById('entries').dataset.marker = 'kept'")
    before = page.evaluate("scrollY")
    assert before > 0
    # Tap the head's top-left, as _tap_card does: the center can land on a
    # "Who:" line (2026-12-09, the sixth card's Who line after that day's publish).
    card.locator(".card-head").click(position={"x": 8, "y": 8})
    page.wait_for_timeout(700)
    assert _full_screen_state(page)["open"]
    page.locator(".card-fullscreen .card-back").click()
    page.wait_for_timeout(500)
    assert page.locator(".card-fullscreen").count() == 0
    assert not page.evaluate("document.body.classList.contains('card-fullscreen-open')")
    assert abs(page.evaluate("scrollY") - before) <= 2
    assert page.evaluate("document.getElementById('entries').dataset.marker") == "kept"
    assert "open" not in (card.get_attribute("class") or "")
    assert card.locator(".card-head .card-what").get_attribute("aria-expanded") == "false"
    assert page.evaluate("history.state && history.state.type") != "cardfull"
    page.context.close()


def test_browser_back_closes_full_screen(browser, site_url):
    page = _phone_tab(browser, site_url)
    page.evaluate("document.getElementById('entries').dataset.marker = 'kept'")
    before_url = page.url
    _tap_card(page)
    before = page.evaluate("JSON.parse(document.querySelector('.card-fullscreen').dataset.listScroll)")
    assert _full_screen_state(page)["open"]
    page.go_back()
    page.wait_for_timeout(500)
    assert page.locator(".card-fullscreen").count() == 0
    assert "cards=1" in page.url and page.url == before_url
    assert page.evaluate("typeof TRACKERS") == "object"
    assert page.evaluate("document.getElementById('entries').dataset.marker") == "kept"
    assert abs(page.evaluate("scrollY") - before) <= 2
    # Forward reopens the same entry full screen.
    page.go_forward()
    page.wait_for_timeout(900)
    assert _full_screen_state(page)["open"]
    page.context.close()


def _deep_link_page(browser, site_url):
    page = _phone_tab(browser, site_url)
    eid = page.evaluate("TRACKERS.govservices.data[8].id")
    page.context.close()
    context = browser.new_context(**PHONE)
    page = context.new_page()
    page.goto(site_url + "/index.html?cards=1#govservices/" + eid, wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page, eid


def test_deep_link_opens_full_screen_and_back_closes(browser, site_url):
    page, eid = _deep_link_page(browser, site_url)
    st = _full_screen_state(page)
    assert st["open"] and st["covers"], st
    assert page.locator(".card-fullscreen").get_attribute("data-entry-id") == eid
    page.locator(".card-fullscreen .card-back").click()
    page.wait_for_timeout(500)
    assert page.locator(".card-fullscreen").count() == 0
    assert page.locator("#entries .entry-cardmode").first.is_visible()
    # The list waits at the linked card.
    assert page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid).is_visible()
    page.context.close()


def test_deep_link_phone_back_stays_on_site(browser, site_url):
    page, eid = _deep_link_page(browser, site_url)
    assert _full_screen_state(page)["open"]
    page.go_back()
    page.wait_for_timeout(500)
    assert page.url.startswith(site_url) and "cards=1" in page.url
    assert page.locator(".card-fullscreen").count() == 0
    assert page.locator("#entries .entry-cardmode").first.is_visible()
    page.context.close()


def test_timeline_tap_scrolls_inside_full_screen(browser, site_url):
    page = _phone_tab(browser, site_url)
    page.evaluate("ensureFullEntries('govservices')")
    nth = page.evaluate("""() => [...document.querySelectorAll('#entries .entry-cardmode')].findIndex(c => {
      const e = TRACKERS.govservices.data.find(x => x.id === c.dataset.entryId);
      return e && (e.key_events || []).some(k => (k.sources || []).length);
    })""")
    if nth < 0:
        nth = 0
    _tap_card(page, nth)
    card = page.locator(".card-fullscreen")
    assert card.count() == 1
    link = card.locator(".key-event-link").first
    y = page.evaluate("scrollY")
    link.click()
    page.wait_for_timeout(1000)
    src = card.locator(".opened-sections details.field-toggle:has(.exhibit-list)").first
    assert src.evaluate("d => d.open") is True
    inside = page.evaluate("""() => [...document.querySelectorAll('.card-fullscreen li.source-flash')]
      .some(li => { const r = li.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })""")
    assert inside
    assert abs(page.evaluate("scrollY") - y) <= 1
    page.context.close()


def test_escape_closes_full_screen_without_a_stale_step(browser, site_url):
    page = _phone_tab(browser, site_url)
    _tap_card(page)
    assert _full_screen_state(page)["open"]
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    assert page.locator(".card-fullscreen").count() == 0
    assert page.evaluate("history.state && history.state.type") != "cardfull"
    page.context.close()


def test_desktop_stays_in_place(browser, site_url):
    page = _open_tab(browser, site_url)
    card = _open_first_card(page)
    assert "open" in (card.get_attribute("class") or "")
    assert page.locator(".card-fullscreen, .card-back").count() == 0
    assert not page.evaluate("document.body.classList.contains('card-fullscreen-open')")
    page.context.close()


def test_old_layout_phone_stays_in_place(browser, site_url):
    page = _phone_tab(browser, site_url, query="?cards=0")
    page.locator("#entries .entry .entry-head").first.click()
    page.wait_for_timeout(500)
    assert page.locator("#entries .entry.open").count() == 1
    assert page.locator(".card-fullscreen, .card-back").count() == 0
    page.context.close()


# --- Phase 3 task 3 review fix: a list re-render drops full screen -------------------

def _scrolls(page):
    page.evaluate("window.scrollTo(0, 0)")
    page.evaluate("window.scrollBy(0, 300)")
    page.wait_for_timeout(100)
    return page.evaluate("scrollY") > 0


def _assert_dropped(page):
    assert page.locator(".card-fullscreen, .card-back").count() == 0
    assert not page.evaluate("document.body.classList.contains('card-fullscreen-open')")
    # The pushed step is put back to the state under it, so Back isn't dead.
    assert page.evaluate("history.state && history.state.type") != "cardfull"
    assert _scrolls(page)


def test_group_mode_rerender_drops_full_screen(browser, site_url):
    # The guided tour's Cabinet-Level steps: open the first entry, then
    # "List by Individual" changes #group-mode, which calls renderEntries().
    page = _phone_tab(browser, site_url, key="prosecution")
    page.evaluate("openEntryCard(document.querySelector('#entries .entry'))")
    page.wait_for_timeout(600)
    assert _full_screen_state(page)["open"]
    page.evaluate("""() => { const g = document.getElementById('group-mode');
      g.value = 'individual'; g.dispatchEvent(new Event('change', {bubbles: true})); }""")
    page.wait_for_timeout(500)
    _assert_dropped(page)
    page.context.close()


def test_render_entries_drops_full_screen(browser, site_url):
    page = _phone_tab(browser, site_url)
    _tap_card(page)
    assert _full_screen_state(page)["open"]
    page.evaluate("renderEntries()")
    page.wait_for_timeout(300)
    _assert_dropped(page)
    # Back now leaves the dropped step for the page underneath, still on the site.
    page.go_back()
    page.wait_for_timeout(400)
    assert page.url.startswith(site_url) and "cards=1" in page.url
    assert page.locator(".card-fullscreen").count() == 0
    page.context.close()


# --- Phase 3 task 4: related-entry links add a history step -------------------------

# A Government Service Redirection entry whose story links (cause_references)
# to a Cabinet-Level Accountability entry.
RELATED_FROM = "cbp-mail-rule-personal-prescription-imports-2026"
RELATED_TO = "trump-mfn-drug-pricing-claims-2026"


def _open_related_source(page):
    """Open RELATED_FROM by tapping/clicking its head; return the card."""
    page.evaluate("ensureFullEntries('govservices')")
    page.wait_for_timeout(800)
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % RELATED_FROM)
    card.scroll_into_view_if_needed()
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    return card


def _click_related(page, card):
    link = card.locator('.related-entry-link[data-id="%s"]' % RELATED_TO).first
    # The link may sit in a folded section: open its folds first.
    link.evaluate("a => { for (let d = a.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }")
    link.click()
    page.wait_for_timeout(1000)


def _opened_ids(page):
    return page.evaluate("[...document.querySelectorAll('#entries .entry.open')].map(c => c.dataset.entryId)")


def test_back_from_a_related_link_returns_to_the_entry(browser, site_url):
    page = _open_tab(browser, site_url)
    card = _open_related_source(page)
    assert RELATED_FROM in _opened_ids(page)
    _click_related(page, card)
    assert page.evaluate("activeTracker") == "prosecution"
    assert RELATED_TO in _opened_ids(page)
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "govservices"
    assert RELATED_FROM in _opened_ids(page)
    assert "cards=1" in page.url and page.url.startswith(site_url)
    page.context.close()


def test_phone_back_from_a_related_link_reopens_the_entry_full_screen(browser, site_url):
    page = _phone_tab(browser, site_url)
    card = _open_related_source(page)
    assert _full_screen_state(page)["open"]
    _click_related(page, card)
    full = page.locator(".card-fullscreen")
    assert full.count() == 1 and full.get_attribute("data-entry-id") == RELATED_TO
    # One Back: the first entry, full screen again.
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "govservices"
    full = page.locator(".card-fullscreen")
    assert full.count() == 1 and full.get_attribute("data-entry-id") == RELATED_FROM
    assert _full_screen_state(page)["covers"]
    # Back again: the list, nothing full screen, still on the site.
    page.go_back()
    page.wait_for_timeout(800)
    assert page.locator(".card-fullscreen").count() == 0
    assert not page.evaluate("document.body.classList.contains('card-fullscreen-open')")
    assert page.url.startswith(site_url) and "cards=1" in page.url
    assert page.evaluate("activeTracker") == "govservices"
    assert page.locator("#entries .entry-cardmode").first.is_visible()
    page.context.close()


def test_related_link_without_the_flag_adds_no_step(browser, site_url):
    page = _open_tab(browser, site_url, query="?cards=0")
    page.evaluate("ensureFullEntries('govservices')")
    page.wait_for_timeout(800)
    n = page.evaluate("history.length")
    page.evaluate("openCardById('%s')" % RELATED_FROM)
    page.wait_for_timeout(800)
    link = page.locator('#entries .entry.open .related-entry-link[data-id="%s"]' % RELATED_TO).first
    link.evaluate("a => { for (let d = a.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; }")
    link.click()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.evaluate("history.length") == n
    page.context.close()


def test_phone_back_to_list_after_a_related_link_shows_its_list(browser, site_url):
    page = _phone_tab(browser, site_url)
    card = _open_related_source(page)
    _click_related(page, card)
    page.locator(".card-fullscreen .card-back").click()
    page.wait_for_timeout(600)
    # The button closes to the target's list, leaving no cardfull step.
    assert page.locator(".card-fullscreen").count() == 0
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.evaluate("history.state && history.state.type") == "entry"
    # Back then reopens the first entry full screen.
    page.go_back()
    page.wait_for_timeout(1000)
    full = page.locator(".card-fullscreen")
    assert full.count() == 1 and full.get_attribute("data-entry-id") == RELATED_FROM
    page.context.close()


# --- Phase 3 task 4 review fixes: search place, coverage tags --------------------

def test_back_from_a_related_link_restores_the_search(browser, site_url):
    page = _open_records(browser, site_url)
    _search(page, "Mail-Entry Rule")
    card = page.locator(_CURATED + ' .entry-cardmode[data-entry-id="%s"]' % RELATED_FROM)
    card.locator(".card-head").click()
    page.wait_for_timeout(1000)
    _click_related(page, card)
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.input_value("#global-search") == ""
    page.go_back()
    page.wait_for_timeout(1200)
    assert page.input_value("#global-search") == "Mail-Entry Rule"
    assert page.locator(_CURATED + ' .entry-cardmode[data-entry-id="%s"]' % RELATED_FROM).count() == 1
    page.context.close()


def test_coverage_tag_on_a_closed_card_backs_to_the_list(browser, site_url):
    page = _open_tab(browser, site_url, key="communitytopics")
    # The card's "Also in:" line link (Claim-checks cards, 2026-12-09).
    tag = page.locator("#entries .entry:not(.open) .card-also a.related-entry-link").first
    assert tag.count() == 1
    tag.click()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") != "communitytopics"
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "communitytopics"
    assert page.locator("#entries .entry.open").count() == 0
    page.context.close()


# --- Phase 3 final review fixes: fold titles, Back to list ----------------------

def _fold_summaries(page, n=12):
    """Open the first n cards of the current tab; return every fold title."""
    cards = page.locator("#entries .entry-cardmode")
    out = []
    for i in range(min(cards.count(), n)):
        c = cards.nth(i)
        c.locator("button.card-what").click()  # headline is the toggle; head center is now the Who line (a link)
        page.wait_for_timeout(250)
        out += c.evaluate("c => [...c.querySelectorAll('.opened-fold > summary')].map(s => s.textContent)")
    return out


@pytest.mark.parametrize("key,needle", [
    ("prosecution", "Anticipated Defense"),  # F20: Rebuttal is a sublabel, not in the title
    ("govservices", "Estimated impact"),
    ("deregulation", "Estimated impact"),
    ("dai", "Human toll"),
    ("trumpfamily", "Financial stake"),
])
def test_fold_titles_name_every_section(browser, site_url, key, needle):
    page = _open_tab(browser, site_url, key=key)
    page.evaluate(f"ensureFullEntries(TRACKERS['{key}'].trackerKey || TRACKERS['{key}'].kind)")
    page.wait_for_timeout(1000)
    sums = _fold_summaries(page)
    assert sums and all(s.strip() for s in sums), sums
    assert any(needle in s for s in sums), sums
    page.context.close()


def test_fold_title_keeps_real_parentheticals(browser, site_url):
    page = _open_tab(browser, site_url, key="trumpfamily")
    page.evaluate("ensureFullEntries('trumpfamily')")
    page.wait_for_timeout(1000)
    sums = _fold_summaries(page, 20)
    assert any("Legal context (not a finding)" in s for s in sums), sums
    # Inner labels still head their sections once the fold is open.
    inner = page.evaluate("""() => [...document.querySelectorAll('.opened-fold > .field-label')]
      .some(l => l.textContent.includes('Legal context'))""")
    assert inner
    page.context.close()


def test_double_tap_back_to_list_stays_on_the_site(browser, site_url):
    page = _phone_tab(browser, site_url)
    _tap_card(page)
    assert _full_screen_state(page)["open"]
    page.evaluate("() => { const b = document.querySelector('.card-fullscreen .card-back'); b.click(); b.click(); }")
    page.wait_for_timeout(1000)
    assert page.url.startswith(site_url) and "cards=1" in page.url
    assert page.locator(".card-fullscreen").count() == 0
    assert page.locator("#entries .entry-cardmode").first.is_visible()
    page.context.close()


def test_phone_back_after_back_to_list_and_retap_shows_the_list(browser, site_url):
    page = _phone_tab(browser, site_url)
    card = _open_related_source(page)
    _click_related(page, card)
    page.locator(".card-fullscreen .card-back").click()
    page.wait_for_timeout(600)
    assert page.locator(".card-fullscreen").count() == 0
    target = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % RELATED_TO)
    target.scroll_into_view_if_needed()
    target.locator(".card-head").click()
    page.wait_for_timeout(700)
    assert _full_screen_state(page)["open"]
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.locator(".card-fullscreen").count() == 0
    assert not page.evaluate("document.body.classList.contains('card-fullscreen-open')")
    assert page.evaluate("activeTracker") == "prosecution"
    assert target.get_attribute("class").split().count("open") == 0
    assert page.locator("#entries .entry-cardmode").first.is_visible()
    page.context.close()


# --- Phase 4 follow-ups F5-F10 (Joe's second phone check, 2026-12-03) ---------------

def test_opened_top_names_link_to_who_and_carry_institution(browser, site_url):
    page = _open_tab(browser, site_url, key="dai")
    page.evaluate("ensureFullEntries('dai')")
    page.wait_for_timeout(1000)
    eid = page.evaluate("""() => {
      const e = TRACKERS.dai.data.find(x => x.institution && (x.responsible || []).some(r => r.slug)
        && !(x.responsible || []).some(r => (r.display || '').toLowerCase() === x.institution.toLowerCase()));
      return e ? e[TRACKERS.dai.idField] : null; }""")
    assert eid, "no dai entry with a slugged name and a separate institution"
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid)
    card.scroll_into_view_if_needed()
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    line = card.locator(".opened-top .opened-who")
    assert line.inner_text().startswith("Who:")
    assert "—" in line.inner_text()
    # The Institution moved to the top line, so no Agencies card below.
    assert card.locator(".opened-sections .field-label", has_text="Agencies").count() == 0
    line.locator("a.who-link").first.click()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == "who"
    page.context.close()


def test_impact_own_fold_and_by_the_numbers(browser, site_url):
    page = _open_tab(browser, site_url, key="govservices")
    page.evaluate("ensureFullEntries('govservices')")
    page.wait_for_timeout(1000)
    eid = page.evaluate("""() => {
      const e = TRACKERS.govservices.data.find(x => x.estimated_impact && (x.estimated_impact.figures || []).length > 1);
      return e ? e[TRACKERS.govservices.idField] : null; }""")
    assert eid
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid)
    card.scroll_into_view_if_needed()
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    sums = card.evaluate("c => [...c.querySelectorAll('.opened-fold > summary')].map(s => s.textContent)")
    # F14: no Status fold; the timeline's last event is the current status.
    assert "Estimated impact" in sums and "Status" not in sums, sums
    assert "By the numbers" in sums, sums
    assert not any("Key figures" in s for s in sums), sums
    assert card.locator(".opened-sections .figure-group-label").count() == 0
    page.context.close()


def test_broader_pattern_not_bold(browser, site_url):
    # F15: <strong> from **markers** in a Broader Pattern box renders at normal weight.
    page = _open_tab(browser, site_url, key="govservices")
    page.evaluate("ensureFullEntries('govservices')")
    page.wait_for_timeout(1000)
    eid = page.evaluate("""() => { const e = TRACKERS.govservices.data.find(x => /\\*\\*/.test(x.cause || ''));
      return e ? e[TRACKERS.govservices.idField] : null; }""")
    assert eid, "no entry with bold in its cause"
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid)
    card.scroll_into_view_if_needed()
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    weights = card.evaluate("""c => [...c.querySelectorAll('.pattern-card strong')]
      .map(s => [getComputedStyle(s).fontWeight, getComputedStyle(s.parentElement).fontWeight])""")
    assert weights, "no strong inside the pattern card"
    assert all(w == p for w, p in weights), weights
    page.context.close()


def test_phone_status_key_uses_full_names(browser, site_url):
    # F16, now without the fold-out key (2026-12-06): on the portrait phone the
    # stage dropdown names stages in short form with their meanings, and the
    # page still fits the screen. No key box or link remains.
    page = _phone_tab(browser, site_url)
    assert page.locator(".status-key-toggle").count() == 0
    assert not page.locator("#status-key-tab").is_visible()
    names = page.evaluate("""() => [...document.querySelectorAll('#status-filter option')]
      .map(o => o.textContent)""")
    assert names[1].startswith("Reversed: undone or withdrawn ("), names
    assert names[2].startswith("Court ruled: a decision on the merits ("), names
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.context.close()


def test_by_the_numbers_two_columns_metric_bold(browser, site_url):
    # F17: metric (bold) on the left, value + source on the right, one row per figure.
    page = _phone_tab(browser, site_url)
    page.evaluate("ensureFullEntries('govservices')")
    page.wait_for_timeout(1000)
    eid = page.evaluate("""() => { const e = TRACKERS.govservices.data.find(x => x.estimated_impact
        && (x.estimated_impact.figures || []).length > 2); return e && e.id; }""")
    card = page.locator('#entries .entry-cardmode[data-entry-id="%s"]' % eid)
    card.scroll_into_view_if_needed()
    card.locator(".card-head").click()
    page.wait_for_timeout(800)
    fold = card.locator(".opened-fold", has=page.locator("summary", has_text="By the numbers")).first
    fold.locator("summary").click()
    page.wait_for_timeout(300)
    rows = fold.evaluate("""f => [...f.querySelectorAll('.numbers-row')].map(r => {
      const dt = r.querySelector('dt').getBoundingClientRect(), dd = r.querySelector('dd').getBoundingClientRect();
      return [dt.right <= dd.left + 0.5, Math.abs(dt.top - dd.top) < 2,
              Number(getComputedStyle(r.querySelector('dt')).fontWeight) >= 700]; })""")
    assert len(rows) > 2 and all(all(r) for r in rows), rows
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.context.close()



def test_anticipated_defense_own_fold(browser, site_url):
    # F20: CLA's Anticipated Defense (with TAP's Rebuttal) is its own fold;
    # Broader Pattern's fold names only itself.
    page = _open_tab(browser, site_url, key="prosecution")
    page.evaluate("ensureFullEntries('prosecution')")
    page.wait_for_timeout(1000)
    card = _open_first_card(page)
    sums = card.evaluate("c => [...c.querySelectorAll('.opened-fold > summary')].map(s => s.textContent)")
    assert "Broader Pattern" in sums and "Anticipated Defense" in sums, sums
    assert not any("Rebuttal" in s for s in sums), sums
    page.context.close()


def test_confidence_note_shows_nothing_when_closed(browser, site_url):
    # F19: a closed Confidence note shows only its title; the summary is inside.
    page = _open_tab(browser, site_url, key="govservices")
    card = _open_first_card(page)
    info = card.evaluate("""c => { const d = [...c.querySelectorAll('details.field-toggle')]
        .find(x => /Confidence note/.test(x.querySelector('summary').textContent));
      const next = d.nextElementSibling;
      return [d.open, !!(next && next.classList.contains('field-summary')), !!d.querySelector('.field-summary')]; }""")
    assert info == [False, False, True], info
    page.context.close()


# --- Final review fixes (desktop 46rem column) ------------------------------

def test_records_without_the_flag_keeps_full_width(browser, site_url):
    page = _open_records(browser, site_url, query="?cards=0")
    got = page.evaluate("""() => ({
      w: document.querySelector('#headlines-view').getBoundingClientRect().width,
      cap: parseFloat(getComputedStyle(document.documentElement).fontSize) * 46 })""")
    assert got["w"] > got["cap"] * 1.5, got
    page.context.close()


def test_search_group_headings_line_up_with_cards(browser, site_url):
    page = _open_records(browser, site_url)
    _search(page, "Noem")
    got = page.evaluate("""() => {
      const card = document.querySelector('""" + _CURATED + """ .entry-cardmode').getBoundingClientRect();
      const h = document.querySelector('""" + _CURATED + """ .search-group-heading').getBoundingClientRect();
      return { card: card.left, head: h.left, headRight: h.right, cardRight: card.right };
    }""")
    assert abs(got["head"] - got["card"]) <= 2 and got["headRight"] <= got["cardRight"] + 2, got
    page.context.close()


def test_opened_card_shows_each_line_once(browser, site_url):
    page = _open_tab(browser, site_url)
    card = page.locator("#entries .entry-cardmode").first
    card.locator("button.card-what").click()
    page.wait_for_timeout(400)
    counts = card.evaluate("""c => {
      const out = {};
      for (const label of ['Who:', 'Harms:', 'At issue:', 'Status:']) {
        const inTop = [...c.querySelectorAll('.opened-top b')].some(b => b.textContent.trim() === label);
        if (!inTop) continue;
        out[label] = [...c.querySelectorAll('b')]
          .filter(b => b.textContent.trim() === label && b.offsetWidth > 0).length;
      }
      return out;
    }""")
    assert counts and all(n == 1 for n in counts.values()), counts
    card.locator("button.card-what").click()
    page.wait_for_timeout(300)
    assert card.locator(".card-head .card-resp").is_visible()
    page.context.close()
