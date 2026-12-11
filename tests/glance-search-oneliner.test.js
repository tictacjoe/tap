const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function extractFunction(source, name) {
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
// figureKindOf is only reached when an entry has figures; stubbed so the
// figure-suffix test does not drag in the whole figure classifier.
const stub = "function figureKindOf() { return 'harm'; }";
const combined =
  extractFunction(source, "status-stage") + "\n" +
  extractFunction(source, "escape-html") + "\n" +
  extractFunction(source, "highlight-matches") + "\n" +
  extractFunction(source, "glance-head") + "\n" +
  extractFunction(source, "visible-search-text") + "\n" +
  extractFunction(source, "one-liner-base") + "\n" +
  extractFunction(source, "one-liner-for") + "\n" + stub;
const api = (0, eval)(`${combined}\n({ visibleSearchText, oneLinerFor });`);

function validGlance(overrides = {}) {
  return {
    who: "Jane Example",
    what: "Ordered an example detention policy",
    harm: { kind: "rights", certainty: "alleged", who: "Example detainees" },
    reviewed: "2026-09-20",
    ...overrides,
  };
}
const cfgOn = { kind: "prosecution", titleField: "official", glanceEnabled: true };
const cfgOff = { kind: "prosecution", titleField: "official", glanceEnabled: false };

test("visibleSearchText includes the visible glance text when active", () => {
  const entry = { official: "Jane Example, Secretary", glance: validGlance() };
  const text = api.visibleSearchText(entry, cfgOn);
  assert.ok(text.includes("Ordered an example detention policy"));
  assert.ok(text.includes("Example detainees"));
  assert.ok(text.includes("Rights & liberty"));
});

test("visibleSearchText leaves glance text out when the flag is off", () => {
  const entry = { official: "Jane Example, Secretary", glance: validGlance() };
  assert.ok(!api.visibleSearchText(entry, cfgOff).includes("Ordered an example detention policy"));
});

test("oneLinerFor is unchanged for entries without an active glance", () => {
  const entry = { official: "Jane Example", status_category: "Indicted", offense_category: "Abuse", contested: false, glance: validGlance() };
  assert.equal(api.oneLinerFor(entry, cfgOff).line, "Jane Example — Indicted: Abuse");
});

test("oneLinerFor becomes who - what for an active glance", () => {
  const entry = { official: "Jane Example", glance: validGlance() };
  const result = api.oneLinerFor(entry, cfgOn);
  assert.equal(result.line, "Jane Example — Ordered an example detention policy");
  assert.equal(result.figure, null);
});

test("oneLinerFor keeps the figure suffix for an active glance", () => {
  const cfg = { kind: "deregulation", titleField: "rule_name", glanceEnabled: true };
  const entry = {
    rule_name: "Rule", agency: "EPA", status: "Fully repealed",
    estimated_health_impact: { figures: [{ metric: "Deaths", value: "10" }] },
    glance: validGlance(),
  };
  const result = api.oneLinerFor(entry, cfg);
  assert.equal(result.line, "Jane Example — Ordered an example detention policy");
  assert.equal(result.figure, "Deaths: 10.");
  assert.equal(result.figureKind, "harm");
});

const cfgDereg = { kind: "deregulation", titleField: "rule_name", glanceEnabled: true };
const cfgDeregOff = { kind: "deregulation", titleField: "rule_name", glanceEnabled: false };
const deregEntry = () => ({
  rule_name: "Rule", agency: "Example Agency of Testing", short_summary: "Zorblax wording only in the summary",
  glance: validGlance(),
});

test("visibleSearchText for Deregulation leaves short_summary out but keeps agency when glance is active", () => {
  const text = api.visibleSearchText(deregEntry(), cfgDereg);
  assert.ok(!text.includes("Zorblax"));
  assert.ok(text.includes("Example Agency of Testing"));
});

test("visibleSearchText for Deregulation still includes short_summary when the flag is off", () => {
  const text = api.visibleSearchText(deregEntry(), cfgDeregOff);
  assert.ok(text.includes("Zorblax"));
  assert.ok(text.includes("Example Agency of Testing"));
});

// GSR/CDR Broader Pattern is visible on the expanded card (2026-09-23 spec,
// sec-5 item 3), so this function's own rule puts it in the haystack.
for (const kind of ["govservices", "deregulation"]) {
  test(`visibleSearchText includes cause for ${kind} (Broader Pattern card is visible)`, () => {
    const entry = { title: "T", rule_name: "T", cause: "[TAP Analysis, not sourced] zebra pattern" };
    assert.ok(api.visibleSearchText(entry, { kind, titleField: "title" }).includes("zebra pattern"));
  });
}

test("CLA one-liner shows status_stage once live", () => {
  const entry = { official: "Jane Example", status_category: "Alleged", status_stage: "In court", offense_category: "Abuse" };
  const live = api.oneLinerFor(entry, { kind: "prosecution", statusStageLive: true }).line;
  assert.ok(live.includes("In court"), live);
  assert.ok(!live.includes("undefined"), live);
  // Not live: byte-identical to today (computed status_category).
  const off = api.oneLinerFor(entry, { kind: "prosecution" }).line;
  assert.equal(off, "Jane Example \u2014 Alleged: Abuse");
});

test("visibleSearchText: status_stage is searchable once live, haystack unchanged otherwise", () => {
  const cla = { official: "Jane Example", status_category: "Alleged", status_stage: "In court" };
  const claLive = api.visibleSearchText(cla, { kind: "prosecution", titleField: "official", statusStageLive: true });
  assert.ok(claLive.includes("In court"));
  assert.ok(!claLive.includes("Alleged"));
  const claOff = api.visibleSearchText(cla, { kind: "prosecution", titleField: "official" });
  assert.ok(claOff.includes("Alleged"));
  assert.ok(!claOff.includes("In court"));

  const gsr = { title: "A title", status_stage: "Court ruled" };
  const gsrCfg = { kind: "govservices", titleField: "title" };
  assert.ok(api.visibleSearchText(gsr, Object.assign({}, gsrCfg, { statusStageLive: true })).includes("Court ruled"));
  assert.ok(!api.visibleSearchText(gsr, gsrCfg).includes("Court ruled"));
});

test("visibleSearchText includes key_events[].text so rail-only terms match", () => {
  const entry = {
    official: "Jane Example",
    key_events: [
      { date: "2026-01-02", text: "Quokka memo leaked to press", sources: ["https://example.com/a"] },
      { date: "2026-02-03", text: "Second event", sources: ["https://example.com/a"] },
    ],
  };
  const cfg = { kind: "prosecution", titleField: "official", glanceEnabled: false };
  assert.match(api.visibleSearchText(entry, cfg), /Quokka memo leaked/);
  assert.doesNotMatch(api.visibleSearchText({ official: "Jane" }, cfg), /Quokka/);
});

// Final-review fix M3 (2026-12-05): the screened-out marker is not visible text, so
// "concern"/"listed" must not match all 44 marked entries invisibly. The law text after
// the marker stays searchable, and the data itself is untouched.
test("visibleSearchText strips the concern marker from offense_category_raw", () => {
  const raw = "Concern, no violation listed: Hatch Act Violation (5 U.S.C. §7323)";
  const entry = { official: "Jane Example", offense_category: "Other/Unclassified", offense_category_raw: raw, concern_type: "Hatch Act Concern" };
  const hay = api.visibleSearchText(entry, { kind: "prosecution", titleField: "official" });
  assert.ok(!hay.includes("Concern, no violation listed"), hay);
  assert.ok(!/listed/i.test(hay), hay);
  assert.ok(hay.includes("Hatch Act Violation (5 U.S.C. §7323)"), hay);
  assert.equal(entry.offense_category_raw, raw);
  // Unmarked raw text is kept whole.
  const plain = api.visibleSearchText({ official: "J", offense_category_raw: "Listed under the Hatch Act" }, { kind: "prosecution", titleField: "official" });
  assert.ok(plain.includes("Listed under the Hatch Act"), plain);
});

// Cross-Ex (2026-12-11): extra defense/rebuttal pairs and their source labels
// are visible text in the Anticipated Defense card, so search finds them.
test("cla visible search text includes more_defenses", () => {
  const entry = {
    official: "Jane Example, Secretary", rebuttal_anticipated: "Def one.", comeback: "Reb one.",
    more_defenses: [{ defense: "Unique defense phrase", rebuttal: "Unique rebuttal phrase", basis: "on_record",
      sources: [{ url: "https://example.org/a", label: "Unique label" }] }],
  };
  const text = api.visibleSearchText(entry, cfgOff);
  assert.ok(text.includes("Unique defense phrase"));
  assert.ok(text.includes("Unique rebuttal phrase"));
  assert.ok(text.includes("Unique label"));
  const without = { ...entry };
  delete without.more_defenses;
  assert.ok(!api.visibleSearchText(without, cfgOff).includes("Unique"));
});
