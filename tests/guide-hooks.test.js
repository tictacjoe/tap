// TAP Guide hooks (2026-12-08): invisible data-fact markers on the elements
// that hold TAP facts, so the guide (tap-data guide/) can point at them.
// Marker format "<field>/<key>"; see the guide plan's Shared definitions.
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

const api = (0, eval)(
  ["escape-html", "highlight-matches", "principal-repeat", "tracker-colors", "status-stage", "glance-head",
   "format-key-event-date", "key-events-rail", "illegality-label-text", "violation-concern-value",
   "opened-entry", "summary-line", "card-sorts", "card-head"].map(region).join("\n") +
  "\n({ buildKeyEventsRailHtml, buildOpenedIllegalityCardHtml, summaryLineHtml, buildGlanceHeadHtml, buildCardHeadHtml, escapeHtml });"
);
const hl = t => api.escapeHtml(t || "");

test("key events rail items carry data-fact key_events/<data index>", () => {
  const html = api.buildKeyEventsRailHtml({ key_events: [
    { date: "2025-05-21", text: "Indicted" }, { date: "2025-06-06", text: "Returned" }] }, hl);
  assert.match(html, /<li class="key-event" data-fact="key_events\/0">.*Indicted/);
  assert.match(html, /<li class="key-event" data-fact="key_events\/1">.*Returned/);
});

test("illegality items keep their data index after sorting by legal status", () => {
  const data = {
    entries: { e1: [
      { law: "apa", legal_status: "possible", why: "Possible APA problem." },
      { law: "dp", legal_status: "found", why: "A court found a due process violation." },
    ] },
    laws: { apa: { name: "Administrative Procedure Act" }, dp: { name: "Due Process Clause" } },
  };
  const html = api.buildOpenedIllegalityCardHtml("e1", data, hl);
  const items = html.match(/<li[^>]*>/g);
  // "found" sorts first, but it is index 1 in the data.
  assert.deepEqual(items, ['<li data-fact="illegality/1">', '<li data-fact="illegality/0">']);
  assert.ok(html.indexOf("Due Process Clause") < html.indexOf("Administrative Procedure Act"));
});

test("summary line carries data-fact section_summaries/<section> when given one", () => {
  assert.equal(api.summaryLineHtml("Short.", "", false, "status"),
    '<p class="field-summary" data-fact="section_summaries/status">Short.</p>');
  assert.equal(api.summaryLineHtml("Short.", "", false), '<p class="field-summary">Short.</p>');
  assert.equal(api.summaryLineHtml("", "", false, "status"), "");
});

const GLANCE_ENTRY = {
  id: "g1", title: "T",
  glance: { who: "Someone", what: "Did a thing", harm: { kind: "money", certainty: "documented", who: "Taxpayers" } },
};
const CFG = { kind: "govservices", glanceEnabled: true, titleField: "title" };

test("glance line carries data-fact glance/what", () => {
  const html = api.buildGlanceHeadHtml(GLANCE_ENTRY, CFG, { hl });
  assert.match(html, /<p class="entry-title glance-line" data-fact="glance\/what">/);
});

test("card head headline carries data-fact glance/what only when it shows the glance", () => {
  assert.match(api.buildCardHeadHtml(GLANCE_ENTRY, CFG, "updated", hl, 20261208),
    /<button type="button" class="card-what" data-fact="glance\/what" aria-expanded="false">Did a thing<\/button>/);
  const noGlance = api.buildCardHeadHtml({ id: "g2", title: "Plain title" }, CFG, "updated", hl, 20261208);
  assert.doesNotMatch(noGlance, /data-fact/);
});

test("guide-hooks region defines window.TAPGuideHooks and nothing visible", () => {
  const hooks = region("guide-hooks");
  assert.match(hooks, /window\.TAPGuideHooks\s*=/);
  for (const name of ["openEntry", "openWho", "entryElement", "findFact", "onViewChange"]) {
    assert.match(hooks, new RegExp(name + "\\s*[(:]"), name);
  }
  assert.doesNotMatch(hooks, /createElement|innerHTML|insertAdjacentHTML/);
});
