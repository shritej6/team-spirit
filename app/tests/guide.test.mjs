// The guided tour: node --test app/tests/guide.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { moment, stops } from "../static/story.js";

// guide.js imports /story.js, which only the app serves. Here the import names the file itself.
const code = readFileSync(new URL("../static/guide.js", import.meta.url), "utf8")
  .replace('"/story.js"', JSON.stringify(new URL("../static/story.js", import.meta.url).href));
const { after, before, oneStop, place } = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`);

const about = { steps: true, machine: "a server", each: "Each dot is a copy.", because: "", means: { "no process": "nginx died." } };
const copy = (order, state, note) => ({ name: `root:${order}`, order, state, note, tries: 1 });
const worlds = [{ name: "root", order: null, state: "split", note: "" }, copy(0, "passed", "not killed: nobody cut off"),
  copy(1, "failed", "killed before step 7, x: no process 25"), copy(2, "failed", "killed before step 8, y: 16 of 20 old connections cut off"),
  copy(3, "passed", "killed before step 9, z: nobody cut off")];
const run = { about, worlds, servers: ["one", "two"], release: { own: { decision: "REVIEW" }, reference: { decision: "BLOCK" } } };
const plan = { last: 3, about, runs: 5000, first: 0, stops: oneStop(run, stops(run)) };

test("the tour opens one failed copy, one whose customers were cut off when there is one", () => {
  assert.deepEqual(plan.stops.filter(({ world }) => world).map(({ world }) => world), ["root:2"]);
  const other = { ...run, worlds: worlds.slice(0, 3) };
  assert.deepEqual(oneStop(other, stops(other)).filter(({ world }) => world).map(({ world }) => world), ["root:1"]);
});

test("the replay waits at six moments, in order, and the text has the numbers of the run", () => {
  const found = before(run, plan), times = found.map(({ until }) => until);
  assert.equal(found.length, 6);
  assert.ok(times.every(Number.isFinite));
  assert.deepEqual(times, [...times].sort((a, b) => a - b));
  assert.equal(moment(found[2].until, plan).world, "root:2");
  assert.equal(moment(found[3].until, plan).stop.world, null);
  assert.equal(moment(found[5].until, plan), null);
  assert.match(found[1].text, /starts 3 copies .* all 4 dots copies/); // the saved machine is the fourth
  assert.match(found[2].text, /before step 8\. 16 of the 20 customers/);
  assert.match(found[5].text, /^2 of 4 copies failed.*BLOCK/);
});

test("without a decision the tour names none", () => {
  const [last, menu] = after({ ...run, release: null, worlds: worlds.slice(0, 2) }, { ...plan, stops: [] });
  assert.match(last.text, /0 of 1 copies failed\. The new/);
  assert.deepEqual(menu.lit, ["#runs"]);
});

test("the text covers no lit part while there is room, and stays in the window", () => {
  const view = { width: 1600, height: 900 }, card = { width: 380, height: 260 };
  for (const lit of [[{ x: 0, y: 200, width: 1190, height: 540 }], [{ x: 1190, y: 200, width: 400, height: 380 }], [{ x: 0, y: 720, width: 1190, height: 100 }],
    [{ x: 360, y: 500, width: 70, height: 70 }, { x: 1190, y: 340, width: 400, height: 150 }]]) {
    const at = place(lit, card, view);
    assert.ok(at.x >= 0 && at.y >= 0 && at.x + card.width <= view.width && at.y + card.height <= view.height);
    for (const box of lit) assert.ok(at.x + card.width <= box.x || at.x >= box.x + box.width || at.y + card.height <= box.y || at.y >= box.y + box.height);
  }
});
