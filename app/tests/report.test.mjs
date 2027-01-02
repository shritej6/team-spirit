// Which parts of a report the page shows: node --test app/tests/report.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { parts } from "../static/report.js";

const said = (kind, text) => ({ kind, text });

test("every statement keeps how well it is known, and an empty part is left out", () => {
  const shown = parts({ work: said("observed", "a"), observed: [said("calculated", "b"), said("suspected", "c")], cause: [],
    nearest_passed: { said: [said("observed", "d")] }, fixed_version: null });
  assert.deepEqual(shown.map(([title]) => title), ["The work", "What happened", "The nearest future that passed"]);
  assert.deepEqual(shown[1][1].map(({ kind }) => kind), ["calculated", "suspected"]);
});
