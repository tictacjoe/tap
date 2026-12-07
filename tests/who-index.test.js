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
  "\n({ WHO_VIEW, buildWhoIndex, whoEntries, whoStatusCounts, whoHashParse, whoHashAction, whoLinkHistory, whoButtonsHtml, whoHeaderHtml, whoStatusButtonsHtml });"
);
const { buildWhoIndex, whoEntries, whoStatusCounts, whoHashParse, whoHashAction, whoLinkHistory,
  whoButtonsHtml, whoHeaderHtml, whoStatusButtonsHtml } = api;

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
  assert.equal(whoHashAction("#who", "headlines", "load"), "open");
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
  assert.equal(whoLinkHistory(place, "#p", "")[1].url, "#who");
});
test("status counts follow STATUS_STAGES order and skip absent stages", () => {
  const pairs = whoEntries(TRACKERS_FX, ["dai", "govservices"], "kristi-noem");
  assert.deepEqual(whoStatusCounts(pairs), [
    { stage: "Court ruled", count: 1 }, { stage: "In court", count: 1 }, { stage: "Finding issued", count: 1 }]);
  const html = whoStatusButtonsHtml(whoStatusCounts(pairs), 3, "In court");
  assert.match(html, /role="group"/);
  assert.match(html, /data-stage="" aria-pressed="false">All \(3\)</);
  assert.match(html, /data-stage="In court" title="[^"]*" aria-pressed="true">In court \(1\)</);
  // A stage button's title is its dropdown row without the count; All has none.
  assert.match(html, /data-stage="In court" title="In court: lawsuit or appeal pending" aria-pressed="true"/);
  assert.match(whoStatusButtonsHtml([{ stage: "Unchallenged", count: 1 }], 1, ""),
    /data-stage="Unchallenged" title="No formal challenge yet"/);
});
test("buttons and header escape names; empty role leaves no role line", () => {
  const items = [{ slug: "a-b", display: "A <b>&", kind: "person", sort: "a", count: 2, trackers: ["dai"] },
    { slug: "c", display: "C", kind: "person", sort: "c", count: 1, trackers: ["dai"] }];
  const html = whoButtonsHtml(items, 1);
  assert.match(html, /A &lt;b&gt;&amp;/);
  assert.match(html, /href="#who\/a-b" data-slug="a-b"/);
  assert.ok(!html.includes('data-slug="c"'));
  assert.ok(whoButtonsHtml(items, 0).includes('data-slug="c"'));
  const h = whoHeaderHtml(items[0], "");
  assert.ok(!h.includes("who-role"));
  assert.match(h, /2 entries/);
  assert.match(h, /tracker-chip/);
  assert.match(whoHeaderHtml(items[1], "Role <i>"), /who-role">Role &lt;i&gt;/);
  assert.match(whoHeaderHtml(items[1], ""), /1 entry</);
});
