// Opened-entry builders (cards redesign phase 3, 2026-12-02): the top block,
// timeline and illegality card of the opened-entry view. F5/F7 (Joe
// 2026-12-03): the top block runs Harms, Who, summary, Status;
// no chip, headline or Harm card.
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
  ["escape-html", "principal-repeat", "tracker-colors", "status-stage", "glance-head", "format-key-event-date", "key-events-rail",
   "illegality-label-text", "violation-concern-value", "opened-entry"].map(region).join("\n") +
  "\n({ openedSummaryText, buildOpenedTopHtml, buildOpenedTimelineHtml, buildOpenedIllegalityCardHtml, buildKeyEventsRailHtml, escapeHtml, ILLEGALITY_LABEL_TEXT, relatedLinkHistory });"
);
const { openedSummaryText, buildOpenedTopHtml, buildOpenedTimelineHtml,
  buildOpenedIllegalityCardHtml, buildKeyEventsRailHtml, escapeHtml, relatedLinkHistory } = api;

const CFG = { kind: "govservices", glanceEnabled: true, titleField: "title" };
const hl = t => escapeHtml(t || "");

const FULL = {
  id: "g1",
  title: "Barracks title",
  status_stage: "Finding issued",
  glance: {
    who: "Joint Task Force-Southern Border",
    what: "Housed ~2,400 soldiers in barracks with sewage leaks",
    harm: { who: "About 2,400 border-mission soldiers", kind: "physical", certainty: "projected" },
  },
  responsible: [{ display: "Joint Task Force-Southern Border", slug: "jtf-sb" }, { display: "Pete Hegseth" }],
  institution: "U.S. Army",
  key_events: [{ date: "2026-03-01", text: "Leak reported", sources: [] }],
};

test("top block runs Who, Harms, Status, summary in order; no chip or headline (F22)", () => {
  const html = buildOpenedTopHtml(FULL, CFG, hl, "<p>SUMMARY_MARKER</p>");
  const order = ["<b>Who:</b>", "<b>Harms:</b>", "<b>Status:</b>", "SUMMARY_MARKER"].map(s => html.indexOf(s));
  order.forEach((at, i) => assert.notEqual(at, -1, "missing piece " + i));
  assert.deepEqual(order, order.slice().sort((a, b) => a - b));
  assert.match(html, /^<div class="opened-top"><div class="card-line opened-who">/);
  assert.doesNotMatch(html, /At issue/);
  assert.match(html, /<b>Harms:<\/b> About 2,400 border-mission soldiers <span class="opened-certainty">\(projected\)<\/span>/);
  assert.match(html, /<b>Status:<\/b>\s*Finding issued/);
  assert.doesNotMatch(html, /tracker-chip|opened-title|opened-what|Housed ~2,400/);
});

test("Who: Who links for slugs, plain names otherwise, institution after the names", () => {
  const html = buildOpenedTopHtml(FULL, CFG, hl, "");
  assert.match(html, /<b>Who:<\/b> <a class="who-link" href="#who\/jtf-sb" data-slug="jtf-sb">Joint Task Force-Southern Border<\/a>, Pete Hegseth \u2014 U.S. Army<\/div>/);
});

test("institution is left off when it repeats a name, and shown alone when no names", () => {
  const rep = { ...FULL, institution: "Joint Task Force-Southern Border" };
  assert.doesNotMatch(buildOpenedTopHtml(rep, CFG, hl, ""), /\u2014/);
  const part = { ...FULL, responsible: [{ display: "ICE", slug: "ice" }], institution: "ICE, DHS" };
  assert.match(buildOpenedTopHtml(part, CFG, hl, ""), /<\/a> \u2014 DHS<\/div>/);
  const slash = { ...FULL, responsible: [{ display: "Doug Burgum" }], institution: "National Park Service / Department of the Interior" };
  assert.match(buildOpenedTopHtml(slash, CFG, hl, ""), /Doug Burgum \u2014 National Park Service \/ Department of the Interior<\/div>/);
  const none = { id: "n", institution: "ICE" };
  assert.match(buildOpenedTopHtml(none, CFG, hl, ""), /<b>Who:<\/b> ICE<\/div>/);
});

test("prosecution summary comes from incident_summary, others from what_changed", () => {
  assert.equal(openedSummaryText({ section_summaries: { incident_summary: "A", what_changed: "B" } }, { kind: "prosecution" }), "A");
  assert.equal(openedSummaryText({ section_summaries: { what_changed: "B" } }, { kind: "govservices" }), "B");
  assert.equal(openedSummaryText({}, { kind: "govservices" }), "");
});

test("no glance: no Harms line; names still show", () => {
  const e = { id: "n", title: "Plain title", responsible: [{ display: "Kristi Noem" }, { display: "Tom Homan" }] };
  const html = buildOpenedTopHtml(e, CFG, hl, "");
  assert.doesNotMatch(html, /Harms:|Plain title/);
  assert.match(html, /<b>Who:<\/b> Kristi Noem, Tom Homan<\/div>/);
  assert.doesNotMatch(html, /opened-status/);
});

test("no key_events: no Timeline heading at all", () => {
  assert.equal(buildOpenedTimelineHtml({ key_events: [] }, hl), "");
  assert.equal(buildOpenedTimelineHtml({}, hl), "");
});

test("timeline wraps the unchanged rail", () => {
  const html = buildOpenedTimelineHtml(FULL, hl);
  assert.match(html, /^<div class="opened-timeline"><div class="field-label">Timeline/);
  assert.match(html, /field-label-hint/);
  assert.ok(html.includes(buildKeyEventsRailHtml(FULL, hl)));
});

test("illegality card lists each law with cite, label, who and why", () => {
  const data = { laws: { "due-process-clause": { name: "Due Process Clause", cite: "U.S. Const. amend. V", label: "civil" } },
    entries: { x: [{ law: "due-process-clause", who: "ICE", why: "A judge ruled..." }] } };
  const html = buildOpenedIllegalityCardHtml("x", data, hl);
  assert.match(html, /Possible illegality/);
  for (const s of ["Due Process Clause", "(U.S. Const. amend. V)", "Civil/constitutional", "ICE", "A judge ruled..."])
    assert.ok(html.includes(s), s);
  assert.equal(buildOpenedIllegalityCardHtml("y", data, hl), "");
  assert.equal(buildOpenedIllegalityCardHtml("x", { laws: {}, entries: { x: [] } }, hl), "");
});

test("text is escaped through hl", () => {
  const e = { ...FULL, glance: { ...FULL.glance, harm: { ...FULL.glance.harm, who: "<b>x</b>" } } };
  assert.match(buildOpenedTopHtml(e, CFG, hl, ""), /&lt;b&gt;x&lt;\/b&gt;/);
});

test("relatedLinkHistory returns a replace then a push", () => {
  assert.deepEqual(relatedLinkHistory({ type: "headlines" }, "#x", "dai", "e1"), [
    { op: "replace", state: { type: "headlines" }, url: "#x" },
    { op: "push", state: { type: "entry", tracker: "dai", id: "e1" }, url: "#x" },
  ]);
});

// F22 (Joe 2026-12-03): Cabinet-Level's opened top block carries the full
// Violation/Concern Type as an At issue line between Harms and Status.
const CLA_CFG = { kind: "prosecution", glanceEnabled: true, titleField: "title" };
test("At issue: Cabinet-Level only, full text, between Harms and Status", () => {
  const e = { ...FULL, offense_category: "Hatch Act -- used the office to campaign for allies" };
  const html = buildOpenedTopHtml(e, CLA_CFG, hl, "<p>S</p>");
  assert.match(html, /<b>At issue:<\/b> Hatch Act -- used the office to campaign for allies<\/div>/);
  const order = ["<b>Harms:</b>", "<b>At issue:</b>", "<b>Status:</b>", "<p>S</p>"].map(s => html.indexOf(s));
  assert.deepEqual(order, order.slice().sort((a, b) => a - b));
  assert.doesNotMatch(buildOpenedTopHtml(e, CFG, hl, ""), /At issue/);
});

test("At issue: a concern carries the caveat; no type leaves the line out", () => {
  const c = { ...FULL, offense_category: "Other/Unclassified", concern_type: "Conflict of interest \u2014 long story" };
  assert.match(buildOpenedTopHtml(c, CLA_CFG, hl, ""),
    /<b>At issue:<\/b> Conflict of interest \u2014 long story <em>\(finding issued; no violation listed\)<\/em>/);
  assert.doesNotMatch(buildOpenedTopHtml({ ...FULL, offense_category: "Uncategorized" }, CLA_CFG, hl, ""), /At issue/);
});

// At issue for all trackers (2026-12-03 spec): opened shows every flagged law.
test("At issue (all trackers): opened joins all laws; unknown key shown raw; drafted line same as closed", () => {
  const ill = { laws: { apa: { name: "Administrative Procedure Act" }, fa: { name: "First Amendment retaliation" } },
                entries: { [FULL.id]: [{ law: "fa" }, { law: "apa" }, { law: "zz-unknown" }] } };
  assert.match(buildOpenedTopHtml(FULL, CFG, hl, "", ill),
    /<b>At issue:<\/b> Possible legal violation: First Amendment retaliation \+ Possible legal violation: Administrative Procedure Act \+ Possible legal violation: zz-unknown<\/div>/);
  const e = { ...FULL, at_issue: "Family conflict of interest" };
  assert.match(buildOpenedTopHtml(e, CFG, hl, "", { laws: {}, entries: {} }),
    /<b>At issue:<\/b> Family conflict of interest <em>\(finding issued; no violation listed\)<\/em><\/div>/);
});

// Legal status per law (2026-12-05 spec): opened joins "label: law" items strongest first.
const LS_ILL = {
  laws: { apa: { name: "Administrative Procedure Act" }, dp: { name: "Due Process Clause" } },
  entries: { [FULL.id]: [{ law: "apa", legal_status: "possible" }, { law: "dp", legal_status: "found" }] },
};
test("At issue: opened shows each law with its legal status, strongest first", () => {
  assert.match(buildOpenedTopHtml(FULL, CFG, hl, "", LS_ILL),
    /<b>At issue:<\/b> Violation found: Due Process Clause \+ Possible violation: Administrative Procedure Act<\/div>/);
});
test("At issue: opened, a law without legal_status keeps the plain wording", () => {
  const ill = { laws: LS_ILL.laws, entries: { [FULL.id]: [{ law: "dp", legal_status: "alleged" }, { law: "apa" }] } };
  assert.match(buildOpenedTopHtml(FULL, CFG, hl, "", ill),
    /<b>At issue:<\/b> Violation alleged: Due Process Clause \+ Possible legal violation: Administrative Procedure Act<\/div>/);
});
test("At issue: opened, a Cabinet-Level entry listed in Possible Illegality shows laws, not offense_category", () => {
  const e = { ...FULL, id: "c1", offense_category: "Hatch Act -- used the office" };
  const ill = { laws: LS_ILL.laws, entries: { c1: [{ law: "dp", legal_status: "likely" }] } };
  const html = buildOpenedTopHtml(e, CLA_CFG, hl, "", ill);
  assert.match(html, /<b>At issue:<\/b> Court found likely violation: Due Process Clause<\/div>/);
  assert.doesNotMatch(html, /Hatch Act/);
});
test("At issue: opened, no-law entries take the stage caveat; hl marks survive in law names", () => {
  const e = { ...FULL, at_issue: "Detention conditions", status_stage: "Unchallenged" };
  assert.match(buildOpenedTopHtml(e, CFG, hl, ""), /<b>At issue:<\/b> Detention conditions <em>\(no legal claim\)<\/em>/);
  const mark = t => escapeHtml(t).replace("Due", "<mark>Due</mark>");
  assert.match(buildOpenedTopHtml(FULL, CFG, mark, "", LS_ILL), /<mark>Due<\/mark> Process Clause/);
});

test("illegality card: labelled by legal status, strongest first", () => {
  const data = { laws: { a: { name: "A", label: "civil" }, b: { name: "B", label: "civil" } },
    entries: { x: [{ law: "a", legal_status: "possible" }, { law: "b", legal_status: "likely" }, { law: "a" }] } };
  const html = buildOpenedIllegalityCardHtml("x", data, hl);
  assert.match(html, /<ul><li data-fact="illegality\/\d+"><b>Court found likely violation: B<\/b>/);
  assert.ok(html.indexOf("Possible violation: A") < html.indexOf("Possible legal violation: A"));
  assert.match(html, /Possible illegality<\/div>/);
});

test("Status: opened, Unchallenged with a found law gets the qualifier", () => {
  const e = { ...FULL, status_stage: "Unchallenged" };
  const ill = { laws: { x: { name: "NEPA" } }, entries: { [FULL.id]: [{ law: "x", legal_status: "found" }] } };
  assert.match(buildOpenedTopHtml(e, CFG, hl, "", ill),
    /<b>Status:<\/b> No formal challenge yet <em class="status-qualifier">\(the ruling covered an earlier or related action\)<\/em><\/div>/);
});
