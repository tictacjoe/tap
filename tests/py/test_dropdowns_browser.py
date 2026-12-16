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

SITE_DIR = pathlib.Path(__file__).parents[2]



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
    "All",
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
    opts = page.evaluate("() => [...document.querySelector('#status-filter').options].map(o => [o.value, o.disabled])")
    # Zero-count rows are greyed out unless picked (dropdown polish 2026-12-07).
    assert all(off == (_count(t) == 0) for (_v, off), t in list(zip(opts, texts))[1:]), (opts, texts)
    for (stage, off), text in list(zip(opts, texts))[1:]:
        if off:
            continue
        page.select_option("#status-filter", stage)
        shown = 0 if page.locator("#entries .entry-cardmode").count() == 0 else _total(page)
        assert shown == _count(text), (stage, text, shown)
        assert page.input_value("#status-filter") == stage  # the pick never disappears
    assert errors == []
    page.context.close()


def test_category_options_wording(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    texts = page.evaluate(_OPTS, "#filter")
    assert texts[0].startswith("All (") and texts[0].endswith(")")
    assert all("_" not in t for t in texts), texts
    assert all(t.endswith(")") for t in texts)
    assert errors == []
    page.context.close()


def test_cla_where_it_stands(browser, site_url):
    page, errors = _tracker(browser, site_url, "prosecution")
    texts = page.evaluate(_OPTS, "#filter")
    assert texts[0].startswith("All (") and texts[0].endswith(")")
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


def test_who_page_where_it_stands_dropdown(browser, site_url):
    """Joe 2026-12-14: a Who page's status buttons became the labeled Where
    it stands dropdown, with the same rows as Records' and a tracker's, and
    the brass "on" look while a stage is picked."""
    page, errors = _open(browser, site_url, "#who/kristi-noem")
    page.wait_for_selector("#who-status-filter")
    texts = page.evaluate(_OPTS, "#who-status-filter")
    assert [t.rsplit(" (", 1)[0] for t in texts] == STAGE_ROWS
    assert sum(_count(t) for t in texts[1:]) <= _count(texts[0])
    field = page.locator("#who-status-filter").locator("xpath=..")
    assert "dd-field" in field.get_attribute("class")
    assert "dd-on" not in field.get_attribute("class")
    stage = page.evaluate("[...document.querySelectorAll('#who-status-filter option')].find(o => o.value && !o.disabled).value")
    page.select_option("#who-status-filter", stage)
    page.wait_for_function("whoState.status === %r" % stage)
    assert "dd-on" in field.get_attribute("class")
    assert page.evaluate(_OPTS, "#who-status-filter") == texts  # counts don't change with the pick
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
    page.click("#more-menu-btn")
    page.click('#more-menu .tracker-menu-opt[data-value="tracker"]')
    page.wait_for_function("reportingLoaded", timeout=60000)
    page.wait_for_selector("#headlines-view .reporting-card")
    return page, errors


_RSORT = "#headlines-controls .card-sort-select"


def _sort_options(page, sel):
    """(value, text) for each option of a sort dropdown."""
    return page.eval_on_selector_all(sel + " option", "os => os.map(o => [o.value, o.textContent])")


def test_reporting_feed_sort_dropdown(browser, site_url):
    page, errors = _reporting_feed(browser, site_url)
    assert not page.locator("#headlines-sort").is_visible()
    assert _sort_options(page, _RSORT) == [
        ["date:desc", "Date: newest first"], ["date:asc", "Date: oldest first"],
        ["alpha:asc", "Title: A to Z"], ["alpha:desc", "Title: Z to A"]]
    assert page.input_value(_RSORT) == "date:desc"
    ids = "() => [...document.querySelectorAll('#headlines-view .reporting-card')].map(c => c.dataset.entryId)"
    newest = page.evaluate(ids)
    page.select_option(_RSORT, "date:asc")
    oldest = page.evaluate(ids)
    assert oldest[0] != newest[0]
    dates = page.evaluate("""ids => {
        const t = todayDateNum();
        const by = new Map(buildHeadlineItems().filter(i => i.tracker === 'tracker').map(i => [i.id, extractFirstDate(headlineSortDate(i, t))]));
        return ids.map(i => by.get(i));
    }""", oldest)
    assert dates == sorted(dates)
    page.select_option(_RSORT, "alpha:asc")
    heads = page.evaluate("() => [...document.querySelectorAll('#headlines-view .reporting-what b')].map(b => b.textContent)")
    assert page.evaluate("h => h.every((x, i) => i === 0 || h[i - 1].localeCompare(x) <= 0)", heads)
    assert page.input_value(_RSORT) == "alpha:asc"
    page.select_option(_RSORT, "alpha:desc")
    assert page.evaluate("headlinesSortValue") == "alpha-desc"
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
    assert page.locator("#headlines-subfilter").count() == 0  # categories removed 2026-12-06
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


# (view, search box, dropdown ids, sort dropdown, count line, first card).
# The sort dropdown is the last control of the filters' row (2026-12-06).
ORDER_CASES = {
    "dai": ("#search", ["#filter", "#status-filter"], "#tab-controls .card-sort-select", "#count", "#entries .entry-cardmode"),
    "records": (None, ["#headlines-status-filter"], "#headlines-controls .card-sort-select", "#headlines-count", "#headlines-view .entry-cardmode"),
    "harms": (None, ["#harms-kind", "#harms-certainty"], ".harms-controls .card-sort-select", ".harms-total", ".harm-card"),
    "illegality": ("#ill-search", ["#ill-status", "#ill-label", "#ill-tracker", "#ill-law"], ".ill-controls .card-sort-select", None, ".ill-card"),
    "topics": ("#search", ["#filter"], "#tab-controls .card-sort-select", "#count", "#entries .entry"),
}

# True when the sort dropdown shares the last dropdown's row and comes after it.
_SORT_LAST = """([sort, last]) => {
    const s = document.querySelector(sort).closest('.dd-field'), l = document.querySelector(last).closest('.dd-field');
    return !!s && !!l && s.parentElement === l.parentElement && !!(l.compareDocumentPosition(s) & Node.DOCUMENT_POSITION_FOLLOWING);
}"""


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
    # The sort dropdown is in the dropdowns' row, after the last of them.
    assert page.evaluate(_SORT_LAST, [bar, drops[-1]]), view
    assert bar_top >= min(drop_tops) - 1, (view, drop_tops, bar_top)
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


_MEASURE = """sel => {
    const s = document.querySelector(sel);
    const cs = getComputedStyle(s);
    const ctx = document.createElement('canvas').getContext('2d');
    ctx.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    const avail = s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    return { client: s.clientWidth, avail, opts: [...s.options].map(o => [o.value, o.textContent, ctx.measureText(o.textContent).width, o.disabled]) };
}"""


@pytest.mark.parametrize("ctx", [PHONE, DESKTOP], ids=["390", "1440"])
@pytest.mark.parametrize("view", ["dai", "records", "harms", "illegality", "topics"])
def test_no_closed_truncation(browser, site_url, view, ctx):
    page, errors = _open_view(browser, site_url, view, ctx)
    # The sort dropdown has no id: it is named by its row (2026-12-06).
    ids = page.evaluate("""() => [...document.querySelectorAll('select')]
        .filter(s => s.offsetParent !== null && (s.id || s.classList.contains('card-sort-select') || s.closest('.dd-field')) && !s.closest('#tracker-menu') && s.id !== 'tabs' && s.id !== 'global-search-scope')
        .map(s => s.id ? '#' + s.id : '#' + s.parentElement.closest('[id]').id + ' .card-sort-select')""")
    assert any("card-sort-select" in i for i in ids), (view, ids)
    assert ids, view
    # #ill-law included since short law names (2026-12-06, laws.json "short").
    for sel in ids:
        for value, text, width, off in page.evaluate(_MEASURE, sel)["opts"]:
            # A greyed-out (zero-count) option can't be picked, so it is never
            # shown closed (dropdown polish 2026-12-07).
            if off:
                continue
            page.select_option(sel, value)
            m = page.evaluate(_MEASURE, sel)
            w = dict((v, wd) for v, _t, wd, _o in m["opts"])[value]
            # The text fits the select's text area (clientWidth less its padding,
            # which holds the caret); bold when the filter is on (final review 2026-12-07).
            assert w <= m["avail"], (view, sel, text, w, m["avail"])
        # Back to the first option, so the next dropdown's options aren't
        # narrowed (and greyed out) by this one's last pick.
        page.select_option(sel, index=0)
    page.context.close()


# ---- 12-06 review minors (done 2026-12-07) ----

def test_category_option_counts(browser, site_url):
    """Each domain option's count is how many entries that domain holds
    (no search, no stage pick), and All's count is the tracker total."""
    page, errors = _tracker(browser, site_url, "govservices")
    shown = page.evaluate("""() => [...document.querySelector('#filter').options]
      .map(o => [o.value, +o.textContent.split('(').pop().replace(')', '')])""")
    want = page.evaluate("""() => { const cfg = TRACKERS.govservices, f = effectiveFilterField(cfg), c = {};
      cfg.data.forEach(e => { const v = filterBaseValue(e[f]); if (v) c[v] = (c[v] || 0) + 1; });
      return [c, cfg.data.length]; }""")
    assert shown[0] == ["", want[1]]
    assert dict(shown[1:]) == want[0]
    assert errors == []
    page.context.close()


def test_records_status_option_counts_and_load_more(browser, site_url):
    """Records' stage counts match the curated since-2025 items, and Load
    more (appendOnly) leaves the dropdown's options as they were."""
    page, errors = _open(browser, site_url, "")
    page.evaluate("showAllTrackers()")
    page.wait_for_selector("#headlines-view .entry-cardmode")
    shown = page.evaluate("""() => [...document.querySelector('#headlines-status-filter').options]
      .map(o => [o.value, +o.textContent.split('(').pop().replace(')', '')])""")
    want = page.evaluate("""() => { const keys = headlinesCuratedKeys(), c = {};
      const items = buildHeadlineItems().filter(i => extractFirstDate(i.date) >= 20250101 && keys.includes(i.tracker));
      items.forEach(i => { if (i.statusStage) c[i.statusStage] = (c[i.statusStage] || 0) + 1; });
      return [c, items.length]; }""")
    assert shown[0] == ["", want[1]]
    assert all(n == want[0].get(v, 0) for v, n in shown[1:]), (shown, want)
    kept = page.evaluate("""() => { const sel = document.getElementById('headlines-status-filter');
      const first = sel.options[1]; renderHeadlinesView(true); return sel.options[1] === first; }""")
    assert kept
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("view,label", [("dai", "Sort entries"), ("records", "Sort entries"),
                                        ("harms", "Sort harms"), ("illegality", "Sort possible illegality")])
def test_sort_dropdown_names_its_list(browser, site_url, view, label):
    page, errors = _open_view(browser, site_url, view, DESKTOP)
    assert page.get_attribute(ORDER_CASES[view][2], "aria-label") == label
    assert errors == []
    page.context.close()


def test_reporting_sort_dropdown_label(browser, site_url):
    page, errors = _reporting_feed(browser, site_url)
    assert page.get_attribute(_RSORT, "aria-label") == "Sort reporting posts"
    assert errors == []
    page.context.close()


def test_tracker_search_runs_once_per_render(browser, site_url):
    """The tab search builds each entry's haystack once per render, shared by
    the dropdown counts and the list (was: twice)."""
    page, errors = _tracker(browser, site_url, "dai", "?cards=1")
    page.fill("#global-search", "ice")  # one search box (2026-12-07)
    page.wait_for_function("entriesFullFor('dai') && searchTerm === 'ice'", timeout=30000)
    calls = page.evaluate("""() => { const real = visibleSearchText; let n = 0;
      visibleSearchText = (...a) => { n++; return real(...a); };
      trackerSearchCache = { data: null, term: null, base: null };
      try { renderEntries(); } finally { visibleSearchText = real; }
      return [n, TRACKERS.dai.data.length]; }""")
    assert calls[0] == calls[1], calls
    assert errors == []
    page.context.close()


def test_topics_reverse_keeps_blanks_last(browser, site_url):
    """User Topics, each reversible sort: an entry with no value for the
    sorted field stays after every entry that has one."""
    page, errors = _open_view(browser, site_url, "topics", DESKTOP)
    page.evaluate("""() => { const cfg = TRACKERS.communitytopics;
      const blank = Object.assign({}, cfg.data[0], { [cfg.idField]: 'zz-blank-test', [cfg.dateAddedField]: '', last_verified: '' });
      TRACKERS.communitytopics.data = cfg.data.concat([blank]); renderEntries(); }""")
    for key in ("added", "verified"):
        page.select_option("#tab-controls .card-sort-select", key + ":asc")
        order = page.evaluate("""key => { const cfg = TRACKERS.communitytopics;
          const by = new Map(cfg.data.map(e => [e[cfg.idField], e]));
          const field = key === 'added' ? cfg.dateAddedField : 'last_verified';
          return [...document.querySelectorAll('#entries .entry[data-entry-id]')]
            .map(d => [d.dataset.entryId, by.get(d.dataset.entryId)[field] || '']); }""", key)
        vals = [v for _i, v in order if v]
        assert vals == sorted(vals), key
        # Blanks (real ones too: some topics have no last_verified) form the
        # tail, in their own order, and the injected blank is among them.
        tail = order[len(vals):]
        assert all(not v for _i, v in tail), (key, order)
        assert "zz-blank-test" in [i for i, _v in tail], key
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("view", ["dai", "records"])
def test_count_line_round_trip(browser, site_url, view):
    """parkCountLine's round trip: a count line that ended up inside its list
    comes back above the list, the same element, still counting."""
    page, errors = _open_view(browser, site_url, view, DESKTOP)
    count_id, list_id = ("count", "entries") if view == "dai" else ("headlines-count", "headlines-view")
    out = page.evaluate("""([cid, lid]) => { const c = document.getElementById(cid), l = document.getElementById(lid);
      l.appendChild(c); renderDispatch();
      return { same: document.getElementById(cid) === c, home: c.parentNode === l.parentNode && !l.contains(c),
               before: !!(c.compareDocumentPosition(l) & Node.DOCUMENT_POSITION_FOLLOWING), text: c.textContent }; }""",
                        [count_id, list_id])
    assert out["same"] and out["home"] and out["before"], out
    assert out["text"].split()[0].isdigit(), out
    assert errors == []
    page.context.close()


# ---- Dropdown polish (2026-12-07), Task 1: option text ----

def test_picked_zero_option_stays_enabled(browser, site_url):
    page, errors = _tracker(browser, site_url, "dai")
    stage = page.evaluate("() => [...document.querySelector('#status-filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#status-filter", stage)
    page.fill("#global-search", "zzqqxx-no-match")
    page.wait_for_function("searchTerm === 'zzqqxx-no-match'")
    opt = page.evaluate("s => { const o = [...document.querySelector('#status-filter').options].find(o => o.value === s); return [o.disabled, o.selected]; }", stage)
    assert opt == [False, True]
    assert errors == []
    page.context.close()


def test_status_sort_words_match_order(browser, site_url):
    page, errors = _tracker(browser, site_url, "dai")
    sel = "#tab-controls .card-sort-select"
    texts = dict(page.eval_on_selector_all(sel + " option", "os => os.map(o => [o.value, o.textContent])"))
    assert texts["status:asc"] == "Status: reversed first"
    assert texts["status:desc"] == "Status: not yet challenged first"
    stage_of_first = """() => { const cfg = TRACKERS.dai, id = document.querySelector('#entries .entry-cardmode').dataset.entryId;
      return cfg.data.find(e => e[cfg.idField] === id).status_stage; }"""
    ranked = "() => TRACKERS.dai.data.map(e => e.status_stage).sort((a, b) => STATUS_STAGES.findIndex(s => s.name === a) - STATUS_STAGES.findIndex(s => s.name === b))"
    page.select_option(sel, "status:asc")
    assert page.evaluate(stage_of_first) == page.evaluate(ranked)[0]
    page.select_option(sel, "status:desc")
    assert page.evaluate(stage_of_first) == page.evaluate(ranked)[-1]
    assert errors == []
    page.context.close()


# ---- Dropdown polish (2026-12-07), Task 2: labeled fields, on state, one look, layout ----

FIELDS = {"govservices": {"#filter": "Domain", "#tab-controls .card-sort-select": "Sort"},
          "prosecution": {"#filter": "Where it stands", "#group-mode": "View"},
          "dai": {"#filter": "Category", "#status-filter": "Where it stands", "#group-mode": "View"},
          "communitytopics": {"#filter": "Verdict"}}
_LABEL = "sel => { const f = document.querySelector(sel).closest('.dd-field'); return f && !f.hidden ? f.dataset.label : null; }"


@pytest.mark.parametrize("key", list(FIELDS))
def test_every_dropdown_has_a_label(browser, site_url, key):
    page, errors = _open_view(browser, site_url, "topics" if key == "communitytopics" else key, DESKTOP)
    for sel, label in FIELDS[key].items():
        assert page.evaluate(_LABEL, sel) == label, (key, sel)
    assert errors == []
    page.context.close()


def test_view_labels(browser, site_url):
    for view, want in {"harms": {"#harms-kind": "Kind", "#harms-certainty": "Certainty"},
                       "illegality": {"#ill-label": "Label", "#ill-status": "Where it stands", "#ill-tracker": "Tracker", "#ill-law": "Law"},
                       "records": {"#headlines-status-filter": "Where it stands"}}.items():
        page, errors = _open_view(browser, site_url, view, DESKTOP)
        for sel, label in want.items():
            assert page.evaluate(_LABEL, sel) == label, (view, sel)
        assert errors == []
        page.context.close()


def test_active_filter_looks_on(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    on = "sel => document.querySelector(sel).closest('.dd-field').classList.contains('dd-on')"
    assert not page.evaluate(on, "#filter")
    value = page.evaluate("() => [...document.querySelector('#filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#filter", value)
    assert page.evaluate(on, "#filter")
    assert page.locator("#filter").evaluate("s => s.closest('.dd-field').querySelector('.dd-on-mark').offsetParent !== null")
    page.select_option("#tab-controls .card-sort-select", "updated:asc")
    assert not page.evaluate(on, "#tab-controls .card-sort-select")
    assert errors == []
    page.context.close()


def test_field_label_follows_tracker(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    value = page.evaluate("() => [...document.querySelector('#filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#filter", value)
    page.evaluate("switchToTracker('prosecution')")
    page.wait_for_selector("#entries .entry-cardmode")
    assert page.evaluate(_LABEL, "#filter") == "Where it stands"
    on = page.evaluate("() => document.querySelector('#filter').closest('.dd-field').classList.contains('dd-on')")
    assert on == (page.input_value("#filter") != "")
    assert errors == []
    page.context.close()


def test_hidden_select_hides_field(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    assert page.evaluate(_LABEL, "#group-mode") is None  # GSR has no View dropdown: no orphan label
    assert page.locator("#group-mode").evaluate("s => s.closest('.dd-field').offsetParent") is None
    assert errors == []
    page.context.close()


def test_search_clear_inside_box(browser, site_url):
    # One search box (2026-12-07): the tracker's search is the big box.
    page, errors = _tracker(browser, site_url, "dai")
    page.fill("#global-search", "ice")
    box = page.locator("#search-mode-box").bounding_box(); x = page.locator("#global-search-clear-btn").bounding_box()
    assert box["x"] < x["x"] and x["x"] + x["width"] <= box["x"] + box["width"] + 1
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("ctx,font,height", [(PHONE, "16px", 46), (DESKTOP, None, None)], ids=["390", "1440"])
def test_select_type_size(browser, site_url, ctx, font, height):
    page, errors = _tracker(browser, site_url, "dai", "?cards=1", **ctx)
    st = page.locator("#filter").evaluate("s => [getComputedStyle(s).fontSize, getComputedStyle(s).fontFamily, s.getBoundingClientRect().height]")
    if font:
        assert st[0] == font and "Georgia" in st[1] and round(st[2]) == height
    else:
        assert "monospace" in st[1]
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("ctx", [DESKTOP, PHONE], ids=["1440", "390"])
@pytest.mark.parametrize("view", ["dai", "harms", "illegality"])
def test_rows_fill_their_width(browser, site_url, view, ctx):
    """Both edges of every control row are flush: the fields of each visual
    line span the row's content box (within 2px)."""
    page, errors = _open_view(browser, site_url, view, ctx)
    gaps = page.evaluate("""() => [...document.querySelectorAll('.dd-field')].filter(f => f.offsetParent).map(f => {
        const row = f.parentElement.getBoundingClientRect(), r = f.getBoundingClientRect();
        const line = [...f.parentElement.children].filter(c => c.offsetParent && Math.abs(c.getBoundingClientRect().top - r.top) < 2);
        return [Math.min(...line.map(c => c.getBoundingClientRect().left)) - row.left, row.right - Math.max(...line.map(c => c.getBoundingClientRect().right))]; })""")
    assert gaps, view
    assert all(abs(a) <= 2 and abs(b) <= 2 for a, b in gaps), (view, gaps)
    assert errors == []
    page.context.close()


# ---- Dropdown polish (2026-12-07), Task 3: filter chips and Clear filters ----

_CHIPS = "sel => [...document.querySelectorAll(sel + ' .filter-chip')].map(c => c.textContent.replace('✕', '').trim())"


def test_tracker_chips_and_clear(browser, site_url):
    page, errors = _tracker(browser, site_url, "govservices")
    assert page.evaluate(_CHIPS, "#count") == []
    value = page.evaluate("() => [...document.querySelector('#filter').options].find(o => o.value === 'funding_redirection').value")
    page.select_option("#filter", value)
    assert page.evaluate(_CHIPS, "#count") == ["Domain: Funding redirection"]
    stage = page.evaluate("() => [...document.querySelector('#status-filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#status-filter", stage)
    assert len(page.evaluate(_CHIPS, "#count")) == 2
    page.click("#count .filter-chip[data-clear='filter']")
    assert page.input_value("#filter") == "" and page.input_value("#status-filter") == stage
    # Focus moves to the next chip (the status one, now the only chip).
    assert page.evaluate("document.activeElement.classList.contains('filter-chip')")
    page.click("#count .filter-clear-all")
    assert page.input_value("#status-filter") == "" and page.evaluate(_CHIPS, "#count") == []
    assert page.locator("#count .filter-clear-all").count() == 0
    # None left: focus goes to the row's first dropdown.
    assert page.evaluate("document.activeElement.id") == "filter"
    assert errors == []
    page.context.close()


def test_clear_filters_keeps_search_and_sort(browser, site_url):
    page, errors = _tracker(browser, site_url, "dai")
    page.fill("#global-search", "ice")  # one search box (2026-12-07)
    page.wait_for_function("searchTerm === 'ice' && entriesFullFor('dai')", timeout=30000)
    page.select_option("#tab-controls .card-sort-select", "updated:asc")
    page.select_option("#group-mode", "agency")
    stage = page.evaluate("() => [...document.querySelector('#status-filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#status-filter", stage)
    page.click("#count .filter-clear-all")
    assert page.input_value("#status-filter") == ""
    assert page.input_value("#global-search") == "ice"
    assert page.input_value("#tab-controls .card-sort-select") == "updated:asc"
    assert page.input_value("#group-mode") == "agency"
    assert errors == []
    page.context.close()


def test_records_chip_survives_load_more(browser, site_url):
    page, errors = _open_view(browser, site_url, "records", DESKTOP)
    stage = page.evaluate("() => [...document.querySelector('#headlines-status-filter').options].find(o => o.value && !o.disabled).value")
    page.select_option("#headlines-status-filter", stage)
    chips = page.evaluate(_CHIPS, "#headlines-count")
    assert len(chips) == 1 and chips[0].startswith("Where it stands: ")
    page.evaluate("renderHeadlinesView(true)")
    assert page.evaluate(_CHIPS, "#headlines-count") == chips
    page.click("#headlines-count .filter-chip")
    assert page.input_value("#headlines-status-filter") == "" and page.evaluate(_CHIPS, "#headlines-count") == []
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("view,sel,line", [("harms", "#harms-kind", ".harms-list .filter-chip-line"),
                                           ("illegality", "#ill-label", ".ill-view .filter-chip-line")])
def test_chip_line_views(browser, site_url, view, sel, line):
    page, errors = _open_view(browser, site_url, view, DESKTOP)
    assert not page.locator(line).is_visible()
    value = page.evaluate("s => [...document.querySelector(s).options].find(o => o.value && !o.disabled).value", sel)
    page.select_option(sel, value)
    assert page.locator(line).is_visible() and len(page.evaluate(_CHIPS, line)) == 1
    if view == "illegality":
        assert page.evaluate(_CHIPS, line)[0] in ("Label: Criminal", "Label: Civil")
    page.click(line + " .filter-chip")
    assert page.input_value(sel) == "" and not page.locator(line).is_visible()
    assert errors == []
    page.context.close()


# ---- Dropdown polish final review (2026-12-07) ----

@pytest.mark.parametrize("frag,wait", [("#illegality", "#ill-status"), ("#harms", "#harms-kind")])
def test_old_layout_harms_illegality_sort_unchanged(browser, site_url, frag, wait):
    """?cards=0: Harms and Possible illegality keep the bare sort select with
    its old "Sort: X, words" text; no labeled field leaks in."""
    page, errors = _open(browser, site_url, "?cards=0" + frag)
    page.wait_for_selector(wait)
    page.wait_for_timeout(300)
    assert page.locator(".dd-field").count() == 0
    texts = page.eval_on_selector_all(".card-sort-select option", "os => os.map(o => o.textContent)")
    assert texts and all(t.startswith("Sort: ") for t in texts), texts
    assert errors == []
    page.context.close()


# ---- Dropdown polish deferred minors (Joe, 2026-12-07) ----

# Each visible row's visual lines (children whose heights overlap), as
# [gap at left, gap at right, how many controls] against the row's box.
_LINES = """sel => [...document.querySelectorAll(sel)].filter(r => r.offsetParent).map(row => {
  const rb = row.getBoundingClientRect(), lines = [];
  for (const k of [...row.children].filter(c => c.offsetParent).map(c => c.getBoundingClientRect())) {
    const l = lines.find(l => l.some(o => k.top < o.bottom - 1 && o.top < k.bottom - 1));
    if (l) l.push(k); else lines.push([k]);
  }
  return lines.map(l => [Math.round(Math.min(...l.map(k => k.left)) - rb.left),
                         Math.round(rb.right - Math.max(...l.map(k => k.right))), l.length]); })"""


@pytest.mark.parametrize("ctx", [DESKTOP, PHONE], ids=["1440", "390"])
def test_cla_group_by_status_shares_a_row(browser, site_url, ctx):
    """CLA: the "Group by status" checkbox shares a row with a
    dropdown (beside View) instead of taking a row of its own, centered on
    that dropdown's select; every row stays flush."""
    page, errors = _open_view(browser, site_url, "prosecution", ctx)
    got = page.evaluate("""() => {
      const box = document.getElementById('status-group-label').getBoundingClientRect();
      const sels = [...document.querySelectorAll('#tab-controls .dd-field > select')].filter(s => s.offsetParent)
        .map(s => s.getBoundingClientRect()).filter(r => r.top < box.bottom && box.top < r.bottom);
      return { n: sels.length, off: sels.length ? Math.abs((box.top + box.height / 2) - (sels[0].top + sels[0].height / 2)) : null };
    }""")
    assert got["n"] >= 1 and got["off"] <= 2, got
    lines = page.evaluate(_LINES, "#tab-controls")
    assert all(abs(a) <= 2 and abs(b) <= 2 for row in lines for a, b, _ in row), lines
    assert errors == []
    page.context.close()


@pytest.mark.parametrize("ctx", [DESKTOP, PHONE], ids=["1440", "390"])
def test_lone_sort_fills_its_row(browser, site_url, ctx):
    """A Sort on a row of its own looks the same everywhere: on search results
    (.card-sort-bar) it fills the row, as a lone Sort in a controls row does."""
    page, errors = _open(browser, site_url, "?cards=1", **ctx)
    page.fill("#global-search", "Noem")
    page.wait_for_selector("#entries .card-sort-bar .dd-sort")
    lines = page.evaluate(_LINES, "#entries .card-sort-bar")
    assert lines and all(abs(a) <= 2 and abs(b) <= 2 for row in lines for a, b, _ in row), lines
    assert errors == []
    page.context.close()
