"""
iOS focus-zoom regression test: every field a phone reader can type in or
pick from must have a computed font-size of at least 16px.

iOS Safari zooms the whole page in when a focused <input>, <textarea> or
<select> is under 16px, and doesn't zoom back out when focus leaves. On this
site that is easy to trip: `html { font-size: 80% }` makes 1rem 12.8px, so a
field styled "0.95rem" is really 12.16px. Before the fix (2026-12-07) the top
search box was 13.44px, the tracker and Possible illegality search boxes
12.16px, the Suggest-a-topic fields 11.52px, and every old-layout dropdown
10.24px. Cards-mode dropdowns were already 16px on phones (dropdown polish).

The fix is one touch-only floor in index.html ("iOS focus-zoom floor"). Delete
it and this test fails for every one of those fields. Landscape is checked too:
an iPhone on its side is 844px wide, past the 600px phone breakpoint, so the
floor also has to apply on any coarse pointer.

Like test_mobile_overflow.py, it serves this repo's own directory on a free
local port and skips if Playwright or its Chromium build is not installed.
"""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

MIN_PX = 16


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep pytest output pristine
        pass


@pytest.fixture(scope="module")
def site_url():
    handler = functools.partial(_QuietHandler, directory=str(pathlib.Path(__file__).parents[2]))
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


# Every text-entry field and dropdown that is rendered, plus the Suggest-a-topic
# modal's two fields (closed at load, so not rendered, but a reader opens it).
# The hidden Google Form relay inputs sit in display:none forms and are never
# focusable, so the rendered check leaves them out.
_SMALL_FIELDS = """(min) => {
  const sel = 'input[type=text], input[type=search], input[type=url], textarea, select';
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    if (!el.getClientRects().length && !el.closest('.suggest-modal')) continue;
    const px = parseFloat(getComputedStyle(el).fontSize);
    if (px < min) out.push((el.id ? '#' + el.id : el.tagName.toLowerCase()) + ' ' + px + 'px');
  }
  return out;
}"""

# Same view switch as test_mobile_overflow.py: the page listens for change on
# the (hidden) #tabs select.
_SELECT_VIEW = """(value) => {
    const select = document.getElementById('tabs');
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
}"""


@pytest.mark.parametrize("layout", ["", "?cards=0"], ids=["cards", "old-layout"])
@pytest.mark.parametrize("size", [(390, 844), (844, 390)], ids=["portrait", "landscape"])
def test_no_phone_field_is_under_16px(site_url, browser, layout, size):
    width, height = size
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=3, is_mobile=True, has_touch=True,
    )
    try:
        page = context.new_page()
        page.goto(site_url + layout, wait_until="networkidle")
        page.wait_for_timeout(1500)
        views = page.evaluate("() => [...document.querySelectorAll('#tabs option')].map(o => o.value)")
        assert len(views) >= 5, f"expected the database views to be listed, got {views}"

        small = {}
        for value in views:
            page.evaluate(_SELECT_VIEW, value)
            page.wait_for_timeout(900)
            for field in page.evaluate(_SMALL_FIELDS, MIN_PX):
                small.setdefault(field, []).append(value or "(choose)")
        assert not small, f"fields under {MIN_PX}px (iOS zooms on focus): {small}"
    finally:
        context.close()
