// Legal-status helpers (2026-12-05 spec): per-law legal_status labels, strongest-first
// ordering, and the stage-based caveat for entries with no listed law.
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
const { concernCaveatText, concernCaveatHtml, legalStatusLabel, sortByLegalStatus, listedLaws, lawLabelsHtml, lawLabelsText, stageQualifierText, entryStageQualifierHtml } = (0, eval)(
  region("violation-concern-value") +
  "\n({ concernCaveatText, concernCaveatHtml, legalStatusLabel, sortByLegalStatus, listedLaws, lawLabelsHtml, lawLabelsText, stageQualifierText, entryStageQualifierHtml });"
);

test("no-law caveat follows the entry's stage", () => {
  assert.equal(concernCaveatText({ status_stage: "Unchallenged" }), "no legal claim");
  assert.equal(concernCaveatText({ status_stage: "In court" }), "in court; no violation listed");
  assert.equal(concernCaveatText({ status_stage: "Under investigation" }), "under investigation; no violation listed");
  assert.equal(concernCaveatText({ status_stage: "Court ruled", court_outcome: "upheld" }), "courts let it stand");
  assert.equal(concernCaveatText({ status_stage: "Court ruled" }), "court ruled; no violation listed");
  assert.equal(concernCaveatText({ status_stage: "Court ruled", court_outcome: "bogus" }), "court ruled; no violation listed");
  assert.equal(concernCaveatText({ status_stage: "Finding issued" }), "finding issued; no violation listed");
  assert.equal(concernCaveatText({ status_stage: "Reversed or withdrawn" }), "reversed; no legal claim");
  assert.equal(concernCaveatText({}), "no legal claim");
  assert.equal(concernCaveatText(null), "no legal claim");
  assert.equal(concernCaveatText({ status_stage: "Weird" }), "no legal claim");
  assert.equal(concernCaveatHtml({ status_stage: "In court" }), " <em>(in court; no violation listed)</em>");
});

test("legalStatusLabel maps each value; missing/unknown falls back", () => {
  assert.equal(legalStatusLabel({ legal_status: "found" }), "Violation found");
  assert.equal(legalStatusLabel({ legal_status: "likely" }), "Court found likely violation");
  assert.equal(legalStatusLabel({ legal_status: "alleged" }), "Violation alleged");
  assert.equal(legalStatusLabel({ legal_status: "possible" }), "Possible violation");
  assert.equal(legalStatusLabel({}), "Possible legal violation");
  assert.equal(legalStatusLabel({ legal_status: "toString" }), "Possible legal violation");
});

test("sortByLegalStatus is stable, puts unknown last, and does not mutate", () => {
  const input = [{ n: 1 }, { n: 2, legal_status: "possible" }, { n: 3, legal_status: "found" }, { n: 4, legal_status: "possible" }];
  const copy = input.slice();
  assert.deepEqual(sortByLegalStatus(input).map(v => v.n), [3, 2, 4, 1]);
  assert.deepEqual(input, copy);
});

test("listedLaws returns names and labels, strongest first", () => {
  const ill = { laws: { a: { name: "A" }, b: { name: "B" }, c: { name: "C" } },
    entries: { x: [{ law: "a" }, { law: "b", legal_status: "alleged" }, { law: "c", legal_status: "found" }, { law: "zz" }] } };
  const got = listedLaws({ id: "x" }, { idField: "id" }, ill);
  assert.deepEqual(got.map(l => l.name), ["C", "B", "A", "zz"]);
  assert.equal(got[0].label, "Violation found");
  assert.deepEqual(listedLaws({ id: "y" }, { idField: "id" }, ill), []);
  assert.deepEqual(listedLaws({ id: "x" }, {}, null), []);
});

// Final-review fix M1 (2026-12-05): one helper per form for the "label: law" join.
test("lawLabelsHtml / lawLabelsText join label: law items", () => {
  const laws = [{ label: "Violation found", name: "A<b>" }, { label: "Possible violation", name: "B" }];
  const hl = t => String(t).replace(/</g, "&lt;");
  assert.equal(lawLabelsHtml(laws, hl), "Violation found: A&lt;b> + Possible violation: B");
  assert.equal(lawLabelsHtml(laws.slice(0, 1), hl), "Violation found: A&lt;b>");
  assert.equal(lawLabelsHtml([], hl), "");
  assert.equal(lawLabelsText(laws), "Violation found: A<b>; Possible violation: B");
  assert.equal(lawLabelsText(laws, t => t.toUpperCase()), "VIOLATION FOUND: A<B>; POSSIBLE VIOLATION: B");
});

// Status qualifier (2026-12-06): "Violation alleged" (or found) next to
// "No formal challenge yet" read as a contradiction. Both are right by their
// own rules (a referral is an allegation but not a formal challenge; a ruling
// on a related action leaves the tracked action unchallenged), so only an
// Unchallenged stage with an alleged-or-stronger law gets a qualifier.
test("stageQualifierText: Unchallenged + strongest law alleged/likely/found", () => {
  assert.equal(stageQualifierText("Unchallenged", ["alleged"]), "allegation raised; no court case or official probe");
  assert.equal(stageQualifierText("Unchallenged", ["possible", "found"]), "the ruling covered an earlier or related action");
  assert.equal(stageQualifierText("Unchallenged", ["likely"]), "the ruling covered an earlier or related action");
  assert.equal(stageQualifierText("Unchallenged", ["possible"]), "");
  assert.equal(stageQualifierText("Unchallenged", []), "");
  assert.equal(stageQualifierText("Unchallenged", undefined), "");
  assert.equal(stageQualifierText("In court", ["alleged"]), "");
  assert.equal(stageQualifierText("Court ruled", ["found"]), "");
});

test("entryStageQualifierHtml reads the entry's filed laws; At issue trackers only", () => {
  const ill = { laws: {}, entries: { e1: [{ law: "x", legal_status: "alleged" }] } };
  const e = { id: "e1", status_stage: "Unchallenged" };
  const want = ' <em class="status-qualifier">(allegation raised; no court case or official probe)</em>';
  assert.equal(entryStageQualifierHtml(e, { kind: "prosecution" }, ill), want);
  assert.equal(entryStageQualifierHtml(e, { kind: "deregulation" }, ill), want);
  assert.equal(entryStageQualifierHtml(e, { kind: "govservices" }, ill), want);
  assert.equal(entryStageQualifierHtml(e, { kind: "community" }, ill), "");
  assert.equal(entryStageQualifierHtml(e, null, ill), "");
  assert.equal(entryStageQualifierHtml(e, { kind: "prosecution" }, null), "");
  assert.equal(entryStageQualifierHtml({ ...e, status_stage: "In court" }, { kind: "prosecution" }, ill), "");
});
