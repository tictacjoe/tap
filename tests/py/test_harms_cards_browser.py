"""Harms view as tracker-style cards (2026-12-03; spec tap-data/docs/
superpowers/specs/2026-12-03-harms-illegality-cards-design.md). With
?cards=1 each harm is a card (certainty tag + tracker chip, headline link,
Harms line) in the 46rem desktop column; without it the one-line rows stay.
Server/browser fixtures copied from test_cards_browser.py; skips without
Playwright/Chromium."""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

# 46rem in px, plus a pixel of rounding slack (same as test_cards_browser.py).
_CAP = "parseFloat(getComputedStyle(document.documentElement).fontSize) * 46 + 1"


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


def _harms(browser, site_url, query="?cards=1", **ctx):
    """Open #harms; returns (page, errors) with page and console errors collected."""
    context = browser.new_context(**(ctx or {"viewport": {"width": 1440, "height": 900}}))
    page = context.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html" + query + "#harms", wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page, errors


def test_harms_cards_under_flag(browser, site_url):
    page, errors = _harms(browser, site_url)
    assert page.locator(".harm-card").count() > 0
    assert page.locator(".harm-row").count() == 0
    got = page.evaluate("""() => {
      const cap = """ + _CAP + """;
      const box = document.querySelector('#entries');
      const cs = getComputedStyle(box), r = box.getBoundingClientRect();
      const mid = r.left + parseFloat(cs.paddingLeft) + (r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)) / 2;
      const list = document.querySelector('#entries .harms-list').getBoundingClientRect();
      return { cap, w: list.width, off: Math.abs(list.left + list.width / 2 - mid) };
    }""")
    assert got["w"] <= got["cap"], got
    assert got["off"] <= 2, got
    assert errors == []
    page.context.close()


def test_harms_rows_without_flag(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=0")
    assert page.locator(".harm-row").count() > 0
    assert page.locator(".harm-card").count() == 0
    page.context.close()


def test_harm_card_headline_opens_entry(browser, site_url):
    page, errors = _harms(browser, site_url)
    link = page.locator(".harm-card .card-what").first
    key, entry_id = link.get_attribute("data-tracker-key"), link.get_attribute("data-id")
    link.click()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == key
    assert page.locator(".entry.open").count() >= 1
    assert entry_id
    assert errors == []
    page.context.close()


def test_harm_card_chip_opens_tracker(browser, site_url):
    page, errors = _harms(browser, site_url)
    chip = page.locator(".harm-card .card-chip-btn").first
    key = chip.get_attribute("data-goto-tracker")
    chip.click()
    page.wait_for_timeout(800)
    assert page.evaluate("activeTracker") == key
    assert errors == []
    page.context.close()


def test_harms_cards_fit_phone(browser, site_url):
    page, errors = _harms(browser, site_url, viewport={"width": 360, "height": 780},
                          device_scale_factor=3, is_mobile=True, has_touch=True)
    assert page.locator(".harm-card").count() > 0
    assert page.evaluate("[innerWidth, document.documentElement.scrollWidth]") == [360, 360]
    assert errors == []
    page.context.close()


def test_averted_headline_is_not_bold(browser, site_url):
    # Georgia has no 600 face, so 600 renders Bold; averted reads at 400.
    page, errors = _harms(browser, site_url)
    weight = page.evaluate("getComputedStyle(document.querySelector('.harm-card.harm-line-averted .card-what')).fontWeight")
    assert weight == "400"
    page.context.close()


def test_harm_cards_show_tracker_card_lines(browser, site_url):
    # Closed harm cards carry Who / Harms / At issue / Status like tracker
    # cards (Joe, 2026-12-04); on live data most cards have all four.
    page, errors = _harms(browser, site_url)
    got = page.evaluate("""() => {
      const cards = [...document.querySelectorAll('.harm-card')];
      const has = c => cards.filter(x => x.querySelector('.card-line.' + c)).length;
      const ordered = cards.every(x => {
        const ix = ['card-resp', 'card-harm', 'card-issue', 'card-status']
          .map(c => { const el = x.querySelector('.' + c); return el ? [...x.children].indexOf(el) : null; })
          .filter(i => i !== null);
        return ix.every((v, i) => i === 0 || ix[i - 1] < v);
      });
      return { n: cards.length, resp: has('card-resp'), harm: has('card-harm'),
               issue: has('card-issue'), status: has('card-status'), ordered };
    }""")
    assert got["harm"] == got["n"], got
    assert got["resp"] > got["n"] * 0.8, got
    assert got["issue"] > got["n"] * 0.5, got
    assert got["status"] > got["n"] * 0.8, got
    assert got["ordered"], got
    assert errors == []
    page.context.close()


# Kind filter (2026-12-06; spec tap-data/docs/superpowers/specs/
# 2026-12-06-harms-kind-filter-design.md).
_ROW_KINDS = """(sel) => [...document.querySelectorAll(sel)].map(a => {
  const cfg = TRACKERS[a.dataset.trackerKey];
  const e = cfg.data.find(x => String(x[cfg.idField]) === a.dataset.id);
  return e.glance.harm.kind;
})"""


def _first_kind(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('#harms-kind option')].map(o => o.value).find(v => v)")


def test_kind_filter_narrows_and_keeps_focus(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=0")
    before = page.locator(".harm-entry-link").count()
    k = _first_kind(page)
    page.focus("#harms-kind")
    page.select_option("#harms-kind", k)
    page.wait_for_timeout(300)
    kinds = page.evaluate(_ROW_KINDS, ".harm-entry-link")
    assert kinds and set(kinds) == {k}
    assert len(kinds) < before
    assert page.evaluate("document.activeElement.id") == "harms-kind"
    assert errors == []
    page.context.close()


def test_kind_filter_survives_back(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=0")
    k = _first_kind(page)
    page.select_option("#harms-kind", k)
    page.wait_for_timeout(300)
    page.locator(".harm-entry-link").first.click()
    page.wait_for_timeout(500)
    page.go_back()
    page.wait_for_timeout(800)
    assert page.input_value("#harms-kind") == k
    assert set(page.evaluate(_ROW_KINDS, ".harm-entry-link")) == {k}
    assert errors == []
    page.context.close()


def test_kind_filter_resets_on_fresh_open(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=0")
    k = _first_kind(page)
    page.select_option("#harms-kind", k)
    page.wait_for_timeout(300)
    page.evaluate("switchToTracker('harms')")
    page.wait_for_timeout(300)
    assert page.input_value("#harms-kind") == ""
    assert errors == []
    page.context.close()


def test_kind_filter_in_cards(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=1")
    # All kinds (the default) highlights every card's Harms line too.
    assert page.locator(".harm-card .card-harm mark.card-hl").count() == page.locator(".harm-card").count() > 0
    k = _first_kind(page)
    page.select_option("#harms-kind", k)
    page.wait_for_timeout(300)
    kinds = page.evaluate(_ROW_KINDS, ".harm-card .harm-entry-link")
    assert kinds and set(kinds) == {k}
    # Each card's Harms line value is highlighted (Joe 2026-12-06).
    got = page.evaluate("""() => {
      const marks = [...document.querySelectorAll('.harm-card .card-harm mark.card-hl')];
      return { marks: marks.length, cards: document.querySelectorAll('.harm-card').length,
               bg: marks.length ? getComputedStyle(marks[0]).backgroundColor : '' };
    }""")
    assert got["marks"] == got["cards"] == len(kinds), got
    assert got["bg"] not in ("", "rgba(0, 0, 0, 0)", "transparent"), got
    assert errors == []
    page.context.close()


_HSORT = ".harms-controls .card-sort-select"


# Certainty dropdown and the Sort dropdown beside it (dropdown consistency,
# 2026-12-06; one Sort dropdown instead of buttons, same day).
def test_harms_cards_sort_dropdown_and_no_key(browser, site_url):
    page, errors = _harms(browser, site_url)
    assert page.locator(".harms-key").count() == 0
    labels = page.eval_on_selector_all(_HSORT + " option", "os => os.map(o => o.textContent)")
    assert labels == [
        "Certainty: documented first", "Certainty: averted first",
        "Updated: newest first", "Updated: oldest first",
        "Tracker: A to Z", "Tracker: Z to A"], labels
    # Default is newest first (Joe, 2026-12-16).
    assert page.input_value(_HSORT) == "updated:desc"
    page.focus(_HSORT)
    page.select_option(_HSORT, "certainty:asc")
    page.wait_for_timeout(300)
    assert page.evaluate("document.activeElement.className") == "card-sort-select"
    assert page.input_value(_HSORT) == "certainty:asc"
    assert errors == []
    page.context.close()


def test_harms_cards_certainty_and_sort_survive_back(browser, site_url):
    page, errors = _harms(browser, site_url)
    page.select_option(_HSORT, "updated:desc")
    page.wait_for_timeout(300)
    page.focus("#harms-certainty")
    page.select_option("#harms-certainty", "alleged")
    page.wait_for_timeout(300)
    assert page.evaluate("document.activeElement.id") == "harms-certainty"
    certs = page.evaluate("[...document.querySelectorAll('.harm-card .harm-cert')].map(e => e.textContent)")
    assert certs and set(certs) == {"Alleged"}
    page.locator(".harm-card .card-what").first.click()
    page.wait_for_timeout(500)
    page.go_back()
    page.wait_for_timeout(800)
    assert page.input_value("#harms-certainty") == "alleged"
    assert page.input_value(_HSORT) == "updated:desc"
    assert errors == []
    page.context.close()


def test_harms_old_layout_keeps_key_box(browser, site_url):
    page, errors = _harms(browser, site_url, query="?cards=0")
    assert page.locator(".harms-key").count() == 1
    assert page.locator("#harms-certainty").count() == 0
    page.context.close()
