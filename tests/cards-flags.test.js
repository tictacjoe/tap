// Cards cutover (2026-12-06, spec tap-data docs/superpowers/specs/2026-12-06-cards-cutover-design.md):
// cards is the default layout, ?cards=0 shows the old rows, and the two
// card-only preview switches (&tags=1, &frontwho=1) apply only in cards.
// Reporting labels are off by default (Joe, 2026-12-06); &tags=1 shows them.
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

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const { cardsLayoutFlags } = (0, eval)(`${extractFunction(source, "cards-flags")}\n({ cardsLayoutFlags });`);

test("no query string means cards, previews off, Reporting labels off", () => {
  assert.deepEqual(cardsLayoutFlags(""), { cards: true, frontWho: false, tagsOff: true });
});

test("?cards=1 (old shared links) still opens cards", () => {
  assert.equal(cardsLayoutFlags("?cards=1").cards, true);
});

test("?cards=0 is the old row layout", () => {
  assert.equal(cardsLayoutFlags("?cards=0").cards, false);
});

test("anything but cards=0 is cards", () => {
  assert.equal(cardsLayoutFlags("?cards=yes").cards, true);
});

test("&tags=1 shows Reporting labels with or without ?cards=1", () => {
  assert.equal(cardsLayoutFlags("?tags=1").tagsOff, false);
  assert.equal(cardsLayoutFlags("?cards=1&tags=1").tagsOff, false);
});

test("old &tags=0 links still hide the labels", () => {
  assert.equal(cardsLayoutFlags("?tags=0").tagsOff, true);
});

test("labels-off never applies in the old layout", () => {
  assert.equal(cardsLayoutFlags("?cards=0").tagsOff, false);
});

test("&frontwho=1 works without ?cards=1 and not with ?cards=0", () => {
  assert.equal(cardsLayoutFlags("?frontwho=1").frontWho, true);
  assert.equal(cardsLayoutFlags("?cards=0&frontwho=1").frontWho, false);
});
