// The window "What is this?": node --test app/tests/tested.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { groups } from "../static/tested.js";

test("tests of one group are together, and the order stays", () => {
  const all = ["a", "b", "a"].map((group, number) => ({ group, number }));
  assert.deepEqual(groups(all).map(([group, tests]) => [group, tests.map(({ number }) => number)]), [["a", [0, 2]], ["b", [1]]]);
});
