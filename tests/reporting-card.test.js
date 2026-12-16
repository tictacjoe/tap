// Reporting card markup (cards mode, 2026-12-04; spec
// tap-data docs/superpowers/specs/2026-12-04-reporting-cards-design.md):
// top line "date · source", outlined Reporting chip, bold first sentence
// then the rest of the paragraph (clamped by CSS), and a hidden opened part.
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

// buildReportingCardHtml -> buildReportingTriageHtml -> buildCoverageTagHtml
// reads the global TRACKERS for labels (2026-12-16).
globalThis.TRACKERS = {};
const { splitFirstSentence, reportingSourceLabel, reportingDateLabel, buildReportingCardHtml, escapeHtml, REPORTING_EXCLUDED_CATEGORIES } = (0, eval)(
  "const location = { href: \"https://example.org/\" };\n" + ["escape-html", "safe-href", "card-sorts", "triage-form-config", "build-triage-button-html", "related-tracker-field-to-key", "build-coverage-tag-html", "build-reporting-triage-html", "reporting-card"].map(region).join("\n") +
  "\n({ splitFirstSentence, reportingSourceLabel, reportingDateLabel, buildReportingCardHtml, escapeHtml, REPORTING_EXCLUDED_CATEGORIES });"
);

const TODAY = 20261204;
const hl = t => escapeHtml(t || "");
const E = { id: "r1", date: "2026-12-03", what_happened: "A b. C d.", why_it_matters: null, source_name: "Axios", source_url: "https://a.x", source_names: null, source_urls: null };

test("splitFirstSentence keeps abbreviations inside the first sentence", () => {
  assert.deepEqual(splitFirstSentence("Loan to a startup backed by Don Jr.’s firm. The loan is big."),
    ["Loan to a startup backed by Don Jr.’s firm.", "The loan is big."]);
  assert.deepEqual(splitFirstSentence("Projects in the U.S. The Act would streamline."),
    ["Projects in the U.S.", "The Act would streamline."]);
  assert.deepEqual(splitFirstSentence("No break here"), ["No break here", ""]);
  assert.deepEqual(splitFirstSentence("He said it. “Do not ignore this.”"), ["He said it.", "“Do not ignore this.”"]);
  assert.deepEqual(splitFirstSentence(""), ["", ""]);
});

test("source label counts extras", () => {
  assert.equal(reportingSourceLabel({ source_name: "Reuters", source_names: ["Reuters", "Politico", "WSJ"] }), "Reuters +2");
  assert.equal(reportingSourceLabel({ source_name: "Axios", source_names: null }), "Axios");
  assert.equal(reportingSourceLabel({}), "");
});

test("date label drops the year only for this year", () => {
  assert.equal(reportingDateLabel("2026-12-03", TODAY), "Dec 3");
  assert.equal(reportingDateLabel("2025-02-18", TODAY), "Feb 18, 2025");
  assert.equal(reportingDateLabel("", TODAY), "");
});

test("card: top line, chip, bold head then rest, closed by default", () => {
  const html = buildReportingCardHtml(E, "2026-12-03", hl, TODAY);
  assert.match(html, /data-entry-id="r1"/);
  assert.match(html, /class="card-date">Dec 3 · Axios</);
  // No "Reporting" chip (Joe, 2026-12-04): the pinned feed label and the
  // search group heading say where you are.
  assert.doesNotMatch(html, /reporting-chip"|>Reporting</);
  assert.match(html, /aria-expanded="false"><b>A b\.<\/b><span class="reporting-rest"> C d\.<\/span><\/button>/);
  assert.match(html, /class="reporting-open" hidden/);
  // No hover tooltip on the card itself (Copy link's own title is fine).
  assert.doesNotMatch(html.slice(0, html.indexOf('class="reporting-open"')), /\btitle="/);
});

test("card: opened part has More, Source link, triage and copy link", () => {
  const html = buildReportingCardHtml(E, "2026-12-03", hl, TODAY, true);
  const open = html.slice(html.indexOf('class="reporting-open"'));
  assert.match(open, /class="field-label">More</);
  assert.match(open, /reporting-full-text">C d\.</);
  assert.doesNotMatch(open, /What happened/);
  assert.match(open, /<b>Source:<\/b> <a href="https:\/\/a\.x/);
  assert.match(open, />Queue for triage</);
  assert.match(open, /data-share-tracker="tracker" data-share-id="r1"/);
  assert.match(open, /🔗 Copy link/);
  assert.doesNotMatch(html, /Why it matters/);
  assert.doesNotMatch(html, /TAP has not checked it/);
  assert.doesNotMatch(html, /reporting-full-entry/);
});

test("public device reads Triage this", () => {
  assert.match(buildReportingCardHtml(E, "2026-12-03", hl, TODAY), />Triage this</);
});

test("two sources read Sources", () => {
  const html = buildReportingCardHtml({ ...E, source_names: ["Reuters", "WSJ"], source_urls: ["https://r.x", "https://w.x"] }, "2026-12-03", hl, TODAY);
  assert.match(html, /<b>Sources:<\/b>/);
});

test("no id: no triage, no copy link, no action row", () => {
  const html = buildReportingCardHtml({ ...E, id: null }, "2026-12-03", hl, TODAY, true);
  assert.doesNotMatch(html, /triage-btn/);
  assert.doesNotMatch(html, /data-share-id/);
  assert.doesNotMatch(html, /reporting-actions/);
});

test("no source: no Source line", () => {
  assert.doesNotMatch(buildReportingCardHtml({ ...E, source_name: null }, "2026-12-03", hl, TODAY), /reporting-sources/);
});

test("More text is escaped and passed through hl", () => {
  const html = buildReportingCardHtml({ ...E, what_happened: "First. Then <i>x</i> Yes" }, "2026-12-03", t => "[" + escapeHtml(t || "") + "]", TODAY);
  assert.match(html, /reporting-full-text">\[Then &lt;i&gt;x&lt;\/i&gt; Yes\]</);
});

test("no source: date alone, no stray separator", () => {
  assert.match(buildReportingCardHtml({ ...E, source_name: null }, "2026-12-03", hl, TODAY), /class="card-date">Dec 3</);
});

test("one-sentence item: whole text bold, nothing after it", () => {
  assert.match(buildReportingCardHtml({ ...E, what_happened: "Only one" }, "2026-12-03", hl, TODAY), /aria-expanded="false"><b>Only one<\/b><\/button>/);
});

test("override headline is bold, followed by the full text", () => {
  const html = buildReportingCardHtml({ ...E, narrative_override: { headline: "Short head" } }, "2026-12-03", hl, TODAY);
  assert.match(html, /<b>Short head<\/b><span class="reporting-rest"> A b\. C d\.<\/span>/);
});

test("multi-source links all sources", () => {
  const html = buildReportingCardHtml({ ...E, source_names: ["Axios", "CNN"], source_urls: ["https://a.x/p", "https://c.x/q"] }, "2026-12-03", hl, TODAY);
  assert.match(html, /Dec 3 · Axios \+1/);
  assert.match(html, /<a href="https:\/\/a\.x\/p" target="_blank" rel="noopener">Axios<\/a>, <a href="https:\/\/c\.x\/q"/);
});

test("a source with no URL is plain text", () => {
  const html = buildReportingCardHtml({ ...E, source_url: null }, "2026-12-03", hl, TODAY);
  assert.match(html, /<b>Source:<\/b> Axios</);
});

test("a non-http source URL is not linked", () => {
  const html = buildReportingCardHtml({ ...E, source_url: "javascript:alert(1)" }, "2026-12-03", hl, TODAY);
  assert.doesNotMatch(html, /javascript:/);
  assert.match(html, /<b>Source:<\/b> Axios</);
});

test("the opened part starts with More, holding only the rest", () => {
  const html = buildReportingCardHtml({ ...E, what_happened: "First part here. Second part there.", why_it_matters: "w" }, "2026-12-03", hl, TODAY);
  const open = html.slice(html.indexOf('class="reporting-open"'));
  assert.match(open, /^class="reporting-open" hidden><div class="field-label">More<\/div><div class="field-value reporting-full-text">Second part there\.<\/div>/);
  assert.doesNotMatch(open, />First part here/);
});

test("title and initial abbreviations do not end the headline (final review I1)", () => {
  assert.deepEqual(splitFirstSentence("Rep. Jamie Raskin said it was illegal. Republicans disagreed."), ["Rep. Jamie Raskin said it was illegal.", "Republicans disagreed."]);
  assert.deepEqual(splitFirstSentence("Acting U.S. Attorney Ed Martin opened a probe. Critics objected."), ["Acting U.S. Attorney Ed Martin opened a probe.", "Critics objected."]);
  assert.deepEqual(splitFirstSentence("Judge Elizabeth G. Oyer ruled. Appeal next."), ["Judge Elizabeth G. Oyer ruled.", "Appeal next."]);
  assert.deepEqual(splitFirstSentence("The D.C. Circuit sided with Trump v. Slaughter today. More."), ["The D.C. Circuit sided with Trump v. Slaughter today.", "More."]);
});

test("a sentence ending in a closing quote or bracket ends the headline (final review I2)", () => {
  assert.deepEqual(splitFirstSentence("He called it a “site.” Leaders objected."), ["He called it a “site.”", "Leaders objected."]);
  assert.deepEqual(splitFirstSentence("She said \"no.\" Then left."), ["She said \"no.\"", "Then left."]);
  assert.deepEqual(splitFirstSentence("It passed (narrowly.) Next vote."), ["It passed (narrowly.)", "Next vote."]);
});

test("a middle initial before a surname is not a sentence end", () => {
  assert.deepEqual(splitFirstSentence("Bills would rename Dulles for Donald J. Trump. Critics balked."), ["Bills would rename Dulles for Donald J. Trump.", "Critics balked."]);
});

test("one-sentence item has no More section", () => {
  const html = buildReportingCardHtml({ ...E, what_happened: "Only one." }, "2026-12-03", hl, TODAY, true);
  const open = html.slice(html.indexOf('class="reporting-open"'));
  assert.doesNotMatch(open, /field-label">More</);
  assert.doesNotMatch(open, /reporting-full-text/);
  assert.match(open, /reporting-sources/);
  assert.match(open, /share-link-btn/);
});

test("override headline: More holds the full text", () => {
  const html = buildReportingCardHtml({ ...E, narrative_override: { headline: "Short head" } }, "2026-12-03", hl, TODAY);
  const open = html.slice(html.indexOf('class="reporting-open"'));
  assert.match(open, /field-label">More<\/div><div class="field-value reporting-full-text">A b\. C d\.</);
});

// Category labels and dropdowns removed (Joe, 2026-12-06): a card shows no
// category, and the Reporting tab has no category filter.
test("card top line shows no category label", () => {
  const html = buildReportingCardHtml({ ...E, category: "Resistance" }, "2026-12-03", hl, TODAY);
  assert.doesNotMatch(html, /reporting-tag|reporting-chips|Checks and Balances/);
  assert.match(html, /<div class="card-top"><span class="card-date">[^<]*<\/span><\/div>/);
});

test("excluded Reporting categories no longer include Uncategorized", () => {
  assert.deepEqual([...REPORTING_EXCLUDED_CATEGORIES].sort(), ["Announcement", "Other", "White Supremacist"]);
});

// The filter slot holds the triage-status dropdown since 2026-12-16
// (spec 2026-12-16-reporting-promoted-callout-design.md), not categories.
test("Reporting tracker config has no category filter", () => {
  const block = source.match(/  tracker: \{[\s\S]*?kind: "tracker"/)[0];
  assert.match(block, /filterField: "triage_status"/);
  assert.doesNotMatch(source, /id="headlines-subfilter"|id="reporting-category-note"/);
});
