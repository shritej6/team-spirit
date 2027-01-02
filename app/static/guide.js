// The guided tour. It begins when the recorded page opens, and with the button "Show me around". It shows the page as it is, lights one part of it at a time, and says in
// one or two sentences what that part is. The replay waits at each stop until the visitor goes on.
import { moment, told } from "/story.js";

const FIRST_RUN = 6; // how many stops are in the run before the fix
const MOVE = 2600; // the longest time in ms from one stop to the next
const GAP = 16, EDGE = 8; // px: from a lit part to the text, and beside a lit part
const $ = (id) => document.getElementById(id);
const copies = (run) => run.worlds.filter((world) => world.state !== "split");
const failures = (run) => copies(run).filter(({ state }) => state === "failed").length;
const cutOff = (note) => told(note)?.came.match(/^(\d+) of (\d+) old connections/);

/** The tour opens one failed copy, where the replay opens one of each kind: the first whose customers were cut off. */
export function oneStop({ worlds }, all) {
  const near = all.filter(({ world }) => world), note = (stop) => worlds.find(({ name }) => name === stop.world)?.note;
  const one = near.find((stop) => cutOff(note(stop))) ?? near[0];
  return all.filter((stop) => !stop.world || stop === one);
}

/** The first ms of a replay at which `test` is true of its moment. */
export function when(plan, test) {
  for (let ms = 0; ms < 120000; ms += 50) if (test(moment(ms, plan))) return ms;
  return Infinity;
}

/** The stops in the run before the fix: what is lit, the words, and the ms at which the replay waits. Numbers
 *  come from the run. `release` is the decision of app/released.py. */
export function before(run, plan) {
  const all = copies(run).length, one = plan.stops.find(({ world }) => world), world = run.worlds.find(({ name }) => name === one.world);
  const { step } = told(world.note), lost = cutOff(world.note), sum = when(plan, (now) => now?.stop && !now.stop.world);
  return [
    { until: 400, lit: ["dot:root", "#story"], title: "A running server", text: "This white dot is a real Linux machine with a web server, and simulated customers are connected to it. It now gets new encryption, built to resist quantum computers. What if that upgrade stops halfway?" },
    { until: when(plan, (now) => now?.at === Math.max(plan.first, 1) - 1) + 700, lit: ["#story", "#picture"], title: "Copies of it", text: `Virtax saves the whole machine while it runs, and starts ${all - 1} copies of it. In each, we kill the upgrade at a different step. The machine itself goes on without a kill. We call all ${all} dots copies.` },
    { until: when(plan, (now) => now?.stop?.world), lit: [`dot:${one.world}`, "#future"], title: "One copy that failed", text: `Here we killed the upgrade before step ${step}. ${lost ? `${lost[1]} of the ${lost[2]} customers lost their connection.` : "Something broke."} The details are beside the picture.` },
    { until: sum, lit: ["#picture"], title: `All ${all} copies`, text: `Grey: every customer stayed connected. Red: something broke.${run.servers.length === 2 ? " The copies ran on two servers, A on the left and B on the right." : ""}` },
    { until: sum, lit: ["#steps"], title: "Where it breaks", text: "Each box is one step of the upgrade, in order. A red box means: if the upgrade stops here, something breaks." },
    { until: when(plan, (now) => !now), lit: ["#rate", "#release"], title: "The answer", next: "See it after the fix", text: `${failures(run)} of ${all} copies failed, and none may.${decided(run, " So the answer is")} This version must not reach the real server.` }];
}

// The other runs of the menu by their names there, which a test holds against the recorded runs.
export const OTHERS = ["Rare memory errors: 1,000 copies, and one of two servers loses its power.", "A known fault in NVIDIA's decoder, which others reported.",
  "Recorded data from Google's quantum chip.", "Online payment: is a customer charged twice when messages get lost?"];

/** The last two stops, in the run after the fix: its result, and the menu with the other runs. */
export const after = (run, plan) => [{ until: when(plan, (now) => !now), lit: ["#picture", "#rate", "#release"], title: "After the fix",
  text: `We fixed the upgrade and ran the test again. ${failures(run)} of ${copies(run).length} copies failed.${decided(run, " The answer is")} The new upgrade has fewer steps, so it needs fewer copies.` },
  { until: when(plan, (now) => !now), lit: ["#runs"], title: "More to watch", text: `This menu has more recorded runs. Choose one, and it plays:\n${OTHERS.map((one) => `• ${one}`).join("\n")}\nIn every run you can click a dot to see what happened in it.` }];

const decided = ({ release }, words) => { const made = release?.reference ?? release?.own; return made ? `${words} ${made.decision}.` : ""; };

/** Where the text goes: of 81 places in the window, the one that covers the least of what is lit, then the nearest
 *  to the first lit part. */
export function place(lit, card, view) {
  const middle = (box) => [box.x + box.width / 2, box.y + box.height / 2];
  const covers = (at, box) => Math.max(0, Math.min(at.x + card.width + GAP, box.x + box.width) - Math.max(at.x - GAP, box.x))
    * Math.max(0, Math.min(at.y + card.height + GAP, box.y + box.height) - Math.max(at.y - GAP, box.y));
  const far = (at) => Math.hypot(...middle(lit[0]).map((value, i) => value - middle({ ...at, width: card.width, height: card.height })[i]));
  const room = (whole, size) => Array.from({ length: 9 }, (_, i) => Math.max(0, GAP + i / 8 * (whole - size - 2 * GAP)));
  return room(view.width, card.width).flatMap((x) => room(view.height, card.height).map((y) => ({ x, y })))
    .map((at) => [at, lit.reduce((sum, box) => sum + covers(at, box), 0), far(at)])
    .sort((a, b) => a[1] - b[1] || a[2] - b[2])[0][0];
}

/** The part of an element that one sees: the column on the right may hide its end. */
function inSight(part) {
  const box = part.getBoundingClientRect(), column = part.closest("aside")?.getBoundingClientRect() ?? box;
  return { x: box.x, y: Math.max(box.y, column.y), width: box.width, height: Math.min(box.bottom, column.bottom) - Math.max(box.y, column.y) };
}

/** `page` is what the tour needs of app.js: open(name), run(), plan(), play(...) and dot(name). */
export class Guide {
  constructor(page) {
    Object.assign(this, { page, box: $("guide"), at: -1 });
    $("next").addEventListener("click", () => this.go(this.at + 1));
    $("back").addEventListener("click", () => this.go(this.at - 1));
    $("skip").addEventListener("click", () => this.box.close());
    this.box.addEventListener("click", (event) => this.leave(event));
    this.box.addEventListener("close", () => this.end());
  }

  /** Begins. `names` are the runs before and after the fix. Without the second, the tour ends before its last two stops. */
  async begin(names) {
    Object.assign(this, { names, at: -1, stops: [], open: -1 });
    this.box.className = "moving";
    this.box.showModal();
    await this.go(0);
  }

  /** Opens the run of a stop, and reads its stops. */
  async load(index) {
    await this.page.open(this.names[index]);
    this.plan = this.page.plan(oneStop);
    this.open = index;
    const found = (index ? after : before)(this.page.run(), this.plan);
    this.stops = index ? [...this.stops, ...found] : found;
    this.many = this.stops.length + (index || !this.names[1] ? 0 : 2);
  }

  async go(to) {
    if (to >= (this.many ?? Infinity) && this.open >= 0) { this.box.close(); return $("runs").focus(); }
    const from = this.at, wanted = this.open < 0 || to < FIRST_RUN ? 0 : 1, fresh = wanted !== this.open;
    this.box.className = "moving"; this.at = to;
    if (fresh) { if (!wanted) this.stops = []; await this.load(wanted); }
    if (!this.box.open) return;
    const stop = this.stops[to], start = fresh && to >= from ? 0 : to > from ? this.stops[from].until : stop.until;
    this.page.play({ from: start, until: stop.until, speed: Math.max(1, (stop.until - start) / MOVE), plan: this.plan, then: () => this.show(stop) });
  }

  show(stop) {
    if (!this.box.open) return;
    $("how-far").textContent = `${this.at + 1} of ${this.many}`;
    $("part").textContent = stop.title; $("words").textContent = stop.text;
    $("next").textContent = stop.next ?? (this.at + 1 < this.many ? "Next" : "Done");
    $("back").disabled = this.at === 0; $("skip").hidden = this.at + 1 === this.many;
    for (const name of [...stop.lit].reverse()) if (!name.startsWith("dot:")) document.querySelector(name)?.scrollIntoView({ block: "nearest" });
    this.box.className = ""; this.lit = stop.lit; this.drawn = "";
    $("next").focus();
    this.follow();
  }

  /** Keeps the light on its parts while the window or the dots move. */
  follow() {
    if (!this.box.open || this.box.className) return;
    const view = { width: innerWidth, height: innerHeight };
    // No part overlaps another, or the overlap would be dark.
    const lit = this.lit.map((name) => (name.startsWith("dot:") ? this.page.dot(name.slice(4)) : inSight(document.querySelector(name))))
      .filter((box) => box?.width && box.height > 0).map((box) => ({ x: box.x - EDGE, y: box.y, width: box.width + 2 * EDGE, height: box.height }));
    const holes = lit.map(({ x, y, width, height }) => `M${x} ${y}h${width}v${height}h${-width}z`).join("");
    if (holes !== this.drawn) {
      this.drawn = holes;
      $("dark").setAttribute("d", `M0 0H${view.width}V${view.height}H0z${holes}`); $("edge").setAttribute("d", holes);
      if (!lit.length) return requestAnimationFrame(() => this.follow());
      const { x, y } = place(lit, $("card").getBoundingClientRect(), view);
      Object.assign($("card").style, { left: `${x}px`, top: `${y}px` });
    }
    requestAnimationFrame(() => this.follow());
  }

  /** A click on a button, a link or the menu behind the dark ends the tour, and does what it would do without it. */
  leave({ target, clientX, clientY }) {
    if (target.closest("#card") || this.box.className) return;
    // By its place, because the browser finds nothing behind an open dialog.
    const behind = [...document.querySelectorAll("header :is(button, select), aside :is(button, a), footer a")].find((part) => {
      const { left, right, top, bottom } = part.getBoundingClientRect();
      return left <= clientX && clientX <= right && top <= clientY && clientY <= bottom && right > left && getComputedStyle(part).visibility === "visible";
    });
    if (!behind) return;
    this.box.close();
    behind.focus();
    if (behind.matches("select")) behind.showPicker?.(); else behind.click();
  }

  /** The page belongs to the visitor again. A replay that waits goes on to its end. */
  end() {
    this.page.play({ from: this.stops[this.at]?.until ?? 0, plan: this.plan });
  }
}
