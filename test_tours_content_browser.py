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

ROOT = pathlib.Path(__file__).parent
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
    """The same context tour.js's ctxFor() builds: the tour's showcase entry
    (if it names one) plus the step's target name."""
    entry = tour.get("entry") or {}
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
              "['Search a person, agency or topic', 'Name, agency or topic']"
              ".includes(document.getElementById('global-search').placeholder);")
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
    },
    "biggest-harms": {
        ("filters", "set-filter"): [("a Harms filter is set or cleared as the step says",
                                     "const k = document.querySelector('#harms-kind').value, "
                                     "c = document.querySelector('#harms-certainty').value; "
                                     "return (c === 'documented' && (k === '' || k === 'physical')) || (k === '' && c === '');")],
    },
    "whats-new": {
        ("first-result", "set-sort"): [("the home list is sorted Updated: newest first",
                                        "return TAPTour.findTarget('sort', {}).querySelector('select').value === 'updated:desc' && "
                                        "!!document.querySelector('#headlines-view .entry');")],
    },
    "one-official": {
        ("who-head", "open-who"): [("Pam Bondi's page is showing",
                                    "return TAPTour.findTarget('who-head', {}).innerText.includes('Pam Bondi');")],
        ("filters", "set-filter"): [("the Court ruled button is pressed",
                                     "const b = document.querySelector('.who-status-btn[aria-pressed=\"true\"]'); "
                                     "return !!b && b.dataset.stage === 'Court ruled';")],
        ("entry", "open-entry"): [_entry_says("Letitia James")],
    },
    "share": {("entry", "open-entry"): [_entry_says("Comey")]},
    "out-of-date": {("entry", "open-entry"): [_entry_says("Endangerment Finding")]},
}

# Wave 4 (2026-12-09): the audience tours. Same idea: each check pins a fact
# the tour's card text states about its showcase entry or the page it set up.
def _target_says(target, words):
    return (f"the {target} part mentions {words!r} (the tour text says so)",
            f"const t = TAPTour.findTarget({target!r}, ctx); return !!t && t.innerText.includes({words!r});")


WAVE4_CHECKS = {
    "for-journalists": {
        ("search-box", "type-search"): [SHOWCASE_IN_RESULTS, NOT_SCOPED],
        # The card describes both groups, so both must be on screen.
        ("search-results", None): GETTING_STARTED_CHECKS[("search-results", None)],
        ("entry", "open-entry"): [_entry_says("shelter")],
        ("sources", "scroll-to"): [_target_says("sources", "courtlistener")],
        ("confidence-note", "scroll-to"): [_target_says("confidence-note", "never adjudicated")],
        ("updates", "scroll-to"): [_target_says("updates", "is not relied on")],
    },
    "for-organizers": {
        ("filters", "set-filter"): [_select_is("#harms-certainty", "documented")],
        ("who-head", "open-who"): [("Robert F. Kennedy Jr.'s page is showing",
                                    "return TAPTour.findTarget('who-head', {}).innerText.includes('Robert F. Kennedy Jr.');")],
        ("entry", "open-entry"): [_entry_says("NIOSH")],
        ("entry-status", "scroll-to"): [_target_says("entry-status", "Reversed or withdrawn")],
        # Estimated impact is collapsed at this step (the card says to open it),
        # so read textContent, which includes closed sections.
        ("by-the-numbers", "scroll-to"): [("the Estimated impact card has a Caveat (the tour text says so)",
                                           "const t = TAPTour.findTarget('estimated-impact', ctx); "
                                           "return !!t && t.textContent.includes('Caveat:');")],
    },
    "for-skeptics": {
        ("entry", "open-entry"): [_entry_says("Tina Peters")],
        ("entry-at-issue", "scroll-to"): [_target_says("entry-at-issue", "no violation listed"),
                                          _entry_says("(alleged)")],
        ("anticipated-defense", "scroll-to"): [_target_says("anticipated-defense", "partial vindication")],
        ("broader-pattern", "scroll-to"): [_target_says("broader-pattern", "[TAP Analysis, not sourced]")],
        ("confidence-note", "scroll-to"): [_target_says("confidence-note", "contested")],
        ("updates", "scroll-to"): [_target_says("updates", "real correction")],
    },
}

# Wave 5 (2026-12-09): one tour per tracker. Same idea: the page state each
# list action promises, and each fact the card text states about the showcase
# entry. Parts that may be collapsed (an Estimated impact's Caveat) are read
# with textContent, which includes closed sections.
def _sort_is(value):
    return (f"the sort is {value!r}",
            f"const t = TAPTour.findTarget('sort', {{}}); const s = t && t.querySelector('select'); "
            f"return !!s && s.value === {value!r};")


def _target_holds(target, words):
    return (f"the {target} part holds {words!r}, open or closed (the tour text says so)",
            f"const t = TAPTour.findTarget({target!r}, ctx); return !!t && t.textContent.includes({words!r});")


WAVE5_CHECKS = {
    "tracker-deregulation": {
        ("result-count", "open-tracker"): [("Corporate Deregulation is the view",
                                            "return activeTracker === 'deregulation';")],
        ("filters", "set-filter"): [_select_is("#filter", "financial")],
        ("sort", "set-sort"): [_sort_is("started:desc")],
        ("entry", "open-entry"): [_entry_says("overdraft"), _target_says("entry-at-issue", "no legal claim")],
        ("estimated-impact", "scroll-to"): [_target_holds("estimated-impact", "$5 billion"),
                                            _target_holds("estimated-impact", "Caveat:"),
                                            _target_holds("estimated-impact", "own projection")],
        ("by-the-numbers", "scroll-to"): [_target_says("by-the-numbers", "$10 billion"),
                                          _target_says("by-the-numbers", "+6.2%"), _target_says("by-the-numbers", "2025 vs. 2023"),
                                          _target_says("by-the-numbers", "National Consumer Law Center")],
    },
    "tracker-cabinet": {
        ("result-count", "open-tracker"): [("Cabinet-Level Accountability is the view",
                                            "return activeTracker === 'prosecution';")],
        ("view-mode", "group-by"): [_select_is("#group-mode", "individual")],
        ("entry", "open-entry"): [_entry_says("Posse Comitatus"), _entry_says("Donald Trump"), _target_says("entry-status", "Court ruled")],
        ("illegality", "scroll-to"): [_target_says("illegality", "Violation found"),
                                      _target_says("illegality", "after trial"),
                                      _target_says("illegality", "stayed on appeal")],
        ("anticipated-defense", "scroll-to"): [_target_holds("anticipated-defense", "federal property and personnel"),
                                               _target_holds("anticipated-defense", "TAP's Rebuttal"),
                                               _target_holds("anticipated-defense", "not a decision on the merits")],
    },
    "tracker-govservices": {
        ("result-count", "open-tracker"): [("Government Service Redirection is the view",
                                            "return activeTracker === 'govservices';")],
        ("filters", "set-filter"): [_select_is("#filter", "staff_office_cuts")],
        ("sort", "set-sort"): [_sort_is("status:asc")],
        ("entry", "open-entry"): [_entry_says("24%"), _target_holds("illegality", "Office of Personnel Management unlawfully directed"), _target_holds("illegality", "not rehiring"), _target_holds("illegality", "appeal is pending")],
        ("estimated-impact", "scroll-to"): [_target_holds("estimated-impact", "all 13 lifeguard positions"),
                                            _target_holds("estimated-impact", "Caveat:"),
                                            _target_holds("estimated-impact", "own collected data against its own public messaging")],
        ("by-the-numbers", "scroll-to"): [_target_says("by-the-numbers", "24% (~4,000 people)"),
                                          _target_says("by-the-numbers", "National Parks Conservation Association"),
                                          _target_says("by-the-numbers", "~200 -> 20"),
                                          _target_says("by-the-numbers", "The Washington Post")],
    },
    "tracker-trumpfamily": {
        ("result-count", "open-tracker"): [("Trump Family is the view",
                                            "return activeTracker === 'trumpfamily';")],
        ("view-mode", "group-by"): [_select_is("#group-mode", "family")],
        ("entry", "open-entry"): [_entry_says("$40M"), _entry_says("Amazon and Bezos deny"), _entry_says("White House screened")],
        ("entry-at-issue", "scroll-to"): [_target_says("entry-at-issue", "no legal claim"), _target_says("entry-at-issue", "First Lady paid by a company with business before the government"), _target_holds("entry", "Lawful-but-concerning")],
        ("by-the-numbers", "scroll-to"): [_target_holds("entry", "Financial stake"),
                                          _target_says("by-the-numbers", "$40 million"),
                                          _target_says("by-the-numbers", "$10.71 million"),
                                          _target_says("by-the-numbers", "financial disclosure")],
        ("broader-pattern", "scroll-to"): [_target_says("broader-pattern", "[TAP Analysis, not sourced]"),
                                           _target_says("broader-pattern", "No official finding has linked the deal")],
    },
    "tracker-dai": {
        ("result-count", "open-tracker"): [("DHS and ICE is the view",
                                            "return activeTracker === 'dai';")],
        ("view-mode", "group-by", "agency"): [_select_is("#group-mode", "agency")],
        ("view-mode", "group-by", "official"): [_select_is("#group-mode", "official")],
        ("entry", "open-entry"): [_entry_says("210 court orders"), _entry_says("143"), _entry_says("Texas"), _entry_says("Schiltz")],
        ("illegality", "scroll-to"): [_target_holds("illegality", "Violation found"),
                                      _target_holds("illegality", "DOJ disputes the characterization"),
                                      _target_holds("illegality", "no ICE official was held in contempt")],
        ("by-the-numbers", "scroll-to"): [_target_holds("entry", "Human toll"),
                                          _target_says("by-the-numbers", "96 court orders"),
                                          _target_says("by-the-numbers", "113 additional orders"), _target_says("by-the-numbers", "97 orders in 66"),
                                          _target_says("by-the-numbers", "Chief Judge Schiltz, D. Minn.")],
    },
}

CONTENT_CHECKS = {"getting-started": GETTING_STARTED_CHECKS, **WAVE3_CHECKS, **WAVE4_CHECKS, **WAVE5_CHECKS}


def test_wave5_checks_have_tours():
    """Every tour with wave 5 content checks exists, so its checks run."""
    missing = sorted(set(WAVE5_CHECKS) - set(ALL_SLUGS))
    assert missing == [], f"content checks for tours that do not exist: {missing}"


def _step_keys(step):
    """The content-check keys that select `step`: (target, action) and
    (target, action, first action argument)."""
    action = step["action"]["name"] if step["action"] else None
    args = (step["action"] or {}).get("args") or []
    keys = [(step["target"], action)]
    if args:
        keys.append((step["target"], action, args[0]))
    return keys


def _checks_for(slug, step):
    """The content checks for one step of tour `slug`, from every key that selects it."""
    checks = CONTENT_CHECKS.get(slug, {})
    return [c for k in _step_keys(step) for c in checks.get(k, [])]


def test_check_keys_match_a_step():
    """Every content-check key names a step its tour has, so no check is dead.
    A key is (target, action) or, to tell two steps with the same target and
    action apart, (target, action, first action argument)."""
    dead = []
    for slug, checks in CONTENT_CHECKS.items():
        steps = TOURS[slug]["steps"]
        for key in checks:
            if not any(key in _step_keys(s) for s in steps):
                dead.append((slug, key))
    assert dead == [], f"content checks that match no step: {dead}"


def test_dai_view_steps_check_their_own_option():
    """Review: one (view-mode, group-by) check accepting agency OR official let a
    broken 'List by official' step pass. Each View step checks its own option."""
    steps = [s for s in TOURS["tracker-dai"]["steps"] if s["target"] == "view-mode"]
    names = [[what for what, _ in _checks_for("tracker-dai", s)] for s in steps]
    assert len(names) == 2
    assert all(len(n) == 1 for n in names), names
    assert "agency" in names[0][0] and "official" not in names[0][0], names
    assert "official" in names[1][0] and "agency" not in names[1][0], names


def _play(page, slug):
    """Play tour `slug` from its first step to Finish, checking every step.

    For each step: the card shows that step (its title, its number), so it
    was not skipped; the step's target resolves (unless it is 'none'); and,
    for tours listed in CONTENT_CHECKS, the step left the page as expected.
    Then press Next (Finish on the last step). At the end the tour must have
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
        page.click("#tour-next")  # "Next", or "Finish" on the last step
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


# ------------------------------------------------- wave 5: tracker tours
TRACKER_TOURS = ["tracker-deregulation", "tracker-cabinet", "tracker-govservices",
                 "tracker-trumpfamily", "tracker-dai"]


def test_tracker_tour_after_other_tracker_view(page):
    """Review focus 1: a visitor leaves DHS and ICE on "List by agency" (by
    closing its tour at that step), then plays the Cabinet-Level tour. Its
    View must offer Cabinet-Level's own choices and no step may be skipped."""
    assert page.evaluate("s => TAPTour.start(s, 0)", "tracker-dai") is True
    _settle(page)
    page.click("#tour-next")              # step 2: group-by agency
    _settle(page)
    assert page.evaluate("TAPTour.state().step") == 1
    assert page.input_value("#group-mode") == "agency"
    page.click("#tour-close")
    page.wait_for_function("!TAPTour.state().running", timeout=5000)
    assert page.evaluate("activeTracker") == "dai"
    _play(page, "tracker-cabinet")
    values = page.evaluate("[...document.querySelectorAll('#group-mode option')].map(o => o.value)")
    assert values == ["", "individual"]


def test_tracker_tour_from_filtered_list(page):
    """Review focus 2: Government Service Redirection is narrowed to a stage
    that hides the showcase entry before its tour starts; the tour must still
    play every step and find the showcase entry (_play checks every step).

    What this covers: a filter left on. The tour's open-tracker step resets
    the stage filter (switchToTracker), so the narrowing is gone by step 1.
    It does not cover a search word left in the box, which open-tracker keeps:
    that case is an open call for Joe (wave 5 final review, Important 1)."""
    showcase = TOURS["tracker-govservices"]["entry"]["id"]
    page.evaluate("TAPTour.runAction({name: 'open-tracker', args: ['govservices']}, {})")
    page.wait_for_timeout(500)
    page.evaluate("TAPTour.runAction({name: 'set-filter', args: ['Unchallenged']}, {})")
    page.wait_for_timeout(500)
    assert page.input_value("#status-filter") == "Unchallenged"
    assert page.evaluate("id => TAPGuideHooks.entryElement(id)", showcase) is None, \
        "the filter left the showcase entry on screen, so this test proves nothing"
    _play(page, "tracker-govservices")


def test_tracker_tour_clears_a_search_word(page):
    """Wave 5 final review, Important 1 (Joe chose the fix, 12-09): a search
    word left in the box narrowed the tracker's list under a tracker tour, so
    the Deregulation tour described an empty Financial list. open-tracker now
    empties the box, and the showcase entry is in the list the cards describe."""
    showcase = TOURS["tracker-deregulation"]["entry"]["id"]
    page.fill("#global-search", "Hegseth")
    page.wait_for_timeout(500)
    assert page.evaluate("TAPTour.start('tracker-deregulation', 0)") is True
    _settle(page)
    assert page.input_value("#global-search") == "", "open-tracker kept the search word"
    page.click("#tour-next")  # step 2: set-filter financial
    _settle(page)
    assert page.evaluate("id => TAPGuideHooks.entryElement(id) !== null", showcase), \
        "the Financial list under the tour does not show the showcase entry"
    page.evaluate("TAPTour.stop()")
    _play(page, "tracker-deregulation")


@pytest.mark.parametrize("slug", TRACKER_TOURS)
def test_tracker_tours_on_phone(phone_page, slug):
    """Review focus 3: each tracker tour plays end to end at phone width."""
    _play(phone_page, slug)
