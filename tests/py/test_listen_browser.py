"""Browser tests for the Listen button and its player bar (spec:
tap-data/docs/superpowers/specs/2026-10-31-tap-entry-listen-button-design.md;
since 2026-12-19 the button sits on the full-story card and reads only the
story, one player section per paragraph).
The site is served from this repo's own directory on a free port. Real speech
can't be heard or checked in a headless browser, so an init script swaps in a
fake speechSynthesis that records every utterance it is handed and never
finishes one on its own -- the reading stays "in progress" for as long as the
test needs. A second variant removes speech entirely, as on a browser without
it. Skips if Playwright or Chromium is missing."""

import functools
import http.server
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]

# The Listen button is switched off site-wide (LISTEN_BUTTON_ON = false in
# index.html, 2026-11-15); this flag turns it back on for these tests.
_LISTEN_ON = "window.__TAP_LISTEN_ON = true;"

_FAKE_SPEECH = """(() => {
    window.__spoken = [];
    window.__cancels = 0;
    window.SpeechSynthesisUtterance = function (text) { this.text = text; };
    const synth = {
        speaking: false, pending: false, paused: false,
        speak(u) { window.__spoken.push(u.text); this.speaking = true; },
        cancel() { window.__cancels++; this.speaking = false; },
        pause() { this.paused = true; },
        resume() { this.paused = false; },
        getVoices() { return []; },
        addEventListener() {},
    };
    Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
})();"""

_NO_SPEECH = """(() => {
    Object.defineProperty(window, 'speechSynthesis', { value: undefined, configurable: true });
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: undefined, configurable: true });
})();"""

_SELECT_VIEW = """(value) => {
    const select = document.getElementById('tabs');
    select.value = value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
}"""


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


def _open(browser, site_url, view="prosecution", speech=True, viewport=None, listen_on=True, n=2):
    """Cards layout (the default); opens the tab's first n cards and their
    "What happened" folds, so each story card's buttons are on screen."""
    context = browser.new_context(viewport=viewport or {"width": 1280, "height": 900})
    if listen_on:
        context.add_init_script(_LISTEN_ON)
    context.add_init_script(_FAKE_SPEECH if speech else _NO_SPEECH)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)
    page.evaluate(f"goToTrackerHome('{view}')")
    page.wait_for_timeout(800)
    page.evaluate(f"ensureFullEntries(TRACKERS['{view}'].trackerKey || TRACKERS['{view}'].kind)")
    page.wait_for_timeout(800)
    # openEntryCard, not a click on the head (which can land on a Who link).
    # Phone width opens one card full screen, so only one there.
    page.evaluate("""n => [...document.querySelectorAll('#entries .entry-cardmode')].slice(0, n)
        .forEach(c => { openEntryCard(c); const f = c.querySelector('.opened-story > details.opened-fold');
                        if (f) f.open = true; })""", n)
    page.wait_for_timeout(600)
    return page, errors


def _listen_buttons(page):
    return page.locator(".entry .opened-story .story-listen-btn:visible")


def _story_paras(page, i=0):
    return page.evaluate("""i => [...document.querySelectorAll('#entries .entry-cardmode.open')][i]
        .querySelector('.opened-story').querySelectorAll('p').length""", i)


def test_listen_reads_only_the_story(browser, site_url):
    page, errors = _open(browser, site_url)
    assert page.locator("#listen-bar").is_hidden()
    _listen_buttons(page).first.click()
    bar = page.locator("#listen-bar")
    assert bar.is_visible()
    n = _story_paras(page)
    assert bar.locator(".listen-bar-section").inner_text() == f"Full story, part 1 of {n}"
    assert bar.locator(".listen-bar-title").inner_text().strip() != ""
    assert "Keep your screen on while listening." in bar.locator(".listen-bar-note").inner_text()
    first_para = page.evaluate("""() => document.querySelector('#entries .entry-cardmode.open .opened-story p')
        .textContent.replace(/\\s+/g, ' ').trim()""")
    spoken = page.evaluate("window.__spoken[0]")
    # Spoken text starts with the story's first words, not a tracker name or
    # "At a glance" (the old whole-entry script).
    assert not spoken.startswith("Cabinet-Level Accountability.")
    assert first_para.split()[0].strip("*") in spoken.split()[0] or spoken.split()[0] in first_para
    assert page.evaluate("document.body.classList.contains('listen-active')")
    assert errors == []


def test_no_listen_at_entry_top(browser, site_url):
    page, _ = _open(browser, site_url)
    assert page.locator(".entry .entry-row-tools .listen-btn, .entry .entry-row-tools .story-listen-btn").count() == 0
    assert _listen_buttons(page).count() > 0


def test_listen_click_does_not_toggle_card(browser, site_url):
    page, _ = _open(browser, site_url)
    btn = _listen_buttons(page).first
    card = btn.locator("xpath=ancestor::*[contains(concat(' ', @class, ' '), ' entry ')][1]")
    before = "open" in (card.get_attribute("class") or "").split()
    btn.click()
    after = "open" in (card.get_attribute("class") or "").split()
    assert before == after


def test_reading_survives_tab_switch(browser, site_url):
    page, _ = _open(browser, site_url)
    _listen_buttons(page).first.click()
    cancels = page.evaluate("window.__cancels")
    page.evaluate("goToTrackerHome('deregulation')")
    page.wait_for_timeout(600)
    assert page.locator("#listen-bar").is_visible()
    assert page.evaluate("window.__cancels") == cancels


def test_next_and_stop(browser, site_url):
    page, _ = _open(browser, site_url)
    _listen_buttons(page).first.click()
    section = page.locator("#listen-bar .listen-bar-section")
    first = section.inner_text()
    if _story_paras(page) > 1:
        page.locator("#listen-bar .listen-next").click()
        assert section.inner_text() != first
    toggle = page.locator("#listen-bar .listen-toggle")
    assert toggle.inner_text() == "Pause"
    toggle.click()
    assert toggle.inner_text() == "Resume"
    page.locator("#listen-bar .listen-stop").click()
    assert page.locator("#listen-bar").is_hidden()
    assert not page.evaluate("document.body.classList.contains('listen-active')")


def test_second_entry_replaces_first(browser, site_url):
    page, _ = _open(browser, site_url)
    buttons = _listen_buttons(page)
    buttons.nth(0).click()
    title = page.locator("#listen-bar .listen-bar-title")
    first_title = title.inner_text()
    cancels = page.evaluate("window.__cancels")
    buttons.nth(1).click()
    assert title.inner_text() != first_title
    assert page.evaluate("window.__cancels") > cancels


def test_same_entry_button_toggles_pause(browser, site_url):
    page, _ = _open(browser, site_url)
    btn = _listen_buttons(page).first
    btn.click()
    count = page.evaluate("window.__spoken.length")
    btn.click()
    assert page.locator("#listen-bar .listen-toggle").inner_text() == "Resume"
    assert page.evaluate("window.__spoken.length") == count


def test_no_button_without_speech(browser, site_url):
    page, errors = _open(browser, site_url, speech=False)
    assert page.locator(".entry .opened-story .story-copy-btn:visible").count() > 0
    assert _listen_buttons(page).count() == 0
    assert errors == []


def test_button_on_by_default(browser, site_url):
    # Default site state: the switch is on (2026-12-19), so with speech
    # available story cards get a Listen button without the test flag.
    page, errors = _open(browser, site_url, listen_on=False)
    assert _listen_buttons(page).count() > 0
    assert errors == []


@pytest.mark.parametrize("view", ["govservices", "deregulation", "trumpfamily", "dai"])
def test_button_on_every_curated_tracker(browser, site_url, view):
    page, _ = _open(browser, site_url, view=view, n=1)
    assert _listen_buttons(page).count() == 1


def test_bar_fits_phone_width(browser, site_url):
    page, _ = _open(browser, site_url, viewport={"width": 390, "height": 844}, n=1)
    _listen_buttons(page).first.click()
    assert page.locator("#listen-bar").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    box = page.locator("#listen-bar").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
