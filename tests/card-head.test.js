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

test("the headline is the card's button; the head is not (no nested links)", () => {
  const html = buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY);
  assert.doesNotMatch(html, /role="button"/);
  assert.match(html, /<button type="button" class="card-what" data-fact="glance\/what" aria-expanded="false">/);
});

test("a full entry draws date, chip, headline and the three labeled lines in order", () => {
  const html = buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY);
  const order = ['class="card-date"', "tracker-chip", 'class="card-what"', "<b>Who:</b>", "<b>Harms:</b>", "<b>Status:</b>"]
    .map(s => html.indexOf(s));
  order.forEach((at, i) => assert.notEqual(at, -1, "missing piece " + i));
  assert.deepEqual(order, order.slice().sort((a, b) => a - b));
  assert.match(html, /Nov 8/);
  assert.match(html, /Housed ~2,400 border-mission soldiers/);
  assert.match(html, /<b>Status:<\/b>\s*<span class="card-status-term" title="[^"]+">(<mark class="card-hl">)?Finding issued/);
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
  assert.match(buildCardHeadHtml(dash, cla, "updated", hl, TODAY), /<b>At issue:<\/b> Nepotism <em>\(finding issued; no violation listed\)<\/em><\/div>/);
  assert.doesNotMatch(buildCardHeadHtml(e, CFG, "updated", hl, TODAY), /At issue/);
  assert.doesNotMatch(buildCardHeadHtml(FULL, cla, "updated", hl, TODAY), /At issue/);
});

// At issue for all trackers (2026-12-03 spec): CDR/GSR/TFS/DAI cards show a
// flagged law ("Possible legal violation: ...", first law + "+N more" when
// closed), else the drafted `at_issue` with the caveat, else nothing.
const ILL = {
  laws: { apa: { name: "Administrative Procedure Act" }, fa: { name: "First Amendment retaliation" } },
  entries: { g1: [{ law: "fa" }, { law: "apa" }, { law: "zz-unknown" }] },
};
const issue = html => (html.match(/<div class="card-line card-issue">(.*?)<\/div>/) || [])[1];

test("At issue (all trackers): flagged laws, first plus +N more", () => {
  assert.equal(issue(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, ILL)),
    "<b>At issue:</b> Possible legal violation: First Amendment retaliation +2 more");
  const one = { laws: ILL.laws, entries: { g1: [{ law: "apa" }] } };
  assert.equal(issue(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, one)),
    "<b>At issue:</b> Possible legal violation: Administrative Procedure Act");
  const dereg = { kind: "deregulation", glanceEnabled: true, titleField: "title" };
  assert.match(buildCardHeadHtml(FULL, dereg, "updated", hl, TODAY, ILL), /Possible legal violation: First Amendment/);
});

test("At issue (all trackers): drafted line with the caveat; law wins; empty list is unflagged", () => {
  const e = { ...FULL, at_issue: "Family conflict of interest" };
  assert.equal(issue(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, { laws: {}, entries: {} })),
    "<b>At issue:</b> Family conflict of interest <em>(finding issued; no violation listed)</em>");
  assert.match(issue(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, ILL)), /Possible legal violation/);
  assert.doesNotMatch(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, ILL), /Family conflict/);
  assert.match(issue(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, { laws: {}, entries: { g1: [] } })), /Family conflict/);
});

test("At issue (all trackers): escaped, none without data, none for User Topics", () => {
  const e = { ...FULL, at_issue: "A <b>x</b>" };
  assert.match(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, undefined), /A &lt;b&gt;x&lt;\/b&gt; <em>/);
  const evil = { laws: { k: { name: "<i>L</i>" } }, entries: { g1: [{ law: "k" }] } };
  assert.match(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, evil), /&lt;i&gt;L&lt;\/i&gt;/);
  assert.doesNotMatch(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, { laws: {}, entries: {} }), /At issue/);
  const topics = { kind: "communitytopics", glanceEnabled: true, titleField: "title" };
  assert.doesNotMatch(buildCardHeadHtml(e, topics, "updated", hl, TODAY, ILL), /At issue/);
});

test("opts.hideChip drops the tracker chip; no opts keeps it", () => {
  assert.match(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY), /card-chip/);
  assert.match(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, undefined, {}), /card-chip/);
  const html = buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, undefined, { hideChip: true });
  assert.doesNotMatch(html, /card-chip/);
  assert.match(html, /class="card-what"/);
});

test("the Status text is wrapped with its definition as a title", () => {
  const html = buildCardHeadHtml({ ...FULL, status_stage: "In court" }, CFG, "updated", hl, TODAY);
  assert.match(html, /<span class="card-status-term" title="In court: A lawsuit or appeal is pending\.">In court<\/span>/);
});

test("the status title survives the sort highlight and hideChip", () => {
  const html = buildCardHeadHtml({ ...FULL, status_stage: "In court" }, CFG, "status", hl, TODAY, undefined, { hideChip: true });
  assert.match(html, /<span class="card-status-term" title="In court: A lawsuit or appeal is pending\."><mark class="card-hl">In court<\/mark><\/span>/);
  assert.doesNotMatch(html, /tracker-chip/);
});

// Court outcome (2026-12-04 spec): on a Court ruled card with no flagged law,
// the court's outcome replaces the stage caveat.
test("At issue: court_outcome replaces the caveat only on Court ruled, unflagged cards", () => {
  const e = { ...FULL, at_issue: "Labor board left without a quorum", status_stage: "Court ruled", court_outcome: "upheld" };
  const none = { laws: {}, entries: {} };
  assert.equal(issue(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, none)),
    "<b>At issue:</b> Labor board left without a quorum <em>(courts let it stand)</em>");
  for (const [v, phrase] of [["struck-rule", "a court struck down the protection"],
    ["mixed", "courts split on whether it was legal"], ["rejected", "a court rejected the attempt"],
    ["convicted", "the prosecution won a conviction"]]) {
    assert.match(issue(buildCardHeadHtml({ ...e, court_outcome: v }, CFG, "updated", hl, TODAY, none)), new RegExp("<em>\\(" + phrase + "\\)</em>$"));
  }
  assert.match(issue(buildCardHeadHtml({ ...e, status_stage: "In court" }, CFG, "updated", hl, TODAY, none)), /<em>\(in court; no violation listed\)<\/em>$/);
  assert.match(issue(buildCardHeadHtml({ ...e, court_outcome: "convicted", status_stage: "In court" }, CFG, "updated", hl, TODAY, none)), /<em>\(in court; no violation listed\)<\/em>$/);
  assert.match(issue(buildCardHeadHtml({ ...e, court_outcome: "against" }, CFG, "updated", hl, TODAY, none)), /<em>\(court ruled; no violation listed\)<\/em>$/);
  const flagged = issue(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, ILL));
  assert.match(flagged, /Possible legal violation/);
  assert.doesNotMatch(flagged, /<em>\(/);
});

// Legal status per law (2026-12-05 spec): short form = strongest law's label + "+N more".
const LS_ILL = {
  laws: { apa: { name: "Administrative Procedure Act" }, dp: { name: "Due Process Clause" } },
  entries: { g1: [{ law: "apa", legal_status: "possible" }, { law: "dp", legal_status: "found" }] },
};
test("At issue: short form leads with the strongest legal status", () => {
  assert.equal(issue(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, LS_ILL)),
    "<b>At issue:</b> Violation found: Due Process Clause +1 more");
  const one = { laws: LS_ILL.laws, entries: { g1: [{ law: "apa", legal_status: "alleged" }] } };
  assert.equal(issue(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, one)),
    "<b>At issue:</b> Violation alleged: Administrative Procedure Act");
  const half = { laws: LS_ILL.laws, entries: { g1: [{ law: "apa" }] } };
  assert.equal(issue(buildCardHeadHtml(FULL, CFG, "updated", hl, TODAY, half)),
    "<b>At issue:</b> Possible legal violation: Administrative Procedure Act");
});
test("At issue: Cabinet-Level entry listed in Possible Illegality shows its law, not offense_category", () => {
  const cla = { kind: "prosecution", glanceEnabled: true, titleField: "title" };
  const e = { ...FULL, offense_category: "Hatch Act -- used the office" };
  const html = buildCardHeadHtml(e, cla, "updated", hl, TODAY, LS_ILL);
  assert.equal(issue(html), "<b>At issue:</b> Violation found: Due Process Clause +1 more");
  assert.doesNotMatch(html, /Hatch Act/);
});
test("At issue: stage caveats on no-law cards (In court concern, Unchallenged drafted line)", () => {
  const cla = { kind: "prosecution", glanceEnabled: true, titleField: "title" };
  const c = { ...FULL, status_stage: "In court", offense_category: "Other/Unclassified", concern_type: "Nepotism" };
  assert.equal(issue(buildCardHeadHtml(c, cla, "updated", hl, TODAY)), "<b>At issue:</b> Nepotism <em>(in court; no violation listed)</em>");
  const u = { ...FULL, status_stage: "Unchallenged", at_issue: "Barracks" };
  assert.equal(issue(buildCardHeadHtml(u, CFG, "updated", hl, TODAY)), "<b>At issue:</b> Barracks <em>(no legal claim)</em>");
});
test("At issue: hl highlighting reaches the law name", () => {
  const mark = t => escapeHtml(t).replace("Due", "<mark>Due</mark>");
  assert.match(buildCardHeadHtml(FULL, CFG, "updated", mark, TODAY, LS_ILL), /<mark>Due<\/mark> Process Clause/);
});

test("Status: Unchallenged with an alleged law gets the qualifier", () => {
  const e = { ...FULL, status_stage: "Unchallenged" };
  const ill = { laws: { x: { name: "False statements" } }, entries: { [FULL.id]: [{ law: "x", legal_status: "alleged" }] } };
  assert.match(buildCardHeadHtml(e, CFG, "updated", hl, TODAY, ill),
    /<b>Status:<\/b> <span class="card-status-term"[^>]*>No formal challenge yet<\/span> <em class="status-qualifier">\(allegation raised; no court case or official probe\)<\/em><\/div>/);
  assert.doesNotMatch(buildCardHeadHtml(e, CFG, "updated", hl, TODAY), /status-qualifier/);
});
