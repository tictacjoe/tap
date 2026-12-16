"""Possible Illegality view (Task 8, 2026-11-19): the dropdown option, the
#illegality address, the filter/sort/search controls, row click-through to
the entry's home tracker (moved ids included) and Back to the view.

data/illegality.json is written by publish.py and is not committed here, so
each test serves a fixture file through page.route(). The fixture rows point
at REAL published entries (read from data/*.json below), so the join in
buildIllegalityRows() runs against the same data the live page loads.

Server/browser fixtures copied from test_moved_redirect_browser.py; skips
without Playwright/Chromium.
"""

import functools
import http.server
import json
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

# loadAllData() reports failed loads in a .regex-error banner it prepends to
# <main> (the static #regex-error element is the search box's, not this one).
LOAD_ERROR_BANNER = "main > .regex-error:not(#regex-error)"


def _first(name):
    """The first published entry of one data file (real ids, real glance)."""
    return json.loads((SITE_DIR / "data" / name).read_text(encoding="utf-8"))[0]


# Three real entries from three trackers. Their published status_stage values
# give the default (status) order; the law names below give a different
# order under the Law sort, so a sort change is visible.
PROS = _first("prosecution.json")
DEREG = _first("deregulation.json")
GSR = _first("government-services.json")

LAWS = {
    "apa": {"name": "Administrative Procedure Act", "label": "civil"},
    "bribery": {"name": "Bribery", "cite": "18 U.S.C. 201", "label": "criminal"},
    "ica": {"name": "Impoundment Control Act", "label": "civil"},
}


def _violation(law, who, why):
    return {"law": law, "who": who, "why": why}


SMALL = {
    "version": 1,
    "laws": LAWS,
    "entries": {
        PROS["id"]: [_violation("apa", "Fixture Agency", "Prosecution fixture reason.")],
        DEREG["id"]: [_violation("ica", "Fixture Office", "Searchable zebra reason (site search matches whole words).")],
        GSR["id"]: [_violation("bribery", "Fixture Official", "Criminal fixture reason.")],
    },
    "progress": {"screened": 7, "total": 900},
}


def _fulfill(body):
    # One-argument handler (see test_mobile_overflow.py's note on why).
    return lambda route: route.fulfill(body=json.dumps(body), content_type="application/json")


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


def _goto(browser, site_url, fragment="", data=SMALL, viewport=None, query="?cards=0"):
    """Open the page with `data` served as data/illegality.json (None = 404).
    Collects uncaught page errors AND console errors."""
    if viewport:  # phone: real mobile emulation, as in test_mobile_overflow.py
        ctx = browser.new_context(viewport=viewport, device_scale_factor=3, is_mobile=True, has_touch=True)
    else:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.set_default_timeout(5000)  # fail fast instead of Playwright's 30s
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    if data is None:
        page.route("**/data/illegality.json", lambda route: route.fulfill(status=404, body=""))
    else:
        page.route("**/data/illegality.json", _fulfill(data))
    page.goto(f"{site_url}/index.html{query}" + (f"#{fragment}" if fragment else ""), wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page, errors


# #tabs is visually hidden on the first (Records) screen, so choose a view
# the way test_mobile_overflow.py does: set the value, fire "change".
_SELECT_VIEW = """(value) => {
    const select = document.getElementById('tabs');
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
}"""


def _select_view(page, value):
    page.evaluate(_SELECT_VIEW, value)
    page.wait_for_timeout(200)


def _open_view(page):
    _select_view(page, "illegality")


def _sort_by_header(page, key):
    """Desktop sort: click the column-header button (one-liner rows,
    2026-11-19). The full #ill-sort dropdown is shown only at phone width,
    but stays in sync, so its value is still checked below."""
    page.locator(f'.ill-sort-btn[data-sort="{key}"]').click()
    page.wait_for_timeout(200)


def _row_ids(page):
    return page.eval_on_selector_all(".ill-entry-link", "els => els.map(a => a.dataset.id)")


def test_option_precedes_harms_and_shows_rows(browser, site_url):
    page, errors = _goto(browser, site_url)
    values = page.eval_on_selector_all("#tabs option", "os => os.map(o => o.value)")
    texts = page.eval_on_selector_all("#tabs option", "os => os.map(o => o.textContent)")
    i = values.index("illegality")
    assert values[i + 1] == "harms"  # listed first, just above Harms (2026-12-06)
    assert texts[i] == "Possible illegality (all trackers)"
    _open_view(page)
    assert page.evaluate("activeTracker") == "illegality"
    assert page.evaluate("location.hash") == "#illegality"
    assert page.locator(".ill-title").inner_text() == "Possible illegality (all trackers)"
    assert "Reviewed so far: 7 of 900 entries" in page.locator(".ill-progress").inner_text()
    assert page.locator(".ill-counts").inner_text().startswith("3 entries")
    assert "with no formal challenge yet" in page.locator(".ill-counts").inner_text()
    # Default (status) order: Unchallenged first, Reversed or withdrawn last.
    assert _row_ids(page) == [DEREG["id"], PROS["id"], GSR["id"]]
    # The tracker's own controls bar and count are hidden, like Harms.
    assert page.locator("#tab-controls").is_hidden()
    assert errors == []


def test_hash_on_load_opens_view(browser, site_url):
    page, errors = _goto(browser, site_url, "illegality")
    assert page.evaluate("activeTracker") == "illegality"
    assert page.evaluate("location.hash") == "#illegality"
    assert page.locator(".ill-entry-link").count() == 3
    assert page.locator("#tabs").input_value() == "illegality"
    assert errors == []


def test_leaving_view_clears_hash(browser, site_url):
    page, errors = _goto(browser, site_url, "illegality")
    _select_view(page, "harms")
    assert page.evaluate("location.hash") == "#harms"
    _select_view(page, "prosecution")
    assert page.evaluate("location.hash") == ""
    assert errors == []


def test_sort_by_law_reorders(browser, site_url):
    page, errors = _goto(browser, site_url)
    _open_view(page)
    _sort_by_header(page, "law")
    # Administrative Procedure Act, Bribery, Impoundment Control Act.
    assert _row_ids(page) == [PROS["id"], GSR["id"], DEREG["id"]]
    assert page.locator('.ill-sort-btn[data-sort="law"]').get_attribute("aria-pressed") == "true"
    assert page.locator("#ill-sort").input_value() == "law"
    assert errors == []


def test_label_filter_criminal(browser, site_url):
    page, errors = _goto(browser, site_url)
    _open_view(page)
    page.select_option("#ill-label", "criminal")
    assert _row_ids(page) == [GSR["id"]]
    # Header counts describe everything listed, not the filtered subset.
    assert page.locator(".ill-counts").inner_text().startswith("3 entries")
    page.select_option("#ill-tracker", "deregulation")
    assert page.locator(".ill-empty").inner_text() == "No entries match."
    assert errors == []


def test_search_filters_and_keeps_focus(browser, site_url):
    page, errors = _goto(browser, site_url)
    _open_view(page)
    page.click("#ill-search")
    page.keyboard.type("zebra", delay=20)
    assert _row_ids(page) == [DEREG["id"]]
    # Typing kept going into the same box: focus and caret survived re-renders.
    assert page.evaluate("document.activeElement.id") == "ill-search"
    assert page.locator("#ill-search").input_value() == "zebra"
    assert page.evaluate("document.getElementById('ill-search').selectionStart") == 5
    page.keyboard.press("Backspace")
    page.keyboard.type("x", delay=20)
    assert page.locator("#ill-search").input_value() == "zebrx"
    assert page.locator(".ill-empty").inner_text() == "No entries match."
    assert errors == []


def test_row_click_opens_entry_in_home_tracker(browser, site_url):
    page, errors = _goto(browser, site_url)
    _open_view(page)
    page.locator(f'.ill-entry-link[data-id="{PROS["id"]}"]').click()
    page.wait_for_timeout(300)
    assert page.evaluate("activeTracker") == "prosecution"
    assert page.locator(f'.entry.open[data-entry-id="{PROS["id"]}"]').count() == 1
    assert errors == []


def test_moved_id_lands_on_new_tracker(browser, site_url):
    moved = {"version": 1, "laws": LAWS, "entries": {"moved-fx": [_violation("bribery", "W", "Why.")]},
             "progress": {"screened": 1, "total": 1}}
    page, errors = _goto(browser, site_url, data=moved)
    # Same in-page fixture as test_moved_redirect_browser.py's _setup().
    page.evaluate("""() => {
      const fx = mapTrumpFamilyEntry({id: "moved-fx", title: "Fixture", category: "crypto",
        family_members: ["Eric Trump"], business_entity: {name: "World Liberty Financial"},
        government_nexus: {action: "a", official: {name: "Steve Witkoff", role: "Envoy"}},
        financial_stake: {summary: "s", figures: [], caveat: "c"}, status: "Ongoing", sources: [],
        glance: {what: "Moved fixture"}});
      TRACKERS.trumpfamily.hidden = false;
      TRACKERS.trumpfamily.data = [fx];
      MOVED_IDS = {"moved-fx": {from: "prosecution", to: "trumpfamily", date: "2026-10-20"}};
    }""")
    _open_view(page)
    page.locator('.ill-entry-link[data-id="moved-fx"]').click()
    page.wait_for_timeout(300)
    assert page.evaluate("activeTracker") == "trumpfamily"
    assert page.locator('.entry.open[data-entry-id="moved-fx"]').count() == 1
    assert errors == []


def test_back_returns_to_view_at_same_scroll(browser, site_url):
    # 60 real CLA entries so the list is tall enough to scroll.
    pros = json.loads((SITE_DIR / "data" / "prosecution.json").read_text(encoding="utf-8"))[:60]
    big = {"version": 1, "laws": LAWS,
           "entries": {e["id"]: [_violation("apa", "Who " + e["id"], "Why.")] for e in pros},
           "progress": {"screened": 60, "total": 60}}
    page, errors = _goto(browser, site_url, data=big)
    _open_view(page)
    _sort_by_header(page, "law")
    page.evaluate("window.scrollTo(0, 1500)")
    page.wait_for_timeout(200)
    y = page.evaluate("window.scrollY")
    assert y > 1000
    link = page.locator(".ill-entry-link").nth(30)
    link.scroll_into_view_if_needed()
    y = page.evaluate("window.scrollY")
    link.click()
    page.wait_for_timeout(500)
    assert page.evaluate("activeTracker") == "prosecution"
    page.go_back()
    page.wait_for_timeout(500)
    assert page.evaluate("activeTracker") == "illegality"
    assert page.evaluate("location.hash") == "#illegality"
    assert abs(page.evaluate("window.scrollY") - y) <= 2
    # Control choices survive the round trip (module-level illegalityState).
    assert page.locator("#ill-sort").input_value() == "law"
    assert errors == []


def test_missing_file_is_harmless(browser, site_url):
    page, errors = _goto(browser, site_url, data=None)
    assert page.evaluate("JSON.stringify(ILLEGALITY_DATA)") == json.dumps(
        {"version": 1, "laws": {}, "entries": {}, "progress": {"screened": 0, "total": 0}}, separators=(",", ":"))
    assert page.locator(LOAD_ERROR_BANNER).count() == 0
    _open_view(page)
    assert page.locator(".ill-empty").inner_text() == "None listed yet."
    # The 404 itself logs a console resource error; only page errors count here.
    assert [e for e in errors if "404" not in e and "Failed to load resource" not in e] == []


def test_fits_phone_width(browser, site_url):
    page, errors = _goto(browser, site_url, data=SMALL, viewport={"width": 390, "height": 844})
    _open_view(page)
    widths = page.evaluate("[window.innerWidth, document.documentElement.scrollWidth]")
    assert widths == [390, 390]
    assert errors == []


def test_typing_keeps_the_same_search_box(browser, site_url):
    # Review fix: the search box must never be replaced while typing (a
    # replaced box loses the phone keyboard on iOS and breaks Android
    # predictive text). A marker property set before typing must still be on
    # the box in the DOM, and that box must still have focus.
    page, errors = _goto(browser, site_url)
    _open_view(page)
    page.click("#ill-search")
    page.evaluate("document.getElementById('ill-search').__marker = 'same-box'")
    page.keyboard.type("zebra", delay=20)
    assert _row_ids(page) == [DEREG["id"]]
    assert page.evaluate("document.getElementById('ill-search').__marker") == "same-box"
    assert page.evaluate("document.activeElement.__marker") == "same-box"
    assert errors == []


def test_select_change_keeps_focus_on_the_select(browser, site_url):
    # #ill-sort is the phone sort dropdown (one-liner rows, 2026-11-19).
    page, errors = _goto(browser, site_url, viewport={"width": 390, "height": 844})
    _open_view(page)
    page.evaluate("document.getElementById('ill-sort').__marker = 'same-select'")
    page.focus("#ill-sort")
    page.select_option("#ill-sort", "law")
    assert _row_ids(page) == [PROS["id"], GSR["id"], DEREG["id"]]
    assert page.evaluate("document.activeElement.id") == "ill-sort"
    assert page.evaluate("document.activeElement.__marker") == "same-select"
    assert errors == []


def test_wrongly_typed_fields_fall_back_to_empty(browser, site_url):
    # Only top-level fields of the right type are taken from the file.
    bad = {"version": 1, "laws": LAWS, "entries": ["not", "an", "object"],
           "progress": {"screened": "7", "total": 900}}
    page, errors = _goto(browser, site_url, data=bad)
    data = page.evaluate("ILLEGALITY_DATA")
    assert data["entries"] == {}
    assert data["progress"] == {"screened": 0, "total": 0}
    assert data["laws"] == LAWS
    assert page.locator(LOAD_ERROR_BANNER).count() == 0
    assert errors == []


# --- Cards mode (?cards=1, 2026-12-03; spec tap-data/docs/superpowers/specs/
# 2026-12-03-harms-illegality-cards-design.md): tracker-style cards, no column
# header, the one Sort dropdown at every width, 46rem desktop column.

_CARDS = "?cards=1"
_CAP = "parseFloat(getComputedStyle(document.documentElement).fontSize) * 46 + 1"


def _open_cards_view(page):
    """Cards mode has no visible #tabs: open the view through the tracker menu."""
    page.click("#more-menu-btn")
    page.click('#more-menu .tracker-menu-opt[data-value="illegality"]')
    page.wait_for_selector(".ill-view")


_ISORT = ".ill-view .ill-controls .card-sort-select"


def _press_sort(page, key, direction):
    """Cards mode: pick a sort in the Sort dropdown (Status, Updated, Label, Tracker, Who)."""
    page.select_option(_ISORT, f"{key}:{direction}")
    page.wait_for_timeout(200)


def test_cards_mode_shows_cards_and_sort_dropdown(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    assert page.locator(".ill-card").count() == 3
    assert page.locator(".ill-head").count() == 0
    # Every card's Law value is highlighted (Joe 2026-12-06).
    assert page.locator(".ill-card .card-line mark.card-hl").count() == 3
    bg = page.evaluate("getComputedStyle(document.querySelector('.ill-card mark.card-hl')).backgroundColor")
    assert bg not in ("", "rgba(0, 0, 0, 0)", "transparent"), bg
    # One Sort dropdown, last in the controls row (2026-12-06); Status descending at first.
    assert page.locator("#ill-sort").count() == 0
    assert page.locator("#ill-sort-more").count() == 0
    assert page.locator("#ill-reverse").count() == 0
    values = page.eval_on_selector_all(_ISORT + " option", "os => os.map(o => o.value)")
    assert [v.split(":")[0] for v in values[::2]] == ["status", "updated", "label", "tracker", "who"]
    assert page.input_value(_ISORT) == "status:desc"
    # Dropdown polish (2026-12-07): the sort dropdown sits in its labeled .dd-sort field.
    assert page.evaluate("(() => { const l = document.querySelector('.ill-controls').lastElementChild; return l.classList.contains('dd-sort') && !!l.querySelector('.card-sort-select'); })()")
    got = page.evaluate("""() => {
      const cap = """ + _CAP + """;
      const box = document.querySelector('#entries');
      const cs = getComputedStyle(box), r = box.getBoundingClientRect();
      const mid = r.left + parseFloat(cs.paddingLeft) + (r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)) / 2;
      const v = document.querySelector('#entries .ill-view').getBoundingClientRect();
      return { cap, w: v.width, off: Math.abs(v.left + v.width / 2 - mid) };
    }""")
    assert got["w"] <= got["cap"], got
    assert got["off"] <= 2, got
    assert errors == []


def test_cards_mode_sort_dropdown_reorders(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    # Status descending is today's order: No formal challenge yet first.
    assert _row_ids(page) == [DEREG["id"], PROS["id"], GSR["id"]]
    _press_sort(page, "status", "asc")  # the other direction reverses
    assert page.input_value(_ISORT) == "status:asc"
    assert _row_ids(page) == [GSR["id"], PROS["id"], DEREG["id"]]
    _press_sort(page, "tracker", "asc")
    assert page.input_value(_ISORT) == "tracker:asc"
    assert errors == []


def test_cards_mode_sort_survives_back(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    _press_sort(page, "updated", "desc")
    page.locator(f'.ill-card .card-what[data-id="{PROS["id"]}"]').click()
    page.wait_for_timeout(300)
    page.go_back()
    page.wait_for_timeout(500)
    assert page.evaluate("activeTracker") == "illegality"
    assert page.input_value(_ISORT) == "updated:desc"
    assert errors == []


def test_cards_mode_zero_count_option_stays_selectable(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    texts = page.eval_on_selector_all("#ill-label option", "os => os.map(o => o.textContent)")
    assert texts == ["All (3)", "Criminal: can be prosecuted (1)", "Civil: court order, not prosecution (2)"]
    # Law = Bribery (the only criminal one): the Civil label now counts 0,
    # stays listed, and is greyed out (dropdown polish 2026-12-07).
    page.select_option("#ill-law", "bribery")
    page.wait_for_timeout(200)
    texts = page.eval_on_selector_all("#ill-label option", "os => os.map(o => o.textContent)")
    assert texts[1] == "Criminal: can be prosecuted (1)"
    assert texts[2] == "Civil: court order, not prosecution (0)"
    assert page.locator('#ill-label option[value="civil"]').is_disabled()
    # Picked first, then narrowed to 0 by the search: the pick stays enabled and selected.
    page.select_option("#ill-law", "")
    page.select_option("#ill-label", "civil")
    page.fill("#global-search", "Criminal fixture reason")  # one search box (2026-12-07)
    page.wait_for_timeout(400)
    assert page.eval_on_selector_all("#ill-label option", "os => os.map(o => o.textContent)")[2] == "Civil: court order, not prosecution (0)"
    assert not page.locator('#ill-label option[value="civil"]').is_disabled()
    assert page.locator(".ill-empty").inner_text() == "No entries match."
    assert page.locator("#ill-label").input_value() == "civil"
    assert errors == []


def test_cards_mode_toggle_survives_rerender(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    card = f'.ill-card:has(.ill-entry-link[data-id="{DEREG["id"]}"])'
    page.locator(f"{card} .ill-toggle-card").click()
    assert page.locator(f"{card} .ill-toggle-card").inner_text() == "\u25BE Hide laws"
    assert page.locator(f"{card} .ill-details").is_visible()
    page.click("#global-search")  # one search box (2026-12-07)
    page.keyboard.type("zebra", delay=20)
    for _ in range(5):
        page.keyboard.press("Backspace")
    page.wait_for_timeout(200)
    assert page.locator(".ill-card").count() == 3
    assert page.locator(f"{card} .ill-toggle-card").inner_text() == "\u25BE Hide laws"
    assert page.locator(f"{card} .ill-details").is_visible()
    page.locator(f"{card} .ill-toggle-card").click()
    assert page.locator(f"{card} .ill-toggle-card").inner_text() == "\u25B8 Show laws"
    assert page.locator(f"{card} .ill-details").is_hidden()
    assert errors == []


def test_cards_mode_headline_opens_entry(browser, site_url):
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    page.locator(f'.ill-card .card-what[data-id="{PROS["id"]}"]').click()
    page.wait_for_timeout(300)
    assert page.evaluate("activeTracker") == "prosecution"
    assert errors == []


def test_cards_mode_fits_phone(browser, site_url):
    page, errors = _goto(browser, site_url, viewport={"width": 360, "height": 780}, query=_CARDS)
    _open_cards_view(page)
    assert page.locator(".ill-card").count() == 3
    assert page.evaluate("[window.innerWidth, document.documentElement.scrollWidth]") == [360, 360]
    assert errors == []


# WCAG AA contrast (4.5:1) of a text element against the page paper.
_CONTRAST = """(sel) => {
  const lum = c => { const [r, g, b] = c.match(/\\d+/g).slice(0, 3).map(Number).map(v => {
    v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const fg = lum(getComputedStyle(document.querySelector(sel)).color);
  const bg = lum(getComputedStyle(document.querySelector('.ill-card')).backgroundColor);
  return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
}"""


def test_cards_mode_small_text_meets_contrast(browser, site_url):
    two = json.loads(json.dumps(SMALL))
    two["entries"][PROS["id"]].append(_violation("bribery", "Other Agency", "Second law."))
    page, errors = _goto(browser, site_url, data=two, query=_CARDS)
    _open_cards_view(page)
    assert page.evaluate(_CONTRAST, ".ill-more") >= 4.5
    assert page.evaluate(_CONTRAST, ".ill-toggle-card") >= 4.5
    assert errors == []


def test_cards_mode_hover_keeps_border(browser, site_url):
    # Like Harms and tracker cards: hovering a card leaves its outline alone.
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    card = page.locator(".ill-card").first
    before = card.evaluate("c => getComputedStyle(c).borderTopColor")
    card.locator(".card-line").first.hover()
    page.wait_for_timeout(100)
    assert card.evaluate("c => getComputedStyle(c).borderTopColor") == before
    assert errors == []


# Label key (Joe 2026-12-06): explains Criminal vs Civil/constitutional,
# laid out as the Harms certainty key's two-column grid, in both layouts.
_KEY = """() => {
  const k = document.querySelector('.ill-view .ill-key');
  if (!k) return null;
  return { display: getComputedStyle(k).display, dts: [...k.querySelectorAll('dt')].map(d => d.textContent),
           visible: k.getBoundingClientRect().height > 0 };
}"""


def test_label_key_shows_in_old_layout(browser, site_url):
    page, errors = _goto(browser, site_url, query="?cards=0")
    _open_view(page)
    got = page.evaluate(_KEY)
    assert got == {"display": "grid", "dts": ["Criminal", "Civil/constitutional", "Either"], "visible": True}, got
    assert errors == []


def test_cards_mode_has_no_key_box(browser, site_url):
    # The Either caveat moved into the .ill-note line.
    page, errors = _goto(browser, site_url, query=_CARDS)
    _open_cards_view(page)
    assert page.evaluate(_KEY) is None
    assert "describes the law, not the case" in page.locator(".ill-note").inner_text()
    assert errors == []


# Short law names (2026-12-06): a law's "short" labels the Law dropdown so a
# long name fits a phone; the card keeps the full name.
def test_cards_mode_law_dropdown_uses_short_name(browser, site_url):
    laws = {k: dict(v) for k, v in LAWS.items()}
    laws["apa"]["short"] = "APA"
    page, errors = _goto(browser, site_url, data=dict(SMALL, laws=laws), query=_CARDS)
    _open_cards_view(page)
    texts = page.eval_on_selector_all("#ill-law option", "os => os.map(o => o.textContent)")
    assert "APA (1)" in texts
    assert not any(t.startswith("Administrative Procedure Act") for t in texts)
    assert "Administrative Procedure Act" in page.locator(".ill-card").all_inner_texts().__str__()
    assert errors == []
    page.context.close()
