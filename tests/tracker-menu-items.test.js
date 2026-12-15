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
  "\n({ trackerMenuItems, trackerMenuValue });"
);
const { trackerMenuItems, trackerMenuValue } = site;

const t = {
  deregulation: { label: "Corporate Deregulation", data: [1, 2] },
  dai: { label: "DHS and ICE", data: [1], hidden: true },
  tracker: { label: "Reporting", data: [] },
};

test("choices in order, hidden tracker absent, Illegality/Harms above a divider", () => {
  const items = trackerMenuItems(t, "Uncurated reporting (0)");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms", undefined, "all", "deregulation", undefined, "tracker"]);
  assert.equal(items[2].divider, true);
  assert.equal(items[5].divider, true);
});

test("no trailing divider when Reporting is hidden", () => {
  const items = trackerMenuItems({ deregulation: t.deregulation }, "RT");
  assert.deepEqual(items.map(i => i.value), ["illegality", "harms", undefined, "all", "deregulation"]);
});

// Ask TAP below the bottom divider, after Reporting (Joe, 2026-12-14).
test("Ask TAP sits below the divider, after Reporting", () => {
  const withAsk = { deregulation: t.deregulation,
    communitytopics: { label: "Ask TAP", data: [1, 2, 3] }, tracker: t.tracker };
  const items = trackerMenuItems(withAsk, "RT");
  assert.deepEqual(items.map(i => i.value),
    ["illegality", "harms", undefined, "all", "deregulation", undefined, "tracker", "communitytopics"]);
  assert.equal(items[7].label, "Ask TAP (3)");
  assert.equal(items[7].swatch, "var(--trk-communitytopics)");
});

test("Ask TAP alone still gets the divider when Reporting is hidden", () => {
  const items = trackerMenuItems({ deregulation: t.deregulation,
    communitytopics: { label: "Ask TAP", data: [] } }, "RT");
  assert.deepEqual(items.map(i => i.value),
    ["illegality", "harms", undefined, "all", "deregulation", undefined, "communitytopics"]);
});

test("labels and swatches", () => {
  const by = Object.fromEntries(trackerMenuItems(t, "RT").filter(i => i.value).map(i => [i.value, i]));
  assert.equal(by.deregulation.label, "Corporate Deregulation (2)");
  assert.equal(by.deregulation.swatch, "var(--trk-deregulation)");
  assert.equal(by.all.label, "All trackers");
  assert.equal(by.all.swatch, null);
  assert.equal(by.harms.label, "Harms (all trackers)");
  assert.equal(by.harms.swatch, "var(--ink)");
  assert.equal(by.illegality.label, "Possible illegality (all trackers)");
  assert.equal(by.illegality.swatch, "var(--ink)");
  assert.equal(by.tracker.label, "RT");
  assert.equal(by.tracker.swatch, "var(--ink-faint)");
});

test("current choice for a view", () => {
  assert.equal(trackerMenuValue("headlines", "curated", t), "all");
  assert.equal(trackerMenuValue("headlines", "reporting", t), "tracker");
  assert.equal(trackerMenuValue("tracker", "curated", t), "tracker");
  assert.equal(trackerMenuValue("deregulation", "curated", t), "deregulation");
  assert.equal(trackerMenuValue("harms", "curated", t), "harms");
  assert.equal(trackerMenuValue("illegality", "curated", t), "illegality");
  assert.equal(trackerMenuValue("who", "curated", t), null);
});

test("a tracker whose file failed reads (unavailable), not (0)", () => {
  const failed = { deregulation: { label: "Corporate Deregulation", data: [], loadFailed: true },
    tracker: { label: "Reporting", data: [] } };
  const by = Object.fromEntries(trackerMenuItems(failed, "RT").filter(i => i.value).map(i => [i.value, i]));
  assert.equal(by.deregulation.label, "Corporate Deregulation (unavailable)");
});
