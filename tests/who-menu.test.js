// Browse by who menu items (Joe 2026-12-14): whoMenuItems over a
// buildWhoIndex result.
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
  "\n({ whoMenuItems, WHO_MENU_ALL, WHO_MENU_MORE_PEOPLE, WHO_MENU_MORE_AGENCIES, WHO_MENU_PEOPLE, WHO_MENU_AGENCIES });"
);
const { whoMenuItems, WHO_MENU_ALL, WHO_MENU_MORE_PEOPLE, WHO_MENU_MORE_AGENCIES } = api;

const person = (slug, count) => ({ slug, display: slug.toUpperCase(), kind: "person", count });
const agency = (slug, count) => ({ slug, display: slug.toUpperCase(), kind: "agency", count });

test("See everyone first, then each side's top names with counts and a More item", () => {
  const idx = { people: [person("a", 9), person("b", 5), person("c", 1)], agencies: [agency("x", 4), agency("y", 2)] };
  const items = whoMenuItems(idx, 2, 1);
  assert.deepEqual(items[0], { value: WHO_MENU_ALL, label: "See everyone (5)" });
  assert.deepEqual(items.map(i => i.divider ? "--" : i.heading ? "#" + i.heading : i.value),
    [WHO_MENU_ALL, "--", "#People", "a", "b", WHO_MENU_MORE_PEOPLE, "--", "#Agencies", "x", WHO_MENU_MORE_AGENCIES]);
  const a = items.find(i => i.value === "a");
  assert.equal(a.label, "A");
  assert.equal(a.count, 9);
  assert.equal(a.ariaLabel, "A, 9 entries");
  assert.equal(items.find(i => i.value === WHO_MENU_MORE_PEOPLE).label, "More people…");
});

test("no More item when a side fits; singular entry; empty side left out", () => {
  const idx = { people: [person("a", 1)], agencies: [] };
  const items = whoMenuItems(idx, 8, 5);
  assert.deepEqual(items.map(i => i.divider ? "--" : i.heading ? "#" + i.heading : i.value),
    [WHO_MENU_ALL, "--", "#People", "a"]);
  assert.equal(items[3].ariaLabel, "A, 1 entry");
});

test("menu values never collide with a slug (slugs have no leading underscore)", () => {
  [WHO_MENU_ALL, WHO_MENU_MORE_PEOPLE, WHO_MENU_MORE_AGENCIES].forEach(v => assert.match(v, /^_/));
});
