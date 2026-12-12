"""Browser tests for status pills and the staged status filter (UX refresh
spec 5.6).

Pills and status filters stay hidden for a tracker until every entry in it
has `status_stage`. Every curated tracker has been backfilled since
2026-11-01 to 2026-11-02 (GSR and CLA last), so the real data can no longer show
the hidden state. Each test therefore starts from the real data files routed
through page.route with `status_stage` stripped (the pre-backfill baseline:
no pills, no new status filters, and Cabinet-Level keeps its computed
"Status Stage" text, `status_category` filter and "Group by status"), then
adds `status_stage` back to the files it names, to show what switches on
once a tracker's backfill is complete. Skips if Playwright or Chromium is
missing.
"""

import functools
import http.server
import json
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

STAGES = [
    "Reversed or withdrawn",
    "Court ruled",
    "In court",
    "Finding issued",
    "Under investigation",
    "No formal challenge yet",  # stored value "Unchallenged" (label, 2026-12-06)
]

# The five curated tracker files with status_stage (tracker.json, the
# Reporting archive, is never touched).
CURATED_FILES = [
    "prosecution.json",
    "deregulation.json",
    "government-services.json",
    "trumpfamily.json",
    "dai.json",
]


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


def _fulfill_with(body):
    # A one-argument handler: Playwright passes (route, request) to a handler
    # that takes two parameters, so a default-argument lambda would get the
    # request as its body.
    return lambda route: route.fulfill(body=body, content_type="application/json")


def inject_status_stage(page, files, stage="Court ruled"):
    """Route each named data file to the real file with `status_stage` set on
    every entry. Shared with test_mobile_overflow.py."""
    for name in files:
        # The slim index (data/index/<name>, read at boot) and the full file
        # (merged in afterwards) both get the change.
        for rel in ("", "index/"):
            entries = json.loads((SITE_DIR / "data" / rel / name).read_text(encoding="utf-8"))
            for entry in entries:
                entry["status_stage"] = stage
            page.route("**/data/" + rel + name, _fulfill_with(json.dumps(entries)))


def strip_status_stage(page, files):
    """Route each named data file to the real file with `status_stage`
    removed from every entry: the pre-backfill state."""
    for name in files:
        for rel in ("", "index/"):  # the slim index and the full file
            entries = json.loads((SITE_DIR / "data" / rel / name).read_text(encoding="utf-8"))
            for entry in entries:
                entry.pop("status_stage", None)
            page.route("**/data/" + rel + name, _fulfill_with(json.dumps(entries)))


# Row pills carry the full form and the short word (tap-site 922d2a6); CSS
# shows one by width. This returns the form a reader sees, never the hidden
# .sr-only name. A non-compact pill has no child spans: its own text.
PILL_VISIBLE_JS = """(p) => {
    const forms = [...p.querySelectorAll('.status-pill-full, .status-pill-short')];
    if (!forms.length) return p.textContent.trim();
    const shown = forms.find(f => getComputedStyle(f).display !== 'none');
    return shown ? shown.textContent.trim() : null;
}"""


def _open(browser, site_url, inject=(), width=1280):
    context = browser.new_context(viewport={"width": width, "height": 900})
    page = context.new_page()
    # Baseline: no curated file has status_stage, except the injected ones.
    strip_status_stage(page, [f for f in CURATED_FILES if f not in inject])
    inject_status_stage(page, inject)
    page.goto(site_url + "/index.html?cards=0", wait_until="networkidle")
    page.wait_for_timeout(800)
    return page


_SELECT_VIEW = """(value) => {
    const select = document.getElementById('tabs');
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
}"""


def _view(page, key):
    page.evaluate(_SELECT_VIEW, key)
    page.wait_for_timeout(500)


def _option_texts(page, selector):
    return page.eval_on_selector_all(selector + " option", "els => els.map(o => o.textContent.trim())")


def test_no_pill_without_field(browser, site_url):
    page = _open(browser, site_url)
    assert page.locator("#headlines-view .headline-entry").count() > 0
    assert page.locator(".status-pill").count() == 0
    assert not page.locator("#headlines-status-filter").is_visible()

    _view(page, "prosecution")
    assert page.locator("#entries .entry").count() > 0
    assert page.locator(".status-pill").count() == 0
    # Rows (2026-11-22) show the computed status_category in the status slot.
    assert page.locator("#entries .entry-row .entry-row-status-text").count() > 0
    assert not page.locator("#status-filter").is_visible()
    # Cabinet-Level's filter is still the computed status_category one.
    options = _option_texts(page, "#filter")
    assert options[0] == "all statuses"
    assert "Court ruled" not in options
    assert any(o in options for o in ("No Formal Action Taken", "Active Litigation — Pending Ruling"))
    assert page.locator("#status-group-label").is_visible()

    _view(page, "deregulation")
    assert page.locator(".status-pill").count() == 0
    assert not page.locator("#status-filter").is_visible()
    page.context.close()


def test_pills_with_injected_field(browser, site_url):
    page = _open(browser, site_url, inject=["prosecution.json"])

    # Records feed: pills on Cabinet-Level rows only, right after the chip.
    rows = page.eval_on_selector_all(
        "#headlines-view .headline-entry",
        """els => els.map(e => {
            const pill = e.querySelector('.status-pill');
            const visible = PILL_VISIBLE;
            return [e.dataset.tracker, pill ? visible(pill) : null,
                    pill ? pill.closest('.headline-row-status').previousElementSibling.classList.contains('headline-row-tracker') : null];
        })""".replace("PILL_VISIBLE", PILL_VISIBLE_JS))
    cla = [r for r in rows if r[0] == "prosecution"]
    other = [r for r in rows if r[0] != "prosecution"]
    assert cla and other
    assert all(r[1] == "⚖ Court ruled" and r[2] for r in cla)
    assert all(r[1] is None for r in other)
    # Not every curated tracker has the field, so the feed filter stays hidden.
    assert not page.locator("#headlines-status-filter").is_visible()

    _view(page, "prosecution")
    cards = page.locator("#entries .entry")
    assert cards.count() > 0
    # Curated rows (2026-11-22): the pill's slot follows the tracker-name slot.
    pills = page.eval_on_selector_all(
        "#entries .entry .entry-row",
        """els => els.map(t => {
            const pill = t.querySelector('.status-pill');
            const visible = PILL_VISIBLE;
            return pill ? [visible(pill), pill.closest('.headline-row-status').previousElementSibling
                .classList.contains('entry-row-tracker-slot')] : null;
        })""".replace("PILL_VISIBLE", PILL_VISIBLE_JS))
    assert pills and all(p == ["⚖ Court ruled", True] for p in pills)
    assert "Status Stage" not in page.locator("#entries").inner_text()

    # The existing filter switches to status_stage, all six in order; no
    # second status dropdown next to it.
    assert _option_texts(page, "#filter") == ["all statuses"] + STAGES
    assert not page.locator("#status-filter").is_visible()
    page.select_option("#filter", "Court ruled")
    page.wait_for_timeout(300)
    assert page.locator("#entries .entry").count() == cards.count()
    page.select_option("#filter", "In court")
    page.wait_for_timeout(300)
    assert page.locator("#entries .entry").count() == 0
    page.select_option("#filter", "")
    page.wait_for_timeout(300)

    # Group by status groups on status_stage.
    page.locator("#status-group-toggle").check()
    page.wait_for_timeout(500)
    names = page.eval_on_selector_all(".official-group-name", "els => els.map(e => e.textContent.trim())")
    assert names == ["Court ruled"]

    # Another tracker without the field: unchanged.
    _view(page, "deregulation")
    assert page.locator("#entries .status-pill").count() == 0
    assert not page.locator("#status-filter").is_visible()
    page.context.close()


def test_status_filters_when_every_tracker_has_field(browser, site_url):
    page = _open(browser, site_url, inject=CURATED_FILES)

    # Records feed: the third control appears, with all six stages.
    sel = page.locator("#headlines-status-filter")
    assert sel.is_visible()
    assert _option_texts(page, "#headlines-status-filter") == ["Where it stands: all"] + STAGES
    before = page.locator("#headlines-view .headline-entry").count()
    assert before > 0
    assert page.locator("#headlines-view .headline-entry .status-pill").count() == before
    page.select_option("#headlines-status-filter", "In court")
    page.wait_for_timeout(500)
    assert page.locator("#headlines-view .headline-entry").count() == 0
    page.select_option("#headlines-status-filter", "Court ruled")
    page.wait_for_timeout(500)
    assert page.locator("#headlines-view .headline-entry").count() == before

    # A domain-filtered tracker gets its own status dropdown next to the
    # domain one.
    _view(page, "deregulation")
    assert page.locator("#status-filter").is_visible()
    assert _option_texts(page, "#status-filter") == ["Where it stands: all"] + STAGES
    n = page.locator("#entries .entry").count()
    assert n > 0
    assert page.locator("#entries .entry .status-pill").count() == n
    page.select_option("#status-filter", "Unchallenged")
    page.wait_for_timeout(300)
    assert page.locator("#entries .entry").count() == 0
    page.select_option("#status-filter", "")
    page.wait_for_timeout(300)
    assert page.locator("#entries .entry").count() == n

    # Global search: curated cards carry the pill too.
    page.fill("#global-search", "rule")
    page.wait_for_timeout(800)
    curated = page.locator("section.search-group").first
    assert curated.locator(".entry").count() > 0
    assert curated.locator(".entry .status-pill").count() == curated.locator(".entry").count()
    page.context.close()


def test_rows_use_compact_pills_at_phone_width(browser, site_url):
    page = _open(browser, site_url, inject=["prosecution.json"], width=400)
    compact = page.eval_on_selector_all(
        "#headlines-view .headline-entry[data-tracker='prosecution'] .status-pill",
        "els => els.map(e => [(" + PILL_VISIBLE_JS + ")(e),"
        " e.querySelector('.sr-only') && e.querySelector('.sr-only').textContent.trim(),"
        " e.getAttribute('title')])")
    assert compact
    # Phone width: the short word shows; the full name is the .sr-only text and the title.
    assert all(c == ["Ruled", "Court ruled", "Court ruled"] for c in compact), compact[:3]
    page.context.close()
