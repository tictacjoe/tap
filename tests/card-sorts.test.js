// Card sorts (cards redesign phase 2, 2026-12-02): the five sort keys the card
// list uses -- Started, Updated, Status, Tracker, Decision-makers -- and the card's
// date line. Functions are taken from index.html by marker region, or by brace
// matching for rowSortKey/compareRowSort (as tools/build_index.js does).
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

function block(token) {
  const at = source.indexOf(token);
  if (at === -1) throw new Error(`${token} not found in index.html`);
  const m = source.slice(at);
  let depth = 0;
  for (let j = m.indexOf("{"); j < m.length; j++) {
    if (m[j] === "{") depth++;
    if (m[j] === "}" && --depth === 0) return m.slice(0, j + 1);
  }
  throw new Error(`${token}: closing brace not found`);
}

const site = (0, eval)(
  ["tracker-colors", "status-stage", "glance-head", "card-sorts"].map(region).join("\n") + "\n" +
  [block("function rowSortKey"), block("function compareRowSort")].join("\n") +
  "\n({ CARD_SORTS, startedSortKey, cardDateLabel, rowSortKey, compareRowSort });"
);
const { CARD_SORTS, startedSortKey, cardDateLabel, rowSortKey, compareRowSort } = site;

const GSR = { kind: "govservices" };
const sortIds = (entries, cfg, key, dir) =>
  entries.slice().sort((a, b) => compareRowSort(a, b, cfg, key, dir)).map(e => e.id);

test("CARD_SORTS lists the five sorts in button order", () => {
  assert.deepEqual(Object.keys(CARD_SORTS), ["started", "updated", "status", "tracker", "responsible"]);
  assert.deepEqual(Object.values(CARD_SORTS).map(s => s.label), ["Started", "Updated", "Status", "Tracker", "Decision-makers"]);
  assert.deepEqual(Object.values(CARD_SORTS).map(s => s.first), ["desc", "desc", "asc", "asc", "asc"]);
});

test("startedSortKey puts a bare year mid-year and a bare month mid-month", () => {
  assert.equal(startedSortKey("2025"), "2025-07-01");
  assert.equal(startedSortKey("2025-03"), "2025-03-15");
  assert.equal(startedSortKey("2025-03-04"), "2025-03-04");
  assert.equal(startedSortKey(undefined), null);
  assert.equal(startedSortKey("Early 2025"), null);
});

test("started sorts by the started field, newest first on desc", () => {
  const es = [{ id: "a", started: "2025" }, { id: "b", started: "2025-03" }, { id: "c", started: "2025-09-01" }];
  assert.deepEqual(sortIds(es, GSR, "started", "desc"), ["c", "a", "b"]);
});

test("responsible sorts by the first item's sort key", () => {
  const e = { responsible: [
    { display: "Kristi Noem", sort: "noem", kind: "person" },
    { display: "Tom Homan", sort: "homan", kind: "person" },
  ] };
  assert.equal(rowSortKey(e, { trackerKey: "dai" }, "responsible"), "noem");
  assert.equal(rowSortKey({ responsible: [] }, GSR, "responsible"), null);
});

test("missing started, responsible and status sort last in both directions", () => {
  const full = { id: "full", started: "2025-05-01", status_stage: "In court",
    responsible: [{ display: "Pam Bondi", sort: "bondi", kind: "person" }] };
  const bare = { id: "bare" };
  for (const key of ["started", "responsible", "status"]) {
    for (const dir of ["asc", "desc"]) {
      assert.deepEqual(sortIds([bare, full], GSR, key, dir), ["full", "bare"], key + " " + dir);
    }
  }
});

test("tracker sorts by the chip name A to Z", () => {
  assert.equal(rowSortKey({}, { kind: "prosecution" }, "tracker"), "cabinet-level officials");
  assert.equal(rowSortKey({}, { trackerKey: "trumpfamily", kind: "trumpfamily" }, "tracker"), "trump family self-dealing");
  assert.equal(rowSortKey({}, { kind: "tracker" }, "tracker"), "reporting");
  assert.equal(rowSortKey({}, { kind: "nosuch" }, "tracker"), null);
  assert.ok(rowSortKey({}, { kind: "prosecution" }, "tracker") < rowSortKey({}, { trackerKey: "trumpfamily" }, "tracker"));
});

test("cardDateLabel reads Started Mar 2025 only under the Started sort", () => {
  const e = { started: "2025-03-04", last_substantive_update: "2026-11-08" };
  assert.equal(cardDateLabel(e, "started", 20261202), "Started Mar 2025");
  assert.equal(cardDateLabel(e, "updated", 20261202), "Nov 8");
  assert.equal(cardDateLabel({ last_verified: "2025-11-08" }, "status", 20261202), "Nov 8, 2025");
  assert.equal(cardDateLabel({ started: "2025" }, "started", 20261202), "Started 2025");
  assert.equal(cardDateLabel({ started: "2025-06" }, "started", 20261202), "Started Jun 2025");
  assert.equal(cardDateLabel({}, "started", 20261202), "");
  assert.equal(cardDateLabel({}, "updated", 20261202), "");
});
