// Who-index builders (cards redesign phase 4, 2026-12-02).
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
  ["escape-html", "tracker-colors", "status-stage", "filter-options", "who-index"].map(region).join("\n") +
  "\n({ WHO_VIEW, buildWhoIndex, whoEntries, whoStageCounts, whoHashParse, whoHashAction, whoLinkHistory, whoButtonsHtml, stageFilterOptions, filterOptionsHtml });"
);
const { buildWhoIndex, whoEntries, whoStageCounts, whoHashParse, whoHashAction, whoLinkHistory,
  whoButtonsHtml, stageFilterOptions, filterOptionsHtml } = api;

const noem = { display: "Kristi Noem", kind: "person", sort: "noem", slug: "kristi-noem" };
const homan = { display: "Tom Homan", kind: "person", sort: "homan", slug: "tom-homan" };
const ice = { display: "ICE", kind: "agency", sort: "ice", slug: "ice" };
const TRACKERS_FX = {
  dai: { label: "DHS", data: [
    { id: "d1", status_stage: "In court", responsible: [noem, homan] },
    { id: "d2", status_stage: "Court ruled", responsible: [noem, noem] },
  ] },
  govservices: { label: "GSR", data: [
    { id: "g1", status_stage: "In court", responsible: [ice, { display: "No slug", kind: "person", sort: "x" }] },
    { id: "g2", status_stage: "Finding issued", responsible: [noem] },
  ] },
  x: { label: "X", data: [{ id: "x1", responsible: [homan, homan] }] },
};

test("index counts each entry once per slug and splits people from agencies", () => {
  const idx = buildWhoIndex(TRACKERS_FX, ["dai", "govservices"]);
  assert.deepEqual(idx.people.map(i => [i.slug, i.count]), [["kristi-noem", 3], ["tom-homan", 1]]);
  assert.deepEqual(idx.agencies.map(i => [i.slug, i.count]), [["ice", 1]]);
  assert.equal(idx.bySlug["ice"].display, "ICE");
  assert.equal(Object.keys(idx.bySlug).length, 3);
});
test("sides sort by count then sort key", () => {
  const t = { a: { data: [
    { responsible: [{ display: "Zed", kind: "person", sort: "zed", slug: "zed" }, { display: "Amy", kind: "person", sort: "amy", slug: "amy" }] },
    { responsible: [{ display: "Bob", kind: "person", sort: "bob", slug: "bob" }] },
    { responsible: [{ display: "Bob", kind: "person", sort: "bob", slug: "bob" }] },
  ] } };
  assert.deepEqual(buildWhoIndex(t, ["a"]).people.map(i => i.slug), ["bob", "amy", "zed"]);
});
test("an item lists the trackers it appears in, in keys order", () => {
  const idx = buildWhoIndex(TRACKERS_FX, ["govservices", "dai"]);
  assert.deepEqual(idx.bySlug["kristi-noem"].trackers, ["govservices", "dai"]);
  assert.deepEqual(idx.bySlug["tom-homan"].trackers, ["dai"]);
});
test("hidden or unlisted trackers are not counted", () => {
  const idx = buildWhoIndex(TRACKERS_FX, ["dai", "govservices"]);
  assert.equal(idx.bySlug["tom-homan"].count, 1);
  assert.deepEqual(whoEntries(TRACKERS_FX, ["dai", "govservices"], "tom-homan").map(p => p.entry.id), ["d1"]);
});
test("whoEntries returns entry and cfg pairs", () => {
  const pairs = whoEntries(TRACKERS_FX, ["dai", "govservices"], "kristi-noem");
  assert.deepEqual(pairs.map(p => p.entry.id), ["d1", "d2", "g2"]);
  assert.equal(pairs[2].cfg, TRACKERS_FX.govservices);
});
test("whoHashParse", () => {
  assert.deepEqual(whoHashParse("#who"), { slug: "" });
  assert.deepEqual(whoHashParse("#who/kristi-noem"), { slug: "kristi-noem" });
  assert.deepEqual(whoHashParse("#who/a%20b"), { slug: "a b" });
  assert.equal(whoHashParse("#govservices/x"), null);
  assert.equal(whoHashParse("#whom"), null);
});
test("whoHashAction clears a stale who hash off the view and never sets", () => {
  // A bare #who (the old index, removed 2026-12-14) opens nothing on load
  // and is cleared like any stale who hash.
  assert.equal(whoHashAction("#who", "headlines", "load"), null);
  assert.equal(whoHashAction("#who", "headlines", "switch"), "clear");
  assert.equal(whoHashAction("#who/ice", "headlines", "load"), "open");
  assert.equal(whoHashAction("#harms", "headlines", "load"), null);
  assert.equal(whoHashAction("#who/ice", "headlines", "switch"), "clear");
  assert.equal(whoHashAction("#who/ice", "who", "switch"), null);
  assert.equal(whoHashAction("", "who", "switch"), null);
  assert.equal(whoHashAction("#x", "headlines", "switch"), null);
});
test("whoLinkHistory replaces the place then pushes the page", () => {
  const place = { type: "records" };
  assert.deepEqual(whoLinkHistory(place, "#p", "kristi-noem"), [
    { op: "replace", state: place, url: "#p" },
    { op: "push", state: { type: "who", slug: "kristi-noem", status: "", scrollY: 0 }, url: "#who/kristi-noem" },
  ]);
});
test("stage counts feed the page's Where it stands dropdown (Joe 2026-12-14)", () => {
  const pairs = whoEntries(TRACKERS_FX, ["dai", "govservices"], "kristi-noem");
  const counts = whoStageCounts(pairs);
  assert.deepEqual(counts, { "In court": 1, "Court ruled": 1, "Finding issued": 1 });
  // Built like Records: All (N), then every stage with its count; a stage
  // with none is disabled unless it is the current pick.
  const html = filterOptionsHtml(pairs.length, stageFilterOptions(counts), "In court");
  assert.match(html, /<option value="" data-name="All">All \(3\)<\/option>/);
  assert.match(html, /value="In court" data-name="In court" selected>In court: lawsuit or appeal pending \(1\)/);
  assert.match(html, /value="Unchallenged" data-name="No formal challenge yet" disabled>No formal challenge yet \(0\)/);
  assert.deepEqual(whoStageCounts([{ entry: {} }]), {});
});
test("front-block buttons escape names and honour the limit", () => {
  const items = [{ slug: "a-b", display: "A <b>&", kind: "person", sort: "a", count: 2, trackers: ["dai"] },
    { slug: "c", display: "C", kind: "person", sort: "c", count: 1, trackers: ["dai"] }];
  const html = whoButtonsHtml(items, 1);
  assert.match(html, /A &lt;b&gt;&amp;/);
  assert.match(html, /href="#who\/a-b" data-slug="a-b"/);
  assert.ok(!html.includes('data-slug="c"'));
  assert.ok(whoButtonsHtml(items, 0).includes('data-slug="c"'));
});
