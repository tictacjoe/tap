"""One search box (spec tap-data docs/superpowers/specs/2026-12-07-one-search-box-design.md).

In the cards layout the big search box (#global-search) is the only search box.
The Tracker menu decides what it searches: a scoped view (one curated tracker,
Claim-checks, Possible illegality) narrows itself and the count line says how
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
    handler = functools.partial(_QuietHandler, directory=str(pathlib.Path(__file__).parent))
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
