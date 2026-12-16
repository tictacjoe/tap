// flattenTrackerPosts keeps every source (spec tap-data
// docs/superpowers/specs/2026-12-04-reporting-uncategorized-design.md, item 2).
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const a = "/* flatten-tracker-posts:start */", b = "/* flatten-tracker-posts:end */";
const body = source.slice(source.indexOf(a) + a.length, source.indexOf(b));
const flattenTrackerPosts = (0, eval)(body + "\nflattenTrackerPosts;");

test("multi-source entries keep both source arrays", () => {
  const [e] = flattenTrackerPosts([{ date: "2026-12-01", entries: [{ id: "x", source_names: ["A", "B"], source_urls: ["u1", "u2"] }] }]);
  assert.deepEqual(e.source_names, ["A", "B"]);
  assert.deepEqual(e.source_urls, ["u1", "u2"]);
});

test("entries without source arrays get null", () => {
  const [e] = flattenTrackerPosts([{ date: "2026-12-01", entries: [{ id: "y" }] }]);
  assert.equal(e.source_names, null);
  assert.equal(e.source_urls, null);
});

// Triage fields stamped by publish.py (tap-data spec
// docs/superpowers/specs/2026-12-16-reporting-promoted-callout-design.md).
test("keeps triage fields", () => {
  const flat = flattenTrackerPosts([{ date: "2026-12-01", entries: [
    { id: "x", promoted_to: "dai/d1", triage_status: "promoted", triage_note: "n" },
    { id: "y" },
  ] }]);
  assert.equal(flat[0].promoted_to, "dai/d1");
  assert.equal(flat[0].triage_status, "promoted");
  assert.equal(flat[0].triage_note, "n");
  assert.ok(!("promoted_to" in flat[1]) || flat[1].promoted_to == null);
  assert.ok(!("triage_status" in flat[1]) || flat[1].triage_status == null);
  assert.ok(!("triage_note" in flat[1]) || flat[1].triage_note == null);
});
