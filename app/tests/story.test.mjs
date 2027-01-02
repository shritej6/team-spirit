// How a replay is told, and the row of steps: node --test app/tests/story.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { groups, moment, reason, stops, told, summary } from "../static/story.js";

// steps.js imports /story.js, which only the app serves. Only its function parts() is tested, which needs nothing of it.
const code = readFileSync(new URL("../static/steps.js", import.meta.url), "utf8").replace(/^import .*$/m, "");
const { parts } = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);

const about = { machine: "a server", each: "Each new dot is a copy.", because: "", means: { "no process": "nginx died." } };
const copy = (order, state, note, more = {}) => ({ name: `root:${order}`, order, state, note, tries: 1, ...more });
const WORLDS = [{ name: "root", order: null, state: "split" }, copy(0, "passed", "not killed: fine"),
  copy(1, "failed", "killed before step 7, let run x: no process 25"), copy(2, "failed", "killed before step 8, y: no process 26"),
  copy(3, "failed", "killed before step 9, z: 16 of 20 connections cut off"), copy(4, "failed", "killed before step 10, z: 4 of 20 connections cut off"),
  copy(5, "passed", "", { tries: 2 })];

test("a note of an upgrade is read in parts, and another note is not", () => {
  assert.deepEqual(told("killed before step 11, write /a/b.so: nobody cut off"), { step: 11, name: "write /a/b.so", came: "nobody cut off" });
  assert.equal(told("not killed: nobody cut off").step, 0);
  assert.equal(told("order 1 was paid 2 times"), null);
  assert.equal(reason({ because: "", means: {} }, { note: "order 1 was paid 2 times" }), "order 1 was paid 2 times.");
});

test("the replay stops once for each kind of failure, and in a run with a power cut only there", () => {
  const found = stops({ about, worlds: WORLDS });
  assert.deepEqual(found.map(({ at }) => at), [1, 3]);
  assert.equal(found[0].words, 'This copy failed, killed before step 7: nginx died.');
  assert.match(found[1].words, /^Another way to fail.*16 of 20/);
  const [cut, ...more] = stops({ about: { ...about, cut: { order: 2 } }, worlds: WORLDS }, "Server B", "Server A");
  assert.deepEqual([cut.at, cut.words, more], [2, "Server B loses its power here. 1 unfinished copy starts again on Server A.", []]);
});

test("the copies never go backwards, each stop stands at its copy, and at the end all are there", () => {
  const plan = { last: 5, runs: 5000, about, stops: stops({ about, worlds: WORLDS }) }, seen = [];
  for (let passed = 0; ; passed += 50) { const now = moment(passed, plan); if (!now) break; seen.push(now); }
  const order = seen.map(({ at }) => at);
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.deepEqual([...new Set(order)], [-1, 0, 1, 2, 3, 4]);
  assert.equal(seen[0].words, "Virtax saves a server: the white dot.");
  assert.ok(seen.filter(({ words }) => words === about.each).length * 50 >= 3000);
  for (const [world, at] of [["root:1", 1], ["root:3", 3]]) {
    const still = seen.filter((now) => now.world === world);
    assert.ok(still.length * 50 >= 3900 && still.every((now) => now.at === at));
  }
});

test("an upgrade explains every group of its failures, and counts them all at the end", () => {
  const notes = ["no process 5", "16 of 20 old connections cut off", "no process 5", "4 of 20 old connections cut off"];
  const worlds = notes.map((came, at) => ({ name: `root:${at + 1}`, state: "failed", order: at, note: `killed before step ${at + 1}, let run x: ${came}` }));
  const run = { about: { ...about, steps: true, because: "", means: { "no process": "nginx died, so it cannot finish." } }, worlds };
  const found = stops(run);
  assert.deepEqual(found.map(({ at, world }) => [at, world]), [[0, "root:1"], [1, "root:2"], [3, "root:4"], [3, null]]);
  assert.equal(found[0].words, "2 copies fail like this one, killed before step 1: nginx died.");
  assert.equal(summary(run), "All 4 failures: in 2, nginx died; in 2, customers were cut off.");
  assert.equal(groups(run).reduce((sum, { worlds: some }) => sum + some.length, 0), 4);
  assert.deepEqual(stops({ ...run, worlds: worlds.map((world) => ({ ...world, state: "passed" })) }), []);
});

test("the first copies appear one by one, and the others after them", () => {
  const plan = { last: 40, runs: 5000, about, stops: [{ at: 20, lasts: 1000, words: "stop", world: "x" }], first: 12 }, order = [];
  for (let passed = 0; ; passed += 20) { const now = moment(passed, plan); if (!now) break; order.push(now.at); }
  assert.deepEqual([...new Set(order)], Array.from({ length: 41 }, (_, at) => at - 1));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.ok(order.filter((at) => at === 11).length * 20 >= 1700 && order.filter((at) => at === 20).length * 20 >= 1000);
});

test("the parts of an upgrade come from the names of its steps, and a part that is not whole is left out", () => {
  const names = new Map([[1, "write a"], [2, "write b"], [3, "take hold of master"], [4, "stop master"], [5, "let go of master"], [6, "take hold of worker 1"], [7, "stop worker 1"], [8, "let go of worker 1"], [9, "map the switch"]]);
  assert.deepEqual(parts(names, 9).map(({ name, from, to }) => [name, from, to]),
    [["copy our files", 1, 2], ["nginx's main process", 3, 5], ["nginx worker 1", 6, 8], ["switch on", 9, 9]]);
  names.delete(8);
  assert.deepEqual(parts(names, 9).map(({ name }) => name), ["nginx's main process"]);
});
