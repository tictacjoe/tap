// Possible Illegality view (2026-11-19): pure row/sort/filter/HTML/hash functions.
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
const combined = ["escape-html", "highlight-matches", "matches-term", "visible-tracker-keys", "tracker-colors", "harms-list", "violation-concern-value", "status-stage", "filter-options", "illegality-view"]
  .map(n => extractFunction(source, n)).join("\n");
const api = (0, eval)(`${combined}
({ buildIllegalityRows, actionSortDate, sortIllegalityRows, filterIllegalityRows, illegalityCounts,
   buildIllegalityHtml, illegalityHashAction, illegalityLinkHistory, ILLEGALITY_SORTS,
   ILLEGALITY_COLUMN_SORTS, ILLEGALITY_MORE_SORTS, illegalityLineCells, buildIllegalityResultsHtml, nextIllegalitySort,
   ILL_CARD_SORTS, illegalityCardSortArgs });`);

const LAWS = {
  bribery: { name: "Bribery", cite: "18 U.S.C. 201", label: "criminal" },
  ica: { name: "Impoundment Control Act", label: "civil" },
  apa: { name: "Administrative Procedure Act", cite: "5 U.S.C. 706", label: "civil" },
};
function ent(id, what, over = {}) {
  return { id, status_stage: "Unchallenged", date_of_action: "2025-03-01", last_substantive_update: "2026-01-01",
    glance: { what, harm: { kind: "money" } }, ...over };
}
function trackers(extra = {}) {
  return {
    govservices: { idField: "id", data: [ent("g1", "Zeta", { glance: { what: "Zeta", harm: { kind: "physical" } } }), ent("g2", "Alpha")] },
    dai: { idField: "id", data: [ent("d1", "Moved one")] },
    tracker: { idField: "id", data: [ent("r1", "Reporting")] },
    prosecution: { idField: "id", hidden: true, data: [ent("h1", "Hidden")] },
    ...extra,
  };
}
const V = (law, who = "Agency", why = "Why.") => ({ law, who, why });
function data(entries) {
  return { version: 1, laws: LAWS, entries, progress: { screened: 3, total: 940 } };
}
const rowsFor = e => api.buildIllegalityRows(trackers(), data(e));

test("two-label row: one row, counts once in total, once per split, sorts as criminal", () => {
  const rows = rowsFor({ g1: [V("bribery"), V("ica")], g2: [V("ica")], d1: [V("apa")] });
  const two = rows.find(r => r.id === "g1");
  assert.deepEqual(two.labels, ["civil", "criminal"]);
  assert.deepEqual(api.illegalityCounts(rows), { total: 3, criminal: 1, civil: 3, unchallenged: 3 });
  const sorted = api.sortIllegalityRows(rows, "label");
  assert.equal(sorted[0].id, "g1");
});

test("moved entry: id held by dai yields key dai", () => {
  const rows = rowsFor({ d1: [V("ica")] });
  assert.equal(rows[0].key, "dai");
  assert.equal(rows[0].what, "Moved one");
});

test("id not in TRACKERS (or hidden / Reporting) skipped", () => {
  const rows = rowsFor({ nope: [V("ica")], h1: [V("ica")], r1: [V("ica")], g2: [V("ica")] });
  assert.deepEqual(rows.map(r => r.id), ["g2"]);
});

test("row fields", () => {
  const r = rowsFor({ g1: [V("bribery", "Sec. X", "Because.")] })[0];
  assert.equal(r.harmTier, 1);
  assert.equal(r.status, "Unchallenged");
  assert.equal(r.actionDate, "2025-03-01");
  assert.equal(r.updated, "2026-01-01");
  assert.deepEqual(r.violations[0], { law: "bribery", name: "Bribery", cite: "18 U.S.C. 201", label: "criminal", who: "Sec. X", why: "Because.",
    legalStatus: undefined, legalLabel: "Possible legal violation" });
});

test("actionSortDate", () => {
  assert.equal(api.actionSortDate("2025-03-01"), "2025-03-01");
  assert.equal(api.actionSortDate("early 2025 ... through 2026-10-15"), "2025-00-00");
  assert.equal(api.actionSortDate("2025-08 (x) through 2026-06-26"), "2025-08-00");
  assert.equal(api.actionSortDate("Ongoing since early 2025"), "2025-00-00");
  assert.equal(api.actionSortDate(null), null);
  assert.equal(api.actionSortDate("unknown"), null);
});

test("null action dates sort last, newest first", () => {
  const t = trackers();
  t.govservices.data = [ent("a", "A", { date_of_action: null }), ent("b", "B", { date_of_action: "2024-01-01" }), ent("c", "C", { date_of_action: "2026-02-02" })];
  const rows = api.buildIllegalityRows(t, data({ a: [V("ica")], b: [V("ica")], c: [V("ica")] }));
  assert.deepEqual(api.sortIllegalityRows(rows, "action").map(r => r.id), ["c", "b", "a"]);
});

function mk(id, status, tier, what, extra = {}) {
  return { id, key: "govservices", what, status, harmTier: tier, actionDate: null, updated: null,
    violations: [{ law: "ica", name: "ICA", label: "civil", who: "W", why: "y" }], labels: ["civil"], ...extra };
}

test("default order: status, harm tier (null last), what, id", () => {
  const rows = [
    mk("1", "In court", 1, "A"), mk("2", "Unchallenged", null, "A"), mk("3", "Unchallenged", 2, "B"),
    mk("4", "Unchallenged", 2, "A"), mk("5", "Reversed or withdrawn", 1, "A"), mk("7", "Unchallenged", 2, "A"),
  ];
  assert.deepEqual(api.sortIllegalityRows(rows, "status").map(r => r.id), ["4", "7", "3", "2", "1", "5"]);
});

test("each sort ties to the default", () => {
  const rows = [
    mk("b", "In court", 2, "B", { actionDate: "2025-01-01", updated: "2026-01-01" }),
    mk("a", "Unchallenged", 3, "A", { actionDate: "2025-01-01", updated: "2026-01-01" }),
    mk("c", "Unchallenged", 1, "Z", { actionDate: "2025-01-01", updated: "2026-01-01" }),
  ];
  for (const [k] of api.ILLEGALITY_SORTS) {
    // all rows tie on label/law/who/tracker/date, so each sort must equal the default order
    if (["harm", "status", "what"].includes(k)) continue;
    assert.deepEqual(api.sortIllegalityRows(rows, k).map(r => r.id), ["c", "a", "b"], k);
  }
  assert.deepEqual(api.sortIllegalityRows(rows, "harm").map(r => r.id), ["c", "b", "a"]);
});

test("entry sort is title A-Z; desc reverses", () => {
  const rows = [mk("1", "Unchallenged", 1, "Beta"), mk("2", "In court", 1, "alpha")];
  assert.deepEqual(api.sortIllegalityRows(rows, "what").map(r => r.id), ["2", "1"]);
  assert.deepEqual(api.sortIllegalityRows(rows, "what", "desc").map(r => r.id), ["1", "2"]);
});

test("desc reverses only the primary key; ties stay default ascending", () => {
  const rows = [mk("a", "In court", 1, "B"), mk("b", "Unchallenged", 1, "Z"), mk("c", "Unchallenged", 1, "A")];
  assert.deepEqual(api.sortIllegalityRows(rows, "status", "desc").map(r => r.id), ["a", "c", "b"]);
});

test("label desc puts civil-only rows first", () => {
  const crim = mk("k", "Unchallenged", 1, "A", { labels: ["criminal"] });
  const civ = mk("v", "Unchallenged", 1, "B", { labels: ["civil"] });
  assert.deepEqual(api.sortIllegalityRows([crim, civ], "label", "desc").map(r => r.id), ["v", "k"]);
});

test("sort lists: column sorts then more sorts", () => {
  assert.deepEqual(api.ILLEGALITY_COLUMN_SORTS.map(s => s[0]), ["label", "status", "what", "law", "who"]);
  assert.deepEqual(api.ILLEGALITY_MORE_SORTS.map(s => s[0]), ["harm", "action", "updated", "tracker"]);
  assert.deepEqual(api.ILLEGALITY_SORTS.map(s => s[0]), ["label", "status", "what", "law", "who", "harm", "action", "updated", "tracker"]);
});

test("law and who sorts use the first violation", () => {
  const a = mk("a", "Unchallenged", 1, "A", { violations: [{ name: "Zed", who: "Yan" }, { name: "Abe", who: "Abe" }] });
  const b = mk("b", "Unchallenged", 1, "B", { violations: [{ name: "Mid", who: "Mid" }] });
  assert.deepEqual(api.sortIllegalityRows([a, b], "law").map(r => r.id), ["b", "a"]);
  assert.deepEqual(api.sortIllegalityRows([a, b], "who").map(r => r.id), ["b", "a"]);
});

test("filters and search", () => {
  const rows = rowsFor({ g1: [V("bribery", "Sec. Smith", "Took gifts")], g2: [V("ica")], d1: [V("apa")] });
  const f = o => api.filterIllegalityRows(rows, o).map(r => r.id).sort();
  assert.deepEqual(f({}), ["d1", "g1", "g2"]);
  assert.deepEqual(f({ label: "criminal" }), ["g1"]);
  assert.deepEqual(f({ tracker: "dai" }), ["d1"]);
  assert.deepEqual(f({ law: "ica" }), ["g2"]);
  assert.deepEqual(f({ status: "Unchallenged" }), ["d1", "g1", "g2"]);
  assert.deepEqual(f({ term: "smith" }), ["g1"]);
  assert.deepEqual(f({ term: "706" }), ["d1"]);
  assert.deepEqual(f({ term: "^Moved", regex: true }), ["d1"]);
});

test("empty rows: progress shown and None listed yet.", () => {
  const html = api.buildIllegalityHtml([], { total: 0, criminal: 0, civil: 0 }, { screened: 0, total: 940 }, {}, {});
  assert.match(html, /Reviewed so far: 0 of 940 entries/);
  assert.match(html, /None listed yet\./);
});

test("rows exist but filtered out: No entries match.", () => {
  const html = api.buildIllegalityHtml([], { total: 5, criminal: 1, civil: 4 }, { screened: 5, total: 940 }, {}, {});
  assert.match(html, /No entries match\./);
});

test("html: row content, escaping, selected control values", () => {
  const rows = rowsFor({ g1: [V("bribery", "<b>Who</b>", "Why & so")] });
  const counts = api.illegalityCounts(rows);
  const html = api.buildIllegalityHtml(rows, counts, { screened: 1, total: 940 }, { govservices: "GSR" }, {
    label: "criminal", status: "", tracker: "govservices", law: "", sort: "who", term: "a\"b",
    laws: [["bribery", "Bribery"]], trackers: [["govservices", "GSR"]] });
  assert.match(html, /1 (entry|entries) · 1 criminal · 0 civil\/constitutional · 1 with no formal challenge yet/);
  assert.match(html, /class="ill-results">/);  // no aria-live: re-renders would read the whole list (Joe, 2026-11-19)
  assert.match(html, /class="ill-entry-link"[^>]*data-tracker-key="govservices"[^>]*data-id="g1"|data-tracker-key="govservices"/);
  assert.match(html, /Bribery \(18 U\.S\.C\. 201\)/);
  assert.match(html, /Who:/);
  assert.match(html, /&lt;b&gt;Who&lt;\/b&gt;/);
  assert.ok(!html.includes("<b>Who</b>"));
  assert.match(html, /id="ill-label"/);
  assert.match(html, /<option value="criminal" selected>/);
  assert.match(html, /<option value="who" selected>/);
  assert.match(html, /id="ill-search"[^>]*value="a&quot;b"/);
  for (const id of ["ill-status", "ill-tracker", "ill-law", "ill-sort"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.match(html, /GSR/);
});

test("line cells: first law/who, +N counts distinct, criminal tag first", () => {
  const r = rowsFor({ g1: [V("ica", "Agency A"), V("bribery", "Agency A"), V("apa", "Agency B")] })[0];
  const c = api.illegalityLineCells(r);
  assert.deepEqual(c.labels, ["criminal", "civil"]);
  assert.equal(c.law, "Impoundment Control Act"); assert.equal(c.lawMore, 2);
  assert.equal(c.who, "Agency A"); assert.equal(c.whoMore, 1);
  assert.equal(c.whoTitle, "Agency A; Agency B");
});

test("line cells: same who on two laws gives no +N", () => {
  const c = api.illegalityLineCells(rowsFor({ g1: [V("ica", "X"), V("apa", "X")] })[0]);
  assert.equal(c.whoMore, 0);
});

test("line cells: missing who / unknown law key never 'undefined'", () => {
  const r = rowsFor({ g1: [{ law: "nolaw", why: "w" }] })[0];
  const c = api.illegalityLineCells(r);
  assert.equal(c.who, ""); assert.equal(c.law, "nolaw");
  assert.ok(!api.buildIllegalityResultsHtml([r], api.illegalityCounts([r]), {}).includes("undefined"));
});

test("results html: header, one line per entry, details hidden, escaping in attributes", () => {
  const rows = rowsFor({ g1: [V("bribery", 'Sec. "Q" <b>', "Why & so"), V("ica", "Other")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), { govservices: "GSR" }, { key: "law", dir: "desc" });
  assert.match(html, /class="ill-head"/);
  assert.match(html, /data-sort="law" aria-pressed="true"[^>]*>Law ▼</);
  assert.match(html, /data-sort="status" aria-pressed="false">Status</);
  assert.equal((html.match(/class="ill-line"/g) || []).length, 1);
  assert.match(html, /aria-controls="ill-d-g1"/);
  assert.match(html, /id="ill-d-g1" hidden/);
  assert.match(html, /title="Sec\. &quot;Q&quot; &lt;b&gt;; Other"/);
  assert.match(html, /Bribery \+1</);
  assert.match(html, /Why: Why &amp; so/);
  assert.match(html, /class="ill-tracker">GSR</);
  assert.ok(!html.includes("<b>"));
});

test("results html: empty rows have no header", () => {
  const html = api.buildIllegalityResultsHtml([], { total: 0 }, {});
  assert.ok(!html.includes("ill-head")); assert.match(html, /None listed yet\./);
});

test("controls: full sort and More sorts dropdowns", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  const counts = api.illegalityCounts(rows);
  let html = api.buildIllegalityHtml(rows, counts, { screened: 1, total: 9 }, {}, { sort: "harm", dir: "asc" });
  assert.match(html, /id="ill-sort"/);
  assert.match(html, /id="ill-sort-more"/);
  assert.match(html, /More sorts/);
  assert.match(html, /id="ill-sort-more"[^>]*>[^]*<option value="harm" selected>/);
  html = api.buildIllegalityHtml(rows, counts, { screened: 1, total: 9 }, {}, { sort: "who", dir: "desc" });
  assert.match(html, /id="ill-sort-more"[^>]*><option value="" selected>Column order/);
  assert.match(html, /data-sort="who" aria-pressed="true"[^>]*>Who ▼</);
});

test("hash action mirrors harms", () => {
  assert.equal(api.illegalityHashAction("#illegality", "headlines", "load"), "open");
  assert.equal(api.illegalityHashAction("#harms", "headlines", "load"), null);
  assert.equal(api.illegalityHashAction("", "illegality", "switch"), "set");
  assert.equal(api.illegalityHashAction("#illegality", "prosecution", "switch"), "clear");
  assert.equal(api.illegalityHashAction("#illegality", "illegality", "switch"), null);
  assert.equal(api.illegalityHashAction("#owner-setup", "prosecution", "switch"), null);
});

test("link history", () => {
  assert.deepEqual(api.illegalityLinkHistory("dai", "d1", 120), [
    { op: "replace", state: { type: "illegality", scrollY: 120 }, url: "#illegality" },
    { op: "push", state: { type: "entry", tracker: "dai", id: "d1" }, url: "#illegality" },
  ]);
});

test("counts: unchallenged is rows whose status is Unchallenged", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")] });
  rows[1].status = "In court";
  assert.deepEqual(api.illegalityCounts(rows), { total: 2, criminal: 1, civil: 1, unchallenged: 1 });
});

// Homepage entry points (Joe, 2026-11-19): a browse chip and a last option in
// the Records "All trackers" filter, both opening the Possible Illegality view.
test("homepage has a Possible Illegality chip and All-trackers option", () => {
  const src = require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "index.html"), "utf8");
  assert.match(src, /ill\.dataset\.view = ILLEGALITY_VIEW;[\s\S]{0,400}ill\.addEventListener\("click", \(\) => switchToTracker\(ILLEGALITY_VIEW\)\)/);
  assert.match(src, /'<option value="' \+ ILLEGALITY_VIEW \+ '">Possible illegality \(all trackers\) \\u2192<\/option>'/);
  assert.match(src, /if \(e\.target\.value === HARMS_VIEW \|\| e\.target\.value === ILLEGALITY_VIEW\) \{\s*const view = e\.target\.value;\s*e\.target\.value = headlinesTrackerFilter;\s*switchToTracker\(view\);/);
  // Harms gets the same two entry points. The dropdown options keep the
  // "Harms (all trackers)" label (Joe); the homepage row reads just "Harms"
  // since the contents table (2026-12-02), whose "Across all trackers" box
  // header carries the scope.
  assert.match(src, /const harms = makeRow\("var\(--ink\)", "Harms", null\);[\s\S]{0,300}harms\.addEventListener\("click", \(\) => switchToTracker\(HARMS_VIEW\)\)/);
  assert.match(src, /'<option value="' \+ HARMS_VIEW \+ '">Harms \(all trackers\) \\u2192<\/option>'/);
  assert.match(src, /harmsOpt\.textContent = "Harms \(all trackers\)";/);
});

test("desktop label column fits both short tags (CRIMINAL CIVIL) without clipping", () => {
  // Measured in headless Chrome (final review): both tags need ~121px; 7rem gave 112px.
  const m = source.match(/\.ill-head, \.ill-line \{[^}]*grid-template-columns: 1\.5rem ([\d.]+)rem/);
  assert.ok(m, "grid template not found");
  assert.ok(parseFloat(m[1]) >= 8.5, "label column " + m[1] + "rem");
});

// ---- Deferred review minors (2026-11-19) ----

test("minor 1+2: next sort for header, dropdowns, Column order and Reverse", () => {
  const cur = { sort: "harm", dir: "desc" };
  assert.deepEqual(api.nextIllegalitySort(cur, { type: "header", key: "law" }), { sort: "law", dir: "asc" });
  assert.deepEqual(api.nextIllegalitySort({ sort: "law", dir: "asc" }, { type: "header", key: "law" }), { sort: "law", dir: "desc" });
  assert.deepEqual(api.nextIllegalitySort({ sort: "law", dir: "desc" }, { type: "header", key: "law" }), { sort: "law", dir: "asc" });
  assert.deepEqual(api.nextIllegalitySort(cur, { type: "select", value: "action" }), { sort: "action", dir: "asc" });
  // "Column order" (empty) goes back to the default sort.
  assert.deepEqual(api.nextIllegalitySort(cur, { type: "select", value: "" }), { sort: "status", dir: "asc" });
  assert.deepEqual(api.nextIllegalitySort(cur, { type: "reverse" }), { sort: "harm", dir: "asc" });
  assert.deepEqual(api.nextIllegalitySort({ sort: "who", dir: "asc" }, { type: "reverse" }), { sort: "who", dir: "desc" });
});

test("minor 2: phone Reverse button in the full-sort control, pressed when descending", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  const c = api.illegalityCounts(rows);
  let html = api.buildIllegalityHtml(rows, c, { screened: 1, total: 9 }, {}, { sort: "who", dir: "desc" });
  assert.match(html, /class="ill-control ill-sort-full">[^]*id="ill-reverse"[^>]*aria-pressed="true"/);
  html = api.buildIllegalityHtml(rows, c, { screened: 1, total: 9 }, {}, { sort: "who", dir: "asc" });
  assert.match(html, /id="ill-reverse"[^>]*aria-pressed="false"/);
});

test("minor 3: missing values sort last in both directions", () => {
  const has = mk("h", "Unchallenged", 1, "A", { actionDate: "2025-01-01", updated: "2026-01-01" });
  const none = mk("n", "Unchallenged", null, "B", { actionDate: null, updated: null,
    violations: [{ law: "x", name: "", label: "civil", who: "", why: "" }] });
  const odd = mk("o", "Mystery", 1, "", {});
  for (const k of ["harm", "action", "updated", "law", "who"]) {
    for (const d of ["asc", "desc"]) assert.equal(api.sortIllegalityRows([none, has], k, d)[1].id, "n", k + " " + d);
  }
  for (const d of ["asc", "desc"]) {
    assert.equal(api.sortIllegalityRows([odd, has], "status", d)[1].id, "o", "status " + d);
    assert.equal(api.sortIllegalityRows([odd, has], "what", d)[1].id, "o", "what " + d);
  }
});

test("minor 4: first named person shown when the first law has no who", () => {
  const r = rowsFor({ g1: [{ law: "ica", why: "w" }, V("apa", "Agency B")] })[0];
  const c = api.illegalityLineCells(r);
  assert.equal(c.who, "Agency B");
  assert.equal(c.whoMore, 0);
});

test("minor 5: rows in the open set render expanded", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, null, new Set(["g1"]));
  assert.match(html, /aria-expanded="true" aria-controls="ill-d-g1"[^>]*>▾</);
  assert.match(html, /id="ill-d-g1">/);
  assert.match(html, /aria-expanded="false" aria-controls="ill-d-g2"[^>]*>▸</);
  assert.match(html, /id="ill-d-g2" hidden>/);
});

test("minor 6: screen-reader field names on the line", () => {
  const rows = rowsFor({ g1: [V("bribery", "Sec. X")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {});
  assert.match(html, /class="ill-c-status ill-status"><span class="ill-sr">Status: <\/span>/);
  assert.match(html, /class="ill-c-law"[^>]*><span class="ill-sr">Law: <\/span>Possible legal violation: Bribery/);
  assert.match(html, /class="ill-c-who"[^>]*><span class="ill-sr">Who: <\/span>Sec\. X/);
  assert.match(source, /\.ill-sr \{[^}]*clip/);
});

test("minor 7: active header says its direction to screen readers", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  let html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, { key: "law", dir: "desc" });
  assert.match(html, /data-sort="law" aria-pressed="true" aria-label="Law, sorted descending">/);
  html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, { key: "law", dir: "asc" });
  assert.match(html, /aria-label="Law, sorted ascending"/);
  assert.ok(!/data-sort="who"[^>]*aria-label/.test(html));
});

// Cards mode (?cards=1, 2026-12-03, spec tap-data docs/superpowers/specs/
// 2026-12-03-harms-illegality-cards-design.md): one tracker-style card per entry.
const SORT = { key: "status", dir: "asc" };
const cardOf = (html, id) => {
  const a = html.indexOf('aria-controls="ill-d-' + id + '"');
  return html.slice(html.lastIndexOf("<li", a), html.indexOf("</li>", a));
};

test("cards results: one card per row, no column header", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")], d1: [V("apa")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), { govservices: "GSR" }, SORT, new Set(), true);
  assert.equal(html.split('<li class="ill-row entry curated-card view-card ill-card"').length - 1, 3);
  assert.ok(!html.includes("ill-head"));
  assert.ok(!html.includes("ill-sort-btn"));
});

test("cards results: Law, Who and Status lines with +N more", () => {
  const rows = rowsFor({ g1: [V("bribery", "Agency A"), V("ica", "Agency B")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, SORT, new Set(), true);
  // Values sit in a span whose title lists every distinct value (hover).
  // The Law value is highlighted on every card (Joe 2026-12-06); +N more sits outside the mark.
  assert.match(html, /<b>Law:<\/b> <mark class="card-hl"><span title="Bribery; Impoundment Control Act">Possible legal violation: Bribery<\/span><\/mark><span class="ill-more"> \+1 more/);
  assert.equal(html.split('class="card-hl"').length - 1, 1); // Law only, not Who or Status
  assert.match(html, /<b>Who:<\/b> <span title="Agency A; Agency B">Agency A<\/span>/);
  assert.equal(html.split(" +1 more").length - 1, 2);
  assert.ok(html.includes("<b>Status:</b> No formal challenge yet"));
});

test("cards results: empty values are left out", () => {
  const t = trackers({ govservices: { idField: "id", data: [ent("g1", "Zeta", { status_stage: null })] } });
  const rows = api.buildIllegalityRows(t, { version: 1, laws: { nolabel: { name: "Some law" } }, entries: { g1: [{ law: "nolabel" }] } });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, SORT, new Set(), true);
  assert.ok(html.includes("ill-card"));
  assert.ok(!html.includes("<b>Who:</b>"));
  assert.ok(!html.includes("<b>Status:</b>"));
  assert.ok(!html.includes("ill-label-"));
  assert.ok(!html.includes("undefined"));
});

test("cards results: the open set shows Hide laws, others Show laws", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, SORT, new Set(["g1"]), true);
  const open = cardOf(html, "g1"), shut = cardOf(html, "g2");
  assert.match(open, /aria-expanded="true"[^>]*>\u25BE Hide laws</);
  assert.match(open, /id="ill-d-g1">/);
  assert.match(shut, /aria-expanded="false"[^>]*>\u25B8 Show laws</);
  assert.match(shut, /id="ill-d-g2" hidden>/);
});

test("cards view section class", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  const counts = api.illegalityCounts(rows);
  assert.ok(api.buildIllegalityHtml(rows, counts, { screened: 1, total: 9 }, {}, { cards: true }).includes('class="ill-view ill-view-cards"'));
  assert.ok(!api.buildIllegalityHtml(rows, counts, { screened: 1, total: 9 }, {}, {}).includes("ill-view-cards"));
});

test("default results unchanged without the cards flag", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")] });
  const c = api.illegalityCounts(rows);
  const a = api.buildIllegalityResultsHtml(rows, c, {}, SORT, new Set(["g1"]));
  assert.equal(a, api.buildIllegalityResultsHtml(rows, c, {}, SORT, new Set(["g1"]), false));
  assert.ok(a.includes("ill-head"));
});

test("cards toggle names its entry for screen readers", () => {
  const rows = rowsFor({ g2: [V("ica")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, SORT, new Set(), true);
  assert.match(html, /class="ill-toggle ill-toggle-card"[^>]*aria-label="Show laws for: Alpha"/);
});

// Legal status at issue (2026-12-05): each filed law carries legal_status.
const VS = (law, legal_status) => ({ law, who: "Agency", why: "Why.", legal_status });
const STATUS_ENTRIES = { g1: [VS("apa", "possible"), VS("ica", "likely")] };

test("legal status: violations sort strongest first and carry legalStatus", () => {
  const r = rowsFor(STATUS_ENTRIES)[0];
  assert.equal(r.violations[0].name, "Impoundment Control Act");
  assert.equal(r.violations[0].legalStatus, "likely");
  assert.equal(r.violations[1].legalStatus, "possible");
  // A law with no legal_status yet has an undefined legalStatus and ranks last.
  const m = rowsFor({ g1: [V("apa"), VS("ica", "alleged")] })[0];
  assert.equal(m.violations[0].law, "ica");
  assert.equal(m.violations[1].legalStatus, undefined);
});

test("legal status: Law column leads with the labelled strongest law; plain name stays in c.law", () => {
  const r = rowsFor(STATUS_ENTRIES)[0];
  const c = api.illegalityLineCells(r);
  assert.equal(c.law, "Impoundment Control Act");
  assert.equal(c.lawLabel, "Court found likely violation");
  const html = api.buildIllegalityResultsHtml([r], api.illegalityCounts([r]), {}, { key: "status", dir: "asc" }, new Set(), false);
  assert.match(html, /Court found likely violation: Impoundment Control Act \+1/);
  // The details panel labels every law.
  assert.ok(html.includes("Possible violation: Administrative Procedure Act"));
  assert.ok(html.includes("Court found likely violation: Impoundment Control Act<"));
});

test("legal status: missing legal_status renders Possible legal violation, escaped", () => {
  const t = trackers();
  const rows = api.buildIllegalityRows(t, { laws: { x: { name: "A <b> & B", label: "civil" } }, entries: { g1: [{ law: "x" }] } });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, { key: "status", dir: "asc" }, new Set(), true);
  assert.ok(html.includes("Possible legal violation: A &lt;b&gt; &amp; B"));
});

test("legal status: Law filter still matches plain law keys; Status options unchanged", () => {
  const rows = rowsFor(STATUS_ENTRIES);
  assert.equal(api.filterIllegalityRows(rows, { law: "apa" }).length, 1);
  const html = api.buildIllegalityHtml(rows, api.illegalityCounts(rows), { screened: 1, total: 2 }, {}, {});
  const sel = html.match(/<select id="ill-status"[^>]*>.*?<\/select>/)[0];
  assert.equal(sel.match(/<option /g).length, 1 + 6); // Where it stands: all + the six stages
  assert.ok(!/likely|alleged|Violation found/.test(sel));
});

test("legal status: note text", () => {
  const html = api.buildIllegalityHtml([], api.illegalityCounts([]), { screened: 0, total: 0 }, {}, {});
  assert.ok(html.includes('<p class="ill-note">An entry that cites both kinds of law counts in each split but once in the total. Each law is marked found, likely, alleged or possible.</p>'));
  assert.ok(html.includes("Possible illegality (all trackers)"));
});

test("controls: tracker-style row -- search first, bare dropdowns named by aria-label", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  const html = api.buildIllegalityHtml(rows, api.illegalityCounts(rows), { screened: 1, total: 9 }, {}, {});
  const row = html.match(/<div class="ill-controls">(.*?)<\/div>/)[0];
  assert.match(row, /^<div class="ill-controls"><input type="search" id="ill-search"/);
  for (const [id, name] of [["ill-label", "label"], ["ill-status", "where it stands"], ["ill-tracker", "tracker"], ["ill-law", "law"]]) {
    assert.match(row, new RegExp('<select id="' + id + '" aria-label="Filter by ' + name + '">'));
  }
  assert.match(row, /<select id="ill-sort-more" aria-label="More sorts">/);
  assert.ok(!/<label/.test(row), "no visible captions");
});

// Status qualifier (2026-12-06): the rows view's Status column carries the
// same qualifier as the cards (as a title + screen-reader text) when an Unchallenged row's strongest law is
// alleged or stronger; a possible-only row has none.
test("rows view: Unchallenged + alleged law gets the Status qualifier", () => {
  const rows = rowsFor({ g1: [{ law: "bribery", who: "A", why: "W", legal_status: "alleged" }], g2: [V("ica")] });
  const html = api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {});
  // One ellipsized line: the qualifier is the hover title and screen-reader text only.
  assert.match(html, /class="ill-c-status ill-status" title="No formal challenge yet \(allegation raised; no court case or official probe\)"><span class="ill-sr">Status: <\/span>No formal challenge yet<span class="ill-sr"> \(allegation raised; no court case or official probe\)<\/span><\/span>/);
  assert.equal((html.match(/allegation raised/g) || []).length, 2);
  assert.doesNotMatch(html, /status-qualifier/);
});

test("rows results (not cards) carry no Law highlight", () => {
  const rows = rowsFor({ g1: [V("bribery")] });
  assert.ok(!api.buildIllegalityResultsHtml(rows, api.illegalityCounts(rows), {}, SORT, new Set(), false).includes("card-hl"));
});

test("label key: explains Criminal and Civil/constitutional, between the note and the controls (Joe 2026-12-06)", () => {
  const html = api.buildIllegalityHtml([], api.illegalityCounts([]), { screened: 0, total: 0 }, {}, {});
  assert.ok(html.includes(
    '<dl class="harms-key ill-key">' +
    '<dt>Criminal</dt><dd>the law carries a criminal penalty: someone can be prosecuted</dd>' +
    '<dt>Civil/constitutional</dt><dd>the law limits what the government may do; the remedy is a court order or an administrative penalty, not prosecution</dd>' +
    '<dt>Either</dt><dd>describes the law, not the case: it does not mean anyone was charged or sued</dd>' +
    '</dl>'));
  assert.ok(html.indexOf('class="ill-note"') < html.indexOf('class="harms-key ill-key"'));
  assert.ok(html.indexOf('class="harms-key ill-key"') < html.indexOf('<div class="ill-controls">'));
});

// Cards mode (dropdown consistency, 2026-12-06, Task 5): option text with
// faceted counts, sort buttons in a slot the page fills, no key box.
const HEADER = (rows, controls) => api.buildIllegalityHtml(rows, api.illegalityCounts(rows), { screened: 1, total: 9 }, {}, controls);
const optTexts = (html, id) => [...html.match(new RegExp('<select id="' + id + '"[^>]*>(.*?)</select>'))[1].matchAll(/<option [^>]*>(.*?)<\/option>/g)].map(m => m[1]);

test("cards header: no key box, no old sort controls, no sort slot (the page adds the sort dropdown to the row)", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")] });
  const html = HEADER(rows, { cards: true });
  for (const gone of ["ill-key", 'id="ill-sort"', 'id="ill-sort-more"', 'id="ill-reverse"', "ill-sort-slot"]) assert.ok(!html.includes(gone), gone);
  assert.ok(html.indexOf('class="ill-note"') < html.indexOf('<div class="ill-controls">'));
});

test("cards header: the note carries the Either caveat", () => {
  const html = HEADER([], { cards: true });
  assert.match(html, /<p class="ill-note">[^<]*describes the law, not the case: it does not mean anyone was charged or sued[^<]*<\/p>/);
});

test("cards header: Label and Where it stands option text with counts", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")], d1: [V("apa")] });
  const html = HEADER(rows, { cards: true });
  assert.deepEqual(optTexts(html, "ill-label"), ["All (3)", "Criminal: can be prosecuted (1)", "Civil: court order, not prosecution (2)"]);
  assert.deepEqual(optTexts(html, "ill-status"), [
    "All (3)", "Reversed: undone or withdrawn (0)", "Court ruled: a decision on the merits (0)", "In court: lawsuit or appeal pending (0)",
    "Finding issued: a watchdog has reported (0)", "Under investigation: no finding yet (0)", "No formal challenge yet (3)"]);
});

test("cards header: Tracker and Law options carry counts; counts are faceted and keep zero rows", () => {
  const rows = rowsFor({ g1: [V("bribery")], g2: [V("ica")], d1: [V("apa")] });
  const controls = { cards: true, trackers: [["govservices", "Government Service Redirection"], ["dai", "DHS and ICE"]],
    laws: [["apa", "Administrative Procedure Act"], ["bribery", "Bribery"]], label: "criminal", allRows: rows };
  const html = HEADER(api.filterIllegalityRows(rows, { label: "criminal" }), controls);
  // Label's own pick is left out of its counts; Tracker and Law apply it.
  assert.deepEqual(optTexts(html, "ill-label").slice(0, 2), ["All (3)", "Criminal: can be prosecuted (1)"]);
  assert.deepEqual(optTexts(html, "ill-tracker"), ["All (1)", "Government Service Redirection (1)", "DHS and ICE (0)"]);
  assert.deepEqual(optTexts(html, "ill-law"), ["All (1)", "Administrative Procedure Act (0)", "Bribery (1)"]);
  assert.match(html, /<option value="criminal" data-name="Criminal" selected>/);
  assert.match(html, /<option value="dai" data-name="DHS and ICE" disabled>/);
  assert.match(html, /<option value="civil" data-name="Civil">/);
});

test("cards sorts: five buttons with first directions", () => {
  assert.deepEqual(Object.keys(api.ILL_CARD_SORTS), ["status", "updated", "label", "tracker", "who"]);
  assert.deepEqual(Object.values(api.ILL_CARD_SORTS).map(s => s.first), ["asc", "desc", "asc", "asc", "asc"]);
  assert.deepEqual(Object.values(api.ILL_CARD_SORTS).map(s => s.label), ["Status", "Updated", "Label", "Tracker", "Who"]);
});

test("cards sorts: illegalityCardSortArgs maps the buttons onto sortIllegalityRows keys", () => {
  const f = api.illegalityCardSortArgs;
  assert.deepEqual(f({ key: "status", dir: "desc" }), ["stage", "desc"]);
  assert.deepEqual(f({ key: "status", dir: "asc" }), ["stage", "asc"]);
  assert.deepEqual(f({ key: "updated", dir: "desc" }), ["updated", "asc"]);
  assert.deepEqual(f({ key: "updated", dir: "asc" }), ["updated", "desc"]);
  assert.deepEqual(f({ key: "label", dir: "asc" }), ["label", "asc"]);
  assert.deepEqual(f({ key: "tracker", dir: "desc" }), ["trackername", "desc"]);
  assert.deepEqual(f({ key: "who", dir: "asc" }), ["who", "asc"]);
});

test("cards Tracker sort orders by medium tracker name, not internal key; old tracker sort keeps the key", () => {
  // internal keys: dai < deregulation < govservices; medium names: Corporate < DHS < Gov't
  const t = trackers({ deregulation: { idField: "id", data: [ent("c1", "Corp")] } });
  const rows = api.buildIllegalityRows(t, data({ g1: [V("ica")], d1: [V("ica")], c1: [V("ica")] }));
  const [k, d] = api.illegalityCardSortArgs({ key: "tracker", dir: "asc" });
  assert.deepEqual(api.sortIllegalityRows(rows, k, d).map(r => r.id), ["c1", "d1", "g1"]);
  assert.deepEqual(api.sortIllegalityRows(rows, ...api.illegalityCardSortArgs({ key: "tracker", dir: "desc" })).map(r => r.id), ["g1", "d1", "c1"]);
  assert.deepEqual(api.sortIllegalityRows(rows, "tracker").map(r => r.id), ["d1", "c1", "g1"]);
});

test("stage sort: STATUS_STAGES order; descending puts Unchallenged first", () => {
  const t = trackers({ govservices: { idField: "id", data: ["Unchallenged", "Under investigation", "Finding issued", "In court", "Court ruled", "Reversed or withdrawn"]
    .map((st, i) => ent("s" + i, "E" + i, { status_stage: st })) } });
  const rows = api.buildIllegalityRows(t, data(Object.fromEntries([0, 1, 2, 3, 4, 5].map(i => ["s" + i, [V("ica")]]))));
  const names = d => api.sortIllegalityRows(rows, "stage", d).map(r => r.status);
  assert.deepEqual(names("desc"), ["Unchallenged", "Under investigation", "Finding issued", "In court", "Court ruled", "Reversed or withdrawn"]);
  assert.deepEqual(names("asc"), names("desc").slice().reverse());
});
