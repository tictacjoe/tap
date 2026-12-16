// In-card triage piece for opened Reporting cards (tap-data spec
// docs/superpowers/specs/2026-12-16-reporting-promoted-callout-design.md):
// "→ In <tracker>" link for promoted items, decline reason / "In queue" on
// Joe's device only, and the Triage button hidden or relabeled to match.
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

globalThis.TRACKERS = {
  trumpfamily: { label: "Trump Family", hidden: true },
  prosecution: { label: "Cabinet-Level Accountability" },
  govservices: { label: "Government Service Redirection" },
};
const { buildReportingTriageHtml, buildTriageButtonHtml } = (0, eval)(
  ["escape-html", "related-tracker-field-to-key", "build-coverage-tag-html", "triage-form-config",
   "build-triage-button-html", "build-reporting-triage-html"].map(region).join("\n") +
  "\n({ buildReportingTriageHtml, buildTriageButtonHtml });");

const F = { action: "https://x" };

test("promoted shows In link, no button, for everyone", () => {
  const e = { id: "a", promoted_to: "government-services/x", triage_status: "promoted" };
  for (const owner of [false, true]) {
    const html = buildReportingTriageHtml(e, owner, F);
    assert.match(html, /→ In Government Service Redirection/);
    assert.doesNotMatch(html, /triage-btn/);
  }
});

test("promoted without link", () => {
  const e = { id: "a", triage_status: "promoted" };
  assert.equal(buildReportingTriageHtml(e, false, F), "");
  assert.equal(buildReportingTriageHtml(e, true, F), "");
});

test("declined: owner sees reason and Re-triage; public sees Triage this only", () => {
  const e = { id: "a", triage_status: "declined", triage_note: "not a federal action" };
  const owner = buildReportingTriageHtml(e, true, F);
  assert.match(owner, /Declined: not a federal action/);
  assert.match(owner, />Re-triage</);
  const pub = buildReportingTriageHtml(e, false, F);
  assert.match(pub, />Triage this</);
  assert.doesNotMatch(pub, /triage-status/);
});

test("declined note is escaped", () => {
  const html = buildReportingTriageHtml({ id: "a", triage_status: "declined", triage_note: '<b>&"' }, true, F);
  assert.ok(html.includes("&lt;b&gt;&amp;&quot;"));
  assert.ok(!html.includes("<b>"));
});

test("queued: owner sees In queue, no button; public sees nothing", () => {
  const e = { id: "a", triage_status: "queued" };
  const owner = buildReportingTriageHtml(e, true, F);
  assert.match(owner, /In queue/);
  assert.doesNotMatch(owner, /triage-btn/);
  assert.equal(buildReportingTriageHtml(e, false, F), "");
});

test("never triaged: unchanged", () => {
  const e = { id: "a", what_happened: "w" };
  assert.equal(buildReportingTriageHtml(e, false, F), buildTriageButtonHtml(e, false, F));
  assert.match(buildReportingTriageHtml(e, true, F), /Queue for triage/);
});
