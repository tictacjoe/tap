// Tracker menu choices (nav cleanup, 2026-12-03): the pure list behind the
// cards-layout dropdown, plus which choice is current for a given view.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");

function region(name) {
  const a = `/* ${name}:start */`, b = `/* ${name}:end */`;
  const s = source.indexOf(a), e = source.indexOf(b);
  if (s === -1 || e === -1) throw new Error(`Markers for ${name} not found in index.html`);
  return source.slice(s + a.length, e);
}

// Stubs stand in for the page constants/helpers the region reads.
const site = (0, eval)(
  region("reporting-load-labels") + "\n" +
  'const visibleTrackerKeys = t => Object.keys(t).filter(k => !t[k].hidden);\n' +
  'const HARMS_VIEW = "harms", ILLEGALITY_VIEW = "illegality", ALL_TRACKERS_VIEW = "all";\n' +
  region("tracker-menu-items") +
  "\n({ trackerMenuItems, trackerMenuValue, moreViewsItems, moreViewsValue });"
);
const { trackerMenuItems, trackerMenuValue, moreViewsItems, moreViewsValue } = site;

const t = {
  deregulation: { label: "Corporate Deregulation", data: [1, 2] },
  dai: { label: "DHS and ICE", data: [1], hidden: true },
  tracker: { label: "Reporting", data: [] },
};
const ask = { label: "Ask TAP", data: [1, 2, 3] };

// Browse more views (Joe, 2026-12-16): type of action keeps All trackers and
// the curated trackers; Illegality, Harms, Reporting and Ask TAP move out.
test("type-of-action: All trackers first, curated trackers only, no dividers", () => {
  const items = trackerMenuItems({ ...t, communitytopics: ask });
  assert.deepEqual(items.map(i => i.value), ["all", "deregulation"]);
  assert.ok(items.every(i => !i.divider));
});

test("more views: Illegality, Harms, divider, Reporting", () => {
  const items = moreViewsItems(t, "RT");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms", undefined, "tracker"]);
  assert.equal(items[2].divider, true);
});

test("more views: Ask TAP after Reporting", () => {
  const items = moreViewsItems({ ...t, communitytopics: ask }, "RT");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms", undefined, "tracker", "communitytopics"]);
  assert.equal(items[4].label, "Ask TAP (3)");
  assert.equal(items[4].swatch, "var(--trk-communitytopics)");
});

test("more views: Ask TAP alone keeps the divider when Reporting is hidden", () => {
  const items = moreViewsItems({ deregulation: t.deregulation, communitytopics: ask }, "RT");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms", undefined, "communitytopics"]);
});

test("more views: no trailing divider when neither is visible", () => {
  const items = moreViewsItems({ deregulation: t.deregulation }, "RT");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms"]);
});

test("labels and swatches", () => {
  const by = Object.fromEntries(trackerMenuItems(t).map(i => [i.value, i]));
  assert.equal(by.deregulation.label, "Corporate Deregulation (2)");
  assert.equal(by.deregulation.swatch, "var(--trk-deregulation)");
  assert.equal(by.all.label, "All trackers");
  assert.equal(by.all.swatch, null);
  const mv = Object.fromEntries(moreViewsItems(t, "RT").filter(i => i.value).map(i => [i.value, i]));
  assert.equal(mv.harms.label, "Harms (all trackers)");
  assert.equal(mv.harms.swatch, "var(--ink)");
  assert.equal(mv.illegality.label, "Possible illegality (all trackers)");
  assert.equal(mv.illegality.swatch, "var(--ink)");
  assert.equal(mv.tracker.label, "RT");
  assert.equal(mv.tracker.swatch, "var(--ink-faint)");
});

test("type-of-action current choice", () => {
  const tt = { ...t, communitytopics: ask };
  assert.equal(trackerMenuValue("headlines", "curated", tt), "all");
  assert.equal(trackerMenuValue("deregulation", "curated", tt), "deregulation");
  for (const v of ["tracker", "harms", "illegality", "communitytopics", "who"]) {
    assert.equal(trackerMenuValue(v, "curated", tt), null, v);
  }
  assert.equal(trackerMenuValue("headlines", "reporting", tt), null);
});

test("more views current choice", () => {
  assert.equal(moreViewsValue("headlines", "reporting"), "tracker");
  assert.equal(moreViewsValue("tracker", "curated"), "tracker");
  for (const v of ["harms", "illegality", "communitytopics"]) assert.equal(moreViewsValue(v, "curated"), v);
  assert.equal(moreViewsValue("headlines", "curated"), null);
  assert.equal(moreViewsValue("deregulation", "curated"), null);
  assert.equal(moreViewsValue("who", "curated"), null);
});

test("a tracker whose file failed reads (unavailable), not (0)", () => {
  const failed = { deregulation: { label: "Corporate Deregulation", data: [], loadFailed: true },
    tracker: { label: "Reporting", data: [] } };
  const by = Object.fromEntries(trackerMenuItems(failed).map(i => [i.value, i]));
  assert.equal(by.deregulation.label, "Corporate Deregulation (unavailable)");
});
