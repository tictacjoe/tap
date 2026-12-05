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
