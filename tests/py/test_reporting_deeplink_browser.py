"""Browser tests for deep links to Reporting cards (connector spec sec-7.2): a recent and an old
item open and highlight, an unknown or hidden-category id shows the note, curated links still work,
Headlines jump and Back reach an old item. Served from this repo on a free port; skips without
Playwright/Chromium."""

import functools
import http.server
import json
import pathlib
import threading

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

SITE_DIR = pathlib.Path(__file__).parents[2]
CURATED_ID = "bondi-tirrell-ethics-jack-smith-purge-2025"
NOTE = "isn't on TAP's Reporting tab"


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


def _goto(browser, site_url, fragment):
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{site_url}/index.html?cards=0" + (f"#{fragment}" if fragment else ""), wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page, errors


def _goto_highlighted(browser, site_url, tracker, item):
    """Open a deep link and wait for its card's highlight itself, not a fixed
    sleep: the highlight lasts DEEP_LINK_HIGHLIGHT_MS (2.5s) from when the
    card opens, and networkidle + 1.5s sometimes ran past it (flaky, 2026-12-04)."""
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{site_url}/index.html?cards=0#{tracker}/{item}")
    page.wait_for_selector(f'.entry.deep-linked[data-entry-id="{item}"]', timeout=15000)
    return page, errors


def _ids(page):
    """(ids drawn on the Reporting tab's default list, every visible Reporting id oldest first)."""
    return page.evaluate("""() => [
        [...document.querySelectorAll('#entries .entry[data-entry-id]')].map(e => e.dataset.entryId),
        [...TRACKERS.tracker.data].sort((a, b) => (a.date || '').localeCompare(b.date || '')).map(e => e.id)]""")


HIDDEN_ID = "aaaaaaaaaaaaaaaa"


def _goto_with_hidden_item(browser, site_url, fragment):
    """Like _goto, but data/tracker.json gains one item under a category the
    site removes ("Announcement"). Since 2026-12-04 the published data has
    none left (TAP assigns them real categories), so the test supplies its own."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})

    def add_hidden(route):
        posts = json.loads(route.fetch().text())
        posts.append({"date": "2025-01-02", "title": "test", "url": "https://example.test/p",
                      "entries": [{"id": HIDDEN_ID, "date": "2025-01-02", "category": "Announcement",
                                   "what_happened": "Housekeeping."}]})
        route.fulfill(status=200, content_type="application/json", body=json.dumps(posts))

    context.route("**/data/tracker.json", add_hidden)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{site_url}/index.html?cards=0#{fragment}", wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page, errors


def test_a_recent_reporting_link_opens_and_highlights_its_card(browser, site_url):
    page, errors = _goto(browser, site_url, "tracker/x")  # land on Reporting to learn a drawn id
    drawn, _ = _ids(page)
    page, errors = _goto_highlighted(browser, site_url, "tracker", drawn[0])
    card = page.locator(f'.entry[data-entry-id="{drawn[0]}"]')
    assert card.count() == 1
    assert "open" in card.get_attribute("class")
    assert page.locator(".deep-link-note").count() == 0
    assert errors == []


def test_an_old_reporting_item_past_the_render_cap_is_drawn_and_opened(browser, site_url):
    page, _ = _goto(browser, site_url, "tracker/x")
    drawn, every = _ids(page)
    old = next(i for i in every if i not in set(drawn))  # the oldest undrawn item, from 2025
    page, errors = _goto_highlighted(browser, site_url, "tracker", old)
    card = page.locator(f'.entry[data-entry-id="{old}"]')
    assert card.count() == 1
    assert "linked-item" in card.get_attribute("class") and "open" in card.get_attribute("class")
    assert "deep-linked" in card.get_attribute("class")
    assert page.locator("#entries > .entry").first.get_attribute("data-entry-id") == old
    # Once the highlight ends the card must still say why it sits above newer items.
    assert card.locator(".linked-item-tag").text_content().strip() == "Linked item"
    assert errors == []


@pytest.mark.parametrize("which", ["unknown", "hidden"])
def test_an_unknown_or_hidden_reporting_id_shows_the_note(browser, site_url, which):
    if which == "unknown":
        page, errors = _goto(browser, site_url, "tracker/ffffffffffffffff")
    else:
        page, errors = _goto_with_hidden_item(browser, site_url, "tracker/" + HIDDEN_ID)
    note = page.locator("#entries > .deep-link-note")
    assert note.count() == 1 and NOTE in note.inner_text()
    assert page.evaluate("activeTracker") == "tracker"
    assert errors == []


def test_curated_links_still_open_and_now_highlight(browser, site_url):
    # Not _goto: its networkidle now also waits out the background full-entry
    # downloads, which can outlast the DEEP_LINK_HIGHLIGHT_MS highlight.
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{site_url}/index.html?cards=0#prosecution/{CURATED_ID}", wait_until="domcontentloaded")
    page.wait_for_function("curatedLoaded === true", timeout=60000)
    card = page.locator(f'.entry[data-entry-id="{CURATED_ID}"]')
    assert "open" in card.get_attribute("class") and "deep-linked" in card.get_attribute("class")
    assert errors == []


def test_the_highlight_fades(browser, site_url):
    page, _ = _goto(browser, site_url, "prosecution/" + CURATED_ID)
    page.wait_for_timeout(page.evaluate("DEEP_LINK_HIGHLIGHT_MS") + 300)
    assert page.locator(".entry.deep-linked").count() == 0
    # The transition must outlive the class, or the highlight snaps off instead of fading.
    card = page.locator(f'.entry[data-entry-id="{CURATED_ID}"]')
    assert card.evaluate("c => getComputedStyle(c).transitionDuration") != "0s"


def test_reporting_cards_offer_copy_link_with_their_id(browser, site_url):
    page, _ = _goto(browser, site_url, "tracker/x")
    drawn, _ = _ids(page)
    btn = page.locator(f'.entry[data-entry-id="{drawn[0]}"] .share-link-btn')
    assert btn.get_attribute("data-share-tracker") == "tracker"
    assert page.evaluate("([t, i]) => buildShareUrl(t, i)", ["tracker", drawn[0]]).endswith("#tracker/" + drawn[0])


def test_a_second_link_replaces_the_first_drawn_card_and_back_redraws_it(browser, site_url):
    page, _ = _goto(browser, site_url, "tracker/x")
    drawn, every = _ids(page)
    old = [i for i in every if i not in set(drawn)][:2]
    page.evaluate("(id) => { history.pushState({type: 'entry', tracker: 'tracker', id}, '', location.href);"
                  " goToTrackerHome('tracker'); openCardById(id); }", old[0])
    page.evaluate("(id) => { history.pushState({type: 'entry', tracker: 'tracker', id}, '', location.href);"
                  " goToTrackerHome('tracker'); openCardById(id); }", old[1])
    assert page.locator(".entry.linked-item").count() == 1
    assert page.locator(f'.entry[data-entry-id="{old[1]}"]').count() == 1
    page.go_back()
    page.wait_for_timeout(800)
    assert page.locator(".entry.linked-item").count() == 1
    assert page.locator(f'.entry[data-entry-id="{old[0]}"].open').count() == 1


def test_a_headlines_jump_to_an_old_reporting_row_opens_it_and_back_forward_replay(browser, site_url):
    """The real Headlines button, not a simulated jump: load Headlines rows until a Reporting row whose
    card is outside the 300 drawn appears, click it, then Back (Headlines) and Forward (the card again)."""
    page, errors = _goto(browser, site_url, "")  # the plain page; Headlines is reached from there
    page.evaluate("selectDatabaseTab('headlines')")
    page.wait_for_timeout(800)
    page.locator("#feed-tab-reporting").click()  # Reporting rows live on their own Records tab now
    page.wait_for_timeout(500)
    for _ in range(15):
        more = page.locator("#headlines-load-more-btn")
        if not more.is_visible():
            break
        more.click()
        page.wait_for_timeout(300)
    # The headline text opens the entry (2026-11-15; was the tracker chip).
    buttons = page.locator('.headline-entry[data-tracker="tracker"] .headline-row-text')
    last = next((i for i in range(buttons.count() - 1, -1, -1)
                 if buttons.nth(i).is_visible()), None)
    if last is None:
        pytest.skip("no visible Reporting row among the loaded Headlines rows")
    buttons.nth(last).click()
    page.wait_for_timeout(1000)
    item = page.evaluate("history.state.id")
    if page.locator(f'#entries > .entry:not(.linked-item)[data-entry-id="{item}"]').count():
        pytest.skip("the oldest loaded Reporting row is among the 300 drawn")
    assert page.locator(f'.entry.linked-item.open[data-entry-id="{item}"]').count() == 1
    page.go_back()
    page.wait_for_timeout(1000)
    assert page.evaluate("activeTracker") == "headlines"
    page.go_forward()
    page.wait_for_timeout(1000)
    assert page.locator(f'.entry.linked-item.open[data-entry-id="{item}"]').count() == 1
    assert page.locator(".entry.linked-item").count() == 1
    assert errors == []


# --- "Triage this" button (2026-10-17) ---
# The committed TRIAGE_FORM is now configured (real Google Form, 2026-10-17). Tests never
# submit to it: each case rewrites the committed line in the served HTML (the file on disk is
# untouched) to either an EMPTY form (button hidden) or a DUMMY form pointing at example.invalid.
COMMITTED_TRIAGE = (
    'const TRIAGE_FORM = {\n'
    '  action: "https://docs.google.com/forms/d/e/1FAIpQLSfCs7t0aFJdiNTJWn719TId9zC0UEHOVOtI6epncgAIEm1knQ/formResponse",\n'
    '  postId: "entry.136952817",\n'
    '  postTitle: "entry.1751102515",\n'
    '  requester: "entry.1026576232",\n'
    '};'
)
EMPTY_TRIAGE = 'const TRIAGE_FORM = { action: "", postId: "", postTitle: "", requester: "" };'
DUMMY_TRIAGE = ('const TRIAGE_FORM = { action: "https://example.invalid/formResponse", '
                'postId: "entry.1", postTitle: "entry.2", requester: "entry.3" };')


def _goto_with_triage(browser, site_url, configured):
    """Load the Reporting tab with TRIAGE_FORM swapped in the served HTML:
    `configured=True` -> DUMMY_TRIAGE (button shows); `configured=False` -> EMPTY_TRIAGE (hidden)."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})

    def fulfil(route):
        body = (SITE_DIR / "index.html").read_text(encoding="utf-8")
        assert COMMITTED_TRIAGE in body
        replacement = DUMMY_TRIAGE if configured else EMPTY_TRIAGE
        route.fulfill(body=body.replace(COMMITTED_TRIAGE, replacement), content_type="text/html")
    context.route("**/index.html*", fulfil)
    # Don't let the dummy form submission leave the machine.
    context.route("https://example.invalid/**", lambda r: r.fulfill(status=200, body="ok"))
    page = context.new_page()
    page.goto(f"{site_url}/index.html?cards=0#tracker/x", wait_until="networkidle")
    page.wait_for_timeout(1500)
    return page


def test_no_triage_button_while_the_form_is_unconfigured(browser, site_url):
    page = _goto_with_triage(browser, site_url, configured=False)
    assert page.locator("#entries .entry").count() > 0
    assert page.locator(".triage-btn").count() == 0


def test_triage_button_shows_and_locks_when_configured(browser, site_url, first_triageable):
    page = _goto_with_triage(browser, site_url, configured=True)
    # The card's detail (and its Triage button) is built when it is first opened.
    # First card that still has a Triage button (promoted cards have none).
    item = first_triageable(page, "#entries .entry")
    card = page.locator(f'#entries .entry[data-entry-id="{item}"]')
    card.locator(".entry-head").first.click()
    btn = card.locator(".triage-btn").first
    assert btn.text_content() == "Triage this"  # text_content: the opened button is CSS-uppercased
    post_id = btn.get_attribute("data-post-id")
    btn.evaluate("b => b.click()")  # card is open (opened above); click without needing it visible
    assert btn.is_disabled()
    assert page.evaluate("(id) => localStorage.getItem('tap-triage-requested:' + id)", post_id) == "1"
    assert page.locator("#triage-hidden-post-id").get_attribute("name") == "entry.1"
    page.wait_for_timeout(1200)
    assert btn.text_content() == "Queued, thanks ✓"


def test_empty_tfs_tab_says_no_entries_yet_but_other_empties_keep_the_filter_message(browser, site_url):
    """An empty Trump Family tab says "No entries yet", not "try a different search"
    (was the OEA tab until OEA's retirement, 2026-11-19)."""
    page, errors = _goto(browser, site_url, "")
    # Force the empty-data case regardless of what trumpfamily.json holds today.
    page.evaluate("() => { TRACKERS.trumpfamily.data = []; switchToTracker('trumpfamily'); }")
    page.wait_for_timeout(300)
    assert page.locator("#entries .empty-state").inner_text().strip() == "No entries yet."
    # A tracker with data and a search matching nothing keeps the generic message.
    page.evaluate("() => switchToTracker('deregulation')")
    page.fill("#search", "zzzqqqxxxnomatch")
    page.wait_for_timeout(600)
    assert "No entries match" in page.locator("#entries .empty-state").inner_text()
    assert not errors
