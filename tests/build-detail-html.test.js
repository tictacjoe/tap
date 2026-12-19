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

const indexHtmlPath = path.join(__dirname, "..", "index.html");
const source = fs.readFileSync(indexHtmlPath, "utf8");

// Extract all the functions buildDetailHtml transitively depends on --
// summaryLineHtml for the curated trackers, escapeHtml/highlightMatches
// for the tracker (Reporting) kind's search-term highlighting.
const escapeHtmlFunctionSource = extractFunction(source, "escape-html");
const summaryLineFunctionSource = extractFunction(source, "summary-line");
const highlightMatchesFunctionSource = extractFunction(source, "highlight-matches");
const buildUpdateRequestHtmlFunctionSource = extractFunction(source, "build-update-request-html");
const triageFormConfigSource = extractFunction(source, "triage-form-config");
const buildTriageButtonHtmlSource = extractFunction(source, "build-triage-button-html");
// Reporting's in-card triage piece (2026-12-16) wraps the button and the
// coverage tag.
const buildCoverageTagHtmlSource = extractFunction(source, "build-coverage-tag-html");
const buildReportingTriageHtmlSource = extractFunction(source, "build-reporting-triage-html");
const updateTimelineFunctionSource = extractFunction(source, "update-timeline");
// Added 2026-11-03: the "What happened" cards now hold the key-events rail and
// collapse the full story behind a disclosure.
const formatKeyEventDateSource = extractFunction(source, "format-key-event-date");
const keyEventsRailSource = extractFunction(source, "key-events-rail");
const fullStoryDisclosureSource = extractFunction(source, "full-story-disclosure");
const buildConfidenceNoteHtmlFunctionSource = extractFunction(source, "build-confidence-note-html");
const buildDetailHtmlFunctionSource = extractFunction(source, "build-detail-html");
// Added 2026-12-11 (Cross-Ex): the Anticipated Defense card folds in up to
// two extra defense/rebuttal pairs.
const buildMoreDefensesHtmlFunctionSource = extractFunction(source, "more-defenses-html");
// Added 2026-09-19: buildDetailHtml gained two more direct dependencies
// with the 2026-09-18 columnar layout (safeHref for source links,
// buildPullQuoteHtml for the pull-quote) that this harness never picked
// up, so 26 of these tests were failing with ReferenceErrors before any
// layout work started.
const safeHrefFunctionSource = extractFunction(source, "safe-href");
const reportingSourcesSource = extractFunction(source, "reporting-sources");
// Pull quotes are switched off on the site (SHOW_PULL_QUOTES = false,
// 2026-11-19). The layout and quote-mark tests below exercise the quotes
// themselves, so they run with the switch on; the off state has its own test.
const buildPullQuoteHtmlSourceAsShipped = extractFunction(source, "build-pull-quote-html");
const buildPullQuoteHtmlFunctionSource = buildPullQuoteHtmlSourceAsShipped.replace("const SHOW_PULL_QUOTES = false;", "const SHOW_PULL_QUOTES = true;");
const buildEntryColsHtmlFunctionSource = extractFunction(source, "build-entry-cols-html");
const evidenceDrawerFunctionSource = extractFunction(source, "evidence-drawer");
// Added 2026-09-22: buildDetailHtml's prosecution/CLA branch now calls
// glanceActive() (to decide whether to omit the Violation/Concern Type and
// Status Stage aside cards, which moved into the glance card's harm line) --
// another direct dependency this harness needs pulled in explicitly, same
// reason as the safeHref/buildPullQuoteHtml note above.
const glanceHeadFunctionSource = extractFunction(source, "glance-head");
// Added 2026-09-23: Deregulation/GSR's Status card (top-middle) and
// collapsible Sources/Confidence note cards (matching CLA's treatment)
// added buildSourcesCardHtml as a direct dependency of buildDetailHtml's
// deregulation/govservices branches.
const buildSourcesCardHtmlFunctionSource = extractFunction(source, "build-sources-card-html");
// Added 2026-11-15: Institution / Primary proponent cards drop when the glance
// Principal repeats them (repeatsPrincipal).
const principalRepeatSource = extractFunction(source, "principal-repeat");
// Added 2026-10-17: cross-reference links (cause_references, User Topics
// callouts) check isHiddenRelatedTarget() against TRACKERS, so a link to a
// hidden tracker (Trump Family, Phase A) renders as plain text / no callout.
const relatedTrackerFieldToKeySource = extractFunction(source, "related-tracker-field-to-key");
// Added 2026-12-13: the Ask TAP detail view ends with askTapFooterHtml().
const askTapFooterSource = extractFunction(source, "asktap-footer");
const trackersStubSource = 'const TRACKERS = { trumpfamily: { label: "Trump Family", hidden: true }, prosecution: { label: "Cabinet-Level Accountability" } };\n' +
  'function verdictLabel(v) { return String(v || ""); }';

// safeHref resolves relative URLs against location.href, which doesn't
// exist in Node -- give it a fixed base so absolute test URLs round-trip.
globalThis.location = { href: "https://example.test/" };

// buildFiguresHtml drags in a whole categorization chain (figureCategory,
// FIGURE_CATEGORY_ORDER, isFigureSavings, ...) that has nothing to do
// with what these tests check. A placeholder keeps figures' *placement*
// (which column the card lands in) testable without evaluating that
// chain; the grouping logic itself isn't covered here.
const buildFiguresHtmlStubSource = "function buildFiguresHtml(figs) { return figs && figs.length ? '<!--figures:' + figs.length + '-->' : ''; }";

// Eval them all together so buildDetailHtml can call summaryLineHtml and
// highlightMatches (which itself calls escapeHtml/escapeRegExp), plus
// buildUpdateRequestHtml (which calls escapeHtml directly),
// the update-timeline functions (buildFieldTimelineHtml, used for each
// curated tracker's What changed / Incident summary / Status fields), and
// buildConfidenceNoteHtml (used for the Confidence note
// field on all three curated-tracker kinds; calls escapeHtml directly).
const combined = escapeHtmlFunctionSource + "\n" + summaryLineFunctionSource + "\n" +
  highlightMatchesFunctionSource + "\n" + buildUpdateRequestHtmlFunctionSource + "\n" +
  triageFormConfigSource + "\n" + buildTriageButtonHtmlSource + "\n" + buildCoverageTagHtmlSource + "\n" + buildReportingTriageHtmlSource + "\n" + "function isOwnerDevice() { return false; }" + "\n" +
  formatKeyEventDateSource + "\n" + keyEventsRailSource + "\n" + fullStoryDisclosureSource + "\n" +
  updateTimelineFunctionSource + "\n" + buildConfidenceNoteHtmlFunctionSource + "\n" +
  safeHrefFunctionSource + "\n" + reportingSourcesSource + "\n" + buildPullQuoteHtmlFunctionSource + "\n" + buildEntryColsHtmlFunctionSource + "\n" +
  buildFiguresHtmlStubSource + "\n" + evidenceDrawerFunctionSource + "\n" + glanceHeadFunctionSource + "\n" +
  principalRepeatSource + "\n" + buildSourcesCardHtmlFunctionSource + "\n" + relatedTrackerFieldToKeySource + "\n" + askTapFooterSource + "\n" + trackersStubSource + "\n" +
  buildMoreDefensesHtmlFunctionSource + "\n" + buildDetailHtmlFunctionSource;
const buildDetailHtml = (0, eval)(`${combined}\nbuildDetailHtml;`);
const buildTriageButtonHtml = (0, eval)(`${combined}\nbuildTriageButtonHtml;`);


// Tests feed buildDetailHtml the PUBLISHED shape: prose fields plus a `timeline`
// object (built in Python by tracker/update_markers.py; its split rules are tested
// there). upd(text, date[, label]) builds one update; tl(base, ...updates) one field.
const upd = (text, date, label = "Update", effective = date) =>
  ({ date: date || null, label, text, effective_date: effective || null });
const tl = (base, ...updates) => ({ base, updates });

test("deregulation with summaries", () => {
  const entry = {
    what_changed: "Agency repealed the rule.",
    estimated_health_impact: {
      summary: "Costs rise."
    },
    confidence_note: "High confidence.",
    section_summaries: {
      what_changed: "Repealed outright.",
      estimated_impact: "Costs rise for workers.",
      confidence_note: "Well-sourced."
    },
    primary_proponent: {
      name: "John Doe",
      role: "Administrator",
      note: ""
    },
    sources: []
  };
  const cfg = { kind: "deregulation" };
  const result = buildDetailHtml(entry, cfg);

  // Check that summary lines are present and come before the paragraph text
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/what_changed">Repealed outright.</p>'), "should include what_changed summary");
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/estimated_impact">Costs rise for workers.</p>'), "should include estimated_impact summary");
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/confidence_note">Well-sourced.</p>'), "should include confidence_note summary");

  // Verify they appear in the right order relative to their content
  const whatChangedIndex = result.indexOf("Repealed outright");
  const whatChangedContentIndex = result.indexOf("Agency repealed the rule");
  assert(whatChangedIndex < whatChangedContentIndex, "what_changed summary should come before content");

  const impactIndex = result.indexOf("Costs rise for workers");
  const impactContentIndex = result.indexOf("Costs rise.");
  assert(impactIndex < impactContentIndex, "estimated_impact summary should come before content");
});

test("deregulation without summaries (regression check)", () => {
  const entry = {
    what_changed: "Agency repealed the rule.",
    estimated_health_impact: {
      summary: "Costs rise."
    },
    confidence_note: "High confidence.",
    // NO section_summaries key at all
    primary_proponent: {
      name: "John Doe",
      role: "Administrator",
      note: ""
    },
    sources: []
  };
  const cfg = { kind: "deregulation" };
  const result = buildDetailHtml(entry, cfg);

  // Should contain ZERO field-summary elements
  assert.equal(
    (result.match(/class="field-summary"/g) || []).length,
    0,
    "should contain zero field-summary classes when no section_summaries"
  );
});

test("govservices with summaries", () => {
  const entry = {
    institution: "Department of Commerce",
    what_changed: "Reduced staffing by 30%.",
    estimated_impact: {
      summary: "Delayed processing times."
    },
    confidence_note: "Moderately confident.",
    section_summaries: {
      what_changed: "Major staffing reduction.",
      estimated_impact: "Processing will slow significantly.",
      confidence_note: "Multiple sources confirm."
    },
    primary_proponent: {
      name: "Jane Smith",
      role: "Secretary",
      note: ""
    },
    sources: []
  };
  const cfg = { kind: "govservices" };
  const result = buildDetailHtml(entry, cfg);

  // Check that summary lines are present
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/what_changed">Major staffing reduction.</p>'), "should include what_changed summary");
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/estimated_impact">Processing will slow significantly.</p>'), "should include estimated_impact summary");
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/confidence_note">Multiple sources confirm.</p>'), "should include confidence_note summary");

  // Verify they appear in the right order relative to their content
  const whatChangedIndex = result.indexOf("Major staffing reduction");
  const whatChangedContentIndex = result.indexOf("Reduced staffing by 30%");
  assert(whatChangedIndex < whatChangedContentIndex, "what_changed summary should come before content");
});

test("govservices (Government Service Redirection) highlights the search term throughout the body", () => {
  const entry = {
    institution: "U.S. Department of Education, Office for Civil Rights",
    what_changed: "Reduced staffing significantly.",
    estimated_impact: {
      summary: "Slower complaint processing.",
      caveat: "Civil rights groups dispute the agency's framing."
    },
    confidence_note: "Civil rights advocates corroborate the timeline.",
    primary_proponent: { name: "Jane Smith", role: "Secretary", note: "" },
    sources: []
  };
  const cfg = { kind: "govservices" };
  const result = buildDetailHtml(entry, cfg, "civil rights", false);

  // institution, caveat, and confidence_note each contain a separate
  // match of the phrase "civil rights" -- all three were previously
  // rendered raw/unhighlighted. Multi-word terms highlight each word
  // independently (matching matchesTerm()'s AND-of-words behavior), so
  // each of the 3 occurrences produces 2 <mark> tags.
  assert.equal(
    (result.match(/<mark class="hl">/g) || []).length,
    6,
    "should highlight the term in institution, caveat, and confidence_note"
  );
});

test("prosecution with summaries", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    offense_category_raw: "18 USC § 1001",
    incident_summary: "False statements on federal forms.",
    status: "Under investigation by DOJ.",
    confidence_note: "Strong evidence.",
    section_summaries: {
      incident_summary: "Allegedly submitted fraudulent documents.",
      confidence_note: "Based on witness accounts and documents."
    }
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  // Check that summary lines are present
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/incident_summary">Allegedly submitted fraudulent documents.</p>'), "should include incident_summary summary");
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/confidence_note">Based on witness accounts and documents.</p>'), "should include confidence_note summary");

  // Verify they appear in the right order relative to their content
  const incidentIndex = result.indexOf("Allegedly submitted fraudulent documents");
  const incidentContentIndex = result.indexOf("False statements on federal forms");
  assert(incidentIndex < incidentContentIndex, "incident_summary summary should come before content");
});

test("prosecution (Cabinet-Level) highlights the search term throughout the body", () => {
  const entry = {
    offense_category: "Civil Rights Violation",
    status_category: "Investigation",
    offense_category_raw: "42 USC 1983",
    incident_summary: "Alleged violation of civil rights during the raid.",
    status: "Under investigation.",
    confidence_note: "Civil rights attorneys corroborate the account.",
    cause: "A civil rights enforcement gap enabled this.",
    rebuttal_anticipated: "Officials may cite civil rights training as a defense.",
    comeback: "That civil rights training claim doesn't survive scrutiny."
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg, "civil rights", false);

  // offense_category, incident_summary, confidence_note, cause,
  // rebuttal_anticipated, and comeback each contain a separate match of
  // the phrase "civil rights" -- all six are rendered raw/unhighlighted
  // without this fix (only the card's collapsed meta line was hit for
  // the pre-existing fields; cause/rebuttal_anticipated/comeback weren't
  // rendered at all). Multi-word terms highlight each word independently
  // (matching matchesTerm()'s AND-of-words behavior), so each of the 6
  // occurrences produces 2 <mark> tags.
  assert.equal(
    (result.match(/<mark class="hl">/g) || []).length,
    12,
    "should highlight the term in offense_category, incident_summary, confidence_note, cause, rebuttal_anticipated, and comeback"
  );
});

test("prosecution renders Broader Pattern, Anticipated Defense, and TAP's Rebuttal in the main column, ahead of the sidebar's Confidence note", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    offense_category_raw: "18 USC § 1001",
    incident_summary: "False statements on federal forms.",
    status: "Under investigation by DOJ.",
    confidence_note: "Strong evidence.",
    cause: "Structural incentive analysis goes here.",
    rebuttal_anticipated: "The likely defense goes here.",
    comeback: "Why that defense doesn't hold up goes here."
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  assert(result.includes('<div class="field-label">Broader Pattern</div><div class="field-value">Structural incentive analysis goes here.</div>'), "should render cause under a Broader Pattern label");
  assert(result.includes('<div class="field-label">Anticipated Defense</div><div class="field-value">The likely defense goes here.</div>'), "should render rebuttal_anticipated under an Anticipated Defense label");
  assert(result.includes("<div class=\"field-label\">TAP's Rebuttal</div><div class=\"field-value\">Why that defense doesn't hold up goes here.</div>"), "should render comeback under a TAP's Rebuttal label");

  const confidenceIndex = result.indexOf("Confidence note");
  const causeIndex = result.indexOf("Broader Pattern");
  const rebuttalIndex = result.indexOf("Anticipated Defense");
  const comebackIndex = result.indexOf("TAP's Rebuttal");
  assert(causeIndex < confidenceIndex, "the main column (Broader Pattern) precedes the sidebar's Confidence note in the DOM");
  assert(causeIndex < rebuttalIndex, "Anticipated Defense should come after Broader Pattern");
  assert(rebuttalIndex < comebackIndex, "TAP's Rebuttal should come after Anticipated Defense");
});

test("prosecution with narrative_combined merges What happened and Status into one card, no separate Status heading", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "First part.",
    status: "Second part.", narrative_combined: true,
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(!result.includes('<div class="field-label">Status</div>'), "no separate Status card");
  assert.equal((result.match(/field-label">What happened</g) || []).length, 1, "exactly one What happened card");
  const whatHappenedStart = result.indexOf('<div class="field-label">What happened</div><div class="field-value">');
  const whatHappenedEnd = result.indexOf('<div class="field-label">Broader Pattern</div>');
  const whatHappenedHtml = result.slice(whatHappenedStart, whatHappenedEnd);
  assert(whatHappenedHtml.includes("<p>First part.</p>"), "incident_summary renders inside the merged card");
  assert(whatHappenedHtml.includes("<p>Second part.</p>"), "status renders inside the SAME merged card, right after incident_summary");
});

test("prosecution without narrative_combined keeps the original two-card layout (backward compatible)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "First part.", status: "Second part.",
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(result.includes('<div class="field-label">What happened</div><div class="field-value"><p>First part.</p></div>'));
  assert(result.includes('<div class="field-label">Status</div><div class="field-value"><p>Second part.</p></div>'));
});

test("prosecution puts Broader Pattern right after What happened (and Sources), merged or not (2026-11-15)", () => {
  const merged = buildDetailHtml({
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    cause: "The pattern.", narrative_combined: true,
  }, { kind: "prosecution" });
  const unmerged = buildDetailHtml({
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    cause: "The pattern.",
  }, { kind: "prosecution" });
  // Broader Pattern follows What happened (and Sources, when there is one -- its
  // label is a <summary>, so it is not in this list) in BOTH cases, so
  // assignCardsToColumns lands it at the top of the third column.
  for (const result of [merged, unmerged]) {
    const cards = [...result.matchAll(/<div class="field-label">([^<]+)<\/div>/g)].map(m => m[1]);
    assert.equal(cards[1], "Broader Pattern", `Broader Pattern should follow What happened, got: ${cards.join(", ")}`);
  }
});

test("prosecution narrative_combined with section_summaries.status renders no Status card; the status stays in What happened (2026-11-21)", () => {
  // Joe, 2026-11-21: the one-line Status card repeated text already in
  // What happened on merged entries, so it was dropped.
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "First part.",
    status: "Second part, the full status prose.", narrative_combined: true,
    section_summaries: { status: "Short current-status skim line." },
    cause: "The pattern.",
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(!result.includes('<div class="field-label">Status</div>'), "no Status card on a merged entry");
  assert(!result.includes("Short current-status skim line."), "the skim line is not shown anywhere");
  const whatHappenedStart = result.indexOf('<div class="field-label">What happened</div>');
  const whatHappenedHtml = result.slice(whatHappenedStart, result.indexOf('<div class="field-label">Broader Pattern</div>'));
  assert(whatHappenedHtml.includes("<p>Second part, the full status prose.</p>"), "full status text stays merged into What happened");
  const cards = [...result.matchAll(/<div class="field-label">([^<]+)<\/div>/g)].map(m => m[1]);
  assert.deepEqual(cards.slice(0, 4), ["What happened", "Broader Pattern", "Anticipated Defense", "TAP's Rebuttal"]);
});

test("prosecution never renders a Violation Type (in full) card (2026-11-21)", () => {
  // Joe, 2026-11-21: it only ever repeated the header's Violation/Concern Type line.
  for (const narrative_combined of [false, true]) {
    const result = buildDetailHtml({ offense_category: "Fraud", offense_category_raw: "18 USC 1001", incident_summary: "x", status: "y",
      narrative_combined }, { kind: "prosecution" });
    assert(!result.includes("Violation Type (in full)"), `no full-violation card (narrative_combined=${narrative_combined})`);
  }
});

test("prosecution narrative_combined without section_summaries.status renders no Status card at all (unchanged from before)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x",
    status: "y", narrative_combined: true,
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(!result.includes('<div class="field-label">Status</div>'), "no Status card without an authored skim line");
});

test("splitCauseReferences returns one plain segment when there are no references", () => {
  assert.deepEqual(splitCauseReferences("Plain text.", undefined), [{ text: "Plain text.", ref: null }]);
  assert.deepEqual(splitCauseReferences("Plain text.", []), [{ text: "Plain text.", ref: null }]);
});

test("splitCauseReferences splits out a matched phrase into its own segment", () => {
  const ref = { match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" };
  const segments = splitCauseReferences("Same structural cause as the Bondi-James entry: DOJ acted.", [ref]);
  assert.deepEqual(segments, [
    { text: "Same structural cause as ", ref: null },
    { text: "the Bondi-James entry", ref },
    { text: ": DOJ acted.", ref: null },
  ]);
});

test("splitCauseReferences drops a stale reference whose match text is no longer present", () => {
  const ref = { match: "wording that was since edited away", tracker: "prosecution", id: "some-id" };
  assert.deepEqual(splitCauseReferences("Current wording, unrelated.", [ref]), [{ text: "Current wording, unrelated.", ref: null }]);
});

test("splitCauseReferences ignores a reference missing match/tracker/id", () => {
  const text = "Mentions the Bondi-James entry here.";
  assert.deepEqual(splitCauseReferences(text, [{ tracker: "prosecution", id: "x" }]), [{ text, ref: null }]);
  assert.deepEqual(splitCauseReferences(text, [{ match: "the Bondi-James entry", id: "x" }]), [{ text, ref: null }]);
  assert.deepEqual(splitCauseReferences(text, [{ match: "the Bondi-James entry", tracker: "prosecution" }]), [{ text, ref: null }]);
});

test("splitCauseReferences keeps the earlier of two overlapping references and drops the later", () => {
  // "the Bondi-James entry" and "James entry" overlap (share "James entry") --
  // only the first-starting one should survive.
  const refA = { match: "the Bondi-James entry", tracker: "prosecution", id: "a" };
  const refB = { match: "James entry", tracker: "prosecution", id: "b" };
  const segments = splitCauseReferences("See the Bondi-James entry for details.", [refA, refB]);
  assert.deepEqual(segments, [
    { text: "See ", ref: null },
    { text: "the Bondi-James entry", ref: refA },
    { text: " for details.", ref: null },
  ]);
});

test("splitCauseReferences handles multiple non-overlapping references in order", () => {
  const refA = { match: "Vought's secret spend-plan footnotes", tracker: "govservices", id: "vought-thing" };
  const refB = { match: "Blanche's recusal failure", tracker: "prosecution", id: "blanche-recusal-irs-settlement-2026" };
  const segments = splitCauseReferences(
    "Consistent with patterns documented across other entries (Vought's secret spend-plan footnotes, Blanche's recusal failure on Trump-personal matters): a pattern.",
    [refA, refB]
  );
  assert.deepEqual(segments.filter(s => s.ref).map(s => s.ref.id), ["vought-thing", "blanche-recusal-irs-settlement-2026"]);
});

test("buildCauseFieldHtml renders a plain Broader Pattern field unchanged when there are no references", () => {
  const entry = { cause: "Structural incentive analysis goes here." };
  assert.equal(buildCauseFieldHtml(entry), "Structural incentive analysis goes here.");
});

test("buildCauseFieldHtml wraps a referenced phrase in a related-entry-link anchor pointing at the right tracker/id", () => {
  const entry = {
    cause: "Same structural cause as the Bondi-James entry: DOJ acted.",
    cause_references: [{ match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" }],
  };
  const result = buildCauseFieldHtml(entry);
  assert.equal(
    result,
    'Same structural cause as <a href="#" class="related-entry-link cause-reference-link" data-tracker="prosecution" data-id="bondi-james-thing">the Bondi-James entry</a>: DOJ acted.'
  );
});

test("buildCauseFieldHtml still strips process labels before linking", () => {
  const entry = {
    cause: "Added 2026-09-10 (round-4 backlog cluster c0309): same pattern as the Bondi-James entry.",
    cause_references: [{ match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" }],
  };
  const result = buildCauseFieldHtml(entry);
  assert(!result.includes("round-4"), "process label should be stripped before the reference split runs");
  assert(result.includes('data-id="bondi-james-thing"'), "reference should still be found and linked after stripping");
});

test("buildCauseFieldHtml highlights a search term inside a linked phrase without breaking the anchor", () => {
  const entry = {
    cause: "See the Bondi-James entry for details.",
    cause_references: [{ match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" }],
  };
  const result = buildCauseFieldHtml(entry, "Bondi", false);
  assert(result.includes('<a href="#" class="related-entry-link cause-reference-link" data-tracker="prosecution" data-id="bondi-james-thing">the <mark class="hl">Bondi</mark>-James entry</a>'));
});

test("buildCauseFieldHtml drops a stale reference and renders the rest as plain text", () => {
  const entry = {
    cause: "The wording has since changed.",
    cause_references: [{ match: "old wording that is gone", tracker: "prosecution", id: "whatever" }],
  };
  assert.equal(buildCauseFieldHtml(entry), "The wording has since changed.");
});

test("buildDetailHtml renders a Broader Pattern reference link end to end for the prosecution/CLA kind", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Under investigation.",
    cause: "Same structural cause as the Bondi-James entry.",
    cause_references: [{ match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" }],
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(result.includes('<div class="field-label">Broader Pattern</div><div class="field-value">Same structural cause as <a href="#" class="related-entry-link cause-reference-link" data-tracker="prosecution" data-id="bondi-james-thing">the Bondi-James entry</a>.</div>'));
});

test("prosecution Status field renders as a single paragraph when there are no Update markers", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Under investigation by DOJ.",
    confidence_note: "Strong evidence.",
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  assert(
    result.includes('<div class="field-label">Status</div><div class="field-value"><p>Under investigation by DOJ.</p></div>'),
    "status with no Update marker should render as one <p> inside field-value"
  );
});

test("prosecution Status field splits into separate paragraphs at each Update marker", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Initial finding here. Update 2026-07-26: first update text. Update 2026-08-02 (real correction): second update text.",
    confidence_note: "Strong evidence.",
    timeline: { status: tl("Initial finding here.", upd("Update 2026-07-26: first update text.", "2026-07-26"), upd("Update 2026-08-02 (real correction): second update text.", "2026-08-02")) },
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  const statusStart = result.indexOf('<div class="field-label">Status</div><div class="field-value">');
  // Confidence note is a collapsible <summary> for prosecution/CLA (2026-09-22),
  // not a plain <div class="field-label">, so the boundary marker matches that.
  const statusEnd = result.indexOf('<summary class="field-label">Confidence note</summary>');
  const statusHtml = result.slice(statusStart, statusEnd);
  assert(statusEnd !== -1, "Confidence note boundary marker should be found");

  assert.equal((statusHtml.match(/<p>/g) || []).length, 3, "should split into 3 paragraphs, one per Update marker plus the lead-in text");
  assert(statusHtml.includes("<p>Initial finding here.</p>"), "lead-in text before the first marker should be its own paragraph");
  assert(statusHtml.includes("<p>First update text.</p>"), "each Update marker should start its own paragraph");
  assert(statusHtml.includes("<p>Second update text.</p>"), "an annotated Update marker should also start its own paragraph");
  assert(statusHtml.indexOf("Second update text") < statusHtml.indexOf("First update text"), "newest update first");
  assert(statusHtml.includes("Updates, newest first"));
  assert(!statusHtml.includes("2026-07-26") && !statusHtml.includes("2026-08-02"), "no TAP-recorded dates shown");
  assert(!statusHtml.includes("real correction"), "marker annotations are not shown");
});

test("tracker (Reporting) highlights the search term in the body", () => {
  const entry = {
    what_happened: "The EPA announced new rules today.",
    source_name: "Example Substack",
    source_url: "https://example.com/post",
  };
  const cfg = { kind: "tracker" };
  const result = buildDetailHtml(entry, cfg, "EPA", false);

  assert(
    result.includes('<mark class="hl">EPA</mark>'),
    "should wrap the matched term in the body text with a <mark> highlight"
  );
});

test("tracker (Reporting) highlights the search term inside the source name", () => {
  const entry = {
    what_happened: "Some unrelated announcement.",
    source_name: "Civil Rights Group Sues Over New Policy",
    source_url: "https://example.com/post",
  };
  const cfg = { kind: "tracker" };
  const result = buildDetailHtml(entry, cfg, "civil rights", false);

  assert(
    result.includes('<mark class="hl">Civil</mark> <mark class="hl">Rights</mark>'),
    "should wrap the matched term in the source name with a <mark> highlight"
  );
});

test("tracker (Reporting) with no active search term leaves body unhighlighted but escaped", () => {
  const entry = {
    what_happened: "Rules & <regulations> changed.",
    source_name: "",
  };
  const cfg = { kind: "tracker" };
  const result = buildDetailHtml(entry, cfg, "", false);

  assert(!result.includes('<mark class="hl">'), "should not highlight anything when no term is active");
  assert(result.includes("Rules &amp; &lt;regulations&gt; changed."), "should still HTML-escape the raw body text");
});

test("deregulation shows last verified date and a request-update button", () => {
  const entry = {
    id: "some-rule-id",
    rule_name: "Some Rule",
    last_verified: "2026-08-01",
    primary_proponent: {},
    estimated_health_impact: {},
  };
  const cfg = { kind: "deregulation", idField: "id", titleField: "rule_name" };
  const result = buildDetailHtml(entry, cfg);

  assert(result.includes('<span class="field-value">Last updated and verified 2026-08-01</span>'), "should show the last_verified date");
  assert(result.includes('class="suggest-submit-btn request-update-btn"'), "should include the request-update button");
  assert(result.includes('data-tracker="deregulation"'), "button should carry the tracker key");
  assert(result.includes('data-entry-id="some-rule-id"'), "button should carry the entry id");
  assert(result.includes('data-entry-title="Some Rule"'), "button should carry the entry title");
  assert(result.includes('data-last-verified="2026-08-01"'), "button should carry the current last_verified date, so the click-time lock can detect a later recheck");
});

test("prosecution falls back to a placeholder when last_verified is missing", () => {
  const entry = {
    id: "some-official-id",
    official: "Some Official, Some Title",
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Under investigation.",
    confidence_note: "Strong evidence.",
  };
  const cfg = { kind: "prosecution", idField: "id", titleField: "official" };
  const result = buildDetailHtml(entry, cfg);

  assert(result.includes('<span class="field-value">Last updated and verified not yet recorded</span>'), "should show the fallback text when last_verified is absent");
  assert(result.includes('data-last-verified=""'), "should carry an empty data-last-verified when the entry has no last_verified value");
});

test("govservices request-update button carries the correct tracker and entry id", () => {
  const entry = {
    id: "some-action-id",
    title: "Some Action",
    institution: "Some Agency",
    last_verified: "2026-07-15",
    estimated_impact: {},
  };
  const cfg = { kind: "govservices", idField: "id", titleField: "title" };
  const result = buildDetailHtml(entry, cfg);

  assert(result.includes('<span class="field-value">Last updated and verified 2026-07-15</span>'), "should show the last_verified date");
  assert(result.includes('data-tracker="govservices"'), "button should carry the govservices tracker key");
  assert(result.includes('data-entry-id="some-action-id"'), "button should carry the entry id");
});

test("prosecution What happened renders as a single paragraph when there are no Update markers", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "False statements on federal forms.",
    status: "Under investigation.",
    confidence_note: "Strong evidence.",
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  assert(
    result.includes('<div class="field-label">What happened</div><div class="field-value"><p>False statements on federal forms.</p></div>'),
    "incident_summary with no Update marker should render as one <p> inside field-value"
  );
});

test("prosecution What happened splits into separate paragraphs at each Update marker", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Initial account here. Update 2026-07-26: additional detail surfaced.",
    status: "Under investigation.",
    confidence_note: "Strong evidence.",
    timeline: { incident_summary: tl("Initial account here.", upd("Update 2026-07-26: additional detail surfaced.", "2026-07-26")) },
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  const start = result.indexOf('<div class="field-label">What happened</div><div class="field-value">');
  const end = result.indexOf('<div class="field-label">Status</div>');
  const html = result.slice(start, end);

  assert.equal((html.match(/<p>/g) || []).length, 2, "should split into 2 paragraphs, one per Update marker plus the lead-in text");
  assert(html.includes("<p>Initial account here.</p>"), "lead-in text before the marker should be its own paragraph");
  assert(html.includes("<p>Additional detail surfaced.</p>"), "the Update marker should start its own paragraph");
  assert(html.includes('<p class="update-timeline-label">Update</p>'));
  assert(!html.includes("2026-07-26"), "the date TAP recorded the update is bookkeeping and never shown");
});

test("govservices What changed renders as a single paragraph when there are no Update markers", () => {
  const entry = {
    institution: "Some Agency",
    what_changed: "Reduced staffing by 30%.",
    estimated_impact: {},
    confidence_note: "Moderately confident.",
  };
  const cfg = { kind: "govservices" };
  const result = buildDetailHtml(entry, cfg);

  assert(
    result.includes('<div class="field-label">What happened</div><div class="field-value"><p>Reduced staffing by 30%.</p></div>'),
    "what_changed with no Update marker should render as one <p> inside field-value"
  );
});

test("govservices What changed splits into separate paragraphs at each Update marker", () => {
  const entry = {
    institution: "Some Agency",
    what_changed: "Initial cuts announced. Update 2026-08-02: further reductions confirmed.",
    estimated_impact: {},
    confidence_note: "Moderately confident.",
    timeline: { what_changed: tl("Initial cuts announced.", upd("Update 2026-08-02: further reductions confirmed.", "2026-08-02")) },
  };
  const cfg = { kind: "govservices" };
  const result = buildDetailHtml(entry, cfg);

  const start = result.indexOf('<div class="field-label">What happened</div><div class="field-value">');
  const end = result.indexOf('<div class="field-label">Estimated impact</div>');
  const html = result.slice(start, end);

  assert.equal((html.match(/<p>/g) || []).length, 2, "should split into 2 paragraphs, one per Update marker plus the lead-in text");
  assert(html.includes("<p>Initial cuts announced.</p>"), "lead-in text before the marker should be its own paragraph");
  assert(html.includes("<p>Further reductions confirmed.</p>"), "the Update marker should start its own paragraph");
  assert(html.includes('<p class="update-timeline-label">Update</p>'));
  assert(!html.includes("2026-08-02"), "the date TAP recorded the update is bookkeeping and never shown");
});

test("deregulation What happened renders as a single paragraph when there are no Update markers", () => {
  const entry = {
    what_changed: "Agency repealed the rule.",
    estimated_health_impact: {},
    confidence_note: "High confidence.",
    primary_proponent: {},
  };
  const cfg = { kind: "deregulation" };
  const result = buildDetailHtml(entry, cfg);

  assert(
    result.includes('<div class="field-label">What happened</div><div class="field-value"><p>Agency repealed the rule.</p></div>'),
    "what_changed with no Update marker should render as one <p> inside field-value"
  );
});

test("deregulation What happened splits into separate paragraphs at each Update marker", () => {
  const entry = {
    what_changed: "Rule repealed outright. Update 2026-08-02: a challenge was filed.",
    estimated_health_impact: {},
    confidence_note: "High confidence.",
    primary_proponent: {},
    timeline: { what_changed: tl("Rule repealed outright.", upd("Update 2026-08-02: a challenge was filed.", "2026-08-02")) },
  };
  const cfg = { kind: "deregulation" };
  const result = buildDetailHtml(entry, cfg);

  const start = result.indexOf('<div class="field-label">What happened</div><div class="field-value">');
  const end = result.indexOf('<div class="field-label">Primary proponent</div>');
  const html = result.slice(start, end);

  assert.equal((html.match(/<p>/g) || []).length, 2, "should split into 2 paragraphs, one per Update marker plus the lead-in text");
  assert(html.includes("<p>Rule repealed outright.</p>"), "lead-in text before the marker should be its own paragraph");
  assert(html.includes("<p>A challenge was filed.</p>"), "the Update marker should start its own paragraph");
  assert(html.includes('<p class="update-timeline-label">Update</p>'));
  assert(!html.includes("2026-08-02"), "the date TAP recorded the update is bookkeeping and never shown");
});

test("prosecution Confidence note splits its base text from a separate Updates section, with no date shown", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Under investigation.",
    confidence_note: "Initially sourced to one outlet. Update 2026-08-02: a second outlet corroborated.",
    timeline: { confidence_note: tl("Initially sourced to one outlet.", upd("Update 2026-08-02: a second outlet corroborated.", "2026-08-02")) },
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  // Collapsible <summary> for prosecution/CLA (2026-09-22), not a plain
  // <div class="field-label">, and the skim-line (none here, no
  // section_summaries.confidence_note on this test entry) would otherwise sit
  // between the label and the box -- see buildConfidenceNoteHtml's comment.
  const confidenceStart = result.indexOf('<summary class="field-label">Confidence note</summary><div class="confidence-box">');
  const updatesStart = result.indexOf('<div class="field-label">Update</div>');
  const causeStart = result.indexOf('<div class="field-label">Broader Pattern</div>');

  assert(confidenceStart !== -1 && updatesStart !== -1 && causeStart !== -1, "all three sections should be present");
  assert(causeStart < confidenceStart && confidenceStart < updatesStart, "main column (Broader Pattern) precedes the sidebar's Confidence note, which precedes its Updates");

  const confidenceHtml = result.slice(confidenceStart, updatesStart);
  assert(confidenceHtml.includes("<p>Initially sourced to one outlet.</p>"), "the base text before the marker stays in the Confidence note box");
  assert(!confidenceHtml.includes("2026-08-02"), "the dated update should not remain in the Confidence note box");

  const updatesHtml = result.slice(updatesStart);
  assert(!updatesHtml.includes("update-date"), "no date heading (TAP-recorded dates are bookkeeping)");
  assert(!updatesHtml.includes("2026-08-02"), "the update's recording date is not shown anywhere");
  assert(updatesHtml.includes("<p>A second outlet corroborated.</p>"), "the update's own text renders without its marker");
});

test("prosecution Confidence note is a closed-by-default <details>/<summary> toggle, base note and Updates both inside it", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    confidence_note: "Initially sourced to one outlet. Update 2026-08-02: a second outlet corroborated.",
    timeline: { confidence_note: tl("Initially sourced to one outlet.", upd("Update 2026-08-02: a second outlet corroborated.", "2026-08-02")) },
  };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('<details class="field-toggle"><summary class="field-label">Confidence note</summary>'), "should open a closed-by-default details/summary toggle");
  assert(!html.includes('<details class="field-toggle" open'), "must not default to open");
  const detailsStart = html.indexOf('<details class="field-toggle"><summary class="field-label">Confidence note</summary>');
  const detailsEnd = html.indexOf("</details>", detailsStart);
  const insideToggle = html.slice(detailsStart, detailsEnd);
  assert(insideToggle.includes("Initially sourced to one outlet."), "base note text should be inside the toggle");
  assert(insideToggle.includes('<div class="field-label">Update</div>'), "the Updates section should be inside the same toggle, not a separate one");
  assert(insideToggle.includes("A second outlet corroborated"), "the update text itself should be inside the toggle");
});

test("prosecution Confidence note's skim-line summary stays visible outside the toggle, under the label (2026-09-22)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    confidence_note: "Full prose goes here.",
    section_summaries: { confidence_note: "Short skim condensation." },
  };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  const summaryLineIdx = html.indexOf('<p class="field-summary" data-fact="section_summaries/confidence_note">Short skim condensation.</p>');
  const detailsIdx = html.indexOf('<details class="field-toggle">');
  const detailsEndIdx = html.indexOf('</details>', detailsIdx);
  assert(summaryLineIdx !== -1, "skim-line summary should render");
  assert(summaryLineIdx > detailsEndIdx, "skim-line summary should render after (outside) the toggle, under its label");
  const detailsHtml = html.slice(detailsIdx, detailsEndIdx);
  assert(!detailsHtml.includes("Short skim condensation."), "the skim-line should not be duplicated inside the toggle");
});

test("prosecution Confidence note's toggle summary shows no as-of date even when last_verified is set (bookkeeping, 2026-09-29)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    confidence_note: "Some note.", last_verified: "2026-09-20",
  };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('<summary class="field-label">Confidence note</summary>'));
  assert(!html.includes("as of 2026-09-20") && !html.includes("field-asof"), "no as-of review date next to the label");
});

test("deregulation and government-services Confidence note and Sources are collapsible; Sources open by default (2026-11-15)", () => {
  for (const kind of ["deregulation", "govservices"]) {
    const entry = {
      what_changed: "x", incident_summary: "x", status: "y", confidence_note: "Some note.",
      sources: [{ name: "Src One", url: "https://example.com/1" }],
    };
    const html = buildDetailHtml(entry, { kind });
    assert(html.includes('<details class="field-toggle"><summary class="field-label">Confidence note</summary>'), `${kind} Confidence note should be a collapsible toggle`);
    assert(html.includes('<details class="field-toggle" open><summary class="field-label">Sources</summary><ul class="exhibit-list">'), `${kind} Sources should be a collapsible toggle, open by default`);
    assert(!html.includes('<details class="field-toggle" open><summary class="field-label">Confidence note</summary>'), `${kind} Confidence note must stay closed by default`);
    assert(html.indexOf(">Sources</summary>") < html.indexOf(">Status</div>"), `${kind} Sources comes right after What happened, before Status`);
  }
});

test("prosecution Sources card is an open-by-default <details>/<summary> toggle, second after What happened (2026-11-15)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    evidence: [{ type: "news_report", description: "x", source_url: "https://example.com/a", maps_to_element: "e1" }],
  };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('<details class="field-toggle" open><summary class="field-label">Sources</summary><ul class="exhibit-list">'));
  assert(!html.includes('<details class="field-toggle" open><summary class="field-label">Confidence note</summary>'), "Confidence note stays closed");
  const what = html.indexOf(">What happened</div>"), src = html.indexOf(">Sources</summary>"), status = html.indexOf(">Status</div>");
  assert(what < src && src < status, "Sources sits between What happened and Status");
});

test("prosecution Confidence note renders no Updates section when it has no Update/Added markers", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "Summary.",
    status: "Under investigation.",
    confidence_note: "Single outlet, no dispute.",
  };
  const cfg = { kind: "prosecution" };
  const result = buildDetailHtml(entry, cfg);

  assert(!result.includes('class="confidence-box updates-box"'), "no updates box should render when there's nothing to put in it");
  assert(!result.includes('class="update-date"'), "no update heading should render when there's nothing to put in it");
  assert(result.includes("<p>Single outlet, no dispute.</p>"), "the whole note stays in the Confidence note box");
});

test("govservices Confidence note splits into separate paragraphs at each Update marker", () => {
  const entry = {
    institution: "Some Agency",
    what_changed: "Reduced staffing.",
    estimated_impact: {},
    confidence_note: "Initially sourced to one outlet. Update 2026-08-02: a second outlet corroborated.",
    timeline: { confidence_note: tl("Initially sourced to one outlet.", upd("Update 2026-08-02: a second outlet corroborated.", "2026-08-02")) },
  };
  const cfg = { kind: "govservices" };
  const result = buildDetailHtml(entry, cfg);

  // Collapsible since 2026-09-23 (matching CLA) -- <details>/<summary>
  // wraps the field-label instead of a plain div.
  const start = result.indexOf('<details class="field-toggle"><summary class="field-label">Confidence note</summary><div class="confidence-box">');
  // Sources moved out of the way in the 2026-09-19 three-column split: it
  // now sits in .entry-aside, *before* the Confidence note's .entry-note
  // column, so the note runs until the update-request row that follows
  // the columns.
  const end = result.indexOf('<div class="update-request-row">');
  const html = result.slice(start, end);

  assert.equal((html.match(/<p>/g) || []).length, 2, "should split into 2 paragraphs, one per Update marker plus the lead-in text");
  assert(html.includes("<p>Initially sourced to one outlet.</p>"), "lead-in text before the marker should be its own paragraph");
  assert(html.includes("<p>A second outlet corroborated.</p>"), "the Update marker should start its own paragraph");
});

test("deregulation Confidence note splits into separate paragraphs at each Update marker", () => {
  const entry = {
    what_changed: "Rule repealed outright.",
    estimated_health_impact: {},
    primary_proponent: {},
    confidence_note: "Initially sourced to one outlet. Update 2026-08-02: a second outlet corroborated.",
    timeline: { confidence_note: tl("Initially sourced to one outlet.", upd("Update 2026-08-02: a second outlet corroborated.", "2026-08-02")) },
  };
  const cfg = { kind: "deregulation" };
  const result = buildDetailHtml(entry, cfg);

  // Collapsible since 2026-09-23 (matching CLA) -- <details>/<summary>
  // wraps the field-label instead of a plain div.
  const start = result.indexOf('<details class="field-toggle"><summary class="field-label">Confidence note</summary><div class="confidence-box">');
  // Sources moved out of the way in the 2026-09-19 three-column split: it
  // now sits in .entry-aside, *before* the Confidence note's .entry-note
  // column, so the note runs until the update-request row that follows
  // the columns.
  const end = result.indexOf('<div class="update-request-row">');
  const html = result.slice(start, end);

  assert.equal((html.match(/<p>/g) || []).length, 2, "should split into 2 paragraphs, one per Update marker plus the lead-in text");
  assert(html.includes("<p>Initially sourced to one outlet.</p>"), "lead-in text before the marker should be its own paragraph");
  assert(html.includes("<p>A second outlet corroborated.</p>"), "the Update marker should start its own paragraph");
});

// ---- Even card distribution across columns (2026-09-19) --------------
// Expanded curated-tracker entries render as .entry-cols holding three
// generic .entry-col containers. The markup puts EVERY card into the first
// one, in reading order; a script (distributeEntryCards) then measures the
// cards and moves each into whichever visible column is currently
// shortest. assignCardsToColumns is the pure "which column" decision,
// tested here in isolation; the DOM moving itself is checked in-browser.
const assignCardsToColumns = (0, eval)(`${extractFunction(source, "assign-cards-to-columns")}\nassignCardsToColumns;`);

test("assignCardsToColumns puts everything in column 0 when there is one column", () => {
  assert.deepEqual(assignCardsToColumns([100, 50, 80], 1, 10), [0, 0, 0]);
});

test("assignCardsToColumns spreads equal cards left to right across the columns", () => {
  assert.deepEqual(assignCardsToColumns([50, 50, 50], 3, 0), [0, 1, 2]);
  assert.deepEqual(assignCardsToColumns([50, 50, 50, 50], 3, 0), [0, 1, 2, 0]);
});

test("assignCardsToColumns sends each card to the currently shortest column", () => {
  // One tall card in column 0; the four short ones all fit under column 1's
  // running total before it catches up (30, 60, 90, then 120 > 100).
  assert.deepEqual(assignCardsToColumns([100, 30, 30, 30, 30], 2, 0), [0, 1, 1, 1, 1]);
});

test("assignCardsToColumns breaks ties toward the leftmost column", () => {
  assert.deepEqual(assignCardsToColumns([50, 50], 3, 0), [0, 1]);
});

test("assignCardsToColumns counts the gap between stacked cards", () => {
  // Column 1 is at 85, then 85+20+10 = 115 after its second card, so the
  // last card belongs in column 0 (100). With no gap it would be 95 and
  // column 1 would win again -- this pins that the gap is included.
  assert.deepEqual(assignCardsToColumns([100, 85, 10, 10], 2, 20), [0, 1, 1, 0]);
  assert.deepEqual(assignCardsToColumns([100, 85, 10, 10], 2, 0), [0, 1, 1, 1]);
});

test("assignCardsToColumns handles no cards and a nonsense column count", () => {
  assert.deepEqual(assignCardsToColumns([], 3, 10), []);
  assert.deepEqual(assignCardsToColumns([10, 20], 0, 10), [0, 0]);
});

const layoutEntries = {
  deregulation: {
    cfg: { kind: "deregulation" },
    entry: {
      what_changed: "Agency repealed the rule.",
      status: "Ongoing.",
      estimated_health_impact: { summary: "Costs rise.", caveat: "Modeled.", figures: [{ metric: "m", value: "1", source: "s" }] },
      confidence_note: "High confidence.",
      pull_quote: "A striking quote.",
      primary_proponent: { name: "John Doe", role: "Administrator", note: "" },
      sources: [{ name: "Src One", url: "https://example.com/1" }],
    },
    // Labels in the order a reader meets them: narrative cards (What
    // happened, Status, Estimated impact, Caveat), then data cards, then
    // the Confidence note, then the pull-quote. Status card and the
    // collapsible Sources/Confidence note treatment added 2026-09-23,
    // matching prosecution/CLA's own pattern.
    // Sources moved to second, right after What happened (2026-11-15).
    order: [">What happened</div>", ">Sources</summary>", ">Status</div>", ">Estimated impact</div>", ">Primary proponent</div>", ">Key figures</div>", "<!--figures:1-->", ">Confidence note</summary>", ">Caveat on the impact</div>", "entry-aside-quote"],
  },
  govservices: {
    cfg: { kind: "govservices" },
    entry: {
      institution: "Some Agency",
      what_changed: "Reduced staffing by 30%.",
      status: "Ongoing.",
      estimated_impact: { summary: "Delays.", caveat: "Estimate.", figures: [{ metric: "m", value: "1", source: "s" }] },
      confidence_note: "Moderately confident.",
      pull_quote: "A striking quote.",
      primary_proponent: { name: "Jane Smith", role: "Secretary", note: "" },
      sources: [{ name: "Src One", url: "https://example.com/1" }],
    },
    // Sources moved to second, right after What happened (2026-11-15).
    order: [">What happened</div>", ">Sources</summary>", ">Status</div>", ">Estimated impact</div>", ">Institution</div>", ">Primary proponent</div>", ">Key figures</div>", "<!--figures:1-->", ">Confidence note</summary>", ">Caveat on the impact</div>", "entry-aside-quote"],
  },
  prosecution: {
    cfg: { kind: "prosecution" },
    entry: {
      offense_category: "Fraud",
      status_category: "Investigation",
      offense_category_raw: "18 USC 1001",
      incident_summary: "Summary.",
      status: "Under investigation.",
      confidence_note: "Strong evidence.",
      pull_quote: "A striking quote.",
      cause: "Pattern.",
      rebuttal_anticipated: "Defense.",
      comeback: "Rebuttal.",
    },
    // Confidence note is a collapsible <summary> for prosecution/CLA (2026-09-22), not a plain <div>.
    order: [">What happened</div>", ">Broader Pattern</div>", ">Anticipated Defense</div>", ">TAP's Rebuttal</div>", ">Status</div>", ">Violation/Concern Type</div>", ">Status Stage</div>", ">Confidence note</summary>", "entry-aside-quote"],
  },
};

for (const [kind, { cfg, entry, order }] of Object.entries(layoutEntries)) {
  test(`${kind} renders .entry-cols as three generic columns with every card in the first`, () => {
    const result = buildDetailHtml(entry, cfg);
    assert(result.startsWith('<div class="entry-cols"><div class="entry-col">'), "entry-cols should open onto the first entry-col");
    assert(result.includes('</div><div class="entry-col"></div><div class="entry-col"></div></div>'), "columns 2 and 3 start empty; the script fills them once the card is open");
    assert.equal((result.match(/<div class="entry-col">/g) || []).length, 3, "exactly three columns");
  });

  test(`${kind} no longer emits the old fixed-role column classes`, () => {
    const result = buildDetailHtml(entry, cfg);
    assert(!result.includes('class="entry-main"'), "entry-main column is gone");
    assert(!result.includes('class="entry-aside"'), "entry-aside column is gone");
    assert(!result.includes('class="entry-note"'), "entry-note column is gone");
  });

  test(`${kind} keeps its cards in reading order (narrative, data cards, Confidence note, quote last)`, () => {
    const result = buildDetailHtml(entry, cfg);
    let last = -1;
    for (const marker of order) {
      const at = result.indexOf(marker);
      assert(at !== -1, `card marker missing: ${marker}`);
      assert(at > last, `${marker} should come after the previous card in reading order`);
      last = at;
    }
  });
}

test("an entry with no pull_quote renders no quote element anywhere", () => {
  const { cfg, entry } = layoutEntries.govservices;
  const { pull_quote, ...withoutQuote } = entry;
  assert(!buildDetailHtml(withoutQuote, cfg).includes("entry-aside-quote"), "no quote markup when pull_quote is unset");
});

// ---- Bold confidence ratings (2026-09-19) -----------------------------
// Confidence notes often carry several ratings ("HIGH confidence on X...
// MODERATE confidence on Y"). buildConfidenceNoteHtml wraps each rating in
// ** markers before the text goes through the site's existing **bold**
// handling. House style (checked against all 769 published notes): the
// rating is UPPERCASE ("HIGH", "MODERATE-HIGH", "VERY HIGH", ...), so
// that's the rule; only sentence-initial "High confidence"-style text is
// also caught. Lowercase prose ("with high confidence until verified") is
// deliberately left alone -- it isn't a rating label.
const boldConfidenceRatings = (0, eval)(`${extractFunction(source, "bold-confidence-ratings")}\nboldConfidenceRatings;`);

test("boldConfidenceRatings bolds a single uppercase rating", () => {
  assert.equal(boldConfidenceRatings("HIGH confidence on the orders."), "**HIGH** confidence on the orders.");
});

test("boldConfidenceRatings bolds every rating when a note has several", () => {
  assert.equal(
    boldConfidenceRatings("HIGH confidence on the orders. MODERATE confidence on the cost. LOW confidence on intent."),
    "**HIGH** confidence on the orders. **MODERATE** confidence on the cost. **LOW** confidence on intent."
  );
});

test("boldConfidenceRatings keeps combined ratings together as one span", () => {
  assert.equal(boldConfidenceRatings("MODERATE-HIGH confidence on X"), "**MODERATE-HIGH** confidence on X");
  assert.equal(boldConfidenceRatings("LOW-MODERATE confidence on X"), "**LOW-MODERATE** confidence on X");
  assert.equal(boldConfidenceRatings("MODERATE-LOW confidence on X"), "**MODERATE-LOW** confidence on X");
  assert.equal(boldConfidenceRatings("MODERATE/HIGH confidence on X"), "**MODERATE/HIGH** confidence on X");
  assert.equal(boldConfidenceRatings("VERY HIGH confidence -- this is"), "**VERY HIGH** confidence -- this is");
});

test("boldConfidenceRatings bolds only the rating in attributive and qualified forms", () => {
  assert.equal(boldConfidenceRatings("the entry's HIGH-confidence sourcing"), "the entry's **HIGH**-confidence sourcing");
  assert.equal(boldConfidenceRatings("MODERATE/contested confidence on X"), "**MODERATE**/contested confidence on X");
  assert.equal(boldConfidenceRatings("raised from MODERATE-to-HIGH confidence"), "raised from **MODERATE**-to-**HIGH** confidence");
});

test("boldConfidenceRatings bolds ratings that aren't followed by the word confidence", () => {
  assert.equal(boldConfidenceRatings("flagged MODERATE pending a primary source"), "flagged **MODERATE** pending a primary source");
  assert.equal(boldConfidenceRatings("MODERATE rather than HIGH confidence"), "**MODERATE** rather than **HIGH** confidence");
});

test("boldConfidenceRatings catches a sentence-initial capitalized rating followed by confidence", () => {
  assert.equal(boldConfidenceRatings("High confidence throughout."), "**High** confidence throughout.");
  assert.equal(boldConfidenceRatings("Moderate confidence on downstream impact."), "**Moderate** confidence on downstream impact.");
});

test("boldConfidenceRatings leaves lowercase prose and non-rating words alone", () => {
  const untouched = [
    "cannot name a specific individual with high confidence until verified",
    "supports moderate-high rather than low confidence",
    "High stakes for rural hospitals",
    "Low-income families are affected",
    "HIGHLY corroborated; LOWER estimate; MODERATED tone",
  ];
  for (const text of untouched) assert.equal(boldConfidenceRatings(text), text, `should not change: ${text}`);
});

test("boldConfidenceRatings does not touch text already inside a ** span, and is idempotent", () => {
  assert.equal(
    boldConfidenceRatings("**HIGH confidence** on X. MODERATE confidence on Y."),
    "**HIGH confidence** on X. **MODERATE** confidence on Y."
  );
  const once = boldConfidenceRatings("HIGH confidence on X. MODERATE-HIGH confidence on Y.");
  assert.equal(boldConfidenceRatings(once), once, "a second pass must not double-bold");
});

test("boldConfidenceRatings returns an empty string for missing text", () => {
  assert.equal(boldConfidenceRatings(""), "");
  assert.equal(boldConfidenceRatings(undefined), "");
  assert.equal(boldConfidenceRatings(null), "");
});

const ratingNote = "HIGH confidence on the order. MODERATE-HIGH confidence on the cost. Update 2026-08-02: LOW confidence on intent.";
for (const [kind, extra] of [
  ["deregulation", { what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [] }],
  ["govservices", { institution: "I", what_changed: "x", estimated_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [] }],
  ["prosecution", { offense_category: "Fraud", status_category: "Investigation", incident_summary: "s", status: "t" }],
]) {
  test(`${kind} Confidence note bolds ratings in the main text and in the dated updates`, () => {
    const result = buildDetailHtml({ ...extra, confidence_note: ratingNote, timeline: { confidence_note: tl("HIGH confidence on the order. MODERATE-HIGH confidence on the cost.", upd("Update 2026-08-02: LOW confidence on intent.", "2026-08-02")) } }, { kind });
    assert(result.includes("<strong>HIGH</strong> confidence on the order"), "main-text rating should be bold");
    assert(result.includes("<strong>MODERATE-HIGH</strong> confidence on the cost"), "combined rating should be one bold span");
    assert(result.includes("<strong>LOW</strong> confidence on intent"), "a rating inside a dated update should be bold too");
  });
}

test("the one-line Confidence summary is left as it was (already fully bold), not run through rating-bolding", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "HIGH confidence on X.",
    section_summaries: { what_changed: "a", estimated_impact: "b", confidence_note: "HIGH overall." },
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" });
  assert(result.includes('<p class="field-summary" data-fact="section_summaries/confidence_note">HIGH overall.</p>'), "summary line should not gain a nested <strong>");
});

test("a search term that matches a bolded rating still highlights inside the bold", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "HIGH confidence on X.",
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" }, "high", false);
  assert(result.includes('<strong><mark class="hl">HIGH</mark></strong>'), "search mark should nest cleanly inside the rating's bold");
});

test("a Confidence note with no ratings renders unchanged", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "Sourced to two outlets; no dispute identified.",
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" });
  assert(result.includes("<p>Sourced to two outlets; no dispute identified.</p>"), "text without a rating passes through untouched");
});

// ---- Bold the leading sourcing-quality phrase (2026-09-19) ------------
// ~140 notes (mostly Deregulation and Government Service) open with a
// sourcing-quality phrase ("Strong sourcing on...", "Very strong...",
// "Well-corroborated across...") instead of a HIGH/MODERATE rating. Those
// describe how solid the entry's SOURCES are, not a per-claim confidence,
// so they are bolded for visual consistency but never rewritten into a
// rating. Only at the very start of the base text; only the quality words
// themselves (not the noun after them), matching how ratings are bolded.
const boldLeadingSourcingQuality = (0, eval)(`${extractFunction(source, "bold-leading-sourcing-quality")}\nboldLeadingSourcingQuality;`);

test("boldLeadingSourcingQuality bolds the leading quality words, not the noun after them", () => {
  const cases = [
    ["Strong sourcing on the waiver.", "**Strong** sourcing on the waiver."],
    ["Very strong sourcing: court filings are primary.", "**Very strong** sourcing: court filings are primary."],
    ["Exceptionally strong sourcing across outlets.", "**Exceptionally strong** sourcing across outlets."],
    ["Unusually strong entry, similar to X.", "**Unusually strong** entry, similar to X."],
    ["Extremely well-documented from many angles.", "**Extremely well-documented** from many angles."],
    ["Well-corroborated across multiple outlets.", "**Well-corroborated** across multiple outlets."],
    ["Well documented across specialist outlets.", "**Well documented** across specialist outlets."],
    ["Solid on the facts of the action.", "**Solid** on the facts of the action."],
    ["Strong, multi-source documentation.", "**Strong**, multi-source documentation."],
    ["Strongly sourced: a primary-source coalition.", "**Strongly sourced**: a primary-source coalition."],
    ["Extensively corroborated by independent outlets.", "**Extensively corroborated** by independent outlets."],
    ["Very strongly sourced across outlets.", "**Very strongly sourced** across outlets."],
  ];
  for (const [input, expected] of cases) assert.equal(boldLeadingSourcingQuality(input), expected, input);
});

test("boldLeadingSourcingQuality only acts at the very start of the text", () => {
  const untouched = [
    "The sourcing here is strong and solid.",
    "Sourced primarily to one outlet; strong on the facts.",
    "Corroborated across multiple independent outlets.",
    "This is legislation, not a rule.",
    "Strongly worded criticism from the opposition.",
    "Extensively reported on by the trade press.",
    "The claim is strongly sourced and extensively corroborated.",
    "HIGH confidence on the orders; strong sourcing overall.",
  ];
  for (const text of untouched) assert.equal(boldLeadingSourcingQuality(text), text, text);
});

test("boldLeadingSourcingQuality leaves already-bold text alone and is idempotent", () => {
  assert.equal(boldLeadingSourcingQuality("**Strong sourcing** on X."), "**Strong sourcing** on X.");
  const once = boldLeadingSourcingQuality("Very strong sourcing on X.");
  assert.equal(boldLeadingSourcingQuality(once), once);
});

test("boldLeadingSourcingQuality returns an empty string for missing text", () => {
  assert.equal(boldLeadingSourcingQuality(""), "");
  assert.equal(boldLeadingSourcingQuality(undefined), "");
});

test("Confidence note bolds a leading sourcing-quality phrase alongside ratings, but not inside a dated update", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "Strong sourcing on the order. MODERATE confidence on intent. Update 2026-08-02: Strong sourcing on the follow-up.",
    timeline: { confidence_note: tl("Strong sourcing on the order. MODERATE confidence on intent.", upd("Update 2026-08-02: Strong sourcing on the follow-up.", "2026-08-02")) },
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" });
  assert(result.includes("<strong>Strong</strong> sourcing on the order"), "leading quality phrase should be bold");
  assert(result.includes("<strong>MODERATE</strong> confidence on intent"), "rating should still be bold");
  assert(result.includes("<p>Strong sourcing on the follow-up.</p>"), "an update's own text is not treated as a note opening");
  assert(!result.includes("2026-08-02"), "the update's recording date is not shown");
  assert.equal((result.match(/<strong>Strong<\/strong>/g) || []).length, 1, "only the note's opening is bolded");
});

test("a note that opens with a rating gets no extra opening bold", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "HIGH confidence on the order.",
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" });
  assert(result.includes("<p><strong>HIGH</strong> confidence on the order.</p>"), "just the rating is bold in the note paragraph, nothing extra");
});

// ---- Root font size (2026-09-19) --------------------------------------
// Joe found the 80% browser-zoom look right (3 columns, text large enough)
// and wanted 100% to match. The stylesheet is rem-based throughout (the
// only px font sizes are the self-contained .demo-* tour popover), so one
// root rule rescales text AND the rem-based layout thresholds/columns in
// step -- which is what makes 3 columns appear at 100%. It is a
// PERCENTAGE, not a px value, so a visitor's own browser default font size
// (accessibility setting) still scales the whole site.
test("the stylesheet sets a percentage root font size on html", () => {
  const m = source.match(/(?:^|\n)\s*html\s*\{([^}]*)\}/);
  assert(m, "an html { ... } rule should exist");
  const fs = m[1].match(/font-size:\s*([\d.]+)(%|px|rem|em)/);
  assert(fs, "the html rule should set font-size");
  assert.equal(fs[2], "%", "root font size must be a percentage so browser font settings still apply");
  assert.equal(Number(fs[1]), 80, "root font size is 80%");
});

test("the only px font sizes left are the self-contained guided-tour popover's", () => {
  const css = source.slice(source.indexOf("<style"), source.indexOf("</style>"));
  const lines = css.split("\n");
  const offenders = [];
  let selector = "";
  for (const line of lines) {
    if (/\{\s*$/.test(line)) selector = line.trim();
    if (/font-size:\s*[\d.]+px/.test(line) && !selector.startsWith(".demo-")) offenders.push(`${selector} ${line.trim()}`);
  }
  assert.deepEqual(offenders, [], "a px font size outside .demo-* would not scale with the root font size");
});

// ---- Hide internal provenance labels (2026-09-19) ---------------------
// Entry text carries workflow labels from the round-4 backlog fold --
// "(round-4 backlog cluster c0309)", "Round-4 backlog fold, cluster c0757:"
// -- that mean nothing to a reader. stripProcessLabels() hides them at
// display time only; the data keeps them so an entry can still be traced
// back to its candidate. Only pure LABELS are stripped. Sentences that
// narrate the process ("Built under the round-4 backlog fold's leaner-rigor
// pass...") can't be removed mechanically without changing what the note
// says, so they are deliberately left alone here.
const stripProcessLabels = (0, eval)(`${extractFunction(source, "strip-process-labels")}\nstripProcessLabels;`);

test("stripProcessLabels removes a parenthetical label and the space before it", () => {
  assert.equal(
    stripProcessLabels("Added 2026-09-10 (round-4 backlog cluster c0309): the root cause was"),
    "The root cause was"
  );
});

test("stripProcessLabels handles every parenthetical variant found in the corpus", () => {
  const variants = [
    "(round-4 backlog cluster c0510)",
    "(round-4 backlog fold, cluster c0757)",
    "(round 4 batch 27, cluster c0385)",
    "(round 4 batch 27)",
    "(cluster c1234)",
    "(residual-record fold, cluster c0123)",
    "(round-4 candidate discovery, cluster c0555)",
    "(round-4 candidate discovery, cluster c0555, batch 9)",
    "(round-4 backlog fold, cluster c0371, added 2026-09-12)",
    "(round-4 discovery fold)",
    "(added 2026-09-12, round-4 discovery fold)",
    "(round-4 candidate discovery, clusters c0100/c0101)",
    "(cluster c0810, 2 of 8 records; the other 6 went elsewhere -- see doe-oced-dismantlement-trump2.json)",
  ];
  for (const v of variants) {
    assert.equal(stripProcessLabels(`Fact one (${"x"}). Added 2026-09-01 ${v}: next.`), "Fact one (x). Next.", v);
  }
});

test("stripProcessLabels removes recheck-batch labels and dated markers but keeps Re-verified clauses (2026-09-29)", () => {
  assert.equal(
    stripProcessLabels("Base fact. Update 2026-09-01 (GSR recheck batch 51): a dollar figure."),
    "Base fact. A dollar figure."
  );
  assert.equal(
    stripProcessLabels("Sourced well. Re-verified 2026-08-17: no material change."),
    "Sourced well. Re-verified 2026-08-17: no material change.",
    "Joe chose to keep Re-verified clauses visible"
  );
  assert.equal(stripProcessLabels("The Update team met (Tuesday)."), "The Update team met (Tuesday).", "undated prose is untouched");
  assert.equal(
    stripProcessLabels("Figures stand. Real correction, GSR recheck batch 28 (2026-08-30): the tracker had it wrong."),
    "Figures stand. The tracker had it wrong."
  );
  assert.equal(
    stripProcessLabels("Programs grew. Light update, GSR recheck batch 18 (2026-08-17): both continued."),
    "Programs grew. Both continued."
  );
});

test("stripProcessLabels removes every label when a field has several", () => {
  assert.equal(
    stripProcessLabels("A (cluster c0001). B (round-4 backlog fold, cluster c0002) here."),
    "A. B here."
  );
});

test("stripProcessLabels removes a 'Round-4 backlog fold, cluster cNNNN:' prefix and re-capitalizes what follows", () => {
  assert.equal(
    stripProcessLabels("Wrote a letter in December 2025. Round-4 backlog fold, cluster c0757: separately, in a letter released"),
    "Wrote a letter in December 2025. Separately, in a letter released"
  );
  assert.equal(
    stripProcessLabels("Round-4 backlog fold, cluster c0509: The New York Times reported"),
    "The New York Times reported"
  );
});

test("stripProcessLabels removes a colon label right after a '; ' or ': ' join, not just after '.'/'!'/'?'", () => {
  // Found 2026-09-22: prosecution's Records-feed evidence text is assembled as
  // "Evidence: " + descriptions.join("; "), so a label can start right after
  // either separator -- neither is a sentence-ending punctuation mark.
  assert.equal(
    stripProcessLabels("A fact here; Round-4 backlog fold, cluster c0740: Media Matters compiled records."),
    "A fact here; Media Matters compiled records."
  );
  assert.equal(
    stripProcessLabels("Evidence: Round-4 backlog fold, cluster c0284: The Washington Post reported."),
    "Evidence: The Washington Post reported."
  );
});

test("stripProcessLabels leaves unrelated parentheticals and prose alone", () => {
  const untouched = [
    "Reported by outlets (AP/ABC News) at the time.",
    "A slowdown (Reuters investigation published; backlog and understaffing conditions accumulated over the preceding months).",
    "Talks reached round 4 of negotiations (see cluster of cases in Texas).",
    "A fivefold jump from the original $50B cutoff.",
    "Built under the Round-4 backlog fold's leaner-rigor pass -- facts and sourcing verified directly.",
    "Folded in round-4 backlog cluster c0494 (AP/ABC News) at creation time.",
  ];
  for (const text of untouched) assert.equal(stripProcessLabels(text), text, text);
});

test("stripProcessLabels is idempotent and safe on missing text", () => {
  const once = stripProcessLabels("Added 2026-09-10 (round-4 backlog cluster c0309): x");
  assert.equal(stripProcessLabels(once), once);
  assert.equal(stripProcessLabels(""), "");
  assert.equal(stripProcessLabels(undefined), "");
  assert.equal(stripProcessLabels(null), "");
});

test("expanded entry text no longer shows the label, and the Added marker still splits paragraphs", () => {
  const entry = {
    institution: "Some Agency",
    what_changed: "Original account. Added 2026-09-10 (round-4 backlog cluster c0309): a later development.",
    estimated_impact: {},
    confidence_note: "HIGH confidence on X. Update 2026-08-02 (round 4 batch 27, cluster c0385): a recheck. Round-4 backlog fold, cluster c0757: separately, more.",
    primary_proponent: { name: "A", role: "B" }, sources: [],
    timeline: {
      what_changed: tl("Original account.", upd("Added 2026-09-10 (round-4 backlog cluster c0309): a later development.", "2026-09-10", "Added")),
      confidence_note: tl("HIGH confidence on X.", upd("Update 2026-08-02 (round 4 batch 27, cluster c0385): a recheck. Round-4 backlog fold, cluster c0757: separately, more.", "2026-08-02")),
    },
  };
  const result = buildDetailHtml(entry, { kind: "govservices" });
  assert(!/round[- ]?4|cluster c\d/i.test(result), "no label text should remain in the rendered entry");
  assert(result.includes("<p>Original account.</p>"), "lead-in text stays its own paragraph");
  assert(result.includes("<p>A later development.</p>"), "the Added marker still starts its own paragraph, minus the label");
  assert(result.includes("Separately, more."), "a colon-prefix label is stripped and the sentence re-capitalized");
});

test("search highlighting still works on text that had a label stripped", () => {
  const entry = {
    what_changed: "Agency acted (round-4 backlog cluster c0309) against schools.",
    estimated_health_impact: {}, confidence_note: "x", primary_proponent: { name: "A", role: "B" }, sources: [],
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" }, "schools", false);
  assert(result.includes('<mark class="hl">schools</mark>'), "term still highlighted");
  assert(!/round-4|c0309/.test(result), "label gone");
});

test("govservices What happened shows updates newest first, by date, not by written order", () => {
  const entry = {
    institution: "I", what_changed: "raw", estimated_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "x",
    timeline: { what_changed: tl("Base.",
      upd("Update 2026-09-12: a.", "2026-09-12"), upd("Added 2026-08-17: b.", "2026-08-17", "Added"), upd("Update 2026-08-29: c.", "2026-08-29")) },
  };
  const result = buildDetailHtml(entry, { kind: "govservices" });
  const order = ["<p>A.</p>", "<p>C.</p>", "<p>B.</p>"].map(s => result.indexOf(s));
  assert(order.every(i => i !== -1) && order[0] < order[1] && order[1] < order[2], "true date order, newest first");
});

test("Confidence note Updates box is newest first, with no date headings (bookkeeping, 2026-09-29)", () => {
  const entry = {
    what_changed: "x", estimated_health_impact: {}, primary_proponent: { name: "A", role: "B" }, sources: [],
    confidence_note: "raw",
    timeline: { confidence_note: tl("Base.",
      upd("Update 2026-08-01: one.", "2026-08-01"), upd("Update: two, undated.", null, "Update", "2026-08-01"), upd("Added 2026-09-01: three.", "2026-09-01", "Added")) },
  };
  const result = buildDetailHtml(entry, { kind: "deregulation" });
  assert(result.includes('<div class="field-label">Updates, newest first</div>'));
  assert(!result.includes("update-date"), "no date headings");
  assert(!result.includes("2026-09-01") && !result.includes("2026-08-01"), "no recording dates shown");
  const order = ["Three.", "Two, undated.", "One."].map(s => result.indexOf(s));
  assert(order.every(i => i !== -1) && order[0] < order[1] && order[1] < order[2], "still newest first");
});

test("a field with markers but no timeline entry falls back to one unsplit paragraph", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "Summary.",
    status: "Found. Update 2026-07-26: more.", confidence_note: "Strong evidence.",
  };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(result.includes('<div class="field-label">Status</div><div class="field-value"><p>Found. More.</p></div>'));
});

test("prosecution detail places the Evidence drawer between the columns and the update-request area when the flag is on", () => {
  const entry = {
    id: "entry-a", offense_category: "Fraud", status_category: "Investigation", incident_summary: "Summary.",
    status: "Under investigation.", confidence_note: "Strong evidence.",
    evidence: [{ type: "news_report", description: "CNN reporting on the ruling", source_url: "https://www.npr.org/story" }],
  };
  const on = buildDetailHtml(entry, { kind: "prosecution", evidenceDrawerEnabled: true });
  const cols = on.indexOf('class="entry-cols"');
  const drawer = on.indexOf('class="evidence-drawer"');
  assert(cols !== -1 && drawer > cols, "drawer comes after the columns");
  assert(on.includes("Evidence · 1 item<"));
  assert(on.includes("CNN reporting on the ruling"));
  const off = buildDetailHtml(entry, { kind: "prosecution" });
  assert(!off.includes("evidence-drawer"), "no flag, no drawer");
});

// buildDetailHtml never passes opts.checks (the checks arrive later, from the
// browser-only rerender), so the `why` text's escaping is not reachable through
// it. Re-evaluate the same combined source to get at the drawer builder and the
// REAL highlightMatches, and wire hl exactly as wireEvidenceDrawers does.
const evidenceApi = (0, eval)(`${combined}\n({ buildEvidenceDrawerHtml, highlightMatches });`);

test("a check rationale is escaped by the real highlighting path, with and without a search term", () => {
  const entry = {
    id: "entry-a",
    evidence: [{ type: "news_report", description: "CNN on the ruling", source_url: "https://example.com/a" }],
  };
  for (const term of ["", "ruling"]) {
    const hl = (text) => evidenceApi.highlightMatches(stripProcessLabels(text), term, false);
    const html = evidenceApi.buildEvidenceDrawerHtml(entry, { evidenceDrawerEnabled: true }, hl,
      { loadState: "loaded", checks: { "0": { state: "partly", why: "<script>alert(1)</script>", host: "example.com", date: "2026-09-15", kind: "fact", archive: false } } });
    assert(!html.includes("<script>alert(1)</script>"), term);
    assert(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"), term);
  }
});

test("the Evidence drawer escapes hostile evidence text through the entry's hl", () => {
  const entry = {
    id: "entry-a", offense_category: "Fraud", status_category: "Investigation", incident_summary: "S.",
    status: "S.", confidence_note: "C.",
    evidence: [{ type: "news_report", description: "<script>alert(1)</script>", source_url: "https://example.com/a" }],
  };
  const html = buildDetailHtml(entry, { kind: "prosecution", evidenceDrawerEnabled: true });
  assert(!html.includes("<script>alert(1)</script>"));
  assert(html.includes("&lt;script&gt;"));
});

// Cabinet-Level Sources card (2026-09-21): just the URLs of entry.evidence (no `sources` array exists).
test("prosecution renders a Sources card of bare URLs, once each, leaving out recheck notes", () => {
  const entry = {
    offense_category: "Fraud",
    status_category: "Investigation",
    incident_summary: "x",
    status: "y",
    evidence: [
      { type: "news_report", description: "Reuters report on the subpoenas", source_url: "https://example.com/a?x=1&y=2", maps_to_element: "e1" },
      { type: "public_record", description: "Second item citing the same link", source_url: "https://example.com/a?x=1&y=2", maps_to_element: "e2" },
      { type: "news_report", description: "Re-verified 2026-09-01: no new developments", source_url: "https://example.com/a?x=1&y=2", maps_to_element: "e1" },
      { type: "court_filing", description: "Docket entry with no link", source_url: "", maps_to_element: "e3" },
      { type: "news_report", description: "Another outlet", source_url: "https://example.org/b", maps_to_element: "e3" }
    ]
  };
  // Drawer flag left OFF (the live setting): the Sources card must still appear.
  const html = buildDetailHtml(entry, { kind: "prosecution", evidenceDrawerEnabled: false });
  // Collapsible <summary> (2026-09-22, Joe's call), not a plain <div class="field-label">.
  assert(html.includes('<summary class="field-label">Sources</summary>'), "should render a Sources label");
  assert(html.includes('<a href="https://example.com/a?x=1&amp;y=2" target="_blank" rel="noopener">https://example.com/a?x=1&amp;y=2</a>'), "link text is the URL itself, escaped");
  assert(html.includes('>https://example.org/b</a>'), "should list the second URL");
  assert.equal((html.match(/example\.com\/a\?x=1&amp;y=2<\/a>/g) || []).length, 1, "a URL cited by several evidence items is listed once");
  assert(!html.includes("Reuters report") && !html.includes("Docket entry with no link"), "evidence descriptions are not shown");
  assert(!html.includes("Re-verified 2026-09-01"), "recheck notes are not shown");
});

test("prosecution keeps a recheck note's URL when it is the only place that link is cited", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y",
    evidence: [{ type: "news_report", description: "Re-verified 2026-09-01: found new filing", source_url: "https://example.com/only", maps_to_element: "e1" }]
  };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('href="https://example.com/only"'), "the link must not vanish from the site");
});

test("prosecution with no evidence renders no Sources card", () => {
  const entry = { offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "y", evidence: [] };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(!html.includes('<summary class="field-label">Sources</summary>'));
});

// Violation/Concern Type card (2026-09-21): one card, not two. Real violation label wins;
// else the concern label with its caveat; else (neither matched) no card at all
// (2026-11-30, Joe: plain "Other/Unclassified" read like a classified violation).
test("prosecution shows the real Violation Type alone when offense_category is classified", () => {
  const entry = { offense_category: "War Powers Resolution Violation", concern_type: null, status_category: "x", incident_summary: "x", status: "x" };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('<div class="field-label">Violation/Concern Type</div><div class="field-value">War Powers Resolution Violation</div>'));
  // A classified violation carries no caveat (the stage caveat is concern-only).
  assert(!html.includes("<em>("));
  assert.equal((html.match(/field-label">Violation\/Concern Type</g) || []).length, 1, "only one Violation/Concern card, not two");
});

test("prosecution shows the Concern Type, with its caveat, when offense_category is Other/Unclassified but a concern matched", () => {
  const entry = { offense_category: "Other/Unclassified", concern_type: "Press Freedom / Newsgathering Interference", status_category: "x", incident_summary: "x", status: "x" };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes('<div class="field-label">Violation/Concern Type</div><div class="field-value">Press Freedom / Newsgathering Interference <em>(no legal claim)</em></div>'));
  assert.equal((html.match(/field-label">Violation\/Concern Type</g) || []).length, 1);
});

test("prosecution draws no Violation/Concern Type card when neither classifier matched", () => {
  // "Uncategorized" is what classifyOffenseCategory() returns for a missing
  // offense_category; it is no more a finding than Other/Unclassified.
  for (const [offense_category, concern_type] of [["Other/Unclassified", "Other/Unclassified"], ["Other/Unclassified", null],
    ["Other/Unclassified", undefined], ["Uncategorized", "Other/Unclassified"], ["Uncategorized", undefined]]) {
    const entry = { offense_category, concern_type, status_category: "x", incident_summary: "x", status: "x" };
    const html = buildDetailHtml(entry, { kind: "prosecution" });
    assert(!html.includes("Violation/Concern Type"), offense_category + " / " + String(concern_type));
    assert(!html.includes(offense_category), offense_category + " / " + String(concern_type));
  }
});

function validGlanceForDetail() {
  return {
    who: "Example Official, Secretary of Something",
    what: "Did the thing that harmed people",
    harm: { kind: "rights", certainty: "documented", who: "Affected people" },
    reviewed: "2026-09-20",
  };
}

test("prosecution omits the Violation/Concern Type and Status Stage aside cards once glance is showing (moved into the glance line instead)", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "x",
    glance: validGlanceForDetail(),
  };
  const html = buildDetailHtml(entry, { kind: "prosecution", glanceEnabled: true });
  assert(!html.includes("Violation/Concern Type"), "Violation/Concern Type card should be gone from the expanded entry");
  assert(!html.includes('<div class="field-label">Status Stage</div>'), "Status Stage card should be gone from the expanded entry");
});

test("prosecution keeps the Violation/Concern Type and Status Stage aside cards when glance is off or the entry's glance block is invalid", () => {
  const entryFlagOff = { offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "x", glance: validGlanceForDetail() };
  const htmlFlagOff = buildDetailHtml(entryFlagOff, { kind: "prosecution", glanceEnabled: false });
  assert(htmlFlagOff.includes('<div class="field-label">Violation/Concern Type</div>'));
  assert(htmlFlagOff.includes('<div class="field-label">Status Stage</div>'));

  const entryBadGlance = { offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "x", glance: { who: "" } };
  const htmlBadGlance = buildDetailHtml(entryBadGlance, { kind: "prosecution", glanceEnabled: true });
  assert(htmlBadGlance.includes('<div class="field-label">Violation/Concern Type</div>'), "an invalid glance block must not cause this data to disappear entirely");
  assert(htmlBadGlance.includes('<div class="field-label">Status Stage</div>'));
});

// Row list (2026-11-22) draws no glance head, so the opened entry keeps the
// Violation/Concern Type aside card when the caller passes { row: true }
// (audit 5.1, 2026-11-30). Status Stage is unchanged: the row shows the pill.
test("prosecution row mode keeps the Violation/Concern Type aside card with glance showing", () => {
  const entry = {
    offense_category: "Fraud", status_category: "Investigation", incident_summary: "x", status: "x",
    glance: validGlanceForDetail(),
  };
  const html = buildDetailHtml(entry, { kind: "prosecution", glanceEnabled: true }, undefined, undefined, { row: true });
  assert(html.includes('<div class="field-label">Violation/Concern Type</div><div class="field-value">Fraud</div>'));
  assert(!html.includes('<div class="field-label">Status Stage</div>'));
});

test("prosecution row mode shows the concern caveat", () => {
  const entry = {
    offense_category: "Other/Unclassified", concern_type: "Press Freedom / Newsgathering Interference",
    status_category: "x", incident_summary: "x", status: "x", glance: validGlanceForDetail(),
  };
  const html = buildDetailHtml(entry, { kind: "prosecution", glanceEnabled: true }, undefined, undefined, { row: true });
  assert(html.includes('Press Freedom / Newsgathering Interference <em>(no legal claim)</em>'));
});

test("non-prosecution row mode has no Violation/Concern Type card", () => {
  const html = buildDetailHtml({ what_changed: "x", status: "y" }, { kind: "deregulation" }, undefined, undefined, { row: true });
  assert(!html.includes("Violation/Concern Type"));
});

// Row tooltip suffix (audit 5.1, 2026-11-30): CLA only.
const violationConcernTipSuffix = (0, eval)(`${combined}\nviolationConcernTipSuffix;`);
const buildViolationConcernCardHtml = (0, eval)(`${combined}\nbuildViolationConcernCardHtml;`);
const hlPlainForCard = (t) => String(t || "");
test("prosecution draws no Violation/Concern Type card when the entry has no type (row mode or glance off)", () => {
  const entry = { status_category: "x", incident_summary: "x", status: "x", glance: validGlanceForDetail() };
  const rowHtml = buildDetailHtml(entry, { kind: "prosecution", glanceEnabled: true }, undefined, undefined, { row: true });
  assert(!rowHtml.includes("Violation/Concern Type"));
  const offHtml = buildDetailHtml(entry, { kind: "prosecution", glanceEnabled: false });
  assert(!offHtml.includes("Violation/Concern Type"));
});

test("violationConcernTipSuffix", () => {
  const cla = { kind: "prosecution" };
  assert.equal(violationConcernTipSuffix({ offense_category: "Fraud" }, cla), " · Violation/Concern Type: Fraud");
  const concern = { offense_category: "Other/Unclassified", concern_type: "Press Freedom / Newsgathering Interference" };
  assert.equal(violationConcernTipSuffix(concern, cla), " · Violation/Concern Type: Press Freedom / Newsgathering Interference (no legal claim)");
  assert.equal(violationConcernTipSuffix({ offense_category: "Fraud" }, { kind: "deregulation" }), "");
  assert.equal(violationConcernTipSuffix({}, cla), "");
  assert.equal(violationConcernTipSuffix({ offense_category: "Other/Unclassified", concern_type: "Other/Unclassified" }, cla), "");
});

// GSR/CDR Broader Pattern card (2026-09-23 spec, sec-5): same card and renderer
// as CLA's, third in reading order, only when `cause` is present.
for (const kind of ["govservices", "deregulation"]) {
  const impactKey = kind === "govservices" ? "estimated_impact" : "estimated_health_impact";
  const baseEntry = () => ({
    what_changed: "Base narrative.",
    status: "Ongoing.",
    [impactKey]: { summary: "Impact summary.", caveat: "A caveat." },
    confidence_note: "Note.",
    primary_proponent: { name: "Jane", role: "Secretary", note: "" },
    sources: [],
  });
  const cardLabels = (html) => [...html.matchAll(/<div class="field-label">([^<]+)<\/div>/g)].map(m => m[1]);

  test(`${kind} with cause renders Broader Pattern right after What happened, before Status (2026-11-15)`, () => {
    const result = buildDetailHtml({
      ...baseEntry(),
      cause: "[TAP Analysis, not sourced] Pattern text. See also: the DC takeover entry.",
      cause_references: [{ match: "the DC takeover entry", tracker: "prosecution", id: "trump-dc-police-federal-takeover-2025" }],
    }, { kind });
    assert.deepEqual(cardLabels(result).slice(0, 4), ["What happened", "Broader Pattern", "Status", "Estimated impact"]);
    assert(result.includes('<a href="#" class="related-entry-link cause-reference-link" data-tracker="prosecution" data-id="trump-dc-police-federal-takeover-2025">the DC takeover entry</a>'), "reference renders as a link");
    assert(result.includes("[TAP Analysis, not sourced] Pattern text."), "the analysis label is shown, as in CLA");
  });

  test(`${kind} without cause renders no Broader Pattern card and keeps the original order`, () => {
    const result = buildDetailHtml(baseEntry(), { kind });
    assert(!result.includes("Broader Pattern"));
    assert.deepEqual(cardLabels(result).slice(0, 3), ["What happened", "Status", "Estimated impact"]);
  });

  test(`${kind} with an empty cause (even with references) renders no Broader Pattern card`, () => {
    const result = buildDetailHtml({ ...baseEntry(), cause: "", cause_references: [{ match: "x", tracker: "prosecution", id: "y" }] }, { kind });
    assert(!result.includes("Broader Pattern"));
  });

  test(`${kind} highlights a search term inside a linked cause phrase without breaking the anchor`, () => {
    const result = buildDetailHtml({
      ...baseEntry(),
      cause: "[TAP Analysis, not sourced] See also: the zebra entry.",
      cause_references: [{ match: "the zebra entry", tracker: "government-services", id: "zebra-id" }],
    }, { kind }, "zebra", false);
    assert(result.includes('data-id="zebra-id">the <mark class="hl">zebra</mark> entry</a>'));
  });
}

// Estimated impact (and its Caveat) share Status's card (2026-09-23, Joe's call:
// "put estimated impact under status box in middle"). One field-group moves as one
// unit in distributeEntryCards(), and as the second card it always seeds the middle
// column -- same technique as CLA's shared Anticipated Defense / TAP's Rebuttal card.
for (const kind of ["govservices", "deregulation"]) {
  const impactKey = kind === "govservices" ? "estimated_impact" : "estimated_health_impact";
  const entryWith = (impact) => ({
    what_changed: "Base narrative.", status: "Ongoing.", [impactKey]: impact,
    confidence_note: "Note.", primary_proponent: { name: "Jane", role: "Secretary", note: "" }, sources: [],
  });
  // Labels per top-level main card, in order (aside cards trimmed off the last chunk).
  // The Broader Pattern card also carries "pattern-card" (F15), so split on the shared prefix.
  const mainCards = (html) => html.split(/<div class="field-group entry-main-card(?: pattern-card)?">/).slice(1)
    .map(c => [...c.split("entry-aside-card")[0].matchAll(/<div class="field-label">([^<]+)<\/div>/g)].map(m => m[1]));

  test(`${kind} puts Status and Estimated impact together in the second (middle) card; Caveat is not there (2026-11-19)`, () => {
    const cards = mainCards(buildDetailHtml(entryWith({ summary: "Impact.", caveat: "A caveat." }), { kind }));
    assert.deepEqual(cards[0], ["What happened"]);
    assert.deepEqual(cards[1], ["Status", "Estimated impact"]);
    assert.equal(cards.length, 2, "no separate Estimated impact or Caveat card");
  });

  test(`${kind} without a caveat puts just Status and Estimated impact in the second card`, () => {
    const cards = mainCards(buildDetailHtml(entryWith({ summary: "Impact." }), { kind }));
    assert.deepEqual(cards[1], ["Status", "Estimated impact"]);
  });

  test(`${kind} with cause puts Broader Pattern before the Status/impact card`, () => {
    const entry = { ...entryWith({ summary: "Impact.", caveat: "A caveat." }), cause: "[TAP Analysis, not sourced] Pattern." };
    const cards = mainCards(buildDetailHtml(entry, { kind }));
    assert.deepEqual(cards.map(c => c[0]), ["What happened", "Broader Pattern", "Status"]);
  });

  test(`${kind} moves the Caveat, italic, inside the Confidence note toggle (2026-11-19)`, () => {
    const html = buildDetailHtml(entryWith({ summary: "Impact.", caveat: "A caveat." }), { kind });
    const note = html.slice(html.indexOf('<details class="field-toggle">'), html.indexOf("</details>", html.indexOf('<details class="field-toggle">')));
    assert(note.includes('<div class="field-label">Caveat on the impact</div><div class="field-value" style="font-style:italic;">A caveat.</div>'));
  });

  test(`${kind} puts the full impact text behind a toggle when a skim line exists (2026-11-19)`, () => {
    const entry = { ...entryWith({ summary: "Long impact text." }), section_summaries: { estimated_impact: "Skim." } };
    const html = buildDetailHtml(entry, { kind });
    assert(html.includes('<p class="field-summary" data-fact="section_summaries/estimated_impact">Skim.</p><details class="full-story skim-more"><summary>More on the impact</summary>Long impact text.</details>'));
  });

  test(`${kind} Status card: skim line, full status behind "More on the status" (2026-11-19)`, () => {
    const entry = { ...entryWith({ summary: "I." }), status: "Full status text.", section_summaries: { status: "Status skim." } };
    const html = buildDetailHtml(entry, { kind });
    assert(html.includes('<div class="field-label">Status</div><div class="field-value"><p class="field-summary" data-fact="section_summaries/status">Status skim.</p><details class="full-story skim-more"><summary>More on the status</summary><p>Full status text.</p></details></div>'));
  });

  test(`${kind} Status card without a skim shows the full status as before`, () => {
    const html = buildDetailHtml({ ...entryWith({ summary: "I." }), status: "Full status text." }, { kind });
    assert(html.includes('<div class="field-label">Status</div><div class="field-value"><p>Full status text.</p></div>'));
  });

  test(`${kind} Status toggle opens on a search match inside the full status`, () => {
    const entry = { ...entryWith({ summary: "I." }), status: "The zebra ruling.", section_summaries: { status: "Status skim." } };
    assert(buildDetailHtml(entry, { kind }, "zebra", false).includes('<details class="full-story skim-more" open><summary>More on the status</summary>'));
  });

  test(`${kind} shows the full impact text directly when there is no skim line`, () => {
    const html = buildDetailHtml(entryWith({ summary: "Long impact text." }), { kind });
    assert(html.includes('<div class="field-label">Estimated impact</div><div class="field-value">Long impact text.</div>'));
  });
}

test("update-request button uses trackerKey when the config has one", () => {
  const html = buildDetailHtml(
    { id: "x", title: "T", last_verified: "2026-10-17", estimated_impact: {} },
    { kind: "govservices", trackerKey: "somekey", idField: "id", titleField: "title" });
  assert.match(html, /data-tracker="somekey"/);
});

test("share-link button writes the TRACKERS key (trackerKey), not the shared kind", () => {
  // buildEntryCard is not evaluable in this harness, so pin the source line.
  assert.match(source, /data-share-tracker="' \+ escapeHtml\(cfg\.trackerKey \|\| cfg\.kind\)/);
});


// --- Triage this button (2026-10-17) ---
const CONFIGURED = { action: "https://docs.google.com/forms/d/e/X/formResponse",
                     postId: "entry.1", postTitle: "entry.2", requester: "entry.3" };

test("triage button renders for a Reporting entry with an id", () => {
  const html = buildTriageButtonHtml({ id: "cf93853a6528954c", what_happened: "Something" }, false, CONFIGURED);
  assert.match(html, /class="[^"]*triage-btn/);
  assert.match(html, /data-post-id="cf93853a6528954c"/);
  assert.match(html, />Triage this</);
});

test("owner mode changes the label", () => {
  const html = buildTriageButtonHtml({ id: "a1", what_happened: "x" }, true, CONFIGURED);
  assert.match(html, />Queue for triage</);
});

test("no id, no button", () => {
  assert.equal(buildTriageButtonHtml({ id: null, what_happened: "x" }, false, CONFIGURED), "");
});

test("unconfigured form, no button", () => {
  assert.equal(buildTriageButtonHtml({ id: "a1", what_happened: "x" }, false,
    { action: "", postId: "", postTitle: "", requester: "" }), "");
});

test("title is escaped and truncated to 200 chars before escaping", () => {
  const long = '"<b>&' + "y".repeat(300);
  const html = buildTriageButtonHtml({ id: "a1", what_happened: long }, false, CONFIGURED);
  assert.ok(!html.includes("<b>"));
  const title = html.match(/data-post-title="([^"]*)"/)[1];
  assert.equal(title, "&quot;&lt;b&gt;&amp;" + "y".repeat(195));
});


// Hidden-target guard (TFS Phase A): no link or callout may point into a
// hidden tracker, since jumpToRelatedEntry() would do nothing.
test("buildCauseFieldHtml renders a reference into a hidden tracker as plain text", () => {
  const entry = {
    cause: "Same pattern as the WLF stake entry; see the Bondi-James entry.",
    cause_references: [
      { match: "the WLF stake entry", tracker: "trumpfamily", id: "wlf-uae" },
      { match: "the Bondi-James entry", tracker: "prosecution", id: "bondi-james-thing" },
    ],
  };
  const result = buildCauseFieldHtml(entry);
  assert(!result.includes('data-tracker="trumpfamily"'), result);
  assert(result.startsWith("Same pattern as the WLF stake entry; see "), result);
  assert(result.includes('data-id="bondi-james-thing"'), "visible-tracker reference still links");
});

test("User Topics callouts omit hidden-tracker targets", () => {
  const base = { verdict: "true", summary: "S.", sources: [], date_submitted: "2026-10-01" };
  const promoted = buildDetailHtml({ ...base, promoted_to: "trumpfamily/wlf-uae" }, { kind: "communitytopics" });
  assert(!promoted.includes("promoted-callout"), "no promoted callout for a hidden target");
  const related = buildDetailHtml({ ...base, related_entries: [{ tracker: "trumpfamily", id: "wlf-uae", note: "WLF" }] }, { kind: "communitytopics" });
  assert(!related.includes("related-callout"), "no related callout when every target is hidden");
  const mixed = buildDetailHtml({ ...base, related_entries: [
    { tracker: "trumpfamily", id: "wlf-uae", note: "WLF" },
    { tracker: "prosecution", id: "bondi-james-thing", note: "Bondi" },
  ] }, { kind: "communitytopics" });
  assert(mixed.includes('data-id="bondi-james-thing"') && !mixed.includes('data-id="wlf-uae"'), mixed);
  const visible = buildDetailHtml({ ...base, promoted_to: "prosecution/bondi-james-thing" }, { kind: "communitytopics" });
  assert(visible.includes("promoted-callout") && visible.includes("Cabinet-Level Accountability"));
});

// ---- Key events rail + collapsed full story in "What happened" (2026-11-03) ----
const KE = [
  { date: "2026-01-05", text: "First event.", sources: ["https://a.test/1"] },
  { date: "2026-02-10", text: "Second event.", sources: [] },
];
const CASES = [
  { name: "CDR", cfg: { kind: "deregulation" }, field: "what_changed",
    base: { what_changed: "Story para." } },
  { name: "GSR", cfg: { kind: "govservices" }, field: "what_changed",
    base: { what_changed: "Story para." } },
  { name: "DAI", cfg: { kind: "govservices", labels: {} }, field: "what_changed",
    base: { what_changed: "Story para." } },
  { name: "CLA plain", cfg: { kind: "prosecution" }, field: "incident_summary",
    base: { offense_category: "Fraud", status_category: "Investigation", incident_summary: "Story para.", status: "Status para." } },
  { name: "CLA narrative_combined", cfg: { kind: "prosecution" }, field: "incident_summary",
    base: { offense_category: "Fraud", status_category: "Investigation", incident_summary: "Story para.", status: "Status para.", narrative_combined: true } },
];

for (const c of CASES) {
  test(`${c.name}: entry without key_events has no rail or disclosure, story intact`, () => {
    const r = buildDetailHtml({ ...c.base }, c.cfg);
    assert(!r.includes("key-events"), "no rail");
    assert(!r.includes("full-story"), "no disclosure");
    assert(r.includes("<p>Story para.</p>"));
  });
  test(`${c.name}: rail precedes the disclosure inside What happened, summary line stays first`, () => {
    const e = { ...c.base, key_events: KE, section_summaries: { [c.field]: "Skim line." },
      timeline: { [c.field]: tl("Story para.", upd("u1", "2026-03-01"), upd("u2", "2026-04-01")) } };
    const r = buildDetailHtml(e, c.cfg);
    const sum = r.indexOf("Skim line.");
    const rail = r.indexOf('<ol class="key-events"');
    const det = r.indexOf('<details class="full-story"');
    assert(sum !== -1 && sum < rail, "summary first");
    assert(rail < det, "rail before disclosure");
    assert(r.includes("Read the full story (2 updates)</summary>"));
    assert(!r.includes('<details class="full-story" open'), "closed by default");
  });
}

test("narrative_combined: disclosure holds both incident_summary and status; count is incident_summary only", () => {
  const e = { ...CASES[4].base, key_events: KE,
    timeline: { incident_summary: tl("Story para.", upd("u1", "2026-03-01")), status: tl("Status para.", upd("s1", "2026-03-02"), upd("s2", "2026-03-03")) } };
  const r = buildDetailHtml(e, CASES[4].cfg);
  const det = r.indexOf('<details class="full-story"');
  const end = r.indexOf("</details>", det);
  assert(r.slice(det, end).includes("Status para."));
  assert(r.includes("Read the full story (1 update)</summary>"));
});

test("summary has no parenthetical with zero updates", () => {
  const r = buildDetailHtml({ ...CASES[0].base, key_events: KE, timeline: { what_changed: tl("Story para.") } }, CASES[0].cfg);
  assert(r.includes("<summary>Read the full story</summary>"));
});

test("search hit inside the story opens the disclosure", () => {
  const r = buildDetailHtml({ ...CASES[0].base, key_events: KE }, CASES[0].cfg, "Story", false);
  assert(r.includes('<details class="full-story" open>'));
});

test("no disclosure when the story is empty", () => {
  const r = buildDetailHtml({ what_changed: "", key_events: KE }, CASES[0].cfg);
  assert(!r.includes("full-story"));
  assert(r.includes('<ol class="key-events"'));
});

test("sources cards carry data-url on each item", () => {
  const gsr = buildDetailHtml({ what_changed: "x", sources: [{ name: "Src", url: "https://s.test/a?b=1&c=2" }] }, { kind: "deregulation" });
  assert(gsr.includes('<li data-url="https://s.test/a?b=1&amp;c=2">'));
  const cla = buildDetailHtml({ offense_category: "Fraud", status_category: "Investigation", incident_summary: "x",
    evidence: [{ source_url: "https://s.test/e1", quote: "q" }] }, { kind: "prosecution" });
  assert(cla.includes('<li data-url="https://s.test/e1">'));
});

// ---- Institution / Primary proponent vs. the glance Principal (2026-11-15) ----
// Joe: remove those cards "when they are redundant with the principal in the
// glance card" -- whole card, note included -- and the same for TFS/DAI's
// relabeled equivalents (they share the govservices branch).
const repeatsPrincipal = (0, eval)(`${principalRepeatSource}\nrepeatsPrincipal;`);

test("repeatsPrincipal matches whole words, ignoring case and punctuation", () => {
  assert(repeatsPrincipal("Donald Trump", "Donald Trump (President)"));
  assert(repeatsPrincipal("U.S. Coast Guard", "U.S. Coast Guard"));
  assert(repeatsPrincipal("doug burgum", "Doug Burgum"));
  assert(!repeatsPrincipal("Ann", "Joanne Smith"), "no partial-word match");
  assert(!repeatsPrincipal("Department of Education", "Linda McMahon (Education Secretary)"));
  assert(!repeatsPrincipal("", "Donald Trump"), "empty text never repeats");
  assert(!repeatsPrincipal("Donald Trump", ""), "no Principal, no repeat");
});

const principalGlance = (who) => ({ who, what: "Did a thing", harm: { kind: "rights", certainty: "documented", who: "Affected people" } });

for (const kind of ["deregulation", "govservices"]) {
  test(`${kind}: Primary proponent card drops when the glance Principal names the same person`, () => {
    const base = {
      what_changed: "x", status: "y", institution: "Department of the Interior",
      primary_proponent: { name: "Doug Burgum", role: "Secretary of the Interior", note: "Signed it." },
    };
    const shown = buildDetailHtml({ ...base, glance: principalGlance("Doug Burgum (Interior Secretary)") }, { kind, glanceEnabled: true });
    assert(!shown.includes(">Primary proponent</div>"), "repeated proponent card is dropped");
    assert(!shown.includes("Signed it."), "whole card goes, note included");
    const other = buildDetailHtml({ ...base, glance: principalGlance("Donald Trump (President)") }, { kind, glanceEnabled: true });
    assert(other.includes(">Primary proponent</div>"), "a different Principal keeps the card");
    const noGlance = buildDetailHtml({ ...base, glance: principalGlance("Doug Burgum") }, { kind, glanceEnabled: false });
    assert(noGlance.includes(">Primary proponent</div>"), "no glance card showing, nothing is redundant");
    if (kind === "govservices") {
      assert(shown.includes(">Institution</div>"), "an Institution not in the Principal stays");
    }
  });
}

test("govservices: Institution card drops when the glance Principal is the same body", () => {
  const entry = {
    what_changed: "x", status: "y", institution: "U.S. Coast Guard",
    primary_proponent: { name: "Kevin Lunday", role: "Commandant" },
    glance: principalGlance("U.S. Coast Guard"),
  };
  const html = buildDetailHtml(entry, { kind: "govservices", glanceEnabled: true });
  assert(!html.includes(">Institution</div>"));
  assert(html.includes(">Primary proponent</div>"), "proponent not in the Principal stays");
});

test("govservices (TFS/DAI labels): relabeled cards follow the same rule; an empty lead is not drawn", () => {
  const entry = {
    what_changed: "x", status: "y", institution: "ICE, CBP",
    primary_proponent: { name: "", role: "" },
    glance: principalGlance("ICE and DHS leadership"),
  };
  const html = buildDetailHtml(entry, { kind: "govservices", glanceEnabled: true,
    fieldLabels: { institution: "Agencies", proponent: "Lead official" } });
  assert(html.includes(">Agencies</div>"), "agencies list is not in the Principal, so it stays");
  assert(!html.includes(">Lead official</div>"), "no lead official, no empty card");
});

// ---- Pull quotes switched off (2026-11-19) ----
test("pull quotes are hidden as shipped, and come back when the switch is on", () => {
  assert(buildPullQuoteHtmlSourceAsShipped.includes("const SHOW_PULL_QUOTES = false;"), "switch is off in index.html");
  const shipped = (0, eval)(`${buildPullQuoteHtmlSourceAsShipped}\nbuildPullQuoteHtml;`);
  assert.equal(shipped({ pull_quote: "A striking quote." }, s => s), "", "no quote markup while the switch is off");
  assert(shipped({ pull_quote: "A striking quote." }, s => s, true).includes("entry-aside-quote"), "renders when switched on");
});

// ---- Pull quotes that bring their own quote marks (2026-11-15) ----
const buildPullQuoteHtml = (0, eval)(`${buildPullQuoteHtmlFunctionSource}\nbuildPullQuoteHtml;`);
test("a pull quote that opens with its own quote mark turns off the CSS-added marks", () => {
  const id = s => s;
  for (const q of ['"Straight quote" -- Speaker', "\u201CCurly quote,\u201D a speaker said", "'Single quote' -- Speaker", "\u2018Curly single\u2019 -- X", '  "Leading space" -- X']) {
    assert(buildPullQuoteHtml({ pull_quote: q }, id).includes('<blockquote class="own-quotes">'), q);
  }
  assert(buildPullQuoteHtml({ pull_quote: "Plain text with no marks" }, id).includes("<blockquote>"), "plain text keeps the site's marks");
  assert.equal(buildPullQuoteHtml({}, id), "");
});

test("straight double quotes in a pull quote are shown curly", () => {
  const id = s => s;
  assert(buildPullQuoteHtml({ pull_quote: '"We will act," he said, "soon." -- Speaker' }, id)
    .includes("\u201CWe will act,\u201D he said, \u201Csoon.\u201D -- Speaker"));
  assert(buildPullQuoteHtml({ pull_quote: 'Called it a "hoax" (twice)' }, id).includes("a \u201Choax\u201D (twice)"));
});

test("prosecution puts Anticipated Defense and TAP's Rebuttal inside the Broader Pattern card (2026-11-16)", () => {
  for (const narrative_combined of [false, true]) {
    const entry = {
      offense_category: "Fraud", status_category: "Investigation", incident_summary: "Summary.",
      status: "Under investigation.", cause: "Pattern.", rebuttal_anticipated: "Defense.", comeback: "Rebuttal.",
      narrative_combined,
    };
    const result = buildDetailHtml(entry, { kind: "prosecution" });
    assert(result.includes(
      '<div class="field-group entry-main-card pattern-card"><div class="field-label">Broader Pattern</div><div class="field-value">Pattern.</div>' +
      '<div class="field-label">Anticipated Defense</div><div class="field-value">Defense.</div>' +
      '<div class="field-label">TAP\'s Rebuttal</div><div class="field-value">Rebuttal.</div></div>'
    ), `one field-group holds all three (narrative_combined=${narrative_combined})`);
  }
});

// CLA entries not yet merged (2026-11-19, Joe: skim lines instead of a Braid
// merge): with a section_summaries.status skim, the Status card shows it and
// puts the full status behind "More on the status"; without one, unchanged.
test("prosecution (not merged) Status card: skim line, full status behind the toggle", () => {
  const entry = { offense_category: "Fraud", incident_summary: "First part.", status: "Full status prose.",
    section_summaries: { status: "Status skim." }, cause: "The pattern." };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(result.includes('<div class="field-label">Status</div><div class="field-value"><p class="field-summary" data-fact="section_summaries/status">Status skim.</p><details class="full-story skim-more"><summary>More on the status</summary><p>Full status prose.</p></details></div>'));
});

test("prosecution (not merged) Status card without a skim shows the full status", () => {
  const entry = { offense_category: "Fraud", incident_summary: "First part.", status: "Full status prose.", cause: "The pattern." };
  const result = buildDetailHtml(entry, { kind: "prosecution" });
  assert(result.includes('<div class="field-label">Status</div><div class="field-value"><p>Full status prose.</p></div>'));
});

test("the figures card opens with a Key figures label (2026-11-21)", () => {
  // Joe, 2026-11-21: the figures box was the one box with no label.
  const figures = [{ metric: "m", value: "v", source: "s" }];
  const cdr = buildDetailHtml({ what_changed: "x", status: "y", estimated_health_impact: { figures } }, { kind: "deregulation" });
  const gsr = buildDetailHtml({ what_changed: "x", status: "y", estimated_impact: { figures } }, { kind: "govservices" });
  for (const result of [cdr, gsr]) {
    assert(result.includes('<div class="field-group entry-aside-card"><div class="field-label">Key figures</div><!--figures:1--></div>'));
  }
  const none = buildDetailHtml({ what_changed: "x", status: "y" }, { kind: "govservices" });
  assert(!none.includes("Key figures"), "no figures, no card");
});

// Cards mode follow-ups (F8-F10, Joe 2026-12-03): with opts.cards, Estimated
// impact is its own card after Status, there's no Institution card, and the
// figures card reads "By the numbers". Without opts.cards nothing changes.
const F_ENTRY = {
  institution: "Department of Commerce",
  what_changed: "Reduced staffing by 30%.",
  status: "Ongoing.",
  estimated_impact: { summary: "Delayed processing times.", figures: [{ metric: "Jobs", value: "500", source: "OPM" }] },
  sources: [],
};
const cardOf = (html, label) => {
  const at = html.indexOf('<div class="field-label">' + label + '</div>');
  return html.lastIndexOf('<div class="field-group', at);
};

test("cards mode: Estimated impact is its own card after Status (F8)", () => {
  for (const [kind, e] of [["govservices", F_ENTRY],
      ["deregulation", { ...F_ENTRY, estimated_impact: undefined, estimated_health_impact: F_ENTRY.estimated_impact }]]) {
    const cards = buildDetailHtml(e, { kind }, "", false, { row: true, cards: true });
    assert.notEqual(cardOf(cards, "Status"), cardOf(cards, "Estimated impact"), kind);
    assert.ok(cards.indexOf(">Status<") < cards.indexOf(">Estimated impact<"), kind);
    const old = buildDetailHtml(e, { kind });
    assert.equal(cardOf(old, "Status"), cardOf(old, "Estimated impact"), kind + " (no cards)");
  }
});

test("cards mode: no Institution card (F9), By the numbers label (F10)", () => {
  const cards = buildDetailHtml(F_ENTRY, { kind: "govservices" }, "", false, { row: true, cards: true });
  assert.doesNotMatch(cards, />Institution</);
  assert.match(cards, /<div class="field-label">By the numbers<\/div>/);
  assert.doesNotMatch(cards, /Key figures/);
  const old = buildDetailHtml(F_ENTRY, { kind: "govservices" });
  assert.match(old, />Institution</);
  assert.match(old, />Key figures</);
});

test("cards mode: Estimated impact shows skim and full text, no More on the impact toggle (F11)", () => {
  const e = { ...F_ENTRY, section_summaries: { estimated_impact: "Skim." } };
  const cards = buildDetailHtml(e, { kind: "govservices" }, "", false, { row: true, cards: true });
  assert.ok(cards.includes('<div class="field-label">Estimated impact</div><div class="field-value"><p class="field-summary" data-fact="section_summaries/estimated_impact">Skim.</p>Delayed processing times.</div>'));
  assert.doesNotMatch(cards, /More on the impact/);
  assert.match(buildDetailHtml(e, { kind: "govservices" }), /More on the impact/);
});

test("cards mode: the impact caveat moves into the Estimated impact card (F12)", () => {
  for (const [kind, e] of [["govservices", { ...F_ENTRY, estimated_impact: { ...F_ENTRY.estimated_impact, caveat: "Rough estimate." } }],
      ["deregulation", { ...F_ENTRY, estimated_impact: undefined, estimated_health_impact: { ...F_ENTRY.estimated_impact, caveat: "Rough estimate." } }]]) {
    const cards = buildDetailHtml(e, { kind }, "", false, { row: true, cards: true });
    assert.ok(cards.includes('Delayed processing times.<p class="impact-caveat"><b>Caveat:</b> <em>Rough estimate.</em></p></div>'), kind);
    assert.doesNotMatch(cards, /Caveat on the impact/, kind);
    const old = buildDetailHtml(e, { kind });
    assert.match(old, /Caveat on the impact/, kind + " (no cards)");
    assert.doesNotMatch(old, /impact-caveat/, kind + " (no cards)");
  }
});

// F14: no Status card in cards mode when the entry has key_events, so the F13
// test below uses entries without key_events (the case that keeps the card).
test("cards mode: Status shows skim and full status, no More on the status toggle (F13)", () => {
  for (const kind of ["govservices", "deregulation"]) {
    const e = { ...F_ENTRY, status: "Full status text.", section_summaries: { status: "Status skim." } };
    const cards = buildDetailHtml(e, { kind }, "", false, { row: true, cards: true });
    assert.ok(cards.includes('<div class="field-label">Status</div><div class="field-value"><p class="field-summary" data-fact="section_summaries/status">Status skim.</p><p>Full status text.</p></div>'), kind);
    assert.doesNotMatch(cards, /More on the status/, kind);
    assert.match(buildDetailHtml(e, { kind }), /More on the status/, kind + " (no cards)");
  }
});

test("cards mode: no Status card when the entry has a timeline; kept without one (F14)", () => {
  const ke = [{ date: "2026-01-01", text: "Event", sources: [] }];
  for (const [kind, e] of [["govservices", F_ENTRY],
      ["deregulation", { ...F_ENTRY, estimated_impact: undefined, estimated_health_impact: F_ENTRY.estimated_impact }],
      ["prosecution", { incident_summary: "Story.", status: "Pending.", sources: [] }]]) {
    const withTl = buildDetailHtml({ ...e, key_events: ke }, { kind }, "", false, { row: true, cards: true });
    assert.doesNotMatch(withTl, /field-label">Status</, kind);
    if (kind !== "prosecution") assert.match(withTl, /<div class="field-group entry-main-card"><div class="field-label">Estimated impact/, kind);
    const noTl = buildDetailHtml(e, { kind }, "", false, { row: true, cards: true });
    assert.match(noTl, /field-label">Status</, kind + " (no timeline)");
    assert.match(buildDetailHtml({ ...e, key_events: ke }, { kind }), /field-label">Status</, kind + " (no cards)");
  }
});

test("cards mode: a long full story is split into several paragraphs; without cards it is one (F18)", () => {
  const long = Array.from({ length: 20 }, (_, i) => `This is sentence ${i} of a long story with enough words in it.`).join(" ");
  const e = { ...F_ENTRY, what_changed: long };
  const count = html => (html.match(/<p>This is sentence/g) || []).length;
  assert.ok(count(buildDetailHtml(e, { kind: "govservices" }, "", false, { row: true, cards: true })) > 1);
  assert.equal(count(buildDetailHtml(e, { kind: "govservices" })), 1);
});

test("cards mode: Confidence note summary sits inside the closed box, not after it (F19)", () => {
  const e = { ...F_ENTRY, confidence_note: "HIGH confidence.", section_summaries: { confidence_note: "Well sourced." } };
  for (const kind of ["govservices", "deregulation"]) {
    const cards = buildDetailHtml(e, { kind }, "", false, { row: true, cards: true });
    const det = cards.slice(cards.indexOf('<details class="field-toggle"><summary class="field-label">Confidence note'));
    const inside = det.slice(0, det.indexOf("</details>"));
    assert.ok(inside.includes("Well sourced."), kind);
    assert.equal(cards.split("Well sourced.").length - 1, 1, kind);
    const old = buildDetailHtml(e, { kind });
    assert.match(old, /<\/details><p class="field-summary" data-fact="section_summaries\/confidence_note">Well sourced\.<\/p>/, kind + " (no cards)");
  }
});

test("cards mode: CLA Anticipated Defense gets its own box; Rebuttal is a sublabel (F20)", () => {
  const e = { incident_summary: "Story.", status: "Pending.", cause: "Pattern.", rebuttal_anticipated: "Defense.", comeback: "Rebuttal.", sources: [] };
  const cards = buildDetailHtml(e, { kind: "prosecution" }, "", false, { row: true, cards: true });
  assert.ok(cards.includes('<div class="field-group entry-main-card pattern-card"><div class="field-label">Broader Pattern</div><div class="field-value">Pattern.</div></div>' +
    '<div class="field-group entry-main-card pattern-card"><div class="field-label">Anticipated Defense</div><div class="field-value">Defense.</div>' +
    '<div class="field-label field-sublabel">TAP\'s Rebuttal</div><div class="field-value">Rebuttal.</div></div>'));
  const old = buildDetailHtml(e, { kind: "prosecution" });
  assert.ok(old.includes('Pattern.</div><div class="field-label">Anticipated Defense</div>'));
});

test("cards mode: no Violation/Concern Type / At issue box; the opened top block's line carries it (F22)", () => {
  const e = { incident_summary: "Story.", status: "Pending.", cause: "P.", rebuttal_anticipated: "D.", comeback: "R.", offense_category: "War Powers Resolution Violation", sources: [] };
  const cards = buildDetailHtml(e, { kind: "prosecution" }, "", false, { row: true, cards: true });
  assert.doesNotMatch(cards, /At issue|War Powers Resolution Violation/);
  assert.doesNotMatch(cards, /Violation\/Concern Type/);
  assert.match(buildDetailHtml(e, { kind: "prosecution" }, "", false, { row: true }), /Violation\/Concern Type/);
});

// Court outcome (2026-12-04 spec): a Cabinet-Level concern that is Court ruled
// shows the outcome phrase in the detail card and the row tooltip.
test("Cabinet-Level concern: court_outcome replaces the caveat on Court ruled", () => {
  const entry = { offense_category: "Other/Unclassified", concern_type: "Press Freedom / Newsgathering Interference",
    status_stage: "Court ruled", court_outcome: "struck-rule", status_category: "x", incident_summary: "x", status: "x" };
  const html = buildDetailHtml(entry, { kind: "prosecution" });
  assert(html.includes("Press Freedom / Newsgathering Interference <em>(a court struck down the protection)</em>"));
  assert.equal(violationConcernTipSuffix(entry, { kind: "prosecution" }),
    " · Violation/Concern Type: Press Freedom / Newsgathering Interference (a court struck down the protection)");
});

// Multi-source Reporting items list every source in the opened view (2026-12-04).
test("tracker (Reporting) opened view links every source, labelled Sources", () => {
  const entry = { what_happened: "X.", source_name: "AP", source_url: "https://ap.example/1",
    source_names: ["AP", "Reuters"], source_urls: ["https://ap.example/1", "https://reuters.example/2"] };
  const html = buildDetailHtml(entry, { kind: "tracker" }, "", false);
  assert(html.includes('<div class="field-label">Sources</div>'));
  assert(html.includes('href="https://reuters.example/2"') && html.includes(">Reuters</a>"));
});

test("tracker (Reporting) source with no usable URL is plain text", () => {
  const entry = { what_happened: "X.", source_names: ["AP", "Memo"], source_urls: ["https://ap.example/1", null] };
  const html = buildDetailHtml(entry, { kind: "tracker" }, "", false);
  assert(html.includes("<li>Memo</li>"));
});

// Legal status (2026-12-05, Task 4): side card and row tooltip for a Cabinet-Level
// entry listed in Possible Illegality use the law-based labels, never the raw type.
test("Cabinet-Level listed in Possible Illegality: side card and tip show legal-status labels, not the raw Violation Type", () => {
  const entry = { id: "e1", offense_category: "Hatch Act Violation by a senior official", status_category: "x", incident_summary: "x", status: "x" };
  const ill = { laws: { "hatch-act": { name: "Hatch Act" }, "ethics": { name: "Ethics Act" } },
    entries: { e1: [{ law: "ethics", legal_status: "possible" }, { law: "hatch-act", legal_status: "alleged" }] } };
  const cla = { kind: "prosecution", idField: "id" };
  const card = buildViolationConcernCardHtml(entry, hlPlainForCard, "", ill);
  assert(card.includes("Violation alleged: Hatch Act + Possible violation: Ethics Act"), card);
  assert(!card.includes("Hatch Act Violation"));
  const tip = violationConcernTipSuffix(entry, cla, ill);
  assert.equal(tip, " · Violation/Concern Type: Violation alleged: Hatch Act; Possible violation: Ethics Act");
  // Same entry through the detail view (row mode shows the card) with opts.ill.
  const html = buildDetailHtml(entry, cla, undefined, undefined, { row: true, ill });
  assert(html.includes("Violation alleged: Hatch Act") && !html.includes("Hatch Act Violation"));
  // ill omitted: unchanged.
  assert(buildViolationConcernCardHtml(entry, hlPlainForCard, "").includes("Hatch Act Violation by a senior official"));
});


// ---- Cross-Ex (2026-12-11): more_defenses fold in the Anticipated Defense card ----
function claEntry(extra) {
  return Object.assign({
    offense_category: "Obstruction",
    incident_summary: "Something happened.",
    status: "Pending.",
    confidence_note: "Moderate.",
    cause: "A pattern.",
    rebuttal_anticipated: "Def one.",
    comeback: "Reb one."
  }, extra || {});
}
const twoMore = [
  { defense: "Def two.", rebuttal: "Reb two.", basis: "on_record",
    sources: [{ url: "https://example.org/a", label: "Lowell statement" }] },
  { defense: "Def three.", rebuttal: "Reb three.", basis: "anticipated", sources: [] }
];
const CLA = { kind: "prosecution" };

test("cla no more_defenses renders no fold", () => {
  for (const opts of [undefined, { cards: true }]) {
    assert(!buildDetailHtml(claEntry(), CLA, "", false, opts).includes("more-defenses"));
  }
});

test("cla empty more_defenses renders no fold", () => {
  for (const opts of [undefined, { cards: true }]) {
    const e = claEntry({ more_defenses: [] });
    assert(!buildDetailHtml(e, CLA, "", false, opts).includes("more-defenses"));
    assert.equal(buildDetailHtml(e, CLA, "", false, opts), buildDetailHtml(claEntry(), CLA, "", false, opts));
  }
});

test("cla two more_defenses fold after pair one", () => {
  for (const opts of [undefined, { cards: true }]) {
    const result = buildDetailHtml(claEntry({ more_defenses: twoMore }), CLA, "", false, opts);
    const fold = result.indexOf('<details class="more-defenses"');
    assert(fold > -1, "fold present");
    assert(result.indexOf("Reb one.") < fold, "pair one before the fold");
    assert(result.includes("2 more defenses TAP anticipated"));
    for (const t of ["Def two.", "Reb two.", "Def three.", "Reb three.", "Lowell statement"]) {
      assert(result.indexOf(t) > fold, t + " inside the fold");
    }
    assert(result.includes('href="https://example.org/a"'));
    assert(!result.includes('<details class="more-defenses" open'), "closed without a search hit");
  }
});

test("cla one more_defense singular wording", () => {
  const result = buildDetailHtml(claEntry({ more_defenses: [twoMore[0]] }), CLA, "", false);
  assert(result.includes("1 more defense TAP anticipated"));
  assert(!result.includes("1 more defenses"));
});

test("cla more_defenses search hit opens fold", () => {
  for (const opts of [undefined, { cards: true }]) {
    const result = buildDetailHtml(claEntry({ more_defenses: twoMore }), CLA, "Reb two", false, opts);
    assert(result.includes('<details class="more-defenses" open>'));
    assert(result.indexOf("<mark", result.indexOf('<details class="more-defenses"')) > -1);
  }
});

test("cla more_defenses search hit in a source label opens fold", () => {
  const result = buildDetailHtml(claEntry({ more_defenses: twoMore }), CLA, "Lowell", false);
  assert(result.includes('<details class="more-defenses" open>'));
});

test("cla more_defenses bad url not linked", () => {
  const md = [{ defense: "D.", rebuttal: "R.", basis: "on_record", sources: [{ url: "javascript:alert(1)", label: "x" }] }];
  const result = buildDetailHtml(claEntry({ more_defenses: md }), CLA, "", false);
  assert(!result.includes("javascript:"));
});

test("cla more_defenses bold renders like comeback", () => {
  const md = [{ defense: "A **key point** here", rebuttal: "R.", basis: "anticipated", sources: [] }];
  const result = buildDetailHtml(claEntry({ more_defenses: md }), CLA, "", false);
  const viaComeback = buildDetailHtml(claEntry({ comeback: "A **key point** here" }), CLA, "", false);
  assert(viaComeback.includes("<strong>key point</strong>"), "comeback bold path");
  assert(result.slice(result.indexOf('class="more-defenses"')).includes("<strong>key point</strong>"));
});

test("cla more_defenses fold not field-toggle and labels inside it", () => {
  for (const opts of [undefined, { cards: true }]) {
    const result = buildDetailHtml(claEntry({ more_defenses: twoMore }), CLA, "", false, opts);
    const start = result.indexOf('<details class="more-defenses"');
    const end = result.indexOf("</details>", start);
    const fold = result.slice(start, end);
    assert(!fold.includes("field-toggle"));
    // Every label in the fold is a sublabel, so foldOpenedSections' summary
    // (which reads non-sublabel labels outside nested <details>) stays
    // "Anticipated Defense".
    const labels = fold.match(/class="[^"]*field-label[^"]*"/g) || [];
    assert.equal(labels.length, 4);
    for (const l of labels) assert(l.includes("field-sublabel"), l);
  }
});

// Brief-check tag (spec: docs/superpowers/specs/2026-12-19-brief-check-tag-design.md in tap-data).
function briefCheckEntry(extra) {
  return Object.assign({
    id: "some-rule-id",
    rule_name: "Some Rule",
    last_verified: "2026-12-23",
    primary_proponent: {},
    estimated_health_impact: {},
  }, extra);
}
const briefCheckCfg = { kind: "deregulation", idField: "id", titleField: "rule_name" };

test("brief_check tag follows the date", () => {
  const result = buildDetailHtml(briefCheckEntry({ brief_check: "2026-12-23" }), briefCheckCfg);
  assert(result.includes('<span class="field-value">Last updated and verified 2026-12-23<span class="brief-check-tag"> · <button type="button" class="brief-check-btn" aria-expanded="false" title="Rechecked briefly while full updates were paused; a full recheck is queued.">brief check</button></span></span>'));
});

// Phones show no hover titles, so the tag is a button that opens the same
// text as a line under the date (2026-12-19 deferred minor).
test("brief_check tag carries a hidden note that a tap opens", () => {
  const result = buildDetailHtml(briefCheckEntry({ brief_check: "2026-12-23" }), briefCheckCfg);
  assert(result.includes('</span><span class="brief-check-note" hidden>Rechecked briefly while full updates were paused; a full recheck is queued.</span><button class="suggest-submit-btn request-update-btn"'));
});

test("no note without brief_check", () => {
  const result = buildDetailHtml(briefCheckEntry({}), briefCheckCfg);
  assert(!result.includes("brief-check-note"));
});

test("no tag without brief_check", () => {
  const result = buildDetailHtml(briefCheckEntry({}), briefCheckCfg);
  assert(!result.includes("brief-check-tag"));
  assert(result.includes('<span class="field-value">Last updated and verified 2026-12-23</span>'));
});

test("no tag for a malformed brief_check", () => {
  for (const bad of ["bad", 20261223, null, "2026-13-45"]) {
    const result = buildDetailHtml(briefCheckEntry({ brief_check: bad }), briefCheckCfg);
    assert(!result.includes("brief-check-tag"), "no tag for " + JSON.stringify(bad));
  }
});

// Copy-text button on the opened entry's full-story card (Joe 2026-12-19:
// copy the story out to read aloud in another app). Cards mode only.
test("cards mode: full-story card starts with Listen (hidden) and Copy text buttons", () => {
  const cards = buildDetailHtml(F_ENTRY, { kind: "govservices" }, "", false, { row: true, cards: true });
  const at = cards.indexOf('<div class="field-group entry-main-card opened-story">');
  assert.ok(at !== -1);
  assert.ok(cards.startsWith('<div class="field-group entry-main-card opened-story"><div class="story-tools">' +
    '<button type="button" class="share-link-btn story-listen-btn" title="Listen to the full story" hidden>🔊 Listen</button>' +
    '<button type="button" class="share-link-btn story-copy-btn" title="Copy the full story as plain text">📋 Copy text</button></div>', at));
});

test("no Copy text button outside cards mode", () => {
  assert.doesNotMatch(buildDetailHtml(F_ENTRY, { kind: "govservices" }), /story-copy-btn|story-listen-btn/);
});
