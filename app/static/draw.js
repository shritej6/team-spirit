// The picture of the futures, on a canvas. A few futures are a tree, and many are a field around the
// machine. In a field each server has one half. A copy is on the side of the server that it ran on,
// and crosses over when it starts again on the other one.
export const MANY = 24; // more ends of the tree than this are drawn as a field
const SETTLE = 160; // ms in which a copy goes 63% of the way that is left to its place

/** A colour of style.css, where all colours are set. */
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const colours = () => Object.fromEntries(["passed", "failed", "running", "unknown", "text", "quiet", "back"]
  .map((name) => [name, css(`--${name}`)]));

/** The children of each world, by its name. */
function families(worlds) {
  const children = new Map();
  for (const world of worlds) {
    if (world.parent === null) continue;
    if (!children.has(world.parent)) children.set(world.parent, []);
    children.get(world.parent).push(world);
  }
  return children;
}

/** Where each world belongs: {field, places}, with {x, y, r} by name. `size` holds the size of the canvas,
 *  the servers, and `most`, how many futures the run may have. `seats` keeps the seat of each copy
 *  between calls, so that one does not move while others arrive. */
export function layout(worlds, size, seats) {
  const children = families(worlds);
  const leaves = worlds.filter((world) => !children.has(world.name)).length;
  return leaves > MANY ? { field: true, places: field(worlds, size, seats) }
    : { field: false, places: tree(worlds, children, size) };
}

/** The seats of one half, as [x, y] from the middle. They are on arcs around the machine, the nearest
 *  arc first, and `gap` apart. Those outside the half are left out. */
function arcs(gap, { inner, wide, high }) {
  const found = [];
  for (let far = inner; far < Math.hypot(wide, high); far += gap) {
    const row = [], turn = gap / far;
    for (let number = 0; number * turn < Math.PI / 2; number++) {
      for (const angle of number ? [number * turn, -number * turn] : [0]) {
        const x = far * Math.cos(angle), y = far * Math.sin(angle);
        if (x >= inner * 0.55 && x <= wide && Math.abs(y) <= high) row.push([x, y]);
      }
    }
    found.push(...row);
  }
  return found;
}

/** The widest gap, up to `most`, at which one half has room for `count` copies. Each turn halves the
 *  search, so 12 are exact enough. */
function roomFor(count, half, most) {
  let least = 2, gap = most;
  for (let turn = 0; turn < 12; turn++) {
    const middle = (least + gap) / 2;
    if (arcs(middle, half).length >= count) least = middle; else gap = middle;
  }
  return { gap: least, spots: arcs(least, half) };
}

/** Gives each copy a seat on the side of its server. The first to start is nearest to the machine. Gives
 *  the number of seats on the fuller side. */
function seat(leaves, servers, seats) {
  const taken = [0, 0];
  for (const { side, number } of seats.values()) taken[side] = Math.max(taken[side], number + 1);
  for (const world of leaves) {
    const on = servers.indexOf(world.server), had = seats.get(world.name);
    if (had && (on < 0 || had.side === on % 2)) continue;
    // A future that splits again gives its seat to its first child on the same side.
    const left = seats.get(world.parent);
    if (!had && left && (on < 0 || left.side === on % 2)) {
      seats.delete(world.parent); seats.set(world.name, left); continue;
    }
    // Without a server (not known) a copy goes to the side with more room.
    const side = on < 0 ? Number(taken[1] < taken[0]) : on % 2;
    seats.set(world.name, { side, number: taken[side]++ });
  }
  return Math.max(...taken);
}

/** Many futures. The seats are planned for the whole run (0.55 of it on one side), so the dots do not
 *  become smaller while copies arrive. */
function field(worlds, { width, height, rem, servers, most }, seats) {
  const places = new Map(), middle = { x: width / 2, y: height / 2 + 0.75 * rem };
  const leaves = worlds.filter((world) => world.state !== "split")
    .sort((a, b) => (a.order ?? Infinity) - (b.order ?? Infinity) || b.chance - a.chance);
  const used = seat(leaves, servers, seats);
  const half = { inner: 4 * rem, wide: width / 2 - 2.5 * rem, high: height / 2 - 4.75 * rem };
  const { gap, spots } = roomFor(Math.max(used, most * 0.55), half, 4 * rem);
  for (const world of worlds) if (world.state === "split") places.set(world.name, { ...middle, r: 1.1 * rem });
  for (const world of leaves) {
    const { side, number } = seats.get(world.name), [x, y] = spots[Math.min(number, spots.length - 1)];
    places.set(world.name, { x: middle.x + (side ? x : -x), y: middle.y + y, r: gap * 0.33 });
  }
  return places;
}

/** How many answers a world has had: "root:0.2" had two. */
const depthOf = (name) => (name.includes(":") ? name.split(":")[1].split(".").length : 0);

/** A few futures, from left to right. Each end has a row, and a parent is in the middle of its children. */
function tree(worlds, children, { width, height, rem }) {
  const places = new Map();
  const leaves = worlds.filter((world) => !children.has(world.name)).length || 1;
  const depth = Math.max(1, ...worlds.map((world) => depthOf(world.name)));
  const top = 6 * rem, row = (height - top - 4 * rem) / leaves;
  let next = 0;
  const place = (world) => {
    const below = (children.get(world.name) ?? []).slice().sort((a, b) => (a.answer < b.answer ? -1 : 1)).map(place);
    const y = below.length ? below.reduce((sum, at) => sum + at.y, 0) / below.length : top + row * (next++ + 0.5);
    const at = { x: 4 * rem + (width - 18 * rem) * depthOf(world.name) / depth, y, r: Math.min(row * 0.3, 0.85 * rem) };
    places.set(world.name, at);
    return at;
  };
  worlds.filter((world) => world.parent === null).forEach(place);
  return places;
}

/** Draws the picture, again in each frame until every copy is in its place. `now` is where each is. */
export class Picture {
  constructor(canvas) {
    this.canvas = canvas;
    this.now = new Map();
    this.still = matchMedia("(prefers-reduced-motion: reduce)");
    this.frame = null;
  }

  /** Shows these worlds. A new one begins at its parent and goes to its place. */
  show(worlds, picture, chosen, rem, nameOf) {
    Object.assign(this, { worlds, picture, chosen, rem, nameOf, paint: colours() });
    const from = picture.places.get("root");
    for (const world of worlds) {
      const to = picture.places.get(world.name);
      if (!this.now.has(world.name)) this.now.set(world.name, { ...(this.now.get(world.parent) ?? from ?? to) });
    }
    if (this.frame === null) { this.last = performance.now(); this.frame = requestAnimationFrame((at) => this.step(at)); }
  }

  forget() { this.now.clear(); }

  /** One frame. With "reduce motion" every copy is in its place at once. */
  step(at) {
    const part = this.still.matches ? 1 : 1 - Math.exp(-Math.max(0, at - this.last) / SETTLE);
    this.last = at;
    let moving = false;
    for (const [name, to] of this.picture.places) {
      const now = this.now.get(name);
      if (!now) continue;
      const near = Math.abs(to.x - now.x) + Math.abs(to.y - now.y) < 0.3;
      now.x = near ? to.x : now.x + (to.x - now.x) * part;
      now.y = near ? to.y : now.y + (to.y - now.y) * part;
      now.r = to.r;
      moving ||= !near;
    }
    this.draw();
    this.frame = moving ? requestAnimationFrame((next) => this.step(next)) : null;
  }

  draw() {
    const { canvas, worlds, picture, chosen, now, rem, paint } = this;
    const scale = devicePixelRatio || 1, { clientWidth: width, clientHeight: height } = canvas;
    if (canvas.width !== Math.round(width * scale)) canvas.width = Math.round(width * scale);
    if (canvas.height !== Math.round(height * scale)) canvas.height = Math.round(height * scale);
    const pen = canvas.getContext("2d");
    pen.setTransform(scale, 0, 0, scale, 0, 0);
    pen.clearRect(0, 0, width, height);
    pen.font = `500 ${rem}px "Avenir Next", "Segoe UI", sans-serif`;
    if (!picture.field) for (const world of worlds) this.branch(pen, world);
    // What matters most is drawn last, so that nothing covers a failed future.
    const order = { planned: 0, passed: 1, running: 2, split: 3, failed: 4 };
    for (const world of [...worlds].sort((a, b) => (order[a.state] ?? 0) - (order[b.state] ?? 0))) {
      const at = now.get(world.name);
      if (at) mark(pen, world.state, at, paint, picture.field);
    }
    this.point(pen, chosen && now.get(chosen), now.get("root"));
  }

  /** A ring around the chosen future and, in a field, a line to it from the machine. */
  point(pen, at, from) {
    if (!at || !from) return;
    pen.strokeStyle = this.paint.text; pen.lineWidth = this.rem / 9;
    const reach = at.r + 0.45 * this.rem, far = Math.hypot(at.x - from.x, at.y - from.y);
    pen.beginPath(); pen.arc(at.x, at.y, reach, 0, 2 * Math.PI); pen.stroke();
    if (!this.picture.field || far < reach + from.r) return;
    const part = (far - reach) / far;
    pen.beginPath(); pen.moveTo(from.x, from.y);
    pen.lineTo(from.x + (at.x - from.x) * part, from.y + (at.y - from.y) * part); pen.stroke();
  }

  /** One branch of the tree, with its answer and its chance. A likelier branch is wider. */
  branch(pen, world) {
    const { paint, rem, now } = this;
    const from = now.get(world.parent), to = now.get(world.name);
    if (!from || !to) return;
    const half = (from.x + to.x) / 2;
    pen.strokeStyle = world.state === "failed" ? paint.failed : paint.unknown;
    pen.lineWidth = rem * (0.08 + 0.35 * Math.sqrt(world.chance));
    pen.beginPath(); pen.moveTo(from.x, from.y); pen.bezierCurveTo(half, from.y, half, to.y, to.x, to.y); pen.stroke();
    pen.fillStyle = paint.text; pen.textAlign = "right";
    pen.fillText(world.answer, to.x - to.r - 0.6 * rem, to.y - 0.7 * rem);
    pen.textAlign = "left";
    if (world.state !== "split") pen.fillText([`${Number((world.chance * 100).toPrecision(3))}%`, this.nameOf(world.server)].filter(Boolean).join(" on "), to.x + to.r + 0.8 * rem, to.y + 0.35 * rem);
  }
}

/** The mark of one world. A failed one also has a cross, so colour is not its only sign. An empty
 *  ring is a future that is not known: not run yet, or without a clear verdict. */
export function mark(pen, state, { x, y, r }, paint, field) {
  const size = state === "failed" && field ? Math.max(r * 1.4, 4) : r;
  pen.beginPath(); pen.arc(x, y, size, 0, 2 * Math.PI);
  if (state === "planned" || !["passed", "failed", "running", "split"].includes(state)) {
    pen.strokeStyle = paint.unknown; pen.lineWidth = Math.max(1, r / 4); pen.stroke();
    return;
  }
  pen.fillStyle = state === "split" ? paint.text : paint[state]; pen.fill();
  if (state !== "failed") return;
  const arm = size * 0.42;
  pen.strokeStyle = paint.back; pen.lineWidth = Math.max(1.2, size * 0.24);
  pen.beginPath(); pen.moveTo(x - arm, y - arm); pen.lineTo(x + arm, y + arm); pen.moveTo(x + arm, y - arm); pen.lineTo(x - arm, y + arm); pen.stroke();
}

/** The name of the world nearest to a point of the picture, or null when none is within `within` pixels. */
export function nearest(picture, x, y, within) {
  let found = null, best = within;
  for (const [name, at] of picture.places) {
    const far = Math.hypot(at.x - x, at.y - y) - at.r;
    if (far < best) { best = far; found = name; }
  }
  return found;
}
