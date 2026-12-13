// Ask TAP card markup (cards mode, 2026-12-09; spec tap-data
// docs/superpowers/specs/2026-12-09-claimchecks-cards-design.md): the same
// card shape as the curated trackers -- date line, bold headline button, then
// bold-labeled Claim / Verdict / Also in lines -- and an opened part with the
// tools row, callouts, summary, sources and the Back link. Never date_added
// (bookkeeping, Joe 2026-09-29).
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

const { claimCheckDateLabel, buildClaimCheckCardHeadHtml, buildClaimCheckOpenedHtml, escapeHtml } = (0, eval)(
  "const location = { href: \"https://example.org/\" };\n" +
  ["escape-html", "safe-href", "card-sorts", "triage-form-config", "build-triage-button-html", "reporting-card", "verdict-label", "asktap-footer", "claimcheck-card"].map(region).join("\n") +
  "\n({ claimCheckDateLabel, buildClaimCheckCardHeadHtml, buildClaimCheckOpenedHtml, escapeHtml });"
);

const TODAY = 20261209;
const hl = t => escapeHtml(t || "");
const E = {
  id: "c1", topic: "Tariffs <fund> schools", submitted_claim: "money from tariffs funds services",
  verdict: "partially_confirmed", summary: "Short summary.", date_submitted: "2026-12-04", date_added: "2026-12-07",
  sources: [{ name: "CBO", url: "https://cbo.gov/x" }, { name: "Bad", url: "javascript:alert(1)" }],
  submitter_source_link: null,
};
const ALSO = { label: "Also in", trackerField: "government-services", id: "g1", trackerLabel: "Government Service Redirection" };

test("date label is the submitted date, never date_added", () => {
  assert.equal(claimCheckDateLabel(E, TODAY), "Submitted Dec 4");
  assert.equal(claimCheckDateLabel({ date_submitted: "2025-10-31" }, TODAY), "Submitted Oct 31, 2025");
  assert.equal(claimCheckDateLabel({ date_added: "2026-12-07" }, TODAY), "");
});

test("head: card shape, slate bar, headline button, labeled lines", () => {
  const html = buildClaimCheckCardHeadHtml(E, hl, TODAY, ALSO);
  assert.match(html, /^<div class="entry-head card-head">/);
  assert.match(html, /<span class="card-date">Submitted Dec 4<\/span>/);
  assert.doesNotMatch(html, /Dec 7/);
  assert.match(html, /<button type="button" class="card-what" aria-expanded="false">Tariffs &lt;fund&gt; schools<\/button>/);
  assert.match(html, /<div class="card-line card-claim"><b>Claim:<\/b> “money from tariffs funds services”<\/div>/);
  assert.match(html, /<div class="card-line card-verdict"><b>Verdict:<\/b> Partially Confirmed<\/div>/);
  assert.match(html, /<div class="card-line card-also"><b>Also in:<\/b> <a href="#" class="related-entry-link" data-tracker="government-services" data-id="g1">Government Service Redirection<\/a><\/div>/);
  // No badge, chip, Copy link or summary on the closed card.
  assert.doesNotMatch(html, /domain-tag|coverage-tag|share-link-btn|Short summary/);
});

test("head: lines are left out when empty; promoted reads In:", () => {
  const html = buildClaimCheckCardHeadHtml({ topic: "T", verdict: "confirmed" }, hl, TODAY, null);
  assert.doesNotMatch(html, /card-claim|card-also|card-date">S/);
  assert.match(html, /<b>Verdict:<\/b> Confirmed/);
  const promoted = buildClaimCheckCardHeadHtml(E, hl, TODAY, { ...ALSO, label: "In" });
  assert.match(promoted, /<b>In:<\/b> <a /);
});

test("opened: tools row, callouts, summary, safe sources, back link; no repeated blocks", () => {
  const html = buildClaimCheckOpenedHtml(E, hl, '<div class="related-callout">R</div>', '<button class="share-link-btn">L</button>');
  const order = ['class="entry-row-tools"', 'class="related-callout"', 'class="field-value claimcheck-summary"', ">Sources<", "back-home-link"];
  let at = -1;
  order.forEach(s => { const i = html.indexOf(s); assert.ok(i > at, s + " out of order"); at = i; });
  assert.match(html, /<a href="https:\/\/cbo.gov\/x" target="_blank" rel="noopener">CBO<\/a>/);
  assert.doesNotMatch(html, /javascript:/);
  assert.doesNotMatch(html, />As submitted<|>Verdict<|>Submitted</);
  assert.doesNotMatch(html, /Submitter-provided/);
  const withLink = buildClaimCheckOpenedHtml({ ...E, submitter_source_link: "https://x.org/a" }, hl, "", "");
  assert.match(withLink, /Submitter-provided source/);
});

test("opened: Ask TAP footer says lighter check, or promoted when promoted_to is set", () => {
  const plain = buildClaimCheckOpenedHtml(E, hl, "", "");
  assert.match(plain, /This is an Ask TAP check: lighter than a curated tracker entry\./);
  assert.match(plain, /href="about.html#how-ask-tap-works"/);
  assert.ok(plain.indexOf("asktap-footer") < plain.indexOf("back-home-link"), "footer before back link");
  const promoted = buildClaimCheckOpenedHtml({ ...E, promoted_to: "deregulation/x" }, hl, "", "");
  assert.match(promoted, /This question was promoted to a curated tracker\./);
  assert.doesNotMatch(promoted, /lighter than a curated tracker entry/);
});
