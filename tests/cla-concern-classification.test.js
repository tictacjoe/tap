const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function extractFunction(source, name) {
  const startMarker = `/* ${name}:start */`;
  const endMarker = `/* ${name}:end */`;
  const start = source.indexOf(startMarker);
  const end = source.indexOf(endMarker);
  if (start === -1 || end === -1) throw new Error(`Markers for ${name} not found in index.html`);
  return source.slice(start + startMarker.length, end);
}

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
function extractByFunctionName(name) {
  const m = source.slice(source.indexOf("function " + name));
  let i = m.indexOf("{"), depth = 0, end = -1;
  for (let j = i; j < m.length; j++) { if (m[j] === "{") depth++; if (m[j] === "}") { depth--; if (depth === 0) { end = j; break; } } }
  if (end === -1) throw new Error(`function ${name} not found`);
  return m.slice(0, end + 1);
}
const classifyOffenseCategory = (0, eval)(`(${extractByFunctionName("classifyOffenseCategory")})`);
const classifyConcernType = (0, eval)(`(${extractByFunctionName("classifyConcernType")})`);

// 2026-09-21 narrowing pass: real cases pulled from the residual Other/Unclassified bucket,
// verified against the entry's own actual offense_category text -- not invented examples.
test("classifyOffenseCategory recognizes the new statute/doctrine-named patterns", () => {
  assert.equal(classifyOffenseCategory("Foreign Emoluments Clause (U.S. Const. art. I, sec. 9, cl. 8)"), "Foreign Emoluments Clause Violation");
  assert.equal(classifyOffenseCategory("Bypassing the War Powers Resolution -- conducting military strikes"), "War Powers Resolution Violation");
  assert.equal(classifyOffenseCategory("First Federal Raid of a Journalist's Home -- a Privacy Protection Act Violation"), "Privacy Protection Act Violation");
  assert.equal(classifyOffenseCategory("False Statement to Congress (potential concern under 18 U.S.C. §1001 if made with knowledge)"), "False Statement to Congress (18 U.S.C. § 1001)");
  assert.equal(classifyOffenseCategory("26 U.S.C. § 7217 -- federal law making it a felony for the President"), "IRS Non-Interference Violation (26 U.S.C. § 7217)");
  assert.equal(classifyOffenseCategory('circumventing 42 U.S.C. § 1975\'s requirement that the President designate the chair'), "Civil Rights Commission Act Violation (42 U.S.C. § 1975)");
  assert.equal(classifyOffenseCategory("Violation of a Federal Court Injunction (Kennedy Center Naming)"), "Federal Court Order Defiance");
  assert.equal(classifyOffenseCategory("a district court's contempt inquiry, not yet a finding"), "Federal Court Order Defiance");
  assert.equal(classifyOffenseCategory("Possible Violation of the Epstein Files Transparency Act -- DOJ missed the deadline"), "Epstein Files Transparency Act Violation");
  assert.equal(classifyOffenseCategory("the federal illegal-gratuities statute, 18 U.S.C. 201(c), as cited in watchdog complaints"), "Illegal Gratuities (18 U.S.C. § 201(c))");
  assert.equal(classifyOffenseCategory("Subpoenas quashed under the Tenth Amendment's anti-commandeering rule"), "Tenth Amendment (Anti-Commandeering) Violation");
  assert.equal(classifyOffenseCategory("Possible Fourth Amendment violation -- a court found likely success"), "Fourth Amendment Violation");
  // side-batch-IJ (2026-12-09): BOP transgender housing entry, court found likely success on the Eighth Amendment claim
  assert.equal(classifyOffenseCategory("Eighth Amendment (cruel and unusual punishment) -- a federal judge has repeatedly found that specific transgender women are likely to succeed"), "Eighth Amendment (Cruel and Unusual Punishment) Violation");
  // An APA finding named first keeps its earlier label (BOP gender-affirming-care entry)
  assert.equal(classifyOffenseCategory("likely arbitrary and capricious under the Administrative Procedure Act; the inmates' Eighth Amendment (cruel and unusual punishment) claims are undecided"), "APA Violation");
  // 2026-12-18 (owner call, round4-batch75): OLC Presidential Records Act opinion entry; the Federal Records Act rule stays separate
  assert.equal(classifyOffenseCategory("Presidential Records Act Violation (likely, per a preliminary injunction) / Executive Disregard of a Statute"), "Presidential Records Act Violation");
  // 2026-12-14 (owner call): Wyoming grand jury entry, dismissed on Fifth Amendment Grand Jury / Due Process grounds
  assert.equal(classifyOffenseCategory("Prosecutorial Misconduct Before a Grand Jury -- calling defendants 'murderers' to grand jurors"), "Grand Jury Misconduct (Fifth Amendment)");
  assert.equal(classifyOffenseCategory("Removals challenged under the Civil Service Reform Act"), "Civil Service Reform Act Violation");
  assert.equal(classifyOffenseCategory("Order exceeding presidential power under the Elections Clause, as courts found"), "Elections Clause Violation");
  assert.equal(classifyOffenseCategory("Alleged Federal Election Campaign Act soft-money violation"), "Federal Election Campaign Act Violation");
  assert.equal(classifyOffenseCategory("soft money barred by 52 U.S.C. § 30125(e)(1)(A), per an FEC complaint"), "Federal Election Campaign Act Violation");
  assert.equal(classifyOffenseCategory("Recalling commanders, raises Posse Comitatus Act Concerns"), "Posse Comitatus Act Concern");
  assert.equal(classifyOffenseCategory("Contested Exercise of D.C. Home Rule Act Emergency Authority"), "D.C. Home Rule Act Dispute");
  assert.equal(classifyOffenseCategory("Circumventing Senate Advice-and-Consent Review by Installing a Rejected Nominee"), "Senate Confirmation Bypass");
  assert.equal(classifyOffenseCategory("DHS Secretary Missed the 30-Day Corrective-Action Deadline Set by 10 U.S.C. 1034(f)(1) and 41 U.S.C. 4712(c)(1) in All 11 Substantiated Whistleblower Retaliation Cases, GAO Found"), "Whistleblower Protection Statute Violation");
  assert.equal(classifyOffenseCategory("Sanctions order held to violate the First Amendment's Free Speech Clause as applied to U.S. advocates"), "First Amendment (Free Speech) Violation");
  assert.equal(classifyOffenseCategory("Federal Procurement Authority Violation -- exercising contracting authority he did not legally hold"), "Federal Procurement Authority Violation");
});

test("classifyOffenseCategory is unaffected for entries that already matched an earlier rule", () => {
  assert.equal(classifyOffenseCategory("Hatch Act violation by a senior official"), "Hatch Act Violation");
  assert.equal(classifyOffenseCategory("A vindictive prosecution against a political critic"), "Selective/Vindictive Prosecution");
});

test("classifyConcernType recognizes the new concern patterns, on text with no named statute", () => {
  assert.equal(classifyConcernType("Part of a Documented Retribution Pattern Also Reaching Comey and James"), "Retaliation Against Critics or Political Opponents");
  assert.equal(classifyConcernType("Repeated Failure to Persuade D.C. Grand Juries to Indict in Cases Tied to Trump's Federal Policing Surge"), "Failed or Rejected Prosecution");
  assert.equal(classifyConcernType("Drawing Bipartisan Accusations of Obstructing Congressional Oversight of the Military"), "Congressional or Internal Oversight Obstructed");
  assert.equal(classifyConcernType("Press Freedom Advocates Warn Chills Journalism and Whistleblowing"), "Press Freedom / Newsgathering Interference");
  assert.equal(classifyConcernType("Public Health Service Commissioned Corps qualification standards disregarded in nomination"), "Appointment/Nomination With Undisclosed or Disqualifying Record");
  assert.equal(classifyConcernType("Foreign Self-Dealing -- a president's family member profiting"), "Self-Dealing or Undisclosed Financial Conflict");
  assert.equal(classifyConcernType("Personal/Recreational Misuse of FBI Aircraft Delaying Real Investigations"), "Misuse of Official Resources or Authority");
  assert.equal(classifyConcernType("Inhumane Conditions of Immigration Detention -- a DHS Inspector General report found"), "Immigration Enforcement Oversight Weakened");
  assert.equal(classifyConcernType("Alleged Obstruction/Cover-Up of a 2010 In-Custody Death"), "Alleged Obstruction or Cover-Up (Non-Adjudicated)");
  assert.equal(classifyConcernType("Evasion of Court-Ordered Testimony Regarding DOGE's Dismantlement of Federal Agencies"), "Evasion of Court-Ordered Testimony");
  assert.equal(classifyConcernType("no criminal or civil legal violation established; the order was issued while a separate court stay"), "Executive Action With No Established Legal Violation (Policy Dispute)");
});

test("classifyConcernType labels reprogramming over a congressional hold (2026-10-08)", () => {
  assert.equal(classifyConcernType("Reprogramming Congressionally Appropriated Foreign Military Financing Over a Committee Hold"), "Appropriations Purpose or Congressional Hold Bypassed");
});

test("classifyConcernType still falls back to Other/Unclassified for genuinely unmatched text", () => {
  assert.equal(classifyConcernType("Authorizing Live Artillery Fire Directly Over a Major Public Interstate Highway"), "Other/Unclassified");
});

test("the new rules do not change classification for any entry the site actually publishes", () => {
  // Regression guard: rerun both classifiers over the full published dataset and confirm the residual
  // "matched by neither classifier" bucket only shrank (88 -> 34 as of the 2026-09-21 narrowing pass),
  // never grew, and no entry that already had a real Violation Type lost it.
  // 34 -> 42 on 2026-10-07 from data alone: the tracker grew 273 -> 288 entries and rechecks reworded some
  // offense_category text; the current classifiers still give exactly 34 on the 2026-09-21 data (beea173).
  // 42 -> 0 later on 2026-10-07: rules appended to classifyConcernType for those 42 (see the next test);
  // compared over all 288 entries, no entry that already had a label changed. A new entry nothing matches
  // lands here again: give it a rule, or raise this number deliberately.
  // 0 -> 12 by 2026-10-18 (data drift + new entries); 12 -> 0 the same day with appended rules (see EXPECTED_2026_10_18).
  // 0 -> 11 by 2026-10-31 (9 new entries + 2 reworded); 11 -> 0 the same day with appended rules (see EXPECTED_2026_10_31_*).
  // 0 -> 8 by 2026-11-19 (7 new entries + 1 reworded); 8 -> 0 the same day with appended rules (see EXPECTED_2026_11_19_CONCERNS).
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  let residual = 0;
  for (const e of data) {
    const v = classifyOffenseCategory(e.offense_category);
    if (v === "Other/Unclassified" && classifyConcernType(e.offense_category) === "Other/Unclassified") residual++;
  }
  assert.equal(residual, 0, "residual Other/Unclassified count drifted -- update this number deliberately if the ruleset or data changed");
});

// 2026-10-07: rules appended to classifyConcernType for the 42 entries matched by neither classifier.
// Appended rules only see text every earlier rule missed, so no already-classified entry can move.
const EXPECTED_2026_10_07 = {
  "blanche-doj-hundreds-voter-investigations-2026": "Federal Reach Into Election Administration",
  "dhs-unlawful-voter-initiative-uscis-2026": "Federal Reach Into Election Administration",
  "doj-voter-data-lawsuits-election-records-preservation-2025-2026": "Federal Reach Into Election Administration",
  "trump-election-eo-14248-military-voters-2025": "Federal Reach Into Election Administration",
  "blanche-phang-epstein-files-court-orders-2026": "Noncompliance With Court Orders or Statutory Deadlines",
  "doj-fbi-epstein-files-delay-presentation-2026": "Noncompliance With Court Orders or Statutory Deadlines",
  "ice-minnesota-metro-surge-court-order-violations-2026": "Noncompliance With Court Orders or Statutory Deadlines",
  "lutnick-commerce-health-insurance-stripped-2025": "Noncompliance With Court Orders or Statutory Deadlines",
  "hegseth-undisclosed-jordan-strikes-2026": "Information Withheld From the Public",
  "trump-maga-inc-super-pac-control-2026": "Alleged Campaign-Finance Violation (Non-Adjudicated)",
  "bondi-doj-carl-charles-lambda-legal-indictment-2025": "Investigative Power Used Against Critics/Institutions",
  "dhs-capi-subpoena-la-county-2025": "Investigative Power Used Against Critics/Institutions",
  "olsen-white-house-2020-election-referrals-2026": "Investigative Power Used Against Critics/Institutions",
  "pirro-special-grand-jury-reflecting-pool-2026": "Investigative Power Used Against Critics/Institutions",
  "dugan-judge-ice-obstruction-prosecution-2025": "Institutional Independence / Prosecutorial Integrity Concern",
  "rosen-don-lemon-church-protest-prosecution-2026": "Press Freedom / Newsgathering Interference",
  "bondi-doj-renee-good-widow-investigation-2026": "Alleged Obstruction or Cover-Up (Non-Adjudicated)",
  "exum-martinez-midway-blitz-shooting-evidence-2025": "Public Misrepresentation to Public or Congress",
  "doj-birthright-citizenship-segregationist-arguments-2026": "Civil Liberties / Discriminatory Targeting Concern",
  "doj-prairieland-antifa-terrorism-prosecutions-2026": "Civil Liberties / Discriminatory Targeting Concern",
  "trump-us-citizen-deportation-proposal-2025": "Due Process Concern",
  "dhs-staffer-hegseth-security-double-standard-2025": "Retaliation Against Critics or Political Opponents",
  "gabbard-directors-initiatives-group-2026": "Retaliation Against Critics or Political Opponents",
  "miccosukee-tribe-everglades-veto-alligator-alcatraz-2025": "Retaliation Against Critics or Political Opponents",
  "trump-foreign-judiciary-sanctions-pattern-2025": "Retaliation Against Critics or Political Opponents",
  "homan-fbi-bribery-sting-doj-shutdown-2024-2025": "Public Integrity Concern",
  "rfk-jr-donor-gifts-book-advances-2026": "Public Integrity Concern",
  "camp-pendleton-live-fire-i5-shrapnel-2025": "Misuse of Official Resources or Authority",
  "patel-erica-knight-personal-publicist-fbi-payroll-2025": "Misuse of Official Resources or Authority",
  "patel-milan-olympics-jet-2026": "Misuse of Official Resources or Authority",
  "mcmahon-education-dept-activist-capture-2025-2026": "Politicized or Unqualified Appointment/Hiring",
  "ice-mask-anonymity-policy-impersonation-crimes-2025-2026": "Immigration Enforcement Oversight Weakened",
  "ice-newark-pursuit-crash-2026": "Immigration Enforcement Oversight Weakened",
  "coast-guard-swastika-policy-reversal-2026": "Institutional Accountability Concern (General)",
  "grenell-rubio-venezuela-swap-collapse-2025": "Institutional Accountability Concern (General)",
  "bondi-doj-23000-declinations-2026": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "dea-maltz-mexico-strike-proposal-2025": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "gabbard-odni-reorganization-covert-officer-exposure-2025": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "hegseth-grok-pentagon-ai-safeguards-2026": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "hegseth-national-defense-strategy-china-pivot-caine-dissent-2025": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "private-sector-hackback-authorization-2026": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "trump-ukraine-intel-arms-pause-oval-office-clash-2025": "Executive Action With No Established Legal Violation (Policy Dispute)",
};

// Entries pinned below that later moved to another tracker (TFS, DAI cutovers) are no
// longer CLA entries, so they are skipped; moved-ids.json is the record of every move.
const MOVED_OUT_OF_CLA = new Set(Object.entries(
  JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "moved-ids.json"), "utf8")))
  .filter(([, m]) => m.from === "prosecution").map(([id]) => id));

// Concern entries later reclassified as alleged legal violations under the
// Possible Illegality owner rule (Joe, 2026-11-19: when a specific law
// plausibly applies, the entry's offense_category is rewritten to name it).
// They are skipped by the pinned-concern checks and must now carry a Violation Type.
// (boutros-broadview-six was reverted to a concern 2026-11-19: owner call, no contempt finding yet.)
const RECLASSIFIED_TO_VIOLATION = new Set([
  "doj-maurene-comey-firing-2025-2026",
  "doj-voter-data-lawsuits-election-records-preservation-2025-2026",
  "hegseth-pentagon-press-credentialing-restrictions-2025",
  "mullin-save-system-voter-roll-scrub-2026",
  // illegality-IL3 (2026-11-20)
  "patel-bondi-arctic-frost-agents-lawsuit-2026",
  "rosen-don-lemon-church-protest-prosecution-2026",
  // illegality-IL3b (2026-11-20): new Epstein Act and 18 U.S.C. 201(c) rules
  "doj-fbi-epstein-files-delay-presentation-2026",
  "blanche-phang-epstein-files-court-orders-2026",
  "carr-fcc-paramount-gala-gifts-ethics-complaints-2026",
  // illegality-IL5 (2026-11-20)
  "bondi-doj-renee-good-widow-investigation-2026",
  "doge-chatgpt-grant-cuts-deposition-2026",
  "doj-fema-nyc-migrant-shelter-subpoenas-2025",
  // illegality-IL5r (2026-11-20): new Tenth/Fourth Amendment rules
  "doj-walz-frey-subpoenas-quashed-2026",
  "doj-nyu-langone-trans-care-subpoena-2026",
  // illegality-IL6 (2026-11-20)
  "national-trust-white-house-ballroom-lawsuit-2025",
  "noem-perjury-referral-2026",
  // illegality-IL7r (2026-11-20): new Elections Clause and FECA rules
  "trump-election-eo-14248-military-voters-2025",
  "trump-maga-inc-super-pac-control-2026",
  // illegality-IL7 (2026-11-20)
  "trump-gender-affirming-care-eo-2025",
  // side-batch-GY (2026-11-21, owner call confirmed): 18 U.S.C. 208 named
  "rfk-jr-donor-gifts-book-advances-2026",
  // 2026-11-21 (owner call): new whistleblower-statute rule (10 U.S.C. 1034 / 41 U.S.C. 4712)
  "gao-dhs-whistleblower-investigation-2026",
  // 2026-11-21 (owner call): new Free Speech Clause rule
  "trump-foreign-judiciary-sanctions-pattern-2025",
  // round4-batch75 (2026-12-18, owner call): new Presidential Records Act rule
  "gaiser-olc-presidential-records-act-opinion-2026",
  // side-batch-JM owner call (Joe): the entry names the alleged APA and Fifth Amendment
  // claims and has an illegality file, so it carries a Violation Type.
  "gabbard-odni-reorganization-covert-officer-exposure-2025",
  // side-batch-JZ (Joe, 2026-12-23): both name 10 U.S.C. 618(d)/629(a) as a possible violation.
  "hegseth-promotions-blocked-2026",
  "hegseth-navy-promotion-list-2026",
]);

test("entries reclassified under the 2026-11-19 owner rule now have a Violation Type", () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  const byId = Object.fromEntries(data.map(e => [e.id, e]));
  for (const id of RECLASSIFIED_TO_VIOLATION) {
    assert.ok(byId[id], `${id} is not in the published data`);
    assert.notEqual(classifyOffenseCategory(byId[id].offense_category), "Other/Unclassified", id);
  }
});

test("each of the 42 previously unmatched published entries gets its 2026-10-07 concern type", () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  const byId = Object.fromEntries(data.map(e => [e.id, e]));
  const wrong = [];
  for (const [id, label] of Object.entries(EXPECTED_2026_10_07)) {
    if (MOVED_OUT_OF_CLA.has(id) || RECLASSIFIED_TO_VIOLATION.has(id)) continue;
    const e = byId[id];
    assert.ok(e, `${id} is not in the published data`);
    assert.equal(classifyOffenseCategory(e.offense_category), "Other/Unclassified", `${id} now has a Violation Type`);
    const got = classifyConcernType(e.offense_category);
    if (got !== label) wrong.push(`${id}: got ${got}`);
  }
  assert.deepEqual(wrong, []);
});

// 2026-10-18: rules appended to classifyConcernType for the 12 entries matched by neither
// classifier (data drift since 2026-10-07 plus the new Carr gala-gifts entry). Compared over
// all 307 published entries, only these 12 changed classification.
const EXPECTED_2026_10_18 = {
  "blanche-rubio-betancourt-probe-closure-venezuela-oil-2026": "Institutional Independence / Prosecutorial Integrity Concern",
  "miller-fbi-counterterrorism-conference-proia-2026": "Institutional Independence / Prosecutorial Integrity Concern",
  "selig-cftc-iran-oil-trades-referral-retraction-2026": "Institutional Independence / Prosecutorial Integrity Concern",
  "carr-fcc-paramount-gala-gifts-ethics-complaints-2026": "Public Integrity Concern",
  "dhs-hsi-voter-registration-nonprofit-probe-2026": "Federal Reach Into Election Administration",
  "fbi-ohio-organizing-collaborative-raid-2026": "Federal Reach Into Election Administration",
  "hegseth-osc-betancourt-nabep-stake-2026": "Disputed Statutory Authority (Non-Adjudicated)",
  "trump-russian-diesel-import-ban-waiver-2026": "Disputed Statutory Authority (Non-Adjudicated)",
  "kollitides-alvarez-marsal-pentagon-contracts-2026": "Conflict of Interest / Undisclosed Ties (Non-Adjudicated)",
  "mullin-hsi-ilhan-omar-home-search-2026": "Retaliation Against Critics or Political Opponents",
  "noem-daedalus-aircraft-donor-contract-2026": "Contracting Integrity Concern (Non-Adjudicated)",
  "salus-dhs-self-deportation-contract-2026": "Contracting Integrity Concern (Non-Adjudicated)",
};

test("each of the 12 previously unmatched published entries gets its 2026-10-18 concern type", () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  const byId = Object.fromEntries(data.map(e => [e.id, e]));
  const wrong = [];
  for (const [id, label] of Object.entries(EXPECTED_2026_10_18)) {
    if (MOVED_OUT_OF_CLA.has(id) || RECLASSIFIED_TO_VIOLATION.has(id)) continue;
    const e = byId[id];
    assert.ok(e, `${id} is not in the published data`);
    assert.equal(classifyOffenseCategory(e.offense_category), "Other/Unclassified", `${id} now has a Violation Type`);
    const got = classifyConcernType(e.offense_category);
    if (got !== label) wrong.push(`${id}: got ${got}`);
  }
  assert.deepEqual(wrong, []);
});

// 2026-10-31: the 11 entries (of 290) neither classifier matched. Nine are new since
// 2026-10-18; two are data drift that had silently dropped a label they used to get
// (Kennedy Center reworded to "Held to Violate"; Pirro reworded to "were suspended") --
// restored to the same labels they had. Entries whose own text alleges a violation
// (a court finding, formal bar charges, a named statute it "would conflict with") get a
// Violation Type, so the site never tags them "(no legal claim)";
// entries whose text disclaims one get a concern type.
const EXPECTED_2026_10_31_VIOLATIONS = {
  "trump-kennedy-center-injunction-violation-2026": "Federal Court Order Defiance",
  "blanche-essayli-cdcal-de-facto-us-attorney-2025-2026": "Senate Confirmation Bypass",
  "ed-martin-dc-bar-georgetown-dei-charges-2026": "Attorney Discipline Charges (Not Adjudicated)",
  "rubio-state-dept-diplomat-voting-history-questions-2026": "Foreign Service Act Violation",
};
const EXPECTED_2026_10_31_CONCERNS = {
  "pirro-taranto-jan6-mob-rioters-memo-suppression-2025": "Retaliation Against Critics or Political Opponents",
  "carr-fcc-fake-polls-broadcaster-warning-2026": "Press Freedom / Newsgathering Interference",
  "dhillon-doj-school-desegregation-cases-dropped-2025-2026": "Executive Action With No Established Legal Violation (Policy Dispute)",
  "doj-alaska-senate-certification-suit-2026": "Federal Reach Into Election Administration",
  "mullin-doj-voting-machine-eric-probe-request-2026": "Federal Reach Into Election Administration",
  "patel-fbi-ufc-sole-source-training-contract-2026": "Contracting Integrity Concern (Non-Adjudicated)",
  "trump-doj-fraud-tip-rewards-2026": "Misuse of Official Resources or Authority",
};

test("each of the 11 previously unmatched published entries gets its 2026-10-31 label", () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  const byId = Object.fromEntries(data.map(e => [e.id, e]));
  const wrong = [];
  for (const [id, label] of Object.entries(EXPECTED_2026_10_31_VIOLATIONS)) {
    if (MOVED_OUT_OF_CLA.has(id) || RECLASSIFIED_TO_VIOLATION.has(id)) continue;
    assert.ok(byId[id], `${id} is not in the published data`);
    const got = classifyOffenseCategory(byId[id].offense_category);
    if (got !== label) wrong.push(`${id}: violation got ${got}`);
  }
  for (const [id, label] of Object.entries(EXPECTED_2026_10_31_CONCERNS)) {
    if (MOVED_OUT_OF_CLA.has(id) || RECLASSIFIED_TO_VIOLATION.has(id)) continue;
    assert.ok(byId[id], `${id} is not in the published data`);
    const e = byId[id];
    const off = classifyOffenseCategory(e.offense_category);
    if (off !== "Other/Unclassified") { wrong.push(`${id}: now has Violation Type ${off}`); continue; }
    const got = classifyConcernType(e.offense_category);
    if (got !== label) wrong.push(`${id}: concern got ${got}`);
  }
  assert.deepEqual(wrong, []);
});

// 2026-11-19: the 8 entries (of 305) neither classifier matched. Seven are new since
// 2026-10-31; one is data drift (the GAO/DHS whistleblower entry, reworded to "GAO
// Investigation Into DHS's Handling...") restored to the label it had. Every one's own
// text disclaims a legal violation, so each gets a concern type, drawn from the
// existing concern vocabulary (no new labels).
const EXPECTED_2026_11_19_CONCERNS = {
  "doj-harvard-admissions-records-suit-dismissed-2026": "Investigative Power Used Against Critics/Institutions",
  "doj-harvard-antisemitism-title-vi-suit-dismissed-2026": "Investigative Power Used Against Critics/Institutions",
  "gao-dhs-whistleblower-investigation-2026": "Congressional or Internal Oversight Obstructed",
  "grenell-kennedy-center-donation-allegation-2026": "Public Integrity Concern",
  "lutnick-megaspeed-nvidia-chip-diversion-2026": "Conflict of Interest / Undisclosed Ties (Non-Adjudicated)",
  "rfk-jr-kratom-mgpi-ban-reversal-2026": "Public Integrity Concern",
  "trump-us-attorneys-opponent-prosecutions-2026": "Institutional Independence / Prosecutorial Integrity Concern",
  "witkoff-kushner-russian-gas-ukraine-sanctions-2026": "Executive Action With No Established Legal Violation (Policy Dispute)",
};

test("each of the 8 previously unmatched published entries gets its 2026-11-19 label", () => {
  const data = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "data", "prosecution.json"), "utf8"));
  const byId = Object.fromEntries(data.map(e => [e.id, e]));
  const wrong = [];
  for (const [id, label] of Object.entries(EXPECTED_2026_11_19_CONCERNS)) {
    if (MOVED_OUT_OF_CLA.has(id) || RECLASSIFIED_TO_VIOLATION.has(id)) continue;
    assert.ok(byId[id], `${id} is not in the published data`);
    const e = byId[id];
    const off = classifyOffenseCategory(e.offense_category);
    if (off !== "Other/Unclassified") { wrong.push(`${id}: now has Violation Type ${off}`); continue; }
    const got = classifyConcernType(e.offense_category);
    if (got !== label) wrong.push(`${id}: concern got ${got}`);
  }
  assert.deepEqual(wrong, []);
});

// 2026-11-23 owner call (side queue IL2/IL3): text that names the First Amendment
// only as a concern routes to the concern classifier, not First Amendment Retaliation.
test("First Amendment named only as a concern is a concern, not a violation", () => {
  const cases = [
    "Retaliatory/Chilling Personnel Action Against Protected Speech (potential First Amendment retaliation concern; due-process concern) -- NOT charged",
    "Viewpoint-Based Retaliation Against Academic Institutions -- potential First Amendment concern given the explicitly ideological stated rationale",
    "Forcible removal of a sitting U.S. Senator (potential First Amendment/congressional-oversight retaliation concern; no charges filed)",
    "a directive implicating Congress's Article I oversight power and the First Amendment. Directing an investigation is not itself unlawful",
  ];
  for (const t of cases) {
    assert.equal(classifyOffenseCategory(t), "Other/Unclassified");
    assert.equal(classifyConcernType(t), "Retaliation Against Critics or Political Opponents");
  }
  // Alleged or found violations keep the violation label.
  assert.equal(classifyOffenseCategory("First Amendment Retaliation and Fifth Amendment Due Process Violations Alleged in the Firings"), "First Amendment Retaliation");
  assert.equal(classifyOffenseCategory("Retaliation against protected federal whistleblowers -- potential violation of the Whistleblower Protection Act and First Amendment"), "First Amendment Retaliation");
});

// 2026-11-23 (side queue, Rosen NSPM-7 entry): plural "concerns" and the
// freedom-of-association wording get the civil-liberties concern label.
test("First Amendment freedom-of-association concerns are a civil-liberties concern", () => {
  const t = "Use of Federal Conspiracy Charges to Criminalize Protest Organizing -- raising First Amendment freedom-of-association concerns";
  assert.equal(classifyOffenseCategory(t), "Other/Unclassified");
  assert.equal(classifyConcernType(t), "Civil Liberties / Discriminatory Targeting Concern");
});

// 2026-12-02 (side-batch-HQ, cla-unclassified): Bessent/Rubio Venezuela oil-fund entry.
test("foreign sovereign funds stewardship is a policy-dispute concern", () => {
  const t = "Stewardship and oversight of foreign sovereign funds in U.S. custody -- billions in Venezuelan oil revenue held and disbursed by Treasury and State under an emergency executive order. No law is alleged to have been broken";
  assert.equal(classifyOffenseCategory(t), "Other/Unclassified");
  assert.equal(classifyConcernType(t), "Executive Action With No Established Legal Violation (Policy Dispute)");
});

// 2026-12-10 (side-batch-IL, cla-unclassified): NPS Freedom 250 no-bid events entry
// (public-exigency exception to competitive procurement; same label as the other
// urgency-exception contract awards).
test("public-exigency procurement exception is a contracting-integrity concern", () => {
  const t = "Possible misuse of the public-exigency exception to competitive procurement, with a conflict-of-interest concern -- the National Park Service let a White House-preferred firm, whose partner was advising the President on the same events, take the lead role in 250th-anniversary events without competitive bidding; a watchdog attorney says the claimed exigency does not meet the regulations. Not alleged as a crime; no lawsuit, inspector general review or official finding has been reported";
  assert.equal(classifyOffenseCategory(t), "Other/Unclassified");
  assert.equal(classifyConcernType(t), "Contracting Integrity Concern (Non-Adjudicated)");
});

// 2026-12-05 (legal-status-at-issue, Task 6): 44 entries name a law although TAP's own screen
// found no possible illegality. A later data task prefixes their offense_category with this
// exact marker so the site shows them as concerns, not violations.
const SCREENED = "Concern, no violation listed: ";

test("the screened-out marker makes classifyOffenseCategory return Other/Unclassified (a concern)", () => {
  assert.equal(classifyOffenseCategory(SCREENED + "Alleged Hatch Act violation (5 U.S.C. §7323(a)(1))"), "Other/Unclassified");
  assert.equal(classifyOffenseCategory(SCREENED + "Bypassing the War Powers Resolution"), "Other/Unclassified");
});

test("without the marker, law-naming text still classifies as a violation type", () => {
  assert.equal(classifyOffenseCategory("Alleged Hatch Act violation (5 U.S.C. §7323(a)(1))"), "Hatch Act Violation");
  assert.equal(classifyOffenseCategory("Bypassing the War Powers Resolution"), "War Powers Resolution Violation");
  // Unprefixed concern wording is untouched by the new rules.
  assert.equal(classifyConcernType("Alleged Hatch Act violation (5 U.S.C. §7323(a)(1))"), "Other/Unclassified");
});

test("classifyConcernType maps a marked entry by the law it names", () => {
  const cases = [
    ["Alleged Hatch Act violation (5 U.S.C. §7323(a)(1))", "Hatch Act Concern"],
    ["Vindictive/Selective Prosecution (violates Due Process)", "Selective/Vindictive Prosecution Concern"],
    ["Bypassing the War Powers Resolution -- strikes", "War Powers Concern"],
    ["Federal Records Act compliance -- Signal auto-delete", "Federal Records Concern"],
    ["Conflict of Interest / Breach of Sworn Recusal Commitment", "Conflict of Interest / Undisclosed Ties (Non-Adjudicated)"],
    ["Foreign Emoluments Clause (U.S. Const. art. I, sec. 9, cl. 8) -- accepting a gift", "Emoluments Concern"],
    ["First Amendment Retaliation via Government Coercion of Private Actors", "First Amendment Concern"],
    ["Administrative Procedure Act Violation -- rule issued without notice and comment", "Administrative Procedure Concern"],
  ];
  for (const [text, label] of cases) {
    assert.equal(classifyOffenseCategory(SCREENED + text), "Other/Unclassified", text);
    assert.equal(classifyConcernType(SCREENED + text), label, text);
  }
});

test("a marked entry whose law has no new label falls back to the existing concern rules", () => {
  // Names no law with a dedicated concern label; the existing "due process" rule applies.
  assert.equal(classifyConcernType(SCREENED + "a due process problem"), "Due Process Concern");
});

test("marked text takes the law's label even when generic concern words also appear", () => {
  // "retaliation against" would otherwise hit the personnel-action rule first.
  assert.equal(classifyConcernType(SCREENED + "Alleged Hatch Act violation, retaliation against staff"), "Hatch Act Concern");
});

// Task 6 follow-up: the 10 remaining laws among the screened-out entries, one label each.
test("classifyConcernType labels the remaining screened-out law types", () => {
  const cases = [
    ["Potential Federal Advisory Committee Act (FACA, 5 U.S.C. App.) transparency violations", "Federal Advisory Committee Concern"],
    ["Potential Establishment Clause Violation -- Government-Backed Religious Services", "Establishment Clause Concern"],
    ["Potential Law of Armed Conflict Violation (Geneva Conventions Additional Protocol I)", "Law of Armed Conflict Concern"],
    ["Withholding a Whistleblower Complaint -- statutory whistleblower-disclosure and congressional-notification obligations", "Whistleblower Protection Concern"],
    ["Privacy Act Violation (5 U.S.C. § 552a) -- unauthorized disclosure of protected personal records", "Privacy Act Concern"],
    ["False Statement to Congress (potential concern under 18 U.S.C. §1001)", "False Statements Concern"],
    ["26 U.S.C. § 7217 -- federal law making it a felony to request an IRS audit", "Taxpayer Privacy Concern"],
    ["circumventing 42 U.S.C. § 1975's requirement that the President designate the chair", "Civil Rights Commission Concern"],
    ["Recalling commanders; raises Posse Comitatus Act Concerns", "Posse Comitatus Concern"],
    ["Circumventing Senate Advice-and-Consent Review by Installing a Rejected Nominee", "Senate Confirmation Concern"],
  ];
  for (const [text, label] of cases) {
    assert.equal(classifyConcernType(SCREENED + text), label, text);
  }
});

// Final-review fix M2 (2026-12-05): a marked entry is a concern by definition, so it must
// never end Other/Unclassified (no type shown, not counted as a concern). When neither a
// law rule nor any generic concern rule matches, it gets the catch-all label.
test("a marked entry matching no rule at all gets the catch-all concern label", () => {
  assert.equal(classifyConcernType(SCREENED + "Alleged Antideficiency Act violation"), "Legal Concern (No Violation Listed)");
  assert.equal(classifyOffenseCategory(SCREENED + "Alleged Antideficiency Act violation"), "Other/Unclassified");
  // Generic rules still win over the catch-all (the earlier fallback test stays true).
  assert.equal(classifyConcernType(SCREENED + "a due process problem"), "Due Process Concern");
  // Unmarked text matching nothing is still Other/Unclassified.
  assert.equal(classifyConcernType("Alleged Antideficiency Act violation"), "Other/Unclassified");
});

// Added 2026-12-16 (round4-batch68-held, patel-fbi-section-702-sensitive-queries-2025-2026):
// demoting the FBI's own Section 702 audit office is weakened internal oversight.
test("classifyConcernType labels weakened internal oversight of Section 702 searches", () => {
  const text = "Weakening Internal Oversight of Warrantless Section 702 Searches of Americans' Communications -- the FBI demoted its own surveillance-audit office; not alleged as a legal violation";
  assert.equal(classifyConcernType(text), "Congressional or Internal Oversight Obstructed");
});

// Added 2026-12-16 (round4-batch68-held, paoletta-ncpc-lincoln-memorial-promenade-waiver-2026):
// a planning commission waiving its own review of a project is an oversight bypass.
test("classifyConcernType labels evasion of independent planning review", () => {
  const text = "Evasion of independent planning review -- the chairman of the National Capital Planning Commission moved to have the commission waive its own approval authority; a waiver of review is not itself alleged to be a statutory violation";
  assert.equal(classifyConcernType(text), "Congressional or Internal Oversight Obstructed");
});

// Added 2026-12-23 (side-batch-JU, mccotter-jack-smith-book-prepublication-threat-2026):
// prepublication review aimed at a former prosecutor of the President is a
// retaliation concern; the entry says no violation is alleged.
test("classifyConcernType labels retaliatory use of prepublication review", () => {
  const text = "Accountability concern over possible retaliatory use of prepublication review against a former prosecutor of the President -- enforcing a signed review agreement is lawful on its face, and no violation is alleged";
  assert.equal(classifyConcernType(text), "Retaliation Against Critics or Political Opponents");
  assert.equal(classifyOffenseCategory(text), "Other/Unclassified");
});

// Added 2026-12-23 (side-batch-JZ): the Hegseth promotion entries name the limits on
// who may remove one- and two-star selectees; without that citation they stay concerns.
test("classifyOffenseCategory labels possible breaches of the promotion-removal limits", () => {
  const text = "Politicization of a Merit-Based Military Promotion Process -- no criminal charge; possible breach of the limits on who may remove officers from promotion lists (10 U.S.C. 618(d), 629(a)), not ruled on by any court";
  assert.equal(classifyOffenseCategory(text), "Military Promotion-Removal Limits");
  assert.equal(classifyOffenseCategory("Politicization of a Merit-Based Military Promotion Process"), "Other/Unclassified");
});

// Added 2026-12-30 (side-batch-KC, rubio-claver-carone-venezuela-deals-2026):
// awards made without public tender are a contracting concern; the entry names no law.
test("classifyConcernType labels awards made without public tender", () => {
  const text = "Transparency and conflicts of interest in U.S.-directed Venezuela business -- oil fields and major contracts reportedly awarded largely without public tender while Trump-connected people sought or won business";
  assert.equal(classifyConcernType(text), "Contracting Integrity Concern (Non-Adjudicated)");
  assert.equal(classifyOffenseCategory(text), "Other/Unclassified");
});
