"""Browser tests for the card list (cards redesign phase 2, 2026-12-02;
spec tap-data/docs/superpowers/specs/2026-12-02-cards-redesign-design.md).
With ?cards=1 the curated tracker tabs, the Records "TAP entries" feed and
search results draw cards under a five-button sort row (Started, Updated,
Status, Tracker, Responsible); without it the old layout is unchanged. The
site is served from this repo's own directory on a free port. Skips if
Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parent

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


def _sort(page, key, sel="#entries"):
    page.click(f'{sel} .card-sort[data-sort="{key}"]')
    page.wait_for_timeout(300)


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
    return [b.strip() for b in page.locator(f"{sel} .card-sort").all_inner_texts()]


# --- Task 4: sort row, tracker tabs -------------------------------------------

def test_sort_bar_has_five_buttons_in_order(browser, site_url):
    page = _open_tab(browser, site_url)
    assert _bar_labels(page) == ["Started", "Updated ▼", "Status", "Tracker", "Responsible"]
    page.context.close()


def test_default_sort_is_updated_newest_first(browser, site_url):
    page = _open_tab(browser, site_url)
    keys = _keys(page, "updated")
    assert len(keys) > 10
    assert _ordered(keys, "desc")
    page.context.close()


def test_clicking_active_sort_flips_direction(browser, site_url):
    page = _open_tab(browser, site_url)
    _sort(page, "updated")
    assert page.locator('#entries .card-sort[data-sort="updated"]').inner_text().strip().endswith("▲")
    assert page.locator('#entries .card-sort[data-sort="updated"]').get_attribute("aria-pressed") == "true"
    assert _ordered(_keys(page, "updated"), "asc")
    page.context.close()


@pytest.mark.parametrize("key,first", [("started", "desc"), ("status", "asc"), ("responsible", "asc")])
def test_each_sort_orders_the_cards(browser, site_url, key, first):
    page = _open_tab(browser, site_url)
    _sort(page, key)
    keys = _keys(page, key)
    assert _ordered(keys, first), keys[:10]
    label = page.locator(f'#entries .card-sort[data-sort="{key}"]').inner_text().strip()
    assert label.endswith("▼" if first == "desc" else "▲")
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


def test_sort_bar_fits_a_360px_phone(browser, site_url):
    page = _open_tab(browser, site_url, viewport={"width": 360, "height": 740},
                     device_scale_factor=3, is_mobile=True, has_touch=True)
    _sort(page, "responsible")
    assert page.locator('#entries .card-sort[data-sort="responsible"]').inner_text().strip() == "Responsible ▲"
    fit = page.evaluate("""() => {
      const btns = [...document.querySelectorAll('#entries .card-sort')];
      return {
        tops: btns.map(b => b.getBoundingClientRect().top),
        clipped: btns.filter(b => b.scrollWidth > b.clientWidth).map(b => b.textContent),
        right: Math.max(...btns.map(b => b.getBoundingClientRect().right)),
        inner: window.innerWidth,
        scroll: document.documentElement.scrollWidth,
      };
    }""")
    assert len(set(round(t) for t in fit["tops"])) == 1, fit["tops"]
    assert fit["clipped"] == []
    assert fit["right"] <= 360
    assert fit["inner"] == 360 and fit["scroll"] <= 360, fit
    page.context.close()


def test_desktop_headers_sit_over_their_columns(browser, site_url):
    page = _open_tab(browser, site_url)
    offsets = page.evaluate("""() => {
      const card = [...document.querySelectorAll('#entries .entry-cardmode')]
        .find(c => c.querySelector('.card-status') && c.querySelector('.card-resp'));
      const cols = { started: '.card-col-started', updated: '.card-col-updated', status: '.card-status',
                     tracker: '.card-chip', responsible: '.card-resp' };
      const out = {};
      for (const [key, sel] of Object.entries(cols)) {
        const btn = document.querySelector('#entries .card-sort[data-sort="' + key + '"]');
        out[key] = Math.abs(btn.getBoundingClientRect().left - card.querySelector(sel).getBoundingClientRect().left);
      }
      out.entryIsButton = document.querySelector('#entries .card-sort-entry').tagName === 'BUTTON';
      out.entryShown = document.querySelector('#entries .card-sort-entry').getBoundingClientRect().width > 0;
      return out;
    }""")
    assert not offsets.pop("entryIsButton")
    assert offsets.pop("entryShown")
    assert all(v <= 4 for v in offsets.values()), offsets
    page.context.close()


def test_old_layout_without_the_flag(browser, site_url):
    page = _open_tab(browser, site_url, query="")
    assert page.locator("#entries .entry-cardmode").count() == 0
    assert page.locator("#entries .card-sort-bar").count() == 0
    assert page.locator("#entries .entry-row-header").count() == 1
    page.context.close()


def test_reporting_tab_keeps_its_rows_under_the_flag(browser, site_url):
    page = _open_tab(browser, site_url, key="tracker")
    page.wait_for_timeout(1500)
    assert page.locator("#entries .entry-cardmode").count() == 0
    assert page.locator("#entries .card-sort-bar").count() == 0
    page.context.close()
