// "By the numbers" (cards mode, F10/F17, Joe 2026-12-03): buildFiguresHtml's
// flat branch draws one two-column row per figure -- the metric in bold (dt)
// on the left, the value with its source under it (dd) on the right.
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
const { buildFiguresHtml, escapeHtml } = (0, eval)(
  ["escape-html", "build-figures-html"].map(region).join("\n") + "\n({ buildFiguresHtml, escapeHtml });");
const hl = t => escapeHtml(t || "");

test("flat figures: one row each, metric in dt, value then source in dd, data order", () => {
  const html = buildFiguresHtml([
    { metric: "Median loss", value: "$30,000", source: "AAM survey" },
    { metric: "Share <cut>", value: "28%" },
  ], hl, true);
  assert.equal(html,
    '<dl class="numbers">' +
    '<div class="numbers-row"><dt>Median loss</dt><dd><span class="numbers-value">$30,000</span><span class="numbers-source">AAM survey</span></dd></div>' +
    '<div class="numbers-row"><dt>Share &lt;cut&gt;</dt><dd><span class="numbers-value">28%</span></dd></div>' +
    '</dl>');
  assert.doesNotMatch(html, /Scale & scope|<strong>/);
});

test("no figures: empty string", () => {
  assert.equal(buildFiguresHtml([], hl, true), "");
  assert.equal(buildFiguresHtml(null, hl, true), "");
});
