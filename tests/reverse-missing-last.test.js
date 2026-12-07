// reverseMissingLast: User Topics' reversed sort keeps blank values last.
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
const reverseMissingLast = (0, eval)(`${extractFunction(source, "reverse-missing-last")}\nreverseMissingLast;`);

const noDate = e => !e.d;

test("reversing keeps entries with no value last", () => {
  const newestFirst = [{ id: "c", d: "3" }, { id: "b", d: "2" }, { id: "a", d: "1" }, { id: "x" }, { id: "y" }];
  const out = reverseMissingLast(newestFirst, noDate).map(e => e.id);
  assert.deepEqual(out.slice(0, 3), ["a", "b", "c"]);
  assert.deepEqual(out.slice(3).sort(), ["x", "y"]);
});

test("no missing test is a plain reverse; the input is not changed", () => {
  const list = [{ id: 1 }, { id: 2 }, { id: 3 }];
  assert.deepEqual(reverseMissingLast(list).map(e => e.id), [3, 2, 1]);
  assert.deepEqual(list.map(e => e.id), [1, 2, 3]);
});
