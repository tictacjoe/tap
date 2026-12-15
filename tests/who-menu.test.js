// Browse by who menu items (Joe 2026-12-14): whoMenuItems over a
// buildWhoIndex result. The menu is the full list (there is no index page):
// every person, then every agency, most entries first, with counts.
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

const person = (slug, count) => ({ slug, display: slug.toUpperCase(), kind: "person", count });
const agency = (slug, count) => ({ slug, display: slug.toUpperCase(), kind: "agency", count });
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
