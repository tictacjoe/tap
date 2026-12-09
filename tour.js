/* Guided tours for the TAP public site (2026-12-08).
 *
 * One IIFE that builds window.TAPTour. It is organised in sections so later
 * tasks can extend it:
 *   1. data loading   (load, ensureLoaded)       -- Task 2 (this file)
 *   2. target registry (findTarget)              -- Task 2
 *   3. action registry (runAction)               -- Task 2
 *   4. player, menu, markers                     -- later tasks add here
 *
 * It relies on page globals defined by index.html (setTrackerChoice) and on
 * window.TAPGuideHooks (openEntry, entryElement, findFact). Nothing here runs
 * on its own: the page is unchanged until a tour is started.
 */
(function () {
  "use strict";

  // ---------------------------------------------------------------- helpers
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

  // ------------------------------------------------------- 1. data loading
  let dataPromise = null; // cached promise: tours.json is fetched at most once

  // Tests inject fixture data here; ensureLoaded() then never fetches.
  function load(data) {
    dataPromise = Promise.resolve(data);
  }

  // Resolves to the parsed tours.json, or null on ANY failure (offline, 404,
  // bad JSON). Never throws, so callers can show "unavailable" and move on.
  function ensureLoaded() {
    if (!dataPromise) {
      dataPromise = fetch(TOURS_URL)
        .then(r => (r.ok ? r.json() : null))
        .catch(() => null);
    }
    return dataPromise;
  }

  // Typing generation token: bumped by every type-search / clear-search and by
  // cancelTyping(), so an older typing loop notices it is stale and stops.
  let typingGen = 0;
  function cancelTyping() { typingGen++; }

  // ------------------------------------------------------ 2. target registry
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
    "entry": entryEl,
    "entry-status": inEntry(".opened-status"),
    "entry-at-issue": inEntry(".opened-issue"),
    "confidence-note": inEntry(".confidence-box", ".field-group"),
    "sources": inEntry(".exhibit-list", ".field-group"),
    "illegality": inEntry(".ill-label", ".field-group"),
    "request-update": inEntry(".request-update-btn"),
    "copy-link": inEntry(".share-link-btn"),
    "suggest-topic": bySel("#suggest-claim-link"),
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

  // ------------------------------------------------------ 3. action registry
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

    // type-search <text>: clear the box, then type one character per 60 ms,
    // firing 'input' events (the site's search listens for 'input' on
    // #global-search and calls renderDispatch). Instant under reduced motion.
    "type-search": async (args) => {
      const box = byId("global-search");
      if (!box) return;
      const gen = ++typingGen;
      const text = (args && args[0]) || "";
      const fire = () => box.dispatchEvent(new Event("input", { bubbles: true }));
      box.value = "";
      fire();
      if (reducedMotion()) {
        box.value = text;
        fire();
        return;
      }
      for (const ch of text) {
        await sleep(60);
        if (gen !== typingGen) return; // superseded or cancelled
        box.value += ch;
        fire();
      }
    },

    // clear-search: empty the box and let the site re-render.
    "clear-search": async () => {
      const box = byId("global-search");
      if (!box) return;
      cancelTyping();
      box.value = "";
      box.dispatchEvent(new Event("input", { bubbles: true }));
    },

    // open-tracker <tracker>: calls setTrackerChoice(), the very function a
    // click on a #tracker-menu option runs (see choose() in index.html).
    "open-tracker": async (args) => {
      const value = args && args[0];
      if (value && typeof window.setTrackerChoice === "function") window.setTrackerChoice(value);
    },

    // scroll-to: bring the step's target (ctx.target name, or args[0]) to the
    // middle of the window.
    "scroll-to": async (args, ctx) => {
      const name = (args && args[0]) || (ctx && ctx.target);
      const el = name && findTarget(name, ctx);
      if (el) el.scrollIntoView({ block: "center", behavior: reducedMotion() ? "auto" : "smooth" });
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

  // ------------------------------------------------------------ public API
  // Later tasks add start/next/back/stop, the menu and markers here.
  window.TAPTour = { registry, load, ensureLoaded, findTarget, runAction, cancelTyping };
})();
