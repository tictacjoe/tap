// Browse by who menu items (Joe 2026-12-14): whoMenuItems over a
// buildWhoIndex result. The menu is the full list (there is no index page):
// every person, then every agency, with counts; A to Z by last name unless
// the Sort switch says most entries first, and the Show switch can keep just
// one side (Joe 2026-12-15).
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
  "\n({ whoMenuItems });"
);
const { whoMenuItems } = api;

const person = (slug, count, sort = slug) => ({ slug, display: slug.toUpperCase(), kind: "person", count, sort });
const agency = (slug, count, sort = slug) => ({ slug, display: slug.toUpperCase(), kind: "agency", count, sort });
const shape = items => items.map(i => i.divider ? "--" : i.heading ? "#" + i.heading : i.value);

test("every person, then every agency, each under its heading with counts", () => {
  const idx = { people: [person("a", 9), person("b", 5), person("c", 1)], agencies: [agency("x", 4), agency("y", 2)] };
  const items = whoMenuItems(idx);
  assert.deepEqual(shape(items), ["#People", "a", "b", "c", "--", "#Agencies", "x", "y"]);
  const a = items.find(i => i.value === "a");
  assert.equal(a.label, "A");
  assert.equal(a.count, 9);
  assert.equal(a.ariaLabel, "A, 9 entries");
});

test("no See everyone or More items; every value is a slug", () => {
  const idx = { people: [person("a", 2)], agencies: [agency("x", 1)] };
  const values = whoMenuItems(idx).filter(i => i.value !== undefined).map(i => i.value);
  assert.deepEqual(values, ["a", "x"]);
  assert.ok(!whoMenuItems(idx).some(i => /See everyone|More /.test(i.label || "")));
});

test("singular entry; an empty side is left out with no leading divider", () => {
  assert.deepEqual(shape(whoMenuItems({ people: [person("a", 1)], agencies: [] })), ["#People", "a"]);
  assert.equal(whoMenuItems({ people: [person("a", 1)], agencies: [] })[1].ariaLabel, "A, 1 entry");
  assert.deepEqual(shape(whoMenuItems({ people: [], agencies: [agency("x", 3)] })), ["#Agencies", "x"]);
});

// Joe 2026-12-15: A to Z by last name is the default; Most entries keeps
// buildWhoIndex's order (count, ties A to Z).
test("default order is A to Z by sort key, then display", () => {
  const idx = {
    people: [person("zed", 9, "adams"), person("amy", 5, "zane"), person("don", 1, "trump"), person("ivanka", 1, "trump")],
    agencies: [agency("y", 4), agency("x", 2)],
  };
  assert.deepEqual(shape(whoMenuItems(idx)), ["#People", "zed", "don", "ivanka", "amy", "--", "#Agencies", "x", "y"]);
  assert.deepEqual(shape(whoMenuItems(idx, { order: "az" })), shape(whoMenuItems(idx)));
});

test("order count keeps the index's most-entries-first order", () => {
  const idx = { people: [person("b", 9, "b"), person("a", 1, "a")], agencies: [agency("y", 4), agency("x", 2)] };
  assert.deepEqual(shape(whoMenuItems(idx, { order: "count" })), ["#People", "b", "a", "--", "#Agencies", "y", "x"]);
});

test("show people or agencies keeps one side, with no stray divider", () => {
  const idx = { people: [person("b", 9), person("a", 1)], agencies: [agency("y", 4), agency("x", 2)] };
  assert.deepEqual(shape(whoMenuItems(idx, { show: "people" })), ["#People", "a", "b"]);
  assert.deepEqual(shape(whoMenuItems(idx, { show: "agencies" })), ["#Agencies", "x", "y"]);
  assert.deepEqual(shape(whoMenuItems(idx, { show: "agencies", order: "count" })), ["#Agencies", "y", "x"]);
  assert.deepEqual(whoMenuItems({ people: idx.people, agencies: [] }, { show: "agencies" }), []);
});
