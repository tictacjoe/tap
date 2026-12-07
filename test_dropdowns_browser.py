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


def _tracker(browser, site_url, key, tail=""):
    page, errors = _open(browser, site_url, tail)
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
