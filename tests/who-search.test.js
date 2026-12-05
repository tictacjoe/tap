// Global search matches responsible names (cards redesign phase 4, 2026-12-02).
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
const api = (0, eval)(
  ["escape-html", "tracker-colors", "status-stage", "who-index", "visible-search-text"].map(region).join("\n") +
  "\n" + stub + "\n({ buildWhoIndex, whoExactMatch, visibleSearchText });"
);
const { buildWhoIndex, whoExactMatch, visibleSearchText } = api;

const noem = { display: "Kristi Noem", kind: "person", sort: "noem", slug: "kristi-noem" };
const ice = { display: "ICE", kind: "agency", sort: "ice", slug: "ice" };
const cfg = { kind: "prosecution", titleField: "official" };
const entry = { official: "Someone Else", responsible: [noem, ice] };

test("visibleSearchText adds responsible displays only with the option", () => {
  assert.ok(!visibleSearchText(entry, cfg).includes("Kristi Noem"));
  assert.ok(!visibleSearchText(entry, cfg, {}).includes("Kristi Noem"));
  assert.ok(!visibleSearchText(entry, cfg, { responsible: false }).includes("Kristi Noem"));
  const t = visibleSearchText(entry, cfg, { responsible: true });
  assert.ok(t.includes("Kristi Noem") && t.includes("ICE"));
});

test("visibleSearchText without responsible is unchanged for entries lacking it", () => {
  const e = { official: "A" };
  assert.equal(visibleSearchText(e, cfg, { responsible: true }), visibleSearchText(e, cfg));
});

test("whoExactMatch is case-insensitive, trimmed and exact", () => {
  const idx = buildWhoIndex({ t: { data: [entry] } }, ["t"]);
  assert.equal(whoExactMatch("  kristi noem ", idx).slug, "kristi-noem");
  assert.equal(whoExactMatch("ice", idx).slug, "ice");
  assert.equal(whoExactMatch("noem", idx), null);
  assert.equal(whoExactMatch("", idx), null);
});

// Reporting search covers every source of a multi-source item (2026-12-04).
test("visibleSearchText includes every Reporting source name", () => {
  const text = visibleSearchText({ date: "2026-12-01", what_happened: "X.", source_name: "AP",
    source_names: ["AP", "Reuters"] }, { kind: "tracker" });
  assert(text.includes("Reuters"));
});
