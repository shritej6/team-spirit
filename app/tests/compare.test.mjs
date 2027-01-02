// The words and the cells of "Before and after": node --test app/tests/compare.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// compare.js imports /draw.js, which only the app serves. Nothing tested here draws, so the line goes.
const code = readFileSync(new URL("../static/compare.js", import.meta.url), "utf8").replace(/^import .*$/m, "");
const { cells, verdict, words } = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);

const found = (counts, before, after) => ({ counts, before: { failed: before }, after: { failed: after }, steps: false, why_gone: "" });

test("a new failure is said first, and the verdict does not say that there is none", () => {
  const bad = found({ new: 1, fixed: 2 }, 2, 1);
  assert.equal(words(bad)[0], "1 failure is new.");
  assert.doesNotMatch(verdict(bad), /No failure is new/);
});
test("a future without a result is never silently good", () => {
  const half = found({ unknown: 3, same: 5 }, 0, 0);
  assert.match(words(half)[0], /3 futures have no result/);
  assert.doesNotMatch(verdict(half), /No failure is new/);
});
test("a clean fix", () => {
  assert.equal(verdict(found({ fixed: 27, same: 123 }, 27, 0)), "27 futures failed before the fix, and none after it. No failure is new.");
});
test("every future has a place inside the field", () => {
  for (const [number, wide, high] of [[1, 600, 700], [95, 648, 700], [150, 400, 300], [2000, 900, 200]]) {
    const { columns, size } = cells(number, wide, high);
    assert.ok(columns * size <= wide + 1e-9 && Math.ceil(number / columns) * size <= high + 1e-9);
  }
});
