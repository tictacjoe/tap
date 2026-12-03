// Card head markup (cards redesign phase 2, 2026-12-02; spec "Card"):
// date + tracker chip, headline, then bold-labeled Who / Harms /
// Status lines, with the active sort's value highlighted.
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

const { buildCardHeadHtml, escapeHtml } = (0, eval)(
  ["escape-html", "tracker-colors", "status-stage", "glance-head", "violation-concern-value", "card-sorts", "card-head"].map(region).join("\n") +
  "\n({ buildCardHeadHtml, escapeHtml });"
);

const TODAY = 20261202;
const CFG = { kind: "govservices", glanceEnabled: true, titleField: "title" };
const hl = t => escapeHtml(t || "");

const FULL = {
  id: "g1",
  title: "Barracks title",
  last_substantive_update: "2026-11-08",
  started: "2025-03-04",
  status_stage: "Finding issued",
  glance: {
    who: "Joint Task Force-Southern Border",
    what: "Housed ~2,400 border-mission soldiers in barracks with sewage leaks",
    harm: { who: "About 2,400 border-mission soldiers", kind: "physical", certainty: "documented" },
    reviewed: "2026-11-08",
  },
  responsible: [{ display: "Joint Task Force-Southern Border", sort: "joint task force-southern border", kind: "agency" }],
};

test("a full entry draws date, chip, headline and the three labeled lines in order", () => {
  const html = buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY);
  const order = ['class="card-date"', "tracker-chip", 'class="card-what"', "<b>Who:</b>", "<b>Harms:</b>", "<b>Status:</b>"]
    .map(s => html.indexOf(s));
  order.forEach((at, i) => assert.notEqual(at, -1, "missing piece " + i));
  assert.deepEqual(order, order.slice().sort((a, b) => a - b));
  assert.match(html, /Nov 8/);
  assert.match(html, /Housed ~2,400 border-mission soldiers/);
  assert.match(html, /<b>Status:<\/b>\s*(<mark class="card-hl">)?Finding issued/);
  assert.match(html, /<b>Harms:<\/b>\s*About 2,400 border-mission soldiers/);
  assert.doesNotMatch(html, /status-pill/);
});

test("missing responsible, glance harm and status omit their lines", () => {
  const bare = { id: "g2", title: "Plain title only", last_verified: "2026-10-01" };
  const html = buildCardHeadHtml(bare, CFG, "updated", hl, TODAY);
  assert.match(html, /Plain title only/);
  assert.doesNotMatch(html, /Who:|Harms:|Status:/);
});

test("several responsible people are joined with a comma", () => {
  const e = { ...FULL, responsible: [
    { display: "Kristi Noem", sort: "noem", kind: "person" },
    { display: "Tom Homan", sort: "homan", kind: "person" },
  ] };
  assert.match(buildCardHeadHtml(e, CFG, "updated", hl, TODAY), /<b>Who:<\/b>\s*Kristi Noem, Tom Homan/);
});

test("the active sort's value is highlighted and nothing else is", () => {
  const marks = html => html.match(/<mark class="card-hl">([^<]*)<\/mark>/g) || [];
  assert.deepEqual(marks(buildCardHeadHtml(FULL, CFG, "status", hl, TODAY)).filter(m => !/Started|Nov|Mar/.test(m)),
    ['<mark class="card-hl">Finding issued</mark>']);
  assert.ok(marks(buildCardHeadHtml(FULL, CFG, "responsible", hl, TODAY)).includes('<mark class="card-hl">Joint Task Force-Southern Border</mark>'));
  const started = buildCardHeadHtml(FULL, CFG, "started", hl, TODAY);
  assert.match(started, /class="card-date"><mark class="card-hl">Started Mar 2025<\/mark>/);
  assert.doesNotMatch(started, /card-hl">Finding issued/);
  assert.match(buildCardHeadHtml(FULL, CFG, "tracker", hl, TODAY), /<mark class="card-hl"><span class="tracker-chip/);
});

test("the status sort highlights only the status line", () => {
  const html = buildCardHeadHtml(FULL, CFG, "status", hl, TODAY);
  assert.equal((html.match(/class="card-hl"/g) || []).length, 1);
});

test("text is escaped through hl", () => {
  const e = { ...FULL, glance: { ...FULL.glance, what: "<b>x</b>" } };
  const html = buildCardHeadHtml(e, CFG, "updated", hl, TODAY);
  assert.match(html, /&lt;b&gt;x&lt;\/b&gt;/);
});

// F22 (Joe 2026-12-03): Cabinet-Level cards show the short At issue form
// (before the first " -- " / " \u2014 ") between Harms and Status.
test("At issue: Cabinet-Level only, short form, between Harms and Status", () => {
  const cla = { kind: "prosecution", glanceEnabled: true, titleField: "title" };
  const e = { ...FULL, offense_category: "Hatch Act -- used the office to campaign" };
  const html = buildCardHeadHtml(e, cla, "updated", hl, TODAY);
  assert.match(html, /<div class="card-line card-issue"><b>At issue:<\/b> Hatch Act<\/div>/);
  const order = ["<b>Harms:</b>", "<b>At issue:</b>", "<b>Status:</b>"].map(s => html.indexOf(s));
  assert.deepEqual(order, order.slice().sort((a, b) => a - b));
  const dash = { ...FULL, offense_category: "Other/Unclassified", concern_type: "Nepotism \u2014 hired a relative" };
  assert.match(buildCardHeadHtml(dash, cla, "updated", hl, TODAY), /<b>At issue:<\/b> Nepotism<\/div>/);
  assert.doesNotMatch(buildCardHeadHtml(dash, cla, "updated", hl, TODAY), /not alleged/);
  assert.doesNotMatch(buildCardHeadHtml(e, CFG, "updated", hl, TODAY), /At issue/);
  assert.doesNotMatch(buildCardHeadHtml(FULL, cla, "updated", hl, TODAY), /At issue/);
});
