"""Guided tours: the REAL tour content, played in a real browser (2026-12-08).

test_tours_browser.py tests the tour player with small fixture tours that it
injects (or routes in place of tours/tours.json). This file is the other
half: it loads the site's actual tours/tours.json, exactly as a visitor's
browser would, and checks that the tours Joe writes still work on the real
page and the real data. It is the test the pre-push hook runs, so a tour that
points at something the page no longer has (a renamed part, a deleted
showcase entry) fails here before it reaches the public site.

What it checks:
  1. tours/tours.json is fresh: it matches a fresh build of tours/*.md
     (run `python3 build_tours.py` after editing a tour).
  2. Every target, action and explanation name used in tours.json exists in
     tour.js's registries.
  3. Every tour, hidden ones included, plays from its first step to Finish:
     no step is skipped (each step's target is found) and no console error
     is logged along the way.
     Getting started's checks also pin the facts its text states about the
     showcase entry (Status "Court ruled", At issue "Violation found").
  4. Getting started still plays when the visitor starts it from a cluttered
     page (another tracker chosen, plus search text typed or another entry
     open: two variants, since the site cannot hold both at once).
  5. Getting started plays at phone size (390 x 844).

Unlike test_tours_browser.py this module never routes tours/tours.json: the
point is to test the real file. The fixtures (local http.server, browser,
page, phone_page) are copied here rather than imported from another test
module, following test_guide_hooks_browser.py.

Run:  pytest -q test_tours_content_browser.py
"""
import functools
import http.server
import json
import pathlib
import threading

import pytest

import build_tours

sync_api = pytest.importorskip("playwright.sync_api")

ROOT = pathlib.Path(__file__).parents[2]
TOURS_JSON = ROOT / "tours" / "tours.json"


def _load_tours():
    """The tours in tours/tours.json, or [] if the file is missing or broken.

    Read once at import, because pytest needs the slug list when it collects
    the parametrized test. A missing file gives an empty list (so the
    parametrized test collects nothing); test_tours_json_is_fresh and
    test_at_least_one_tour then fail instead, so nothing passes silently."""
    try:
        return json.loads(TOURS_JSON.read_text(encoding="utf-8")).get("tours", [])
    except (OSError, ValueError):
        return []


TOURS = {t["slug"]: t for t in _load_tours()}
ALL_SLUGS = sorted(TOURS)  # every tour, hidden ones included

# Console errors we ignore, and why. Only one kind: GoatCounter's script and
# beacon at gc.zgo.at, which fail when the test machine is offline or the
# request is blocked. They have nothing to do with tours. Every other console
# error, and every uncaught page error, fails the play test.
IGNORED_ERROR_HOSTS = ("gc.zgo.at",)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    """The standard static file server, minus its per-request log lines."""

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site_url():
    """Serve the site folder on a free local port for this module's tests."""
    handler = functools.partial(_Quiet, directory=str(ROOT))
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


def _open_site(browser, site_url, viewport):
    """A fresh page on the site at the given size, recording console errors.

    page.tour_errors collects 'error' console messages (minus the ignored
    hosts above) and uncaught exceptions ('pageerror'). _play() empties it
    before a tour starts, so only errors during the play count."""
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    page.tour_errors = []

    def on_console(msg):
        if msg.type != "error":
            return
        where = (msg.location or {}).get("url", "") + " " + msg.text
        if any(host in where for host in IGNORED_ERROR_HOSTS):
            return
        page.tour_errors.append(f"console: {msg.text} ({where.strip()})")

    page.on("console", on_console)
    page.on("pageerror", lambda exc: page.tour_errors.append(f"pageerror: {exc}"))
    page.goto(site_url + "/index.html", wait_until="networkidle")
    page.wait_for_timeout(1200)  # same settle time as the other browser tests
    return page


@pytest.fixture
def page(browser, site_url):
    page = _open_site(browser, site_url, {"width": 1440, "height": 900})
    yield page
    page.context.close()


@pytest.fixture
def phone_page(browser, site_url):
    """The site at phone size (390 x 844), as the page fixture does at desktop size."""
    page = _open_site(browser, site_url, {"width": 390, "height": 844})
    yield page
    page.context.close()


# ---------------------------------------------------------------- helpers

def _ctx(tour, step):
    """The same context tour.js's ctxFor() builds: the step's entry (after an
    open-entry switch), else the tour's showcase entry (if it names one),
    plus the step's target name."""
    entry = step.get("entry") or tour.get("entry") or {}
    return {"tracker": entry.get("tracker"), "id": entry.get("id"), "target": step["target"]}


def _settle(page):
    """Wait for the card to finish setting up its step.

    The player marks the card .tour-busy while a step's action runs (typing
    a search takes about a second, opening an entry may lazy-load detail)
    and adds .tour-ready once a step is rendered. Waiting on those, as
    _settle_typing in test_tours_browser.py does, beats a fixed sleep. Then
    a short pause past the player's 250 ms and 700 ms positioning passes."""
    page.wait_for_function(
        "document.querySelector('#tour-card.tour-ready') && "
        "!document.querySelector('#tour-card.tour-busy')", timeout=20000)
    page.wait_for_timeout(800)


# What each kind of Getting started step must leave on the page, beyond
# "the target exists". A target such as search-results (#entries) is always
# there, so finding it proves little: these checks look at the outcome. They
# are keyed by (target, action name), not by step number or title, so Joe can
# reword or reorder the tour without touching this file. Each value is a list
# of (description, JS function body) pairs; the body gets `ctx` (the step's
# context, holding the showcase entry's id) and returns true when all is well.
SHOWCASE_IN_RESULTS = ("the showcase entry's card is in the results",
                       "return !!document.querySelector('#entries .entry[data-entry-id=\"' + ctx.id + '\"]');")
NOT_SCOPED = ("search covers all trackers (no single tracker selected)",
              "return !isScopedSearchView(activeTracker, TRACKERS, ILLEGALITY_VIEW) && "
              "document.getElementById('global-search').placeholder === 'Search text';")
GETTING_STARTED_CHECKS = {
    ("search-box", "type-search"): [SHOWCASE_IN_RESULTS, NOT_SCOPED],
    ("search-results", None): [
        SHOWCASE_IN_RESULTS,
        ("the results show the TAP entries and Reporting groups",
         "const h = [...document.querySelectorAll('#entries .search-group-heading')]"
         ".map(e => e.textContent); return h.some(t => t.startsWith('TAP entries')) && "
         "h.some(t => t.startsWith('Reporting, uncurated'));"),
    ],
    ("entry", "open-entry"): [
        ("the showcase entry is open",
         "const e = TAPGuideHooks.entryElement(ctx.id); return !!e && e.classList.contains('open');"),
    ],
    # The Status and At issue steps state facts about the showcase entry
    # ("Here a court has ruled", "reads **Violation found** because a judge
    # ruled"). If the entry is reversed or re-labeled, or the tour's entry:
    # changes, these fail and the pre-push hook blocks the publish until the
    # text in tours/getting-started.md (and these checks) are updated.
    ("entry-status", "scroll-to"): [
        ("the showcase entry's Status reads 'Court ruled' (the tour text says so)",
         "const e = TAPGuideHooks.entryElement(ctx.id); const s = e && e.querySelector('.opened-status');"
         " return !!s && s.textContent.includes('Court ruled');"),
    ],
    ("entry-at-issue", "scroll-to"): [
        ("the showcase entry's At issue reads 'Violation found' (the tour text says so)",
         "const e = TAPGuideHooks.entryElement(ctx.id); const s = e && e.querySelector('.opened-issue');"
         " return !!s && s.textContent.includes('Violation found');"),
    ],
    ("sources", "scroll-to"): [
        ("the Sources list is open",
         "return TAPTour.findTarget('sources', ctx).querySelector('details').open;"),
    ],
    ("confidence-note", "scroll-to"): [
        ("the Confidence note is open",
         "return TAPTour.findTarget('confidence-note', ctx).querySelector('details').open;"),
    ],
    ("search-box", "clear-search"): [
        NOT_SCOPED,
        ("the search box is empty",
         "return document.getElementById('global-search').value === '';"),
    ],
}
# Wave 3 (2026-12-09): the page state each list action promises, and the
# showcase-entry facts the tour text names. Same (target, action) keys.
def _entry_says(words):
    return (f"the showcase entry's card mentions {words!r} (the tour text says so)",
            "const e = TAPGuideHooks.entryElement(ctx.id); return !!e && e.classList.contains('open') && "
            f"e.innerText.includes({words!r});")


def _select_is(selector, value):
    return (f"{selector} is set to {value!r}",
            f"const s = document.querySelector({selector!r}); return !!s && s.value === {value!r};")


WAVE3_CHECKS = {
    "filter-sort": {
        ("tracker-tabs", "open-tracker"): [("Cabinet-Level Accountability is the view",
                                            "return activeTracker === 'prosecution';")],
        ("filters", "set-filter"): [_select_is("#filter", "")],
        ("result-count", "set-filter"): [_select_is("#filter", "Court ruled")],
        ("sort", "set-sort"): [("the sort is Status, reversed first",
                                "return TAPTour.findTarget('sort', {}).querySelector('select').value === 'status:asc';")],
        ("view-mode", "group-by"): [_select_is("#group-mode", "individual")],
        ("first-result", "group-by"): [_select_is("#group-mode", "")],
        # from What's new, folded in 2026-12-09
        ("first-result", "set-sort"): [("the home list is sorted Updated: newest first",
                                        "return TAPTour.findTarget('sort', {}).querySelector('select').value === 'updated:desc' && "
                                        "!!document.querySelector('#headlines-view .entry');")],
    },
    # Biggest harms, folded into The numbers 2026-12-09
    "the-numbers": {
        ("filters", "set-filter"): [("a Harms filter is set or cleared as the step says",
                                     "const k = document.querySelector('#harms-kind').value, "
                                     "c = document.querySelector('#harms-certainty').value; "
                                     "return (c === 'documented' && (k === '' || k === 'physical')) || (k === '' && c === '');")],
    },
    "one-official": {
        ("first-result", "open-who"): [("Pam Bondi's page is showing",
                                        "return whoState.slug === 'pam-bondi' && "
                                        "document.getElementById('who-menu-current').textContent === 'Pam Bondi' && "
                                        "TAPTour.findTarget('first-result', {}).innerText.includes('Pam Bondi');")],
        ("where-it-stands", "set-filter"): [("Where it stands reads Court ruled",
                                             "const s = document.getElementById('who-status-filter'); "
                                             "return !!s && s.value === 'Court ruled';")],
        ("entry", "open-entry"): [_entry_says("Letitia James")],
    },
    # Spot something out of date?, folded into keeps-honest 2026-12-09
    "keeps-honest": {("entry", "open-entry", "@endangerment-finding-rescission-trump2"):
                     [_entry_says("Endangerment Finding")]},
}

# Shared helper (from wave 4, whose audience tours were removed 2026-12-09):
# the target part's visible text includes the words the tour states.
def _target_says(target, words):
    return (f"the {target} part mentions {words!r} (the tour text says so)",
            f"const t = TAPTour.findTarget({target!r}, ctx); return !!t && t.innerText.includes({words!r});")


# Cards folded in from the removed audience tours (2026-12-09). Only the one
# that points at a part of the showcase entry needs a fact check; the rest
# are text-only changes to steps already checked (or target: none).
MOVED_CARD_CHECKS = {
    "over-time": {
        ("broader-pattern", "scroll-to"): [_target_says("broader-pattern", "TAP Analysis, not sourced")],
    },
}


def _target_holds(target, words):
    return (f"the {target} part holds {words!r}, open or closed (the tour text says so)",
            f"const t = TAPTour.findTarget({target!r}, ctx); return !!t && t.textContent.includes({words!r});")


# Tracker by tracker (2026-12-09): the five wave 5 tracker tours merged into
# one. Each entry step checks that its tracker is the view and the facts its
# card states; "@<id>" keys tell the five (entry, open-entry) steps and the
# two (by-the-numbers, scroll-to) steps apart. Parts that may be collapsed
# (an Estimated impact's Caveat) are read with textContent.
def _view_is(tracker, label):
    return (f"{label} is the view", f"return activeTracker === {tracker!r};")


DEREG, CABINET = "@cfpb-overdraft-fee-cap-repeal-2025", "@hegseth-la-guard-federalization-posse-comitatus-2025"
PARKS, MELANIA = "@national-park-service-staffing-crisis-trump2", "@melania-amazon-documentary-deal-2025-2026"
ICE_MN = "@ice-minnesota-metro-surge-court-order-violations-2026"

WAVE5_CHECKS = {
    "tracker-by-tracker": {
        ("entry", "open-entry", DEREG): [_view_is("deregulation", "Corporate Deregulation"),
                                         _entry_says("overdraft"), _target_says("entry-at-issue", "no legal claim")],
        ("estimated-impact", "scroll-to"): [_target_holds("estimated-impact", "$5 billion"),
                                            _target_holds("estimated-impact", "Caveat:"),
                                            _target_holds("estimated-impact", "own projection")],
        ("entry", "open-entry", CABINET): [_view_is("prosecution", "Cabinet-Level Accountability"),
                                           _entry_says("Posse Comitatus"), _entry_says("Donald Trump"),
                                           _target_says("entry-status", "Court ruled")],
        ("anticipated-defense", "scroll-to"): [_target_holds("anticipated-defense", "federal property and personnel"),
                                               _target_holds("anticipated-defense", "TAP's Rebuttal"),
                                               _target_holds("anticipated-defense", "not a decision on the merits")],
        ("entry", "open-entry", PARKS): [_view_is("govservices", "Government Service Redirection"),
                                         _entry_says("24%"),
                                         _target_holds("illegality", "Office of Personnel Management unlawfully directed"),
                                         _target_holds("illegality", "not rehiring"),
                                         _target_holds("illegality", "appeal is pending")],
        ("by-the-numbers", "scroll-to", PARKS): [_target_says("by-the-numbers", "24% (~4,000 people)"),
                                                 _target_says("by-the-numbers", "National Parks Conservation Association"),
                                                 _target_says("by-the-numbers", "~200 -> 20"),
                                                 _target_says("by-the-numbers", "The Washington Post")],
        ("entry", "open-entry", MELANIA): [_view_is("trumpfamily", "Trump Family"),
                                           _entry_says("$40M"), _target_says("entry-at-issue", "no legal claim"),
                                           _target_holds("entry", "Lawful-but-concerning")],
        ("by-the-numbers", "scroll-to", MELANIA): [_target_holds("entry", "Financial stake"),
                                                   _target_says("by-the-numbers", "$40 million"),
                                                   _target_says("by-the-numbers", "$10.71 million"),
                                                   _target_says("by-the-numbers", "financial disclosure")],
        ("entry", "open-entry", ICE_MN): [_view_is("dai", "DHS and ICE"),
                                          _entry_says("143"), _entry_says("Texas"), _entry_says("Schiltz")],
        ("illegality", "scroll-to"): [_entry_says("210 court orders"), _target_holds("entry", "Human toll"),
                                      _target_holds("illegality", "Violation found"),
                                      _target_holds("illegality", "DOJ disputes the characterization"),
                                      _target_holds("illegality", "no ICE official was held in contempt")],
    },
}


CONTENT_CHECKS = {"getting-started": GETTING_STARTED_CHECKS, **WAVE3_CHECKS, **MOVED_CARD_CHECKS, **WAVE5_CHECKS}


def test_content_checks_have_tours():
    """Every tour with content checks exists, so its checks run (a merged
    or renamed tour would otherwise leave its checks silently unused)."""
    missing = sorted(set(CONTENT_CHECKS) - set(ALL_SLUGS))
    assert missing == [], f"content checks for tours that do not exist: {missing}"


def _step_keys(step, tour=None):
    """The content-check keys that select `step`: (target, action),
    (target, action, first action argument), and (target, action, "@<id>")
    where <id> is the entry the step is on (its own after an open-entry
    switch, else the tour's). The "@" form tells apart steps of a merged
    tour that share a target and action but sit on different entries."""
    action = step["action"]["name"] if step["action"] else None
    args = (step["action"] or {}).get("args") or []
    keys = [(step["target"], action)]
    if args:
        keys.append((step["target"], action, args[0]))
    entry = step.get("entry") or (tour or {}).get("entry")
    if entry:
        keys.append((step["target"], action, "@" + entry["id"]))
    return keys


def _checks_for(slug, step):
    """The content checks for one step of tour `slug`, from every key that selects it."""
    checks = CONTENT_CHECKS.get(slug, {})
    return [c for k in _step_keys(step, TOURS.get(slug)) for c in checks.get(k, [])]


def test_check_keys_match_a_step():
    """Every content-check key names a step its tour has, so no check is dead.
    A key is (target, action) or, to tell two steps with the same target and
    action apart, (target, action, first action argument) or
    (target, action, "@<entry id>")."""
    dead = []
    for slug, checks in CONTENT_CHECKS.items():
        steps = TOURS[slug]["steps"]
        for key in checks:
            if not any(key in _step_keys(s, TOURS[slug]) for s in steps):
                dead.append((slug, key))
    assert dead == [], f"content checks that match no step: {dead}"


def test_tracker_tour_checks_every_entry_step():
    """Tracker by tracker opens five entries with the same (entry, open-entry)
    target and action. Each of those steps must get its own fact checks
    (the "@<id>" keys), so a wrong entry on one step cannot pass."""
    steps = [s for s in TOURS["tracker-by-tracker"]["steps"] if s["target"] == "entry"]
    assert len(steps) == 5
    for s in steps:
        assert _checks_for("tracker-by-tracker", s), f"no checks for step {s['title']!r}"


def _play(page, slug):
    """Play tour `slug` from its first step to Finish, checking every step.

    For each step: the card shows that step (its title, its number), so it
    was not skipped; the step's target resolves (unless it is 'none'); and,
    for tours listed in CONTENT_CHECKS, the step left the page as expected.
    Then press Next (on the last step, Quit or Finish). At the end the tour must have
    stopped and no console error may have been logged."""
    tour = TOURS[slug]
    page.tour_errors.clear()
    assert page.evaluate("s => TAPTour.start(s, 0)", slug) is True, f"{slug}: start() failed"
    for i, step in enumerate(tour["steps"]):
        _settle(page)
        where = f"{slug} step {i + 1} ({step['title']!r})"
        # A missing target makes the player skip the step silently; a skip
        # shows up here as the wrong step number or title on the card.
        assert page.evaluate("TAPTour.state().step") == i, f"{where}: was skipped"
        assert page.text_content("#tour-card-title") == step["title"], f"{where}: was skipped"
        if step["target"] != "none":
            found = page.evaluate("([n, c]) => TAPTour.findTarget(n, c) !== null",
                                  [step["target"], _ctx(tour, step)])
            assert found, f"{where}: target {step['target']!r} not found"
        # The step's outcome, for tours that have content checks (above).
        for what, body in _checks_for(slug, step):
            ok = page.evaluate("([body, ctx]) => new Function('ctx', body)(ctx)",
                               [body, _ctx(tour, step)])
            assert ok, f"{where}: expected {what}"
        # Last step: Quit if the card offers a next tour, else Finish (#tour-next).
        last = i == len(tour["steps"]) - 1
        page.click("#tour-quit" if last and page.is_visible("#tour-quit") else "#tour-next")
    page.wait_for_function("!TAPTour.state().running", timeout=5000)
    assert page.evaluate("TAPTour.state().running") is False
    assert page.tour_errors == [], f"{slug}: console errors: {page.tour_errors}"


# ------------------------------------------------------------------ tests

def test_tours_json_is_fresh():
    """tours.json must match the .md files: run python3 build_tours.py."""
    assert build_tours.is_fresh(ROOT / "tours"), build_tours.STALE_MESSAGE


def test_at_least_one_tour():
    """Guards the parametrized test below, which collects nothing if
    tours.json is missing or empty."""
    assert "getting-started" in ALL_SLUGS


def test_every_name_is_registered(page):
    """Every target, action and explanation name in tours.json is one tour.js knows."""
    data = json.loads(TOURS_JSON.read_text(encoding="utf-8"))
    reg = page.evaluate("TAPTour.registry()")
    # 'fact:<field>/<key>' targets are a pattern; check them as the 'fact:' family.
    used_targets = {s["target"].split(":")[0] + (":" if ":" in s["target"] else "")
                    for t in data["tours"] for s in t["steps"]}
    assert used_targets <= set(reg["targets"]) | {"fact:"}
    used_actions = {s["action"]["name"] for t in data["tours"] for s in t["steps"] if s["action"]}
    assert used_actions <= set(reg["actions"])
    assert set(data["explanations"]) <= set(reg["targets"])


@pytest.mark.parametrize("slug", ALL_SLUGS)
def test_tour_plays_end_to_end(page, slug):
    _play(page, slug)


@pytest.mark.parametrize("clutter", ["search-typed", "entry-open"])
def test_getting_started_from_cluttered_state(page, clutter):
    """Each step's action sets up its own state (review focus 4), so the tour
    plays the same from a messy page.

    Both variants start by choosing another tracker (deregulation), through
    the same function a tracker-menu click runs. Then:
      search-typed: "EPA" is in the search box;
      entry-open:   another entry (the first deregulation card) is open.
    They are two variants because the site cannot hold both at once: typing
    a search re-renders the list and closes any open card, and opening a
    card through the guide hook empties the search box.

    _play's content checks do the real work here: with a tracker chosen,
    an unwidened search would miss the showcase card and the result groups
    (type-search and clear-search widen to All trackers first)."""
    page.evaluate("TAPTour.runAction({name: 'open-tracker', args: ['deregulation']}, {})")
    page.wait_for_timeout(500)
    if clutter == "search-typed":
        # Typed the way a visitor's typing reaches the site: one 'input'
        # event on #global-search.
        page.evaluate("""() => { const box = document.getElementById('global-search');
            box.value = 'EPA'; box.dispatchEvent(new Event('input', {bubbles: true})); }""")
        page.wait_for_timeout(500)
        assert page.input_value("#global-search") == "EPA"
    else:
        other = page.evaluate("""() => { const e = document.querySelector('#entries .entry[data-entry-id]');
            return e ? e.dataset.entryId : null; }""")
        assert other, "no deregulation entry on screen to open"
        assert page.evaluate("id => TAPGuideHooks.openEntry('deregulation', id)", other) is True
        page.wait_for_timeout(800)
        assert page.evaluate("id => TAPGuideHooks.entryElement(id).classList.contains('open')", other)
    # Confirm the other tracker is really the one selected before the tour starts.
    assert page.evaluate("document.querySelector('#tracker-menu-opt-deregulation')"
                         ".getAttribute('aria-selected')") == "true"
    _play(page, "getting-started")


def test_getting_started_on_phone(phone_page):
    _play(phone_page, "getting-started")


# ---------------------------------- Tracker by tracker (merged 2026-12-09)
TRACKER_TOUR = "tracker-by-tracker"


def test_tracker_tour_from_filtered_list(page):
    """Government Service Redirection is narrowed to a stage that hides the
    tour's Parks entry before the tour starts; the tour's open-entry steps
    must still open every entry (_play checks every step and its facts)."""
    parks = PARKS[1:]
    page.evaluate("TAPTour.runAction({name: 'open-tracker', args: ['govservices']}, {})")
    page.wait_for_timeout(500)
    page.evaluate("TAPTour.runAction({name: 'set-filter', args: ['Unchallenged']}, {})")
    page.wait_for_timeout(500)
    assert page.input_value("#status-filter") == "Unchallenged"
    assert page.evaluate("id => TAPGuideHooks.entryElement(id)", parks) is None, \
        "the filter left the Parks entry on screen, so this test proves nothing"
    _play(page, TRACKER_TOUR)


def test_tracker_tour_with_a_search_word(page):
    """A search word left in the box must not stop the tour opening each
    tracker's entry (_play checks every entry step's facts)."""
    page.fill("#global-search", "Hegseth")
    page.wait_for_timeout(500)
    _play(page, TRACKER_TOUR)


def test_tracker_tour_back_across_an_entry_switch(page):
    """Back from the Cabinet-Level entry to the Deregulation Estimated impact
    step must reopen the Deregulation entry and find its card again."""
    assert page.evaluate("s => TAPTour.start(s, 3)", TRACKER_TOUR) is True  # Cabinet-Level entry
    _settle(page)
    assert page.text_content("#tour-card-title") == "Cabinet-Level Accountability"
    page.click("#tour-back")
    _settle(page)
    assert page.evaluate("TAPTour.state().step") == 2
    assert page.evaluate("id => { const e = TAPGuideHooks.entryElement(id); "
                         "return !!e && e.classList.contains('open'); }", DEREG[1:]), \
        "Back did not reopen the Deregulation entry"
    assert page.evaluate("c => TAPTour.findTarget('estimated-impact', c) !== null",
                         {"tracker": "deregulation", "id": DEREG[1:], "target": "estimated-impact"})
    page.evaluate("TAPTour.stop()")


def test_tracker_tour_on_phone(phone_page):
    """The merged tracker tour plays end to end at phone width."""
    _play(phone_page, TRACKER_TOUR)


def test_tracker_tour_points_at_more_views_menu():
    """Possible illegality, Harms, Uncurated reporting and Ask TAP left
    Browse by type of action for Browse more views (Joe 2026-12-16): the
    tour step naming them spotlights that menu, and no step spotlighting
    #tracker-menu names them as its choices."""
    import json
    tours = json.loads((pathlib.Path(__file__).parents[2] / "tours" / "tours.json").read_text())
    steps = tours["the-trackers"]["steps"] if isinstance(tours, dict) and "the-trackers" in tours else \
        next(t for t in (tours["tours"] if isinstance(tours, dict) else tours) if t.get("slug") == "the-trackers")["steps"]
    more = [s for s in steps if "Harms" in s["html"] and "Possible illegality" in s["html"]]
    assert more and all(s["target"] == "more-menu" for s in more), [s["target"] for s in more]
    for s in steps:
        if s["target"] == "tracker-tabs":
            # Naming them is fine only to send the reader to the other menu.
            for word in ("Harms", "Possible illegality", "Uncurated reporting", "Ask TAP"):
                assert word not in s["html"] or "Browse more views" in s["html"], (word, s["html"])
