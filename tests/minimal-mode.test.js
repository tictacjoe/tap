const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// Minimal mode (tap-data spec 2026-12-19-minimal-mode-design.md sec-4.3):
// pull minimalModeNoticeText out of index.html between its marker comments.
const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const start = source.indexOf("/* minimal-mode:start */");
const end = source.indexOf("/* minimal-mode:end */");
if (start === -1 || end === -1) throw new Error("minimal-mode markers not found in index.html");
const { minimalModeNoticeText } = (0, eval)(
  source.slice(start, end) + "\n({ minimalModeNoticeText });"
);

test("notice text names the pause date", () => {
  assert.equal(minimalModeNoticeText({ minimal_mode: { since: "2026-12-19" } }),
    "Curated tracker updates are paused since Dec 19, 2026. Reporting still updates.");
  assert.equal(minimalModeNoticeText({ updated: "2026-12-20", minimal_mode: { since: "2027-01-05" } }),
    "Curated tracker updates are paused since Jan 5, 2027. Reporting still updates.");
});

test("no notice when the mode is off or the date is bad", () => {
  assert.equal(minimalModeNoticeText({}), "");
  assert.equal(minimalModeNoticeText(null), "");
  assert.equal(minimalModeNoticeText(undefined), "");
  assert.equal(minimalModeNoticeText({ minimal_mode: null }), "");
  assert.equal(minimalModeNoticeText({ minimal_mode: { since: "bad" } }), "");
  assert.equal(minimalModeNoticeText({ minimal_mode: { since: "2026-13-45" } }), "");
});
