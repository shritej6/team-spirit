// The range of the chance of failure, its words, and the places of the copies in the picture:
// node --test app/tests/closing.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { checkerSays, closing, ends, failedWords } from "../static/closing.js";
import { layout } from "../static/draw.js";

// "12.5%" as the number 0.125.
const number = (text) => Number(text.replace(/[%,]/g, "")) / 100;

test("the range on the screen always holds the true one", () => {
  for (let turn = 0; turn < 20000; turn++) {
    const low = Math.random() * 10 ** (-8 * Math.random()), high = low + (1 - low) * 10 ** (-8 * Math.random());
    const [least, most] = ends(low, high).map(number);
    assert.ok(least <= low * (1 + 1e-9) && most >= high * (1 - 1e-9), `${low} ${high}: ${least} ${most}`);
  }
});

test("a world with no result keeps the range open", () => {
  const worlds = [{ state: "passed", chance: 0.75, order: 0 }, { state: "failed", chance: 0.125, order: 1 }, { state: "silent", chance: 0.125, order: 2 }];
  assert.deepEqual(closing(worlds).at(-1), [0.125, 0.25]);
});

test("a copy keeps its place, and crosses over when its server is lost", () => {
  const size = { width: 1400, height: 900, rem: 16, servers: ["a", "b"], most: 100 }, seats = new Map();
  const worlds = [{ name: "root", parent: null, state: "split", chance: 1 }, ...Array.from({ length: 60 }, (_, at) => (
    { name: `root:${at}`, parent: "root", state: "running", chance: 1 / 60, order: at, server: at % 2 ? "b" : "a" }))];
  // Copy 1 begins on server b. The machine is in the middle, at x = 700.
  const before = layout(worlds.slice(0, 40), size, seats).places;
  worlds[2].server = "a";
  const after = layout(worlds, size, seats).places;
  assert.ok(before.get("root:1").x > 700 && after.get("root:1").x < 700);
  assert.deepEqual(after.get("root:3"), before.get("root:3"));
  const all = [...after.values()].map(({ x, y }) => `${x.toFixed(3)} ${y.toFixed(3)}`);
  assert.equal(new Set(all).size, all.length);
});

test("a run has the same shape in each window", () => {
  const worlds = [{ name: "root", parent: null, state: "split", chance: 1 }, ...Array.from({ length: 95 }, (_, at) => (
    { name: `root:${at}`, parent: "root", state: "passed", chance: 1 / 95, order: at, server: at % 2 ? "b" : "a" }))];
  const shape = (width, height) => {
    const size = { width, height, rem: 16, servers: ["a", "b"], most: 95, round: true };
    const { places } = layout(worlds, size, new Map()), middle = places.get("root"), one = places.get("root:0").x - middle.x;
    for (const { x, y, r } of places.values()) assert.ok(x - r > 0 && x + r < width && y - r > 0 && y + r < height);
    return [...places.values()].map(({ x, y }) => [(x - middle.x) / one, (y - middle.y) / one].map((part) => part.toFixed(6) * 1).join(" "));
  };
  assert.deepEqual(shape(900, 400), shape(1400, 1000));
});

test("a run that just ended is not called wrong before the checker has answered", () => {
  const says = (active, failed_to_run) => checkerSays({ active, checked: failed_to_run === false, about: { failed_to_run } });
  assert.deepEqual([says(true), says(false), says(false, false), says(false, true)],
    ["after the run", "no answer yet", "agrees", "did not agree or run"]);
});

test("a replay, like a live run, does not say that nothing failed before it has ended", () => {
  assert.equal(failedWords(0, 0, true), "None failed so far.");
  assert.equal(failedWords(3, 0, true), "3 futures failed so far.");
  assert.equal(failedWords(0, 0, false), "None failed.");
  assert.equal(failedWords(33, 0, false), "33 futures failed.");
  assert.equal(failedWords(1, 2, false), "1 future failed. 2 have no result.");
});
