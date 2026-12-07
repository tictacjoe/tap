// Shared option-list helpers for dropdowns (cards cutover, dropdown consistency plan task 1):
// filterOptionsHtml builds the <option> markup, stageFilterOptions turns the six
// status stages into dropdown rows with counts, slugOptionLabel makes a readable
// label from a slug value.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function extractRegion(source, name) {
  const startMarker = `/* ${name}:start */`;
  const endMarker = `/* ${name}:end */`;
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker);
  if (start === -1 || end === -1) {
    throw new Error(`Markers for ${name} not found in index.html`);
  }
  return source.slice(start + startMarker.length, end);
}

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const combined =
  extractRegion(source, "escape-html") + "\n" +
  extractRegion(source, "status-stage") + "\n" +
  extractRegion(source, "filter-options") + "\n" +
  "({ filterOptionsHtml, stageFilterOptions, slugOptionLabel, STAGE_MEANINGS });";
const api = (0, eval)(combined);
const { filterOptionsHtml, stageFilterOptions, slugOptionLabel } = api;

test("filterOptionsHtml lists the all-row then stage rows with meanings and counts, in order", () => {
  const html = filterOptionsHtml("All stages", 12, stageFilterOptions({ "In court": 5, "Unchallenged": 7 }), "");
  const at = [
    html.indexOf(">All stages (12)<"),
    html.indexOf(">Reversed: undone or withdrawn (0)<"),
    html.indexOf(">In court: lawsuit or appeal pending (5)<"),
    html.indexOf(">No formal challenge yet (7)<"),
  ];
  at.forEach(i => assert.notEqual(i, -1));
  assert.deepEqual(at, [...at].sort((a, b) => a - b));
});

test("filterOptionsHtml selects the first row when current is empty", () => {
  const html = filterOptionsHtml("All stages", 12, stageFilterOptions({ "In court": 5 }), "");
  assert.match(html, /<option value="" selected>All stages \(12\)<\/option>/);
  assert.equal((html.match(/selected/g) || []).length, 1);
});

test("filterOptionsHtml marks only the current value as selected", () => {
  const html = filterOptionsHtml("All stages", 12, stageFilterOptions({ "In court": 5 }), "In court");
  assert.equal((html.match(/selected/g) || []).length, 1);
  assert.match(html, /<option value="In court" selected>/);
  assert.doesNotMatch(html, /<option value="" selected>/);
});

test("filterOptionsHtml escapes names and values", () => {
  const html = filterOptionsHtml("All <b>", 1, [
    { value: "a&b", name: "R&D <x>", meaning: "say \"hi\"", count: 1 },
  ], "");
  assert.doesNotMatch(html, /<b>|<x>/);
  assert.match(html, /All &lt;b&gt; \(1\)/);
  assert.match(html, /value="a&amp;b"/);
  assert.match(html, /R&amp;D &lt;x&gt;: say &quot;hi&quot; \(1\)/);
});

test("stageFilterOptions omits meaning for Unchallenged and defaults missing counts to 0", () => {
  const rows = stageFilterOptions({});
  assert.equal(rows.length, 6);
  assert.deepEqual(rows.map(r => r.value), [
    "Reversed or withdrawn", "Court ruled", "In court", "Finding issued", "Under investigation", "Unchallenged",
  ]);
  assert.ok(rows.every(r => r.count === 0));
  assert.equal("meaning" in rows[5], false);
  assert.equal(rows[5].name, "No formal challenge yet");
});

test("slugOptionLabel turns underscores into spaces and capitalizes the first letter", () => {
  assert.equal(slugOptionLabel("capacity_dismantlement"), "Capacity dismantlement");
  assert.equal(slugOptionLabel("consumer_safety"), "Consumer safety");
});

test("slugOptionLabel returns a value without underscores unchanged", () => {
  assert.equal(slugOptionLabel("environmental"), "environmental");
});

test("slugOptionLabel turns a non-string into text instead of throwing", () => {
  // 12-06 review minor: the old code called value.indexOf on anything.
  assert.equal(slugOptionLabel(2026), "2026");
  assert.equal(slugOptionLabel(null), "");
  assert.equal(slugOptionLabel(undefined), "");
});
