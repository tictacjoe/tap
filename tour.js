/* Guided tours for the TAP public site (2026-12-08).
 *
 * One IIFE that builds window.TAPTour. Contents, in file order:
 *   1. helpers          small shared utilities (twoFrames, sleep, byId)
 *   2. data loading     load(), ensureLoaded(): tours/tours.json
 *   3. target registry  findTarget(): a target name -> a page element
 *   4. action helpers   widenToAllTrackers(), openHidingDetails()
 *   5. action registry  runAction(): open-entry, type-search, scroll-to, ...
 *   6. player           start/next/back/stop, the spotlight and step card
 *   7. button and menu  the Take the Tour button, its menu, ?tour= links
 *   8. "?" markers      the explanation buttons and their popover
 *   9. start-up         init(): wires the button, markers and ?tour=
 *  10. public API       window.TAPTour
 *
 * It relies on page globals defined by index.html (setTrackerChoice) and on
 * window.TAPGuideHooks (openEntry, entryElement, findFact).
 *
 * What runs on page load (section 9, cards layout only): the Take the Tour
 * button is wired; the "?" markers start watching the page; tours.json is
 * fetched once the page is idle (for the markers' text); and a ?tour= in
 * the address starts a tour or opens the menu. Nothing else changes until
 * the visitor presses something.
 */
(function () {
  "use strict";

  // ------------------------------------------------------------- 1. helpers
  const TOURS_URL = "tours/tours.json";

  // Resolves after two animation frames: lets the page finish the layout and
  // paint work an action just triggered before the next step is measured.
  function twoFrames() {
    return new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  }
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const byId = id => document.getElementById(id);
  const reducedMotion = () =>
    !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  // ------------------------------------------------------- 2. data loading
  // Cached promise for tours.json. A SUCCESSFUL load is kept for the visit;
  // a failed one is forgotten, so the next caller fetches again.
  let dataPromise = null;
  let injected = false;   // true once a test (or caller) supplied data with load()
  let explanations = {};  // target -> {title, html, tour}; feeds the "?" markers (section 8)

  // Keeps the explanations of the loaded data and redraws the markers. A
  // fetch that finishes after load() injected other data must not overwrite
  // it, hence the `injected` check in ensureLoaded.
  function setExplanations(data) {
    explanations = (data && data.explanations && typeof data.explanations === "object")
      ? data.explanations : {};
    refreshMarkers();
  }

  // Tests inject fixture data here; ensureLoaded() then never fetches.
  function load(data) {
    dataPromise = Promise.resolve(data);
    injected = true;
    setExplanations(data);
  }

  // Resolves to the parsed tours.json, or null on ANY failure (offline, 404,
  // bad JSON). Never throws, so callers can show "unavailable" and move on.
  // Callers that ask while a fetch is in flight share that one request.
  // A failure is NOT cached: the idle-time fetch can hit a passing network
  // blip, and caching its null would disable tours for the whole visit. So
  // on null the cached promise is dropped and the next openMenu()/start()
  // tries again (unless load() injected data in the meantime, or another
  // call already replaced the promise).
  function ensureLoaded() {
    if (!dataPromise) {
      const p = fetch(TOURS_URL)
        .then(r => (r.ok ? r.json() : null))
        .catch(() => null)
        .then(d => {
          if (!injected) setExplanations(d);
          if (d === null && !injected && dataPromise === p) dataPromise = null;
          return d;
        });
      dataPromise = p;
    }
    return dataPromise;
  }

  // Typing generation token: bumped by every type-search / clear-search and by
  // cancelTyping(), so an older typing loop notices it is stale and stops.
  let typingGen = 0;
  function cancelTyping() { typingGen++; }

  // ------------------------------------------------------ 3. target registry
  // The entry card a step is about: the one named by ctx.id, else the card
  // that is currently open.
  function entryEl(ctx) {
    if (ctx && ctx.id && window.TAPGuideHooks) return window.TAPGuideHooks.entryElement(ctx.id);
    return document.querySelector("#entries .entry.open");
  }
  // Selector inside the entry card, optionally climbing to a wrapper.
  function inEntry(selector, closest) {
    return ctx => {
      const entry = entryEl(ctx);
      const el = entry && entry.querySelector(selector);
      if (!el) return null;
      return closest ? (el.closest(closest) || el) : el;
    };
  }
  const bySel = selector => () => document.querySelector(selector);

  // The card (.field-group) in the entry whose heading reads `label`. A
  // card's heading is its first <summary> (cards layout folds most cards,
  // details.opened-fold) or its first .field-label. Matched on the heading's
  // start, case ignored, because two cards can share a class (Broader
  // Pattern and Anticipated Defense are both .pattern-card) and a heading
  // may carry extra words. Added for wave 2 (2026-12-08).
  function labelledCard(label) {
    const want = label.toLowerCase();
    return ctx => {
      const entry = entryEl(ctx);
      if (!entry) return null;
      for (const group of entry.querySelectorAll(".field-group")) {
        const head = group.querySelector("summary, .field-label");
        if (head && head.textContent.trim().toLowerCase().indexOf(want) === 0) return group;
      }
      return null;
    };
  }

  // An Ask TAP entry's verdict ("Confirmed", "Misleading as stated", ...):
  // in the card layout, the card's "Verdict:" line (index.html,
  // claimcheck-card region, 2026-12-09); in the old layout, the value after
  // the "Verdict" label in .entry-detail (community-topics detail builder).
  function claimVerdict(ctx) {
    const entry = entryEl(ctx);
    if (!entry) return null;
    const line = entry.querySelector(".card-verdict");
    if (line) return line;
    for (const label of entry.querySelectorAll(".field-label")) {
      if (label.textContent.trim() === "Verdict") return label.nextElementSibling;
    }
    return null;
  }

  // Wave 3 (2026-12-09): page-level parts of whatever list view is showing.
  // Several views keep a hidden copy of their controls (a stale sort
  // dropdown, the tracker row while Records shows), so these finders return
  // the first match that is actually on screen.
  const shown = el => !!el && el.getClientRects().length > 0;
  function firstShown(selectors) {
    for (const s of selectors) {
      for (const el of document.querySelectorAll(s)) if (shown(el)) return el;
    }
    return null;
  }
  // The filter controls of the current view: a tracker's row (#tab-controls),
  // Records' row on the home page (#headlines-controls), the Harms and
  // Possible illegality rows, or a Who page's Where it stands / Sort row
  // (2026-12-14: a dropdown like a tracker's, no longer status buttons).
  const CONTROL_ROWS = ["#tab-controls", "#headlines-controls", ".harms-controls",
    ".ill-controls", "#entries .who-page .who-controls"];
  const controlsRow = () => firstShown(CONTROL_ROWS);
  // The visible "Where it stands" dropdown: a tracker's #status-filter,
  // Records' #headlines-status-filter, or a Who page's #who-status-filter
  // (2026-12-14). Cabinet-Level filters by stage with
  // its main #filter dropdown, relabeled "Where it stands" (its #status-filter
  // stays hidden), so that one counts too, found by its field's label.
  function whereItStandsSelect() {
    const s = firstShown(["#status-filter", "#headlines-status-filter", "#who-status-filter"]);
    if (s) return s;
    const f = byId("filter"), field = f && f.closest(".dd-field");
    return shown(f) && field && field.dataset.label === "Where it stands" ? f : null;
  }
  // The visible Sort field (label plus dropdown).
  const sortField = () => firstShown([".dd-sort"]);

  // name -> function(ctx) returning an Element or null. 'fact:<f>/<k>' is
  // handled separately in findTarget because its name is a pattern.
  const TARGETS = {
    "none": () => null, // card centred, no spotlight
    "top-bar": bySel("#top-bar"),
    "masthead": bySel(".masthead"),
    "take-tour": bySel("#take-tour-btn"),
    "search-box": bySel("#search-mode-box"),
    "search-results": bySel("#entries"),
    "tracker-tabs": bySel("#tracker-menu"),
    "who-menu": bySel("#who-menu"),
    "more-menu": bySel("#more-menu"), // Browse more views (Joe 2026-12-16)
    "entry": entryEl,
    "entry-status": inEntry(".opened-status"),
    "entry-at-issue": inEntry(".opened-issue"),
    "confidence-note": inEntry(".confidence-box", ".field-group"),
    "sources": inEntry(".exhibit-list", ".field-group"),
    "illegality": inEntry(".ill-label", ".field-group"),
    // Hidden in minimal mode (index.html body.minimal-mode): null, so the
    // tour skips the step instead of pointing at nothing.
    "request-update": ctx => { const el = inEntry(".request-update-btn")(ctx); return shown(el) ? el : null; },
    "copy-link": inEntry(".share-link-btn"),
    "suggest-topic": () => { const el = document.querySelector("#suggest-claim-link"); return shown(el) ? el : null; },
    // Wave 2 (2026-12-08): the rest of an opened entry.
    "key-events": inEntry(".opened-timeline"),
    "full-story": inEntry(".opened-story"),
    "updates": inEntry(".updates-box"),
    "last-verified": inEntry(".update-request-row"),
    "broader-pattern": labelledCard("Broader Pattern"),
    "anticipated-defense": labelledCard("Anticipated Defense"),
    "estimated-impact": labelledCard("Estimated impact"),
    "by-the-numbers": labelledCard("By the numbers"),
    "verdict": claimVerdict,
    // Wave 3 (2026-12-09): list views, the Who page and the top bar.
    "filters": controlsRow,
    "sort": sortField,
    // 2026-12-10: the visible "Where it stands" dropdown field (its "?" marker).
    "where-it-stands": () => {
      const s = whereItStandsSelect();
      return s ? s.closest(".dd-field") || s : null;
    },
    "view-mode": () => { const s = byId("group-mode"); return shown(s) ? s.closest(".dd-field") || s : null; },
    "result-count": () => firstShown(["#count", "#headlines-count", "#entries .harms-total", "#entries .who-result-count"]),
    "first-result": () => firstShown(["#entries .entry", "#headlines-view .entry"]),
    "updated-date": bySel("#top-bar-updated"),
    "subscribe": bySel("#top-bar-subscribe"),
    "harms-tiers": () => firstShown(["#entries .harms-tier"]),
    "reporting-label": () => firstShown(["#reporting-feed-label"]),
    // 2026-12-10 (Joe): four more "?" markers. The Harms view's Kind and
    // Certainty dropdown fields, the Status key line, and the Possible
    // illegality view's heading.
    "harm-kind": () => { const s = firstShown(["#harms-kind"]); return s ? s.closest(".dd-field") || s : null; },
    "harm-certainty": () => { const s = firstShown(["#harms-certainty"]); return s ? s.closest(".dd-field") || s : null; },
    "status-key": () => firstShown(["#status-key-tab", "#status-key-records"]) ||
      (firstShown(["#status-group-label"]) ? (byId("group-mode").closest(".dd-field") || null) : null),
    "illegality-view": () => firstShown(["#entries .ill-view .ill-title"]),
  };

  // Returns the Element for a target name, or null (unknown name, or the
  // thing is not on screen right now).
  function findTarget(name, ctx) {
    ctx = ctx || {};
    if (typeof name !== "string") return null;
    if (name.indexOf("fact:") === 0) {
      if (!ctx.id || !window.TAPGuideHooks) return null;
      return window.TAPGuideHooks.findFact(ctx.id, name.slice(5));
    }
    const fn = Object.prototype.hasOwnProperty.call(TARGETS, name) ? TARGETS[name] : null;
    return fn ? (fn(ctx) || null) : null;
  }

  // -------------------------------------------- 4. helpers for the actions
  // True when one tracker (or Possible illegality) is the view, i.e. the
  // search box only searches that view. Uses the site's own predicate,
  // isScopedSearchView() in index.html; activeTracker, TRACKERS and
  // ILLEGALITY_VIEW are index.html top-level names, reachable from this
  // (classic) script. A missing name (an older page) counts as "not scoped".
  function scopedView() {
    try {
      return typeof isScopedSearchView === "function" &&
        isScopedSearchView(activeTracker, TRACKERS, ILLEGALITY_VIEW);
    } catch (err) {
      return false;
    }
  }

  // type-search and clear-search mean "search everything" (controller
  // ruling, 2026-12-08). If a single tracker is selected, widen to All
  // trackers first, through setTrackerChoice() with the site's all-trackers
  // value (ALL_TRACKERS_VIEW, "all"): the same path the tracker menu's
  // "All trackers" choice takes. Off a scoped view this does nothing, so
  // the home page's own view is left alone.
  function widenToAllTrackers() {
    if (!scopedView() || typeof window.setTrackerChoice !== "function") return;
    let all = "all";
    try { if (typeof ALL_TRACKERS_VIEW === "string") all = ALL_TRACKERS_VIEW; } catch (err) { /* keep "all" */ }
    window.setTrackerChoice(all);
  }

  // Opens any closed <details> that would hide el: el itself, its
  // ancestors, and el's own toggle when el is a wrapper whose first child
  // is a <details> (an opened entry's Sources and Confidence note cards:
  // .field-group > details.field-toggle, which the site closes in every
  // opened card, see foldOpenedSections in index.html).
  function openHidingDetails(el) {
    // Skip a "?" marker: on a field group it is the first child (section 8).
    let own = el.firstElementChild;
    while (own && own.classList.contains("tour-help")) own = own.nextElementSibling;
    if (own && own.tagName === "DETAILS" && !own.open) own.open = true;
    for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) {
      if (!d.open) d.open = true;
    }
  }

  // ------------------------------------------------------ 5. action registry
  // Each action is async(args, ctx). runAction() adds the two-frame wait.
  const ACTIONS = {
    // open-entry [tracker/id]: default is ctx. Uses the guide hook (the same
    // path a headline click takes), then waits for the card to be .open.
    "open-entry": async (args, ctx) => {
      let tracker = ctx && ctx.tracker, id = ctx && ctx.id;
      if (args && args[0]) {
        const slash = args[0].indexOf("/");
        if (slash > 0) { tracker = args[0].slice(0, slash); id = args[0].slice(slash + 1); }
        else console.warn("TAPTour: open-entry arg should be tracker/id, got", args[0]);
      }
      if (!tracker || !id || !window.TAPGuideHooks) return;
      // openEntry returns false (unknown tracker, entry missing): don't wait.
      if (!window.TAPGuideHooks.openEntry(tracker, id)) {
        console.warn("TAPTour: open-entry could not open", tracker, id);
        return;
      }
      // Cards open synchronously, or after a lazy detail load; poll up to 3 s.
      for (let i = 0; i < 60; i++) {
        const el = window.TAPGuideHooks.entryElement(id);
        if (el && el.classList.contains("open")) return;
        await sleep(50);
      }
    },

    // type-search <text>: "search everything". First widen the view to All
    // trackers if one tracker is selected (widenToAllTrackers, above), so
    // the results are the same wherever the visitor started; then clear
    // the box and show the text appearing one
    // character per 60 ms (all at once under reduced motion), and only then
    // fire ONE bubbling 'input' event. The site's search listens for 'input'
    // on #global-search and re-renders the whole list (renderDispatch);
    // firing it per character made a 13-letter search take ~5 s. A run that
    // is cancelled or superseded part-way never fires its final event: the
    // action that replaced it (clear-search, another type-search, or the
    // tour closing) decides what the page shows.
    "type-search": async (args) => {
      const box = byId("global-search");
      if (!box) return;
      const gen = ++typingGen;
      widenToAllTrackers();
      const text = (args && args[0]) || "";
      box.value = "";
      if (reducedMotion()) {
        box.value = text;
      } else {
        for (const ch of text) {
          await sleep(60);
          if (gen !== typingGen) return; // superseded or cancelled
          box.value += ch;
        }
      }
      if (gen !== typingGen) return;
      box.dispatchEvent(new Event("input", { bubbles: true }));
    },

    // clear-search: "search everything", left empty for the visitor. Widen
    // to All trackers if one tracker is selected (widenToAllTrackers), then
    // empty the box and let the site re-render.
    "clear-search": async () => {
      const box = byId("global-search");
      if (!box) return;
      cancelTyping();
      widenToAllTrackers();
      box.value = "";
      box.dispatchEvent(new Event("input", { bubbles: true }));
    },

    // open-tracker <tracker>: calls setTrackerChoice(), the very function a
    // click on a #tracker-menu option runs (see choose() in index.html).
    // First it empties the search box (Joe, 2026-12-09): the site carries a
    // search word into the new tracker on purpose, but under a tour a word
    // left from earlier narrowed the list the cards describe, down to an
    // empty one. The site reads the box at render time, so emptying it
    // before the switch is enough; any typing still running is cancelled.
    "open-tracker": async (args) => {
      const value = args && args[0];
      if (!value || typeof window.setTrackerChoice !== "function") return;
      const box = byId("global-search");
      cancelTyping();
      if (box && box.value) box.value = "";
      window.setTrackerChoice(value);
    },

    // scroll-to: bring the step's target (ctx.target name, or args[0]) to the
    // middle of the window. A target that is (or sits in) a closed <details>
    // is opened first (openHidingDetails), so the step shows its content,
    // e.g. the Sources list and the Confidence note text. The player
    // re-fits the spotlight to the now taller target right after the
    // action (place() plus its 250 ms and 700 ms passes).
    "scroll-to": async (args, ctx) => {
      const name = (args && args[0]) || (ctx && ctx.target);
      let el = name && findTarget(name, ctx);
      // Not on the page, but the step names an entry: it is closed, e.g. the
      // visitor pressed Back past a step that opened a different entry.
      // Open the step's entry, then look again.
      if (!el && name && ctx && ctx.id) {
        await ACTIONS["open-entry"]([], ctx);
        el = findTarget(name, ctx);
      }
      if (el) openHidingDetails(el);
      // Instant, not smooth: the player re-places (and may scroll) right
      // after the action, and a smooth scroll still running would fight it.
      if (el) el.scrollIntoView({ block: "center", behavior: "instant" });
    },

    // Wave 3 (2026-12-09). These change a dropdown the way a visitor's pick
    // does: set its value and fire one bubbling 'change', which the site's
    // own handler hears and redraws the list for. A value the view does not
    // offer does nothing (a warning only), and a dropdown already on the
    // value is left alone, so Back re-running a step does not redraw twice.

    // set-filter <value>: picks <value> in the current view's filter
    // dropdowns (controlsRow): the first one that offers it, so on Harms
    // "documented" lands in Certainty and a kind in Kind. `all` puts every filter of
    // the view back to All. The view's Sort and View dropdowns are not
    // filters and are never touched. A Who page's Where it stands dropdown
    // is one of these filters (2026-12-14).
    "set-filter": async (args) => {
      const raw = (args && args[0]) || "";
      const want = raw.toLowerCase() === "all" ? "" : raw;
      const row = controlsRow();
      if (!row) return;
      // Re-query after each change: the site redraws the row on change, so
      // a reference taken before it would point at a detached dropdown.
      const filterSelects = () => [...(controlsRow() || row).querySelectorAll("select")]
        .filter(s => !s.classList.contains("card-sort-select") && s.id !== "group-mode" && shown(s));
      if (want === "") {
        for (let guard = 0; guard < 5; guard++) {
          const s = filterSelects().find(x => x.value !== "");
          if (!s) return;
          s.value = "";
          s.dispatchEvent(new Event("change", { bubbles: true }));
          await twoFrames();
        }
        return;
      }
      const s = filterSelects().find(x => [...x.options].some(o => o.value === want));
      if (!s) { console.warn("TAPTour: set-filter: no filter offers", raw); return; }
      if (s.value === want) return;
      s.value = want;
      s.dispatchEvent(new Event("change", { bubbles: true }));
    },

    // set-sort <key:dir>: picks that option in the visible Sort dropdown,
    // e.g. updated:desc ("Updated: newest first") or status:asc.
    "set-sort": async (args) => {
      const want = (args && args[0]) || "";
      const field = sortField();
      const s = field && field.querySelector("select");
      if (!s || ![...s.options].some(o => o.value === want)) {
        console.warn("TAPTour: set-sort: no sort", want);
        return;
      }
      if (s.value === want) return;
      s.value = want;
      s.dispatchEvent(new Event("change", { bubbles: true }));
    },

    // group-by <mode>: a tracker's View dropdown. `individual` is "List by
    // individual"; `entries` is "Individual entries" (the default).
    "group-by": async (args) => {
      const mode = (args && args[0]) || "";
      const want = mode === "entries" ? "" : mode;
      const s = byId("group-mode");
      if (!shown(s) || ![...s.options].some(o => o.value === want)) {
        console.warn("TAPTour: group-by: no view", mode);
        return;
      }
      if (s.value === want) return;
      s.value = want;
      s.dispatchEvent(new Event("change", { bubbles: true }));
    },

    // open-who <slug>: one official's (or agency's) page, through the guide
    // hook, the path a click on a Who: name takes. A slug is required (the
    // Who's responsible index was removed 2026-12-14): without one it does
    // nothing. Waits up to 3 s for the page to be drawn.
    "open-who": async (args) => {
      const slug = (args && args[0]) || "";
      if (!slug) { console.warn("TAPTour: open-who needs a slug"); return; }
      if (!window.TAPGuideHooks || typeof window.TAPGuideHooks.openWho !== "function") return;
      window.TAPGuideHooks.openWho(slug);
      for (let i = 0; i < 60; i++) {
        if (document.querySelector("#entries .who-page")) return;
        await sleep(50);
      }
    },
  };

  // Runs one action ({name, args} or null). Always resolves, never throws;
  // an unknown name only logs a warning. Ends with two animation frames.
  async function runAction(action, ctx) {
    if (action && Object.prototype.hasOwnProperty.call(ACTIONS, action.name)) {
      try {
        await ACTIONS[action.name](action.args || [], ctx || {});
      } catch (err) {
        console.warn("TAPTour action failed:", action.name, err);
      }
    } else if (action) {
      console.warn("TAPTour: unknown action", action.name);
    }
    await twoFrames();
  }

  function registry() {
    return {
      targets: Object.keys(TARGETS).concat(["fact:<field>/<key>"]),
      actions: Object.keys(ACTIONS),
    };
  }

  // ---------------------------------------------------------- 6. player
  // Plays one tour (spec 6.3): a spotlight box over the step's target and a
  // card docked beside it. Visitor-paced: nothing advances on its own.
  //
  // Layout numbers (px). The tests in test_tours_browser.py use the same
  // values, so change both together.
  const PAD = 6;         // spotlight padding around the target
  const GAP = 14;        // space between target and card (room for the arrow)
  const EDGE = 12;       // the card stays this far inside the window sides
  const PHONE_MAX = 640; // at or below this width the card is a bottom sheet

  // Everything the player needs between calls. One tour at a time.
  const player = {
    running: false,
    tour: null,         // the tour object from tours.json
    slug: null,
    index: 0,           // 0-based step on show
    nav: 0,             // navigation generation: bumped on every step change
                        // and on stop, so a slow action that resolves late
                        // knows it is stale and does nothing
    timers: [],         // the 250 ms / 700 ms positioning passes
    frame: 0,           // pending requestAnimationFrame for scroll/resize
    els: null,          // the card and spotlight elements while running
    dock: null,         // desktop dock mode last used: below/above/left/right/overlap
    returnFocus: null,  // where focus was before the tour, restored on exit
    nextTour: null,     // the tour after this one in menu order, offered on the last step
  };

  // GoatCounter events (spec 6.8). Only if GoatCounter is on the page; an
  // error in it must never break the tour.
  function track(path) {
    const gc = window.goatcounter;
    if (!gc || typeof gc.count !== "function") return;
    try {
      gc.count({ path, title: path, event: true });
    } catch (err) {
      console.warn("TAPTour: analytics failed", err);
    }
  }

  // The context actions and targets get: the step's entry (set by
  // build_tours.py on every step from an `open-entry tracker/id` switch on),
  // else the tour's entry (if its header names one), plus the step's target
  // name (scroll-to reads ctx.target). Going Back past a switch returns to
  // the earlier entry, since each step names its own.
  function ctxFor(step) {
    const entry = step.entry || (player.tour && player.tour.entry);
    return {
      tracker: entry ? entry.tracker : null,
      id: entry ? entry.id : null,
      target: step.target,
    };
  }

  // Builds the spotlight and card. Created on start and removed on stop, so
  // nothing of the tour is left in the page afterwards. The step text is set
  // later with innerHTML: build_tours.py escapes it and allows only <p>,
  // <strong> and safe links, so it is trusted markup by then.
  function buildDom() {
    const spot = document.createElement("div");
    spot.id = "tour-spotlight";
    spot.setAttribute("aria-hidden", "true");

    const card = document.createElement("div");
    card.id = "tour-card";
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-labelledby", "tour-card-title");
    card.setAttribute("aria-describedby", "tour-card-body");
    card.setAttribute("aria-modal", "false"); // the page stays usable behind it
    card.innerHTML =
      '<div id="tour-card-arrow" class="tour-card-arrow" aria-hidden="true"></div>' +
      '<div class="tour-card-head">' +
      '  <span id="tour-step-count" class="tour-step-count"></span>' +
      '  <button id="tour-close" class="tour-close" type="button" aria-label="Close tour">✕</button>' +
      "</div>" +
      // aria-live: a screen reader hears each new step, since focus stays
      // on the Next button and would not otherwise announce the change.
      '<div class="tour-card-text" aria-live="polite">' +
      '  <h2 id="tour-card-title" class="tour-card-title"></h2>' +
      '  <div id="tour-card-body" class="tour-card-body"></div>' +
      "</div>" +
      '<div class="tour-card-foot">' +
      '  <button id="tour-back" class="tour-btn" type="button">Back</button>' +
      '  <button id="tour-quit" class="tour-btn" type="button" hidden>Quit</button>' +
      '  <button id="tour-next" class="tour-btn tour-btn-primary" type="button">Next</button>' +
      "</div>";
    document.body.appendChild(spot);
    document.body.appendChild(card);

    const els = {
      spot, card,
      arrow: card.querySelector("#tour-card-arrow"),
      count: card.querySelector("#tour-step-count"),
      title: card.querySelector("#tour-card-title"),
      body: card.querySelector("#tour-card-body"),
      back: card.querySelector("#tour-back"),
      next: card.querySelector("#tour-next"),
      quit: card.querySelector("#tour-quit"),
      close: card.querySelector("#tour-close"),
    };
    els.back.addEventListener("click", () => back());
    els.next.addEventListener("click", () => next());
    els.quit.addEventListener("click", () => stop("finish"));
    els.close.addEventListener("click", () => stop("close"));
    return els;
  }

  // Fills the card with step i's text. "Step n of N" counts every authored
  // step, including any that end up skipped (controller ruling).
  function render(i) {
    const steps = player.tour.steps, step = steps[i], els = player.els;
    els.count.textContent = "Step " + (i + 1) + " of " + steps.length;
    els.title.textContent = step.title;
    els.body.innerHTML = step.html;
    els.back.disabled = i === 0;
    // Last step: if another tour follows in menu order, Next becomes
    // "Next tour: <title>" and a Quit button appears beside it; otherwise
    // the button just says Finish.
    const last = i === steps.length - 1, after = player.nextTour;
    els.next.textContent = !last ? "Next" : after ? "Next tour: " + after.title : "Finish";
    els.quit.hidden = !(last && after);
  }

  // The step's target element, or null for 'none' or a missing target.
  function currentTarget() {
    const step = player.tour.steps[player.index];
    return step.target === "none" ? null : findTarget(step.target, ctxFor(step));
  }

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, hi));

  // Scrolls the window so the target's top edge lands at `want` (window
  // px). If the window alone can't get it there (the target sits inside an
  // inner scroll box, e.g. a full-screen card), lets the browser scroll that
  // box first, then corrects the window again. Always instant: it honours
  // prefers-reduced-motion and the card lands at once. Returns the new rect.
  function scrollTargetTo(el, want) {
    let r = el.getBoundingClientRect();
    window.scrollBy({ top: r.top - want, behavior: "instant" });
    r = el.getBoundingClientRect();
    if (Math.abs(r.top - want) > 2 && (r.bottom < 0 || r.top > window.innerHeight)) {
      el.scrollIntoView({ block: "start", inline: "nearest", behavior: "instant" });
      r = el.getBoundingClientRect();
      window.scrollBy({ top: r.top - want, behavior: "instant" });
      r = el.getBoundingClientRect();
    }
    return r;
  }

  // How much of a tall target's top must stay uncovered when the card has
  // no room anywhere else: its heading lives there.
  const KEEP_TOP = 120;

  // Exits the card must never sit on: the TAP title link in the masthead
  // (cards layout). The sticky top bar is kept clear by minTop instead.
  function exitRects() {
    const home = byId("home-link");
    if (!home) return [];
    const r = home.getBoundingClientRect();
    return r.width && r.bottom > 0 && r.top < window.innerHeight ? [r] : [];
  }
  const overlaps = (a, b) =>
    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;

  // Positions the spotlight and docks the card. allowScroll is true only in
  // the passes after a step's action (not in the scroll/resize passes), so
  // the player's own scrolling can never feed back into itself.
  function place(allowScroll) {
    if (!player.running || !player.els) return;
    const { spot, card, arrow } = player.els;
    const vw = window.innerWidth, vh = window.innerHeight;
    const phone = vw <= PHONE_MAX;
    card.classList.toggle("tour-sheet", phone);
    const el = currentTarget();

    // No target ('none', or it vanished after the step began): hide the
    // spotlight and centre the card (on a phone it stays a bottom sheet).
    if (!el) {
      spot.hidden = true;
      arrow.hidden = true;
      card.classList.toggle("tour-centred", !phone);
      card.style.top = card.style.left = "";
      return;
    }
    card.classList.remove("tour-centred");
    spot.hidden = false;

    // minTop: the bottom of the sticky top bar, which the card and the
    // target should stay below (0 when the target is in the bar itself).
    const bar = byId("top-bar");
    const minTop = bar && !bar.contains(el) && !el.contains(bar)
      ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;

    let r = el.getBoundingClientRect();
    if (phone) {
      r = placePhone(el, r, minTop, allowScroll);
    } else {
      r = placeDesktop(el, r, minTop, allowScroll);
    }

    // Spotlight: the target plus padding, in window coordinates (it is
    // position: fixed, like the card, so both move together on scroll).
    // On a phone it is cut off at the sheet so the sheet never hides it.
    const sTop = r.top - PAD;
    const sBottom = phone
      ? Math.min(r.bottom + PAD, card.getBoundingClientRect().top)
      : r.bottom + PAD;
    spot.style.top = sTop + "px";
    spot.style.left = (r.left - PAD) + "px";
    spot.style.width = (r.width + 2 * PAD) + "px";
    spot.style.height = Math.max(0, sBottom - sTop) + "px";
  }

  // Phone (<= 640px): the card is a bottom sheet placed by CSS. The target
  // is scrolled into the band between the top bar and the sheet: centred if
  // it fits there, else with its top at the top of the band. Limit: a
  // target taller than the band (e.g. a whole entry card) can't fit, so its
  // lower part runs under the sheet; the spotlight is cut at the sheet's
  // edge so the visible part is what's lit, and the target's top shows.
  function placePhone(el, r, minTop, allowScroll) {
    const { card, arrow } = player.els;
    card.style.top = card.style.left = "";
    arrow.hidden = true; // no docking, so no arrow
    const lo = minTop + PAD, hi = card.getBoundingClientRect().top - PAD;
    if (allowScroll && (r.top < lo || r.bottom > hi)) {
      const want = r.height <= hi - lo ? lo + (hi - lo - r.height) / 2 : lo;
      r = scrollTargetTo(el, want);
    }
    return r;
  }

  // Desktop: dock the card beside its target without covering it, and
  // always keep the whole card on screen (its Next and Close must stay
  // reachable). In order:
  //  1. a target small enough to stack with the card ("small"):
  //     below it, or above it; after an action, scroll the pair into view
  //     if neither fits. If the visitor has scrolled it part-way off screen
  //     (the scroll/resize passes never scroll), the card takes whichever
  //     side has more room and may cover only the off-screen remainder;
  //  2. a taller target: beside it, right (else left), when there is room;
  //  3. otherwise overlap: the card sits at the bottom of the window over
  //     the target's lower part, keeping its top KEEP_TOP px (its heading)
  //     uncovered; above the target instead if that top part is so low
  //     that there's no room under it.
  // Then the card is nudged sideways off the TAP home link (an exit), and
  // finally clamped into the window.
  function placeDesktop(el, r, minTop, allowScroll) {
    const { card, arrow } = player.els;
    const vw = window.innerWidth, vh = window.innerHeight;
    const cardW = card.offsetWidth, cardH = card.offsetHeight;
    const cardMin = minTop + 8, cardMax = vh - 8; // the card's allowed band
    const lo = minTop;                            // the target's top limit

    const belowOK = () => r.top >= lo - 1 && r.bottom + GAP + cardH <= cardMax;
    const aboveOK = () => r.top - GAP - cardH >= cardMin && r.bottom <= vh;
    const rightOK = () => vw - EDGE - (r.right + GAP) >= cardW;
    const leftOK = () => r.left - GAP - EDGE >= cardW;
    const centredLeft = () => clamp(r.left + r.width / 2 - cardW / 2, EDGE, vw - cardW - EDGE);

    let mode = null;
    const small = r.height + GAP + cardH <= cardMax - lo;
    if (small) {
      if (belowOK()) mode = "below";
      else if (aboveOK()) mode = "above";
      else if (allowScroll) {
        // Bring target + card into view together, centred as a pair.
        r = scrollTargetTo(el, lo + (cardMax - lo - (r.height + GAP + cardH)) / 2);
        mode = belowOK() ? "below" : aboveOK() ? "above" : null;
      }
      if (!mode) {
        // Part-way off screen (or the page can't scroll far enough): the
        // side with more room. The final clamp keeps the card on screen.
        mode = cardMax - r.bottom >= r.top - cardMin ? "below" : "above";
      }
    } else {
      // Too tall to stack: keep its top in view; scroll there if it isn't.
      if (allowScroll && (r.top < lo - 1 || r.top > vh - KEEP_TOP - cardH)) {
        r = scrollTargetTo(el, lo + PAD);
      }
      if (rightOK()) mode = "right";
      else if (leftOK()) mode = "left";
      else if (r.top + KEEP_TOP + GAP <= cardMax - cardH) mode = "overlap";
      else mode = "above"; // its top is low on screen: the room is above it
    }

    let top, left;
    if (mode === "below") { top = r.bottom + GAP; left = centredLeft(); }
    else if (mode === "above") { top = r.top - GAP - cardH; left = centredLeft(); }
    else if (mode === "right" || mode === "left") {
      top = r.top;
      left = mode === "right" ? r.right + GAP : r.left - GAP - cardW;
    } else {
      // overlap: as low as possible, never above the target's kept top.
      top = Math.max(cardMax - cardH, r.top + KEEP_TOP + GAP);
      left = centredLeft();
    }
    // The card always stays wholly inside the window.
    const fit = () => {
      top = clamp(top, cardMin, cardMax - cardH);
      left = clamp(left, EDGE, vw - cardW - EDGE);
    };
    fit();

    // Keep the exit link clear: slide the card right of it, else left of
    // it, else drop it below the link. A move that would put the card on
    // the target is undone: the target matters more than the link.
    const boxAt = (t, l) => ({ top: t, left: l, right: l + cardW, bottom: t + cardH });
    const covered = { top: Math.max(r.top, 0), bottom: Math.min(r.bottom, vh), left: r.left, right: r.right };
    const onTarget = (t, l) => covered.bottom > covered.top && overlaps(boxAt(t, l), covered);
    exitRects().forEach(x => {
      if (!overlaps(boxAt(top, left), x)) return;
      const was = [top, left], hitBefore = onTarget(top, left);
      if (x.right + GAP + cardW <= vw - EDGE) left = x.right + GAP;
      else if (x.left - GAP - cardW >= EDGE) left = x.left - GAP - cardW;
      else top = x.bottom + GAP;
      fit();
      if (onTarget(top, left) && !hitBefore) [top, left] = was;
    });
    card.style.top = top + "px";
    card.style.left = left + "px";

    // The arrow points from the card at the target: at its middle when
    // stacked, at its top part when beside it; none when overlapping.
    arrow.className = "tour-card-arrow";
    arrow.style.left = arrow.style.top = "";
    // A clamp may have pulled a stacked card away from its target (the
    // target is part-way off screen): then there's nothing to point at.
    const docked = mode === "below" ? Math.abs(top - (r.bottom + GAP)) < 1
      : mode === "above" ? Math.abs(top + cardH - (r.top - GAP)) < 1
      : mode !== "overlap";
    if (!docked) {
      arrow.hidden = true;
    } else {
      arrow.hidden = false;
      if (mode === "below" || mode === "above") {
        arrow.classList.add(mode === "below" ? "tour-arrow-up" : "tour-arrow-down");
        arrow.style.left = clamp(r.left + r.width / 2 - left - 9, 14, cardW - 32) + "px";
      } else {
        arrow.classList.add(mode === "right" ? "tour-arrow-left" : "tour-arrow-right");
        arrow.style.top = clamp(Math.max(r.top, cardMin) + 20 - top, 14, cardH - 32) + "px";
      }
    }
    player.dock = mode; // read by tests and handy when debugging
    return r;
  }

  function clearTimers() {
    player.timers.forEach(clearTimeout);
    player.timers = [];
  }

  // Shows step `index`, moving in direction dir (+1 forward, -1 back, 0 =
  // stay). A step's action runs first, then its target is looked for; a
  // missing target (other than 'none') skips the step in the direction of
  // travel. Past the last step the tour finishes; past the first it stays
  // on the step the visitor was on.
  async function goTo(index, dir) {
    const gen = ++player.nav;
    clearTimers();
    // Going back abandons the step being left: stop its typing so the page
    // matches the earlier step. Going forward lets it finish, because later
    // steps usually expect the search it was typing.
    if (dir < 0) cancelTyping();
    const steps = player.tour.steps;
    const from = player.index;
    // While the action runs, the card keeps the step it shows and is marked
    // busy. The new text is rendered only once the step is confirmed, so a
    // skipped step's text is never shown or read out (spec 6.3 item 6:
    // "skipped silently"). player.index is the step being shown or set up,
    // so Next/Back pressed meanwhile move on from it.
    const { card } = player.els;
    card.setAttribute("aria-busy", "true");
    card.classList.add("tour-busy");
    let i = index;
    for (;;) {
      if (i >= steps.length) { stop("finish"); return; }
      if (i < 0) { i = from; dir = 0; } // re-show it; its action re-runs too
      player.index = i;
      const step = steps[i];
      await runAction(step.action, ctxFor(step));
      if (gen !== player.nav || !player.running) return; // superseded or stopped
      if (dir === 0 || step.target === "none" || currentTarget()) break;
      i += dir; // target missing: skip silently
    }
    render(i);
    card.classList.add("tour-ready"); // hidden until its first step is rendered
    card.removeAttribute("aria-busy");
    card.classList.remove("tour-busy");
    place(true);
    player.els.next.focus({ preventScroll: true });
    // Two more passes once the page has settled (lazy loads, smooth
    // content that grows after the action), as the old tour did.
    player.timers.push(setTimeout(() => place(true), 250));
    player.timers.push(setTimeout(() => place(true), 700));
  }

  // Scroll and resize: re-place at most once per animation frame.
  function onMove() {
    if (!player.running || player.frame) return;
    player.frame = requestAnimationFrame(() => {
      player.frame = 0;
      place(false);
    });
  }

  // Keys while a tour runs: Right = Next, Left = Back, Escape = close.
  // Captured at document level, before the site's own Escape handler (which
  // would otherwise close a full-screen card instead of the tour).
  function onKey(e) {
    if (!player.running || e.defaultPrevented) return;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return; // Alt+Left is browser Back
    if (e.key === "Escape") {
      // The Suggest-a-topic modal, open above the tour, takes Escape first.
      const modal = byId("suggest-backdrop");
      if (modal && !modal.hidden) return;
      e.preventDefault();
      e.stopPropagation();
      stop("close");
      return;
    }
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    // Never hijack arrows from someone typing (or using a select).
    const t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    e.preventDefault();
    if (e.key === "ArrowRight") next(); else back();
  }

  // The visitor leaves the tour's path: browser Back/Forward...
  function onPopState() { stop("navigate"); }
  // ...or Start Over / the TAP home link (#home-link is built at runtime in
  // the cards layout, so this listens on the document). Capture phase, so
  // the tour is gone before the site redraws.
  function onClick(e) {
    const hit = e.target && e.target.closest && e.target.closest("#start-over-btn, #home-link");
    if (!hit) return;
    // A modified click on the home link opens a new tab; this page stays put.
    if (hit.id === "home-link" && (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || e.button)) return;
    stop("navigate");
  }

  function listen(on) {
    const fn = on ? "addEventListener" : "removeEventListener";
    window[fn]("resize", onMove);
    // capture: also hear scrolls inside boxes (a full-screen card's body).
    window[fn]("scroll", onMove, { capture: true, passive: true });
    window[fn]("popstate", onPopState);
    document[fn]("keydown", onKey, true);
    document[fn]("click", onClick, true);
  }

  // Starts tour `slug` at step `stepIndex` (0-based). Resolves false for an
  // unknown slug (or no tour data), true once the first step is shown.
  async function start(slug, stepIndex) {
    const data = await ensureLoaded();
    const tour = data && Array.isArray(data.tours)
      ? data.tours.find(t => t.slug === slug) : null;
    if (!tour || !Array.isArray(tour.steps) || !tour.steps.length) return false;
    if (player.running) stop("navigate"); // one tour at a time; no event for it
    closeHelp(false);                      // a "?" popover never stays up under a tour

    player.returnFocus = document.activeElement;
    player.tour = tour;
    player.slug = slug;
    player.index = 0;
    player.nextTour = tourAfter(data, slug);
    player.running = true;
    player.els = buildDom();
    document.body.classList.add("tour-running");
    listen(true);
    track("tour/" + slug + "/start");

    const n = tour.steps.length;
    const first = Number.isInteger(stepIndex) ? clamp(stepIndex, 0, n - 1) : 0;
    await goTo(first, 1);
    return true;
  }

  function next() {
    if (!player.running) return;
    const after = player.nextTour;
    if (after && player.index === player.tour.steps.length - 1) {
      // The current tour counts as finished, then the next one starts.
      // Wait out the card's busy state so a step still setting up is not cut.
      if (player.els.card.classList.contains("tour-busy")) return;
      stop("finish");
      start(after.slug);
      return;
    }
    goTo(player.index + 1, 1); // past the last: finish
  }

  function back() {
    if (player.running && player.index > 0) goTo(player.index - 1, -1);
  }

  // Ends the tour. reason: "finish" (Finish button), "close" (the close
  // button or Escape), "navigate" (the visitor went elsewhere, or another
  // tour started). The page stays as the tour left it; only the spotlight
  // and card go. Analytics: finish and close only (spec 6.8).
  function stop(reason) {
    if (!player.running) return;
    const slug = player.slug, shown = player.index + 1;
    player.running = false;
    player.nav++;          // any in-flight goTo sees it is stale
    clearTimers();
    cancelTyping();        // an in-flight type-search stops typing now
    if (player.frame) cancelAnimationFrame(player.frame);
    player.frame = 0;
    listen(false);
    if (player.els) {
      player.els.spot.remove();
      player.els.card.remove();
    }
    player.els = null;
    document.body.classList.remove("tour-running");

    if (reason === "finish") track("tour/" + slug + "/finish");
    else if (reason === "close") track("tour/" + slug + "/close-" + shown);

    // Give focus back (e.g. to the button that started the tour), unless
    // the visitor navigated: then focus is theirs to place.
    const prev = player.returnFocus;
    if (reason !== "navigate" && prev && prev.isConnected && typeof prev.focus === "function") {
      prev.focus({ preventScroll: true });
    }
    player.returnFocus = null;
    player.dock = null;
    player.tour = null;
    player.slug = null;
    player.nextTour = null;
    player.index = 0;
  }

  function state() {
    return { running: player.running, slug: player.slug, step: player.index };
  }

  // ------------------------------------------------- 7. button, menu, URL
  // The "Take the Tour" button in the top bar opens #tour-menu: a panel
  // under the button on desktop, a bottom sheet at phone width (tour.css).

  // Menu groups, in display order, with their labels (spec 6.2).
  const GROUPS = [
    ["start", "Start here"],
    ["reading", "Reading an entry"],
    ["finding", "Finding things"],
    ["trackers", "Tracker by tracker"],
    ["using", "Using what you find"],
    ["taking-part", "Taking part"],
  ];
  const PINNED_SLUG = "getting-started";

  const menu = { el: null, open: false };

  // "~N min": a quarter of a minute a step, never less than one minute.
  const minutes = tour => Math.max(1, Math.round(tour.steps.length * 0.25));

  // One clickable row: title, goal and time. `pinned` adds the star.
  function menuRow(tour, pinned) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "tour-menu-row" + (pinned ? " tour-menu-pinned" : "");
    row.dataset.slug = tour.slug;
    // textContent only: titles and goals come from tours.json as plain text.
    const title = document.createElement("span");
    title.className = "tour-menu-title";
    title.textContent = (pinned ? "★ " : "") + tour.title;
    row.appendChild(title);
    if (pinned) {
      const tag = document.createElement("span");
      tag.className = "tour-menu-tag";
      tag.textContent = "start here";
      row.appendChild(tag);
    }
    const goal = document.createElement("span");
    goal.className = "tour-menu-goal";
    goal.textContent = tour.goal || "";
    row.appendChild(goal);
    const time = document.createElement("span");
    time.className = "tour-menu-time";
    time.textContent = "~" + minutes(tour) + " min";
    row.appendChild(time);
    row.addEventListener("click", () => {
      closeMenu(true);   // focus goes back to the button, so the tour hands it back there on exit
      start(tour.slug);
    });
    return row;
  }

  // The visible tours as the menu lists them: the pinned tour first, then
  // each group in GROUPS order (unknown group keys last), each group in
  // tours.json order. Returns {pinned, groups: [[key, label, tours], ...]}.
  function menuLayout(data) {
    const tours = data && Array.isArray(data.tours)
      ? data.tours.filter(t => t && !t.hidden && Array.isArray(t.steps) && t.steps.length) : [];
    // Pinned first row: Getting started, else the first tour of group "start".
    const pinned = tours.find(t => t.slug === PINNED_SLUG) || tours.find(t => t.group === "start");
    const rest = tours.filter(t => t !== pinned);
    // Known groups in order, then any unknown group key (shown under its key).
    const known = new Set(GROUPS.map(g => g[0]));
    const order = GROUPS.concat(
      [...new Set(rest.map(t => t.group).filter(g => !known.has(g)))].map(g => [g, g]));
    const seen = new Set();
    const groups = [];
    for (const [key, label] of order) {
      if (seen.has(key)) continue;                      // GROUPS may repeat a key
      seen.add(key);
      const list = rest.filter(t => t.group === key);   // tours.json is already sorted
      if (list.length) groups.push([key, label, list]); // empty groups are not shown
    }
    return { pinned, groups };
  }

  // The tour that follows `slug` in menu order, or null (the last tour, a
  // hidden tour, or no data). Offered on a tour's last step.
  function tourAfter(data, slug) {
    const { pinned, groups } = menuLayout(data);
    const flat = (pinned ? [pinned] : []).concat(...groups.map(g => g[2]));
    const at = flat.findIndex(t => t.slug === slug);
    return at >= 0 && at + 1 < flat.length ? flat[at + 1] : null;
  }

  // Fills the panel body from tours.json data (or the "unavailable" note).
  function fillMenu(body, data) {
    body.textContent = "";
    if (!data || !Array.isArray(data.tours)) {
      const p = document.createElement("p");
      p.className = "tour-menu-empty";
      p.textContent = "Tours are unavailable right now.";
      body.appendChild(p);
      return;
    }
    const { pinned, groups } = menuLayout(data);
    if (pinned) body.appendChild(menuRow(pinned, true));
    for (const [, label, list] of groups) {
      const det = document.createElement("details");    // collapsed by default
      det.className = "tour-menu-group";
      const sum = document.createElement("summary");
      sum.textContent = label;
      det.appendChild(sum);
      for (const t of list) det.appendChild(menuRow(t, false));
      body.appendChild(det);
    }
    if (!body.firstChild) fillMenu(body, null);
  }

  function ensureMenuEl() {
    if (menu.el) return menu.el;
    const el = document.createElement("div");
    el.id = "tour-menu";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", "Take a tour");
    el.hidden = true;
    el.innerHTML =
      '<div class="tour-menu-head">' +
      '  <h2 class="tour-menu-heading">Take a tour</h2>' +
      '  <button id="tour-menu-close" class="tour-close" type="button" aria-label="Close tour menu">✕</button>' +
      "</div>" +
      '<div class="tour-menu-body"></div>';
    el.querySelector("#tour-menu-close").addEventListener("click", () => closeMenu(true));
    document.body.appendChild(el);
    menu.el = el;
    return el;
  }

  // Desktop: the panel hangs under the button, right edges aligned. Phone
  // width: tour.css makes it a bottom sheet, so the inline offsets go.
  function placeMenu() {
    const el = menu.el, btn = byId("take-tour-btn");
    if (!el || !btn) return;
    if (window.innerWidth <= PHONE_MAX) {
      el.style.top = el.style.left = el.style.right = "";
      return;
    }
    const r = btn.getBoundingClientRect();
    el.style.top = Math.round(r.bottom + 6) + "px";
    el.style.left = "auto";
    el.style.right = Math.max(EDGE, Math.round(window.innerWidth - r.right)) + "px";
  }

  // Escape closes the menu (focus back to the button); capture phase, so
  // the site's own Escape handling does not also fire.
  function onMenuKey(e) {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    e.preventDefault();
    e.stopPropagation();
    closeMenu(true);
  }

  // A press outside the panel closes it. The button is excluded: its own
  // click handler toggles, and (because this listener is added during the
  // opening click) excluding it also keeps the opening click from closing it.
  function onMenuOutside(e) {
    const btn = byId("take-tour-btn");
    if (menu.el.contains(e.target) || (btn && btn.contains(e.target))) return;
    closeMenu(false);
  }

  // The Take the Tour button toggles the menu. If a tour is running, the
  // visitor is asking to pick a different tour: close the running one first
  // (counted as a close, like the X), because the menu (z-index 9000) would
  // otherwise open UNDER the tour's spotlight and card (10000), and Escape
  // would go to the tour instead of the menu.
  function onTourButton() {
    if (player.running) stop("close");
    if (menu.open) closeMenu(true); else openMenu();
  }

  async function openMenu() {
    const el = ensureMenuEl();
    if (menu.open) return;
    closeHelp(false);              // the popover and the menu are never open together
    menu.open = true;
    el.hidden = false;
    const btn = byId("take-tour-btn");
    if (btn) btn.setAttribute("aria-expanded", "true");
    placeMenu();
    document.addEventListener("keydown", onMenuKey, true);
    document.addEventListener("pointerdown", onMenuOutside, true);
    window.addEventListener("resize", placeMenu);
    const body = el.querySelector(".tour-menu-body");
    body.textContent = "Loading…";
    const data = await ensureLoaded();
    if (!menu.open) return;            // closed while the file was loading
    fillMenu(body, data);
    const first = el.querySelector(".tour-menu-row") || el.querySelector("#tour-menu-close");
    if (first) first.focus({ preventScroll: true });
  }

  // restoreFocus: Escape, the X and a row click send focus back to the button;
  // an outside click leaves focus where the visitor just put it.
  function closeMenu(restoreFocus) {
    if (!menu.open) return;
    menu.open = false;
    menu.el.hidden = true;
    document.removeEventListener("keydown", onMenuKey, true);
    document.removeEventListener("pointerdown", onMenuOutside, true);
    window.removeEventListener("resize", placeMenu);
    const btn = byId("take-tour-btn");
    if (btn) {
      btn.setAttribute("aria-expanded", "false");
      if (restoreFocus) btn.focus({ preventScroll: true });
    }
  }

  // --------------------------------------------------- 8. "?" markers
  // Small "?" buttons that explain a part of the page (spec 6.6). Page-level
  // targets (search-box, tracker-tabs) get one while they are on screen;
  // entry-level targets get one only inside the open entry, never on list
  // cards. Each marker is placed INSIDE its target (for the field-group
  // cards: as the group's first child, beside its label), so it moves with
  // the page. refreshMarkers() is idempotent: it makes the page match the
  // wanted set (one marker per target, none that are stale), so it is safe
  // to call from a MutationObserver and from view-change hooks.

  let markersOn = false;  // set by init(); stays false with ?cards=0
  const help = { pop: null, marker: null, open: false };  // the popover state

  // Page-level targets: where the marker goes. `host` must be visible.
  // Entry-level: see entryAnchor.
  function pageAnchor(name) {
    if (name === "search-box") {
      const box = byId("search-mode-box");
      // End of the search box's row (after the Advanced button).
      return box ? { host: box, before: null } : null;
    }
    if (name === "tracker-tabs") {
      const wrap = byId("tracker-menu");
      if (!wrap) return null;
      // On the "Browse by tracker" heading's line, as a sibling of the
      // heading (not inside it: the heading's text also names the menu
      // button through aria-labelledby, and a "?" there would become part
      // of that name). It comes first in the DOM and tour.css floats it to
      // the right edge, so it sits at the end of the heading line without
      // adding a line of its own.
      const title = byId("tracker-menu-title");
      return { host: wrap, before: title || wrap.firstChild };
    }
    // Browse by who (2026-12-14): the same spot as Browse by tracker.
    if (name === "who-menu") {
      const wrap = byId("who-menu");
      if (!wrap || wrap.hidden) return null;
      return { host: wrap, before: byId("who-menu-title") || wrap.firstChild };
    }
    // Browse more views (2026-12-16): the same spot again.
    if (name === "more-menu") {
      const wrap = byId("more-menu");
      if (!wrap || wrap.hidden) return null;
      return { host: wrap, before: byId("more-menu-title") || wrap.firstChild };
    }
    // Labeled dropdowns (2026-12-10, Joe): the "Where it stands" filter of
    // the view on screen (a tracker's #status-filter, Records'
    // #headlines-status-filter or a Who page's #who-status-filter) and the
    // visible Sort. The marker goes in the
    // .dd-field, after the select, and tour.css pins it to the field's top
    // right, on the small label line, so it adds no height. Not inside
    // .dd-head: that is aria-hidden, which would hide the button from
    // screen readers. The old layout has no .dd-field: no marker there.
    if (name === "where-it-stands") {
      const sel = whereItStandsSelect();
      const field = sel && sel.closest(".dd-field");
      return field ? { host: field, before: null } : null;
    }
    if (name === "sort") {
      const field = sortField();
      return field ? { host: field, before: null } : null;
    }
    // The Harms view's Kind and Certainty dropdowns: the same spot as Where
    // it stands and Sort (last child of the .dd-field, pinned to the label
    // line). The old layout has no .dd-field: no marker there.
    if (name === "harm-kind" || name === "harm-certainty") {
      const sel = firstShown([name === "harm-kind" ? "#harms-kind" : "#harms-certainty"]);
      const field = sel && sel.closest(".dd-field");
      return field ? { host: field, before: null } : null;
    }
    // The status stages. The old layout's Status key: at the end of its
    // "Status key:" label (the key is a grid, so a sibling of the label
    // would take a grid cell of its own). The cards layout has no key, so
    // the marker goes on the View dropdown's label line (same spot as the
    // other dropdown markers), and only where the "Group by status"
    // checkbox beside it shows (Cabinet-Level). Beside the checkbox itself
    // it wrapped onto a line of its own: that row is full. The site redraws
    // the key and shows/hides the checkbox; the observers put it back.
    if (name === "status-key") {
      const key = firstShown(["#status-key-tab", "#status-key-records"]);
      const label = key && key.querySelector(".status-key-label");
      if (label) return { host: label, before: null };
      if (!firstShown(["#status-group-label"])) return null;
      const field = byId("group-mode") && byId("group-mode").closest(".dd-field");
      return field ? { host: field, before: null } : null;
    }
    // The Possible illegality view: a sibling just before its heading, never
    // inside it (the heading's text is read by the site's tests). tour.css
    // floats it right, on the heading's line.
    if (name === "illegality-view") {
      const title = firstShown(["#entries .ill-view .ill-title"]);
      return title ? { host: title.parentNode, before: title } : null;
    }
    // Top-bar "Ask TAP": right after the button, never inside it (a
    // button in a button is invalid, and its click would open the form).
    if (name === "suggest-topic") {
      const b = byId("suggest-claim-link");
      return b && b.parentNode ? { host: b.parentNode, before: b.nextSibling } : null;
    }
    // The "Uncurated reporting" label over the Reporting feed (the cards
    // layout hides the feed tabs, so the label is what names the feed).
    // Inside the label, at its end: the label is pinned (sticky) as the
    // feed scrolls, and a marker beside it would scroll away. Nothing in the
    // site reads this label's text (its test skips .tour-help).
    if (name === "reporting-label") {
      const label = byId("reporting-feed-label");
      return label ? { host: label, before: null } : null;
    }
    return null;
  }

  // Page-level names that get a marker (pageAnchor knows where each goes).
  const PAGE_MARKERS = ["search-box", "tracker-tabs", "who-menu", "more-menu", "where-it-stands", "sort", "suggest-topic", "reporting-label",
    "harm-kind", "harm-certainty", "status-key", "illegality-view"];

  const ENTRY_TARGETS = ["entry-status", "entry-at-issue", "confidence-note", "sources", "illegality",
    "estimated-impact", "request-update"];

  // Entry-level targets: the end of the first line or heading.
  //  - The two one-line facts (Status, At issue) get it appended at the end
  //    of the line.
  //  - The field-group cards (Sources, Confidence note, Possible illegality)
  //    get it as the group's FIRST child, a sibling of the label, never
  //    inside it. Their label is a <summary> (Sources, Confidence note) or
  //    sits in one once the site folds the card (Possible illegality): a
  //    button inside a <summary> is nested interactive content, and its "?"
  //    became part of the summary's text ("Sources?"), which the site and
  //    its tests read. tour.css floats `.field-group > .tour-help` to the
  //    right, so it still shows at the end of the label's line and adds no
  //    height (the same trick as the tracker menu's marker).
  function entryAnchor(name) {
    const open = document.querySelector("#entries .entry.open");
    if (!open) return null;
    const el = findTarget(name, {});
    if (!el || !open.contains(el)) return null;
    if (name === "entry-status" || name === "entry-at-issue") {
      return { host: el, before: null };
    }
    // "Request an update for this entry": right after the button in its
    // row, never inside it (its click opens the request form).
    if (name === "request-update") {
      return { host: el.parentNode, before: el.nextSibling };
    }
    // findTarget climbs to the .field-group for these three; anything else
    // (an older page without the wrapper) gets no marker.
    if (!el.classList.contains("field-group")) return null;
    return { host: el, before: el.firstChild };
  }

  function anchorFor(name) {
    const a = ENTRY_TARGETS.includes(name) ? entryAnchor(name) : pageAnchor(name);
    // Never place a marker in something that is not on screen (the tracker
    // menu stays hidden until the site draws it).
    if (a && a.host.getClientRects().length === 0 && !ENTRY_TARGETS.includes(name)) return null;
    return a;
  }

  function makeMarker(name, ex) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "tour-help";
    b.dataset.help = name;
    b.textContent = "?";
    b.setAttribute("aria-label", "What's this: " + (ex.title || name));
    b.setAttribute("aria-haspopup", "dialog");
    return b;
  }

  function refreshMarkers() {
    if (!markersOn) return;
    clearTimeout(markerTimer);
    // Markers whose explanation is gone, or that sit in a closed/list card.
    document.querySelectorAll(".tour-help").forEach(m => {
      if (!explanations[m.dataset.help] || m.closest("#entries .entry:not(.open)")) removeMarker(m);
    });
    for (const name of Object.keys(explanations)) {
      const ex = explanations[name];
      if (!ex || !(ENTRY_TARGETS.includes(name) || PAGE_MARKERS.includes(name))) continue;
      const a = anchorFor(name);
      const have = [...document.querySelectorAll('.tour-help[data-help="' + name + '"]')];
      // Keep one marker that is already where it belongs (a direct child of
      // the anchor's host; for a field group that also rules out a marker
      // the site moved into a fold or summary); drop the rest.
      const keep = a && have.find(m => m.parentNode === a.host);
      have.forEach(m => { if (m !== keep) removeMarker(m); });
      // A kept marker may date from earlier explanation data (load() can
      // replace what the idle fetch brought in): refresh its label.
      if (keep) keep.setAttribute("aria-label", "What's this: " + (ex.title || name));
      if (a && !keep) a.host.insertBefore(makeMarker(name, ex), a.before && a.before.parentNode === a.host ? a.before : null);
    }
  }

  function removeMarker(m) {
    if (help.marker === m) closeHelp(false);
    m.remove();
  }

  // Debounced refresh for the observers (150 ms, spec 6.6).
  let markerTimer = 0;
  function scheduleMarkers() {
    if (!markersOn) return;
    clearTimeout(markerTimer);
    markerTimer = setTimeout(refreshMarkers, 150);
  }

  // ---- the popover
  function ensureHelpEl() {
    if (help.pop) return help.pop;
    const el = document.createElement("div");
    el.id = "tour-help-pop";
    el.setAttribute("role", "dialog");
    el.tabIndex = -1;
    el.hidden = true;
    document.body.appendChild(el);
    help.pop = el;
    return el;
  }

  // Beside the marker: under it (above if there is no room), kept inside the
  // window. At phone width tour.css makes it a bottom sheet instead.
  function placeHelp() {
    const el = help.pop, m = help.marker;
    if (!el || !m || !help.open) return;
    if (window.innerWidth <= PHONE_MAX) { el.style.top = el.style.left = ""; return; }
    const r = m.getBoundingClientRect();
    const w = el.offsetWidth, h = el.offsetHeight;
    const left = clamp(r.left - 12, EDGE, window.innerWidth - w - EDGE);
    let top = r.bottom + 8;
    if (top + h > window.innerHeight - EDGE) top = Math.max(EDGE, r.top - h - 8);
    el.style.left = Math.round(left) + "px";
    el.style.top = Math.round(top) + "px";
  }

  function onHelpKey(e) {
    // While a tour runs its own Escape handler owns the key.
    if (e.key !== "Escape" || e.defaultPrevented || player.running) return;
    e.preventDefault();
    e.stopPropagation();
    closeHelp(true);
  }
  function onHelpOutside(e) {
    // The markers toggle themselves in their click handler.
    if (help.pop.contains(e.target) || (e.target.closest && e.target.closest(".tour-help"))) return;
    closeHelp(false);
  }

  function openHelp(marker) {
    const name = marker.dataset.help, ex = explanations[name];
    if (!ex) return;
    closeMenu(false);            // the menu and the popover are never open together
    closeHelp(false);
    const el = ensureHelpEl();
    el.textContent = "";
    const h = document.createElement("h2");
    h.className = "tour-help-title";
    h.textContent = ex.title || name;      // titles are plain text
    el.setAttribute("aria-label", ex.title || name);
    const body = document.createElement("div");
    body.className = "tour-help-body";
    body.innerHTML = ex.html || "";        // pre-sanitised by build_tours.py
    el.append(h, body);
    if (ex.tour) {
      const go = document.createElement("button");
      go.type = "button";
      go.className = "tour-help-go";
      go.textContent = "Take a tour on this";
      go.addEventListener("click", () => { closeHelp(true); start(ex.tour); });
      el.appendChild(go);
    }
    help.marker = marker;
    help.open = true;
    el.hidden = false;
    marker.setAttribute("aria-expanded", "true");
    placeHelp();
    document.addEventListener("keydown", onHelpKey, true);
    document.addEventListener("pointerdown", onHelpOutside, true);
    window.addEventListener("resize", placeHelp);
    window.addEventListener("scroll", placeHelp, true);
    el.focus({ preventScroll: true });
  }

  function closeHelp(restoreFocus) {
    if (!help.open) return;
    help.open = false;
    help.pop.hidden = true;
    document.removeEventListener("keydown", onHelpKey, true);
    document.removeEventListener("pointerdown", onHelpOutside, true);
    window.removeEventListener("resize", placeHelp);
    window.removeEventListener("scroll", placeHelp, true);
    const m = help.marker;
    help.marker = null;
    if (m) {
      m.removeAttribute("aria-expanded");
      if (restoreFocus && m.isConnected) m.focus({ preventScroll: true });
    }
  }

  // One delegated click handler for every marker (they come and go).
  function onMarkerClick(e) {
    const m = e.target.closest && e.target.closest(".tour-help");
    if (!m) return;
    // The marker sits inside things that react to clicks (a <summary>, an
    // entry card, the search box): it must not trigger any of them.
    e.preventDefault();
    e.stopPropagation();
    if (help.open && help.marker === m) closeHelp(true); else openHelp(m);
  }

  // Idle-time start: load tours.json once the page has settled (spec 10.3),
  // which hands the explanations to setExplanations, then watch for the page
  // changing under the markers.
  function initMarkers() {
    markersOn = true;
    document.addEventListener("click", onMarkerClick, true);
    const idle = () => ensureLoaded();
    if (window.requestIdleCallback) requestIdleCallback(idle, { timeout: 1500 });
    else setTimeout(idle, 1500);

    const obs = new MutationObserver(scheduleMarkers);
    const entries = byId("entries"), tmenu = byId("tracker-menu"), wmenu = byId("who-menu"),
      mmenu = byId("more-menu");
    // Cards opening/closing (class) and their detail being built (children).
    if (entries) obs.observe(entries, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    // The site redraws the tracker menu from scratch (and un-hides it later).
    if (tmenu) obs.observe(tmenu, { childList: true, attributes: true, attributeFilter: ["hidden"] });
    if (wmenu) obs.observe(wmenu, { childList: true, attributes: true, attributeFilter: ["hidden"] });
    if (mmenu) obs.observe(mmenu, { childList: true, attributes: true, attributeFilter: ["hidden"] });
    // The control rows redraw their dropdowns (Where it stands, Sort), and
    // the Reporting label is shown and hidden as the feed changes.
    ["tab-controls", "headlines-controls"].forEach(id => {
      const row = byId(id);
      if (row) obs.observe(row, { childList: true, subtree: true, attributes: true, attributeFilter: ["hidden", "style"] });
    });
    // The Status keys are redrawn (innerHTML) and shown/hidden per view.
    ["status-key-tab", "status-key-records"].forEach(id => {
      const key = byId(id);
      if (key) obs.observe(key, { childList: true, attributes: true, attributeFilter: ["hidden"] });
    });
    const rlabel = byId("reporting-feed-label");
    if (rlabel) obs.observe(rlabel, { attributes: true, attributeFilter: ["hidden"] });
    if (window.TAPGuideHooks && window.TAPGuideHooks.onViewChange) {
      window.TAPGuideHooks.onViewChange(scheduleMarkers);
    }
    window.addEventListener("popstate", scheduleMarkers);
  }

  // ----------------------------------------------------------- 9. start-up
  // Page start-up: wire the button and act on ?tour= (read once, now).
  function init() {
    const btn = byId("take-tour-btn");
    // The site's own flag (a top-level const in the page script, which ran
    // before this deferred file); the URL is the fallback if it is absent.
    const cardsOn = typeof CARDS_ON !== "undefined"
      ? CARDS_ON : new URLSearchParams(location.search).get("cards") !== "0";
    if (!cardsOn) {               // tours cover the cards layout only
      if (btn) { btn.hidden = true; btn.style.display = "none"; }
      return;
    }
    if (btn) btn.addEventListener("click", onTourButton);
    initMarkers();

    const param = new URLSearchParams(location.search).get("tour");
    if (!param) return;
    const slug = param === "1" ? PINNED_SLUG : param;
    const go = async () => {
      if (param === "menu") { openMenu(); return; }
      // Unknown slug, or no tour data: fall back to the menu.
      if (!(await start(slug))) openMenu();
    };
    // Let the page finish loading first, so the first step finds its data.
    if (document.readyState === "complete") go();
    else window.addEventListener("load", go, { once: true });
  }
  init();

  // -------------------------------------------------------- 10. public API
  // What other scripts (and the browser tests) may call.
  window.TAPTour = {
    registry, load, ensureLoaded, findTarget, runAction, cancelTyping,
    start, next, back, stop, state, openMenu, closeMenu, refreshMarkers,
  };
})();
