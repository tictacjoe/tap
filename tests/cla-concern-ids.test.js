// Tests for tools/cla_concern_ids.js: the list of Cabinet-Level entry ids the
// site shows as "no legal claim" (concern-only).
const test = require("node:test");
const assert = require("node:assert/strict");
const { concernIds, unclassifiedIds } = require("../tools/cla_concern_ids.js");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

test("concernIds keeps only concern-only entries", () => {
  const out = concernIds([
    // Has a real Violation Type (Hatch Act), so it is a violation, not a concern.
    { id: "a", offense_category: "Hatch Act violation by a senior official" },
    // No Violation Type but a concern type matches (string asserted in
    // cla-concern-classification.test.js as "Retaliation Against Critics...").
    { id: "b", offense_category: "Part of a Documented Retribution Pattern Also Reaching Comey and James" },
    // Matches neither classifier, so it is not a concern.
    { id: "c", offense_category: "Authorizing Live Artillery Fire Directly Over a Major Public Interstate Highway" },
  ]);
  assert.deepEqual(out, ["b"]);
});

const MIXED = [
  { id: "a", offense_category: "Hatch Act violation by a senior official" },
  { id: "b", offense_category: "Part of a Documented Retribution Pattern Also Reaching Comey and James" },
  { id: "c", offense_category: "Authorizing Live Artillery Fire Directly Over a Major Public Interstate Highway" },
  { id: "d" },
];

// The site shows no Violation/Concern Type for these (2026-11-30), so the
// tap-data worklist lists them until a classifier rule covers them.
test("unclassifiedIds keeps entries neither classifier matched, including a missing offense_category", () => {
  assert.deepEqual(unclassifiedIds(MIXED), ["c", "d"]);
});

test("CLI --unclassified prints the unclassified ids", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "cla-ids-"));
  const dir = path.join(root, "prosecution", "cabinet-level");
  fs.mkdirSync(dir, { recursive: true });
  for (const e of MIXED) fs.writeFileSync(path.join(dir, e.id + ".json"), JSON.stringify(e));
  const script = path.join(__dirname, "..", "tools", "cla_concern_ids.js");
  assert.deepEqual(JSON.parse(execFileSync("node", [script, root, "--unclassified"], { encoding: "utf8" })), ["c", "d"]);
  assert.deepEqual(JSON.parse(execFileSync("node", [script, root], { encoding: "utf8" })), ["b"]);
});

// Final-review fix M2 (2026-12-05): a marked entry naming a law with no rule is a
// concern (catch-all label), never unclassified.
test("a marked entry naming an unruled law counts as a concern, not unclassified", () => {
  const rows = [{ id: "m", offense_category: "Concern, no violation listed: Alleged Antideficiency Act violation" }];
  assert.deepEqual(concernIds(rows), ["m"]);
  assert.deepEqual(unclassifiedIds(rows), []);
});
