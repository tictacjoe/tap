// Search finds the "brief check" tag (tap-data spec
// docs/superpowers/specs/2026-12-19-brief-check-tag-design.md, deferred
// minor fixed 2026-12-19): the tag is visible on the freshness line, so
// visibleSearchText's own rule (the haystack mirrors what a reader can see)
// puts it in the haystack. Malformed dates show no tag, so they add nothing.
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
// visibleSearchText needs a few globals the page defines elsewhere.
const stub = "const GLANCE_HARM_LABELS = {}; function glanceActive() { return false; }" +
  " function stageOrCategory() { return ''; } function verdictLabel() { return ''; }" +
  " function stripProcessLabels(s) { return s; }";
// build-update-request-html holds isBriefCheckDate, the tag's own date check.
const api = (0, eval)(
  ["escape-html", "status-stage", "build-update-request-html", "visible-search-text"].map(region).join("\n") +
  "\n" + stub + "\n({ visibleSearchText });"
);

const cfg = { kind: "deregulation", titleField: "rule_name" };

test("a valid brief_check puts 'brief check' in the haystack", () => {
  const text = api.visibleSearchText({ rule_name: "Example rule", brief_check: "2026-12-23" }, cfg);
  assert.match(text, /brief check/);
});

test("no brief_check, no 'brief check' in the haystack", () => {
  const text = api.visibleSearchText({ rule_name: "Example rule" }, cfg);
  assert.doesNotMatch(text, /brief check/);
});

test("a malformed or non-string brief_check adds nothing", () => {
  for (const bad of ["2026-02-31", "soon", 20261223, { d: 1 }]) {
    const text = api.visibleSearchText({ rule_name: "Example rule", brief_check: bad }, cfg);
    assert.doesNotMatch(text, /brief check/, String(bad));
  }
});

test("every curated kind indexes the tag", () => {
  for (const [kind, titleField] of [["prosecution", "official"], ["govservices", "title"]]) {
    const text = api.visibleSearchText({ [titleField]: "X", brief_check: "2026-12-23" }, { kind, titleField });
    assert.match(text, /brief check/, kind);
  }
});
