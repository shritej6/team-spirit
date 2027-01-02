// The view "Before and after": the same futures of two versions of a program. Each future has the
// same place on both sides, so only what the fix changed looks different. app/compare.py finds
// which futures are the same.
import { colours, mark } from "/draw.js";

const $ = (id) => document.getElementById(id);
const node = (kind, text, name = "") => Object.assign(document.createElement(kind), { textContent: text, className: name });
const TURNS = 1600; // ms in which the right side goes from before to after
/** A number with its noun: "1 step", "2 steps". */
const some = (number, one, more = `${one}s`) => `${number.toLocaleString("en")} ${number === 1 ? one : more}`;
const sentence = (text) => text && `${text[0].toUpperCase()}${text.slice(1)}.`;
const SIGNS = { failed: "Failed", passed: "Passed", planned: "This step no longer exists" };

/** What the counts mean, one sentence for each kind, the worst first. */
export function words({ counts, steps, why_gone }) {
  const { fixed = 0, still = 0, gone = 0, left = 0, added = 0, unknown = 0 } = counts, fresh = counts.new ?? 0;
  return [fresh && `${some(fresh, "failure")} ${fresh === 1 ? "is" : "are"} new.`,
    still && `${some(still, "copy", "copies")} still ${still === 1 ? "fails" : "fail"}.`,
    unknown && `${some(unknown, "copy", "copies")} ${unknown === 1 ? "has" : "have"} no result, so nothing is said about ${unknown === 1 ? "it" : "them"}.`,
    fixed && `${some(fixed, "failure")} ${steps ? "at the same step " : ""}now ${fixed === 1 ? "passes" : "pass"}.`,
    gone && `${some(gone, "failure")} ${gone === 1 ? "was" : "were"} at steps that no longer exist.${why_gone ? ` ${why_gone}` : ""}`,
    left && `${some(left, "other step")} ${left === 1 ? "is" : "are"} gone too.`,
    added && `${some(added, "step")} ${added === 1 ? "is" : "are"} added, and ${added === 1 ? "passes" : "pass"}.`].filter(Boolean);
}

/** The sentence above the picture. It says that no failure is new only when every result is known. */
export function verdict({ before, after, counts }) {
  return `${some(before.failed, "copy", "copies")} failed before the fix, and ${after.failed ? after.failed.toLocaleString("en") : "none"} after it.`
    + (counts.new || counts.unknown ? "" : " No failure is new.");
}

/** The columns and the size of square cells, so that `number` of them fit in a field. */
export function cells(number, wide, high) {
  let columns = Math.max(1, Math.ceil(Math.sqrt((number * wide) / high)));
  while (Math.ceil(number / columns) * (wide / columns) > high) columns += 1;
  return { columns, size: wide / columns };
}

/** `get` asks the app for the comparison of a run, by its name. `turned` is how much of the right side
 *  shows the version after the fix, from 0 to 1. */
export class Comparison {
  constructor(get) {
    Object.assign(this, { get, found: null, chosen: null, turned: 1 });
    this.canvas = $("both");
    this.canvas.addEventListener("click", (event) => this.pick(this.at(event.offsetX, event.offsetY)));
    this.canvas.addEventListener("keydown", (event) => this.walk(event));
    new ResizeObserver(() => requestAnimationFrame(() => this.draw())).observe(this.canvas);
  }

  /** Opens the view for a run, or closes it when it is open. */
  async toggle(name, about) {
    if (this.found) return this.close();
    this.found = await this.get(name);
    this.about = about;
    document.body.classList.add("comparing");
    $("versions").textContent = "Back to the run";
    $("verdict").textContent = verdict(this.found);
    $("halves").replaceChildren(...["before", "after"].map((side) => {
      const { title, futures, failed } = this.found[side], box = node("div", "");
      box.append(node("b", title), node("span", `${failed.toLocaleString("en")} of ${some(futures, "copy", "copies")} failed`)); return box;
    }));
    this.legend();
    this.pick(this.order()[0]);
    this.turn();
  }

  close() {
    this.found = null;
    document.body.classList.remove("comparing");
    $("versions").textContent = "Before and after";
  }

  /** The right side begins as the left one. After half a second its futures change to the version after
   *  the fix, one after the other. With "reduce motion" they do so at once. */
  turn() {
    const { found } = this, began = performance.now();
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { this.turned = 1; return this.draw(); }
    const step = (now) => {
      if (this.found !== found) return;
      this.turned = Math.min(1, Math.max(0, (now - began - 500) / TURNS));
      this.draw();
      if (this.turned < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  /** Where each future is on both sides, in CSS pixels. */
  places() {
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize), { clientWidth: width, clientHeight: height } = this.canvas;
    const top = 5.5 * rem, half = (width - 9 * rem) / 2, high = Math.max(rem, height - top - 4 * rem);
    const { columns, size } = cells(this.found.rows.length, half, high), cell = Math.min(size, 4.5 * rem);
    return this.found.rows.map((_, number) => {
      const x = 2.5 * rem + (number % columns + 0.5) * cell, y = top + (Math.floor(number / columns) + 0.5) * cell;
      return { x, y, other: x + half + 4 * rem, r: cell * 0.3 };
    });
  }

  draw() {
    const { canvas, found } = this, scale = devicePixelRatio || 1;
    if (!found || !canvas.clientWidth) return;
    canvas.width = canvas.clientWidth * scale; canvas.height = canvas.clientHeight * scale;
    const pen = canvas.getContext("2d"), paint = colours(), places = this.places();
    pen.scale(scale, scale);
    found.rows.forEach((row, number) => {
      const { x, y, other, r } = places[number], now = number / found.rows.length < this.turned;
      if (row === this.chosen) {
        pen.strokeStyle = paint.text; pen.lineWidth = 1.5;
        for (const at of [x, other]) { pen.beginPath(); pen.arc(at, y, r * 1.55, 0, 7); pen.stroke(); }
      }
      mark(pen, row.before?.state ?? "planned", { x, y, r }, paint, false);
      mark(pen, (now ? row.after : row.before)?.state ?? "planned", { x: other, y, r }, paint, false);
    });
  }

  /** The meaning of each mark. The empty ring is there only when a step is missing on one side. */
  legend() {
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize), scale = devicePixelRatio || 1;
    const gone = this.found.rows.some((row) => !row.before || !row.after);
    $("signs").replaceChildren(...Object.entries(SIGNS).filter(([state]) => state !== "planned" || gone).map(([state, text]) => {
      const dot = document.createElement("canvas"), item = node("li", ""), pen = dot.getContext("2d");
      dot.width = dot.height = rem * scale; dot.setAttribute("aria-hidden", "true");
      pen.scale(scale, scale);
      mark(pen, state, { x: rem / 2, y: rem / 2, r: rem * 0.36 }, colours(), false);
      item.append(dot, text); return item;
    }));
  }

  /** The futures in the order of the arrow keys: new failures first, then the others that failed, then the
   *  rest. The likelier one is first among equals. */
  order() {
    const rank = { new: 0, still: 1, unknown: 2, fixed: 3, gone: 4 };
    return [...this.found.rows].sort((a, b) => (rank[a.kind] ?? 5) - (rank[b.kind] ?? 5) || b.chance - a.chance);
  }

  /** The future at a point of the canvas, on either side. Without one, the chosen one stays. */
  at(x, y) {
    const near = this.places().findIndex((place) => [place.x, place.other].some((at) => Math.hypot(at - x, place.y - y) < place.r * 1.6));
    return this.found.rows[near] ?? this.chosen;
  }

  /** Arrow keys go to the next future or the one before. */
  walk(event) {
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    if (!by) return;
    event.preventDefault();
    const all = this.order();
    this.pick(all[(all.indexOf(this.chosen) + by + all.length) % all.length]);
  }

  /** Chooses a future, and writes the text beside the picture. */
  pick(row) {
    this.chosen = row;
    const { before, after, steps } = this.found, list = node("ul", ""), pair = node("div", "", "pair"), ends = node("dl", "");
    const big = node("p", "", "big"), small = node("small", " to ");
    big.append(before.failed.toLocaleString("en"), small, after.failed.toLocaleString("en"));
    list.append(...words(this.found).map((text) => node("li", text)));
    for (const side of ["before", "after"]) ends.append(node("dt", side === "before" ? "Before the fix" : "After the fix"), node("dd", this.end(row[side])));
    pair.append(node("h2", "The chosen copy"), ...this.story(row.story, steps).map((text) => node("p", text)), ends);
    $("change").replaceChildren(node("h2", "Copies that failed"), big, list, pair);
    this.draw();
  }

  /** What went wrong in this future, the same on both sides, in sentences. */
  story(story, steps) {
    if (steps) return [story === "not killed" ? "The upgrade was not killed." : `The upgrade was killed before this step: ${story}.`];
    const bad = story.split(", ").map((part) => part.split(": ")).filter(([, answer]) => answer !== "none");
    return bad.length ? bad.map(([model]) => `${this.about.events[model] ?? model}.`) : ["Nothing went wrong on the way."];
  }

  /** How the future ended on one side. */
  end(world) {
    if (!world) return "This step no longer exists.";
    const came = this.found.steps ? world.note.replace(/^(not killed|killed[^:]*): /, "") : world.note;
    const plain = Object.entries(this.about.means).find(([part]) => came.includes(part))?.[1];
    return `${{ passed: "Passed. ", failed: "Failed. " }[world.state] ?? "No result. "}${plain ?? sentence(came)}`;
  }
}
