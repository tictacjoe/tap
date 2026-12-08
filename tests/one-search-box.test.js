// One search box (spec 2026-12-07): the pure helpers that decide what the
// search box searches and how the count line words a scoped search.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

function extractFunction(source, name) {
  const s = `/* ${name}:start */`, e = `/* ${name}:end */`;
  const a = source.indexOf(s), b = source.indexOf(e);
  if (a === -1 || b === -1) throw new Error(`Markers for ${name} not found in index.html`);
  return source.slice(a + s.length, b);
}
const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const names = ["scoped-search-view", "search-placeholder-for", "scoped-count-text", "elsewhere-clause"];
const { isScopedSearchView, searchPlaceholderFor, scopedCountText, elsewhereClause } = (0, eval)(
  names.map(n => extractFunction(source, n)).join("\n") +
  "\n({ isScopedSearchView, searchPlaceholderFor, scopedCountText, elsewhereClause });");

test("scoped views: curated trackers, Claim-checks and Possible illegality", () => {
  const T = { deregulation: {}, communitytopics: {}, tracker: {} };
  assert.equal(isScopedSearchView("deregulation", T, "illegality"), true);
  assert.equal(isScopedSearchView("communitytopics", T, "illegality"), true);
  assert.equal(isScopedSearchView("illegality", T, "illegality"), true);
  for (const v of ["tracker", "headlines", "harms", "who", ""]) {
    assert.equal(isScopedSearchView(v, T, "illegality"), false, v);
  }
});

test("placeholder names the scope", () => {
  const T = { deregulation: { label: "Corporate Deregulation" } };
  assert.equal(searchPlaceholderFor("deregulation", T, { illegality: "Possible illegality" }, false), "Search Corporate Deregulation");
  assert.equal(searchPlaceholderFor("illegality", T, { illegality: "Possible illegality" }, false), "Search Possible illegality");
  // A phone box fits ~21 characters: longer scoped placeholders fall back.
  assert.equal(searchPlaceholderFor("illegality", T, { illegality: "Possible illegality" }, true), "Search these entries");
  assert.equal(searchPlaceholderFor("deregulation", T, {}, true), "Search this tracker");
  assert.equal(searchPlaceholderFor("dai", { dai: { label: "DHS and ICE" } }, {}, true), "Search DHS and ICE");
  assert.equal(searchPlaceholderFor("headlines", T, {}, false), "Search a person, agency or topic");
  assert.equal(searchPlaceholderFor("harms", T, {}, true), "Name, agency or topic");
});

test("scoped count text", () => {
  assert.equal(scopedCountText({ hereN: 14, shownN: 14, totalN: 94, filtersOn: false, label: "DHS and ICE" }), "14 of 94 entries shown");
  assert.equal(scopedCountText({ hereN: 14, shownN: 3, totalN: 94, filtersOn: true, label: "DHS and ICE" }), "3 of 14 matches shown");
  assert.equal(scopedCountText({ hereN: 14, shownN: 0, totalN: 94, filtersOn: true, label: "DHS and ICE" }), "No matches with these filters (14 in DHS and ICE)");
  assert.equal(scopedCountText({ hereN: 0, shownN: 0, totalN: 94, filtersOn: true, label: "DHS and ICE" }), "No matches in DHS and ICE");
  assert.equal(scopedCountText({ hereN: 0, shownN: 0, totalN: 94, filtersOn: false, label: "DHS and ICE" }), "No matches in DHS and ICE");
});

test("elsewhere clause", () => {
  assert.equal(elsewhereClause({ otherN: 22, repN: 124, hereN: 14 }), "22 more in other trackers, plus 124 in Reporting →");
  assert.equal(elsewhereClause({ otherN: 22, repN: 0, hereN: 0 }), "22 in other trackers →");
  assert.equal(elsewhereClause({ otherN: 0, repN: 5, hereN: 3 }), "5 in Reporting →");
  assert.equal(elsewhereClause({ otherN: 0, repN: 0, hereN: 3 }), "");
  assert.equal(elsewhereClause({ otherN: 40, repN: 0, hereN: 6, acrossAll: true }), "40 across all trackers →");
  // Possible illegality names Reporting too (deferred minor 1, Joe 2026-12-07).
  assert.equal(elsewhereClause({ otherN: 40, repN: 150, hereN: 6, acrossAll: true }), "40 across all trackers, plus 150 in Reporting →");
  assert.equal(elsewhereClause({ otherN: 0, repN: 150, hereN: 6, acrossAll: true }), "150 in Reporting →");
  assert.equal(elsewhereClause({ otherN: 40, repN: 0, hereN: 6, acrossAll: true, repFailed: true }), "40 across all trackers (Reporting unavailable) →");
  assert.equal(elsewhereClause({ otherN: 0, repN: 0, hereN: 3, pending: true }), "checking other trackers…");
  // A failed load is said, never counted as zero (final review 2026-12-07).
  assert.equal(elsewhereClause({ otherN: 0, repN: 0, hereN: 3, failed: true }), "couldn't check other trackers");
  assert.equal(elsewhereClause({ otherN: 22, repN: 0, hereN: 14, repFailed: true }), "22 more in other trackers (Reporting unavailable) →");
  assert.equal(elsewhereClause({ otherN: 0, repN: 0, hereN: 14, repFailed: true }), "Reporting unavailable");
});
