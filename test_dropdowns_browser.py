"""Dropdown consistency in the cards layout (spec tap-data/docs/superpowers/
specs/2026-12-06-dropdown-consistency). Where-it-stands options, faceted
counts and category wording. Fixtures copied from test_cards_default_browser.py;
skips without Playwright/Chromium."""

import json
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


def _open(browser, site_url, url_tail, **ctx):
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 900}}))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html" + url_tail, wait_until="networkidle")
    return page, errors


def _has_class(page, name):
    return page.evaluate(f"document.documentElement.classList.contains('{name}')")


STAGE_ROWS = [
    "All stages",
    "Reversed: undone or withdrawn",
    "Court ruled: a decision on the merits",
    "In court: lawsuit or appeal pending",
    "Finding issued: a watchdog has reported",
    "Under investigation: no finding yet",
    "No formal challenge yet",
]

_OPTS = "sel => [...document.querySelector(sel).options].map(o => o.textContent)"


def _count(text):
    return int(text.rsplit("(", 1)[1].rstrip(")"))


def _tracker(browser, site_url, key, tail="", **ctx):
    page, errors = _open(browser, site_url, tail, **ctx)
    page.evaluate(f"switchToTracker('{key}')")
    page.wait_for_selector("#entries .entry-cardmode")
    return page, errors


def _total(page):
    # "N entries" / "N of M entries": the leading number is what is shown.
    return int(page.locator("#count").inner_text().split()[0])


def test_tracker_status_options(browser, site_url):
    page, errors = _tracker(browser, site_url, "dai")
    texts = page.evaluate(_OPTS, "#status-filter")
    assert [t.rsplit(" (", 1)[0] for t in texts] == STAGE_ROWS
    assert all(t.endswith(")") for t in texts)
    assert _count(texts[0]) == _total(page)
    assert errors == []
    page.context.close()


def test_status_counts_are_faceted(browser, site_url):
    page, errors = _tracker(browser, site_url, "dai")
    cats = page.evaluate("() => [...document.querySelector('#filter').options].map(o => [o.value, o.textContent])")
    value = next(v for v, t in cats if v and _count(t) > 0)
    page.select_option("#filter", value)
    texts = page.evaluate(_OPTS, "#status-filter")
    assert _count(texts[0]) == _total(page)
    stage_values = page.evaluate("() => [...document.querySelector('#status-filter').options].map(o => o.value)")
    for stage, text in list(zip(stage_values, texts))[1:]:
        page.select_option("#status-filter", stage)
        shown = 0 if page.locator("#entries .entry-cardmode").count() == 0 else _total(page)
        assert shown == _count(text), (stage, text, shown)
        assert page.input_value("#status-filter") == stage  # the pick never disappears
    assert errors == []
    page.context.close()


def test_category_options_wording(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    texts = page.evaluate(_OPTS, "#filter")
    assert texts[0].startswith("All domains (") and texts[0].endswith(")")
    assert all("_" not in t for t in texts), texts
    assert all(t.endswith(")") for t in texts)
    assert errors == []
    page.context.close()


def test_cla_where_it_stands(browser, site_url):
    page, errors = _tracker(browser, site_url, "prosecution")
    texts = page.evaluate(_OPTS, "#filter")
    assert texts[0].startswith("All stages (") and texts[0].endswith(")")
    assert page.get_attribute("#filter", "aria-label") == "Filter by where it stands"
    assert not any(t.startswith("all ") for t in texts)
    assert _count(texts[0]) == _total(page)
    assert errors == []
    page.context.close()


def test_records_status_options(browser, site_url):
    page, errors = _open(browser, site_url, "")
    page.evaluate("showAllTrackers()")
    page.wait_for_selector("#headlines-view .entry-cardmode")
    texts = page.evaluate(_OPTS, "#headlines-status-filter")
    assert [t.rsplit(" (", 1)[0] for t in texts] == STAGE_ROWS
    page.select_option("#headlines-status-filter", index=2)
    assert page.evaluate(_OPTS, "#headlines-status-filter")[2] == texts[2]  # same counts, same pick
    assert errors == []
    page.context.close()


def test_who_status_button_titles(browser, site_url):
    page, errors = _open(browser, site_url, "#who/kristi-noem")
    page.wait_for_selector(".who-status-btn")
    titles = {
        b.get_attribute("data-stage"): b.get_attribute("title")
        for b in page.locator(".who-status-btn").all()
    }
    by_stage = {
        "Reversed or withdrawn": STAGE_ROWS[1], "Court ruled": STAGE_ROWS[2], "In court": STAGE_ROWS[3],
        "Finding issued": STAGE_ROWS[4], "Under investigation": STAGE_ROWS[5], "Unchallenged": STAGE_ROWS[6],
    }
    stages = [s for s in titles if s]
    assert stages
    for stage in stages:
        assert titles[stage] == by_stage[stage]
    assert errors == []
    page.context.close()


def test_old_layout_status_unchanged(browser, site_url):
    page, errors = _open(browser, site_url, "?cards=0")
    page.evaluate("switchToTracker('dai')")
    page.wait_for_timeout(800)
    assert page.evaluate(_OPTS, "#status-filter")[0] == "Where it stands: all"
    assert errors == []
    page.context.close()


# ---- Task 6: Reporting feed and User Topics sort buttons, option counts ----

def _reporting_feed(browser, site_url, tail="?cards=1"):
    page, errors = _open(browser, site_url, tail)
    page.click("#tracker-menu-btn")
    page.click('.tracker-menu-opt[data-value="tracker"]')
    page.wait_for_function("reportingLoaded", timeout=60000)
    page.wait_for_selector("#headlines-view .reporting-card")
    return page, errors


def _bar(page, scope):
    """(label, pressed) for each sort button of the visible bar in scope."""
    return page.evaluate("""scope => [...document.querySelectorAll(scope + ' .card-sort')]
        .map(b => [b.dataset.sort, b.getAttribute('aria-pressed')])""", scope)


def test_reporting_feed_sort_bar(browser, site_url):
    page, errors = _reporting_feed(browser, site_url)
    assert not page.locator("#headlines-sort").is_visible()
    assert _bar(page, "#headlines-view") == [["date", "true"], ["alpha", "false"]]
    assert page.locator("#headlines-view .card-sort").all_inner_texts() == ["Date ▼", "A-Z"]
    ids = "() => [...document.querySelectorAll('#headlines-view .reporting-card')].map(c => c.dataset.entryId)"
    newest = page.evaluate(ids)
    page.click('#headlines-view .card-sort[data-sort="date"]')  # active: flips to oldest first
    oldest = page.evaluate(ids)
    assert oldest[0] != newest[0]
    dates = page.evaluate("""ids => {
        const t = todayDateNum();
        const by = new Map(buildHeadlineItems().filter(i => i.tracker === 'tracker').map(i => [i.id, extractFirstDate(headlineSortDate(i, t))]));
        return ids.map(i => by.get(i));
    }""", oldest)
    assert dates == sorted(dates)
    page.click('#headlines-view .card-sort[data-sort="alpha"]')
    heads = page.evaluate("() => [...document.querySelectorAll('#headlines-view .reporting-what b')].map(b => b.textContent)")
    assert page.evaluate("h => h.every((x, i) => i === 0 || h[i - 1].localeCompare(x) <= 0)", heads)
    assert _bar(page, "#headlines-view")[1] == ["alpha", "true"]
    # A second click on A-Z reverses it.
    page.click('#headlines-view .card-sort[data-sort="alpha"]')
    assert page.evaluate("headlinesSortValue") == "alpha-desc"
    assert errors == []
    page.context.close()


def test_reporting_category_options_counted(browser, site_url):
    page, errors = _reporting_feed(browser, site_url)
    texts = page.evaluate(_OPTS, "#headlines-subfilter")
    assert texts[0].startswith("All categories (") and texts[0].endswith(")")
    assert all(t.endswith(")") for t in texts)
    total = _count(texts[0])
    assert sum(_count(t) for t in texts[1:]) <= total
    values = page.evaluate("() => [...document.querySelector('#headlines-subfilter').options].map(o => o.value)")
    for value, text in list(zip(values, texts))[1:]:
        page.select_option("#headlines-subfilter", value)
        words = page.locator("#headlines-count").inner_text().split()
        shown = int(words[words.index("of") + 1]) if "of" in words else int(words[0])
        assert shown == _count(text), (value, text, shown)
        assert page.input_value("#headlines-subfilter") == value
    assert errors == []
    page.context.close()


def test_user_topics_sort_bar_and_verdicts(browser, site_url):
    page, errors = _open(browser, site_url, "")
    page.evaluate("switchToTracker('communitytopics')")
    page.wait_for_selector("#entries .entry")
    assert not page.locator("#sort-order").is_visible()
    assert _bar(page, "#entries") == [["added", "true"], ["activity", "false"], ["verified", "false"],
                                      ["impact", "false"], ["covered", "false"]]
    texts = page.evaluate(_OPTS, "#filter")
    assert texts[0].startswith("All verdicts (") and texts[0].endswith(")")
    assert all(t.endswith(")") for t in texts)
    assert all("_" not in t for t in texts), texts
    assert _count(texts[0]) == _total(page)
    # Clicking Added reverses to oldest first.
    first = page.evaluate("() => document.querySelector('#entries .entry').dataset.entryId")
    page.click('#entries .card-sort[data-sort="added"]')
    assert page.evaluate("() => document.querySelector('#entries .entry').dataset.entryId") != first
    page.click('#entries .card-sort[data-sort="covered"]')
    assert _bar(page, "#entries")[4] == ["covered", "true"]
    assert errors == []
    page.context.close()


def test_old_layout_reporting_and_topics_dropdowns(browser, site_url):
    page, errors = _open(browser, site_url, "?cards=0")
    page.evaluate("switchToTracker('communitytopics')")
    page.wait_for_timeout(800)
    assert page.locator("#sort-order").is_visible()
    assert page.evaluate(_OPTS, "#filter")[0] == "all verdicts"
    page.evaluate("switchToTracker('headlines')")
    page.click("#feed-tab-reporting")
    page.wait_for_function("reportingLoaded", timeout=60000)
    assert page.locator("#headlines-sort").is_visible()
    assert page.evaluate(_OPTS, "#headlines-subfilter")[0] == "All categories"
    assert errors == []
    page.context.close()


# ---- Task 7: one control order, phone dropdown rows ----

PHONE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}
DESKTOP = {"viewport": {"width": 1440, "height": 900}}

_TOP = "sel => { const e = document.querySelector(sel); return e ? e.getBoundingClientRect().top : null; }"


def _open_view(browser, site_url, view, ctx):
    """Open one view in cards mode; returns (page, errors)."""
    if view == "illegality":
        page, errors = _open(browser, site_url, "?cards=1#illegality", **ctx)
        page.wait_for_selector("#ill-status")
    elif view == "harms":
        page, errors = _open(browser, site_url, "?cards=1#harms", **ctx)
        page.wait_for_selector("#harms-certainty")
    elif view == "records":
        page, errors = _open(browser, site_url, "?cards=1", **ctx)
        page.evaluate("switchToTracker('headlines')")
        page.wait_for_selector("#headlines-view .entry-cardmode")
    elif view == "topics":
        page, errors = _open(browser, site_url, "?cards=1", **ctx)
        page.evaluate("switchToTracker('communitytopics')")
        page.wait_for_selector("#entries .entry")
    else:
        page, errors = _tracker(browser, site_url, view, "?cards=1", **ctx)
    return page, errors


# (view, search box, dropdown ids, sort bar, count line, first card)
ORDER_CASES = {
    "dai": ("#search", ["#filter", "#status-filter"], "#entries .card-sort-bar", "#count", "#entries .entry-cardmode"),
    "records": (None, ["#headlines-subfilter", "#headlines-status-filter"], "#headlines-view .card-sort-bar", "#headlines-count", "#headlines-view .entry-cardmode"),
    "harms": (None, ["#harms-kind", "#harms-certainty"], ".harms-list .card-sort-bar", ".harms-total", ".harm-card"),
    "illegality": ("#ill-search", ["#ill-status", "#ill-label", "#ill-tracker", "#ill-law"], ".ill-sort-slot .card-sort-bar", None, ".ill-card"),
    "topics": ("#search", ["#filter"], "#entries .card-sort-bar", "#count", "#entries .entry"),
}


@pytest.mark.parametrize("ctx", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("view", list(ORDER_CASES))
def test_control_order(browser, site_url, view, ctx):
    search, drops, bar, count, card = ORDER_CASES[view]
    page, errors = _open_view(browser, site_url, view, ctx)
    tops = []
    search = search if search and page.locator(search).is_visible() else None
    if search:
        tops.append(("search", page.evaluate(_TOP, search)))
    drop_tops = [page.evaluate(_TOP, d) for d in drops]
    drop_tops = [t for t in drop_tops if t is not None]
    assert drop_tops, view
    if search:
        assert tops[0][1] <= min(drop_tops) + 1, (view, tops, drop_tops)
    bar_top = page.evaluate(_TOP, bar)
    assert bar_top is not None, (view, bar)
    # Dropdowns sit above the sort bar (a row of dropdowns may wrap, so compare the lowest).
    assert max(drop_tops) < bar_top, (view, drop_tops, bar_top)
    first = page.evaluate(_TOP, card)
    assert first is not None, (view, card)
    if count:
        count_top = page.evaluate(_TOP, count)
        assert bar_top < count_top < first, (view, bar_top, count_top, first)
    else:
        assert bar_top < first, (view, bar_top, first)
    assert errors == []
    page.context.close()


_WIDTH = "sel => document.querySelector(sel).getBoundingClientRect().width"
_ROW = "sel => document.querySelector(sel).parentElement.getBoundingClientRect()"


def test_phone_rows(browser, site_url):
    page, errors = _open_view(browser, site_url, "illegality", PHONE)
    row = page.evaluate(_ROW, "#ill-status")
    for sel in ("#ill-status", "#ill-label"):
        assert abs(page.evaluate(_WIDTH, sel) - row["width"]) <= 2, (sel, row)
    tracker = page.evaluate("() => document.querySelector('#ill-tracker').getBoundingClientRect().toJSON()")
    law = page.evaluate("() => document.querySelector('#ill-law').getBoundingClientRect().toJSON()")
    assert abs(tracker["top"] - law["top"]) <= 2, (tracker, law)
    assert tracker["width"] < row["width"] and law["width"] < row["width"]
    assert errors == []
    page.context.close()
    page, errors = _open_view(browser, site_url, "harms", PHONE)
    row = page.evaluate(_ROW, "#harms-certainty")
    assert abs(page.evaluate(_WIDTH, "#harms-certainty") - row["width"]) <= 2, row
    assert errors == []
    page.context.close()


_MEASURE = """sel => {
    const s = document.querySelector(sel);
    const cs = getComputedStyle(s);
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    const avail = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    return { client: s.clientWidth, avail, opts: [...s.options].map(o => [o.value, o.textContent, ctx.measureText(o.textContent).width]) };
}"""


@pytest.mark.parametrize("view", ["dai", "records", "harms", "illegality", "topics"])
def test_no_closed_truncation(browser, site_url, view):
    page, errors = _open_view(browser, site_url, view, PHONE)
    ids = page.evaluate("""() => [...document.querySelectorAll('select')]
        .filter(s => s.offsetParent !== null && s.id && !s.closest('#tracker-menu') && s.id !== 'tabs' && s.id !== 'global-search-scope')
        .map(s => '#' + s.id)""")
    assert ids, view
    # #ill-law is the one exception: its option text is the full law name
    # (up to 104 characters), wider than any phone row; see the Task 7 report.
    for sel in [i for i in ids if i != "#ill-law"]:
        for value, text, width in page.evaluate(_MEASURE, sel)["opts"]:
            page.select_option(sel, value)
            m = page.evaluate(_MEASURE, sel)
            w = dict((v, wd) for v, _t, wd in m["opts"])[value]
            # The brief's rule: option text width plus a 28px arrow allowance fits clientWidth.
            assert w + 28 <= m["client"], (view, sel, text, w, m["client"])
    page.context.close()
