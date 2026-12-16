// Reporting tab's triage-status dropdown (tap-data spec
// docs/superpowers/specs/2026-12-16-reporting-promoted-callout-design.md):
// everyone gets In a tracker / Not in a tracker; Joe's device adds
// Not yet triaged / Declined / In queue.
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
const { reportingTriageMatches, reportingTriageFilterOptions, reportingTriageFilterValue } = (0, eval)(
  region("reporting-triage-filter") +
  "\n({ reportingTriageMatches, reportingTriageFilterOptions, reportingTriageFilterValue });");

const rows = [{ triage_status: "promoted" }, { triage_status: "promoted", promoted_to: "dai/x" },
  { triage_status: "declined" }, { triage_status: "queued" }, {}];
const n = v => rows.filter(r => reportingTriageMatches(r, v)).length;

test("matches", () => {
  assert.equal(n("in-tracker"), 2);
  assert.equal(n("not-in-tracker"), 3);
  assert.equal(n("never"), 1);
  assert.equal(n("declined"), 1);
  assert.equal(n("queued"), 1);
});

test("flattened null status counts as never triaged", () => {
  assert.equal(reportingTriageMatches({ triage_status: null }, "never"), true);
  assert.equal(reportingTriageMatches({ triage_status: null }, "not-in-tracker"), true);
});

test("public options", () => {
  assert.deepEqual(reportingTriageFilterOptions(rows, false), [
    { value: "in-tracker", name: "In a tracker", count: 2 },
    { value: "not-in-tracker", name: "Not in a tracker", count: 3 }]);
});

test("owner options", () => {
  assert.deepEqual(reportingTriageFilterOptions(rows, true), [
    { value: "in-tracker", name: "In a tracker", count: 2 },
    { value: "not-in-tracker", name: "Not in a tracker", count: 3 },
    { value: "never", name: "Not yet triaged", count: 1 },
    { value: "declined", name: "Declined", count: 1 },
    { value: "queued", name: "In queue", count: 1 }]);
});

test("owner-only filter value resets for public", () => {
  assert.equal(reportingTriageFilterValue("declined", false), "");
  assert.equal(reportingTriageFilterValue("in-tracker", false), "in-tracker");
  assert.equal(reportingTriageFilterValue("declined", true), "declined");
});
