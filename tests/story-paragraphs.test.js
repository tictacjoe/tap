// Full-story paragraphs (cards mode, F18, Joe 2026-12-03): long story
// paragraphs are cut at sentence ends (not after abbreviations or inside
// **bold**), and long semicolon lists after semicolons. Display only.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const a = source.indexOf("/* Full-story paragraphs"), b = source.indexOf("/* One field as HTML");
const { splitLongParagraph, PARA_SPLIT_OVER, PARA_TARGET } = (0, eval)(
  source.slice(a, b) + "\n({ splitLongParagraph, PARA_SPLIT_OVER, PARA_TARGET });");

const sentence = i => `Sentence number ${i} says something plain about the U.S. Army and Sen. Smith on Dec. 3, at some length here.`;

test("a short paragraph is left whole", () => {
  assert.deepEqual(splitLongParagraph("One. Two."), ["One. Two."]);
});

test("a long paragraph splits at sentence ends into chunks, losing no text", () => {
  const text = Array.from({ length: 20 }, (_, i) => sentence(i)).join(" ");
  assert.ok(text.length > PARA_SPLIT_OVER);
  const out = splitLongParagraph(text);
  assert.ok(out.length > 2, out.length);
  assert.equal(out.join(" "), text);
  out.slice(0, -1).forEach(c => assert.ok(c.length >= PARA_TARGET && /here\.$/.test(c), c));
});

test("no cut after abbreviations or initials", () => {
  const text = Array.from({ length: 20 }, (_, i) => sentence(i)).join(" ");
  for (const c of splitLongParagraph(text)) assert.doesNotMatch(c, /(U\.S\.|Sen\.|Dec\.)$/);
});

test("no cut inside **bold**", () => {
  const bold = "**" + Array.from({ length: 12 }, (_, i) => sentence(i)).join(" ") + "**";
  const text = bold + " " + Array.from({ length: 6 }, (_, i) => sentence(i)).join(" ");
  const out = splitLongParagraph(text);
  assert.ok(out[0].startsWith("**") && out[0].endsWith("**"), out[0].slice(-40));
  out.forEach(c => assert.equal((c.match(/\*\*/g) || []).length % 2, 0));
});

test("a long semicolon list is cut after semicolons", () => {
  const text = "Deaths include " + Array.from({ length: 40 }, (_, i) => `Oct. ${i}: a person, 50, of somewhere, a facility`).join("; ") + ".";
  const out = splitLongParagraph(text);
  assert.ok(out.length > 2, out.length);
  assert.equal(out.join(" "), text);
});
