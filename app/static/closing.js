// The range of the chance of failure: how it becomes narrower with each result, its graph, and
// the words for it. Nothing here asks the app.
const SVG = "http://www.w3.org/2000/svg";
const ENDED = new Set(["passed", "failed"]);

/** The [lowest, highest] possible rate after each result, in the order in which the copies began. The
 *  lowest is the chance of all that failed. The highest is 1 less the chance of all that passed. */
export function closing(worlds) {
  let failed = 0, passed = 0;
  const steps = [[0, 1]];
  for (const world of worlds.filter((some) => ENDED.has(some.state)).sort((a, b) => a.order - b.order)) {
    if (world.state === "failed") failed += world.chance; else passed += world.chance;
    steps.push([failed, Math.max(failed, 1 - passed)]);
  }
  return steps;
}

const plain = (value) => value.toLocaleString("en", { maximumFractionDigits: 14 });

/** One number in percent, with three digits. */
export const percent = (value) => `${plain(Number((value * 100).toPrecision(3)))}%`;

/** What the independent checker said. A run that just ended has no answer yet, which is not a bad answer. */
export function checkerSays({ active, checked, about }) {
  if (active) return "after the run";
  if (checked) return "agrees";
  return about.failed_to_run === undefined ? "no answer yet" : "did not agree or run";
}

/** Both ends of a range in percent. The low end is rounded down and the high end up, so that the range
 *  on the screen always holds the true one. */
export function ends(low, high) {
  const round = (value, way) => {
    if (value <= 0) return "0%";
    // Two digits of the width of the range, or of the value when that is smaller.
    const step = 10 ** (Math.floor(Math.log10(Math.min(value, high - low || value) * 100)) - 1);
    return `${plain(Number((way(value * 100 / step) * step).toPrecision(12)))}%`;
  };
  return [round(low, Math.floor), round(high, Math.ceil)];
}

/** One SVG element. */
const make = (kind, attributes, text) => {
  const node = document.createElementNS(SVG, kind);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text) node.textContent = text;
  return node;
};

/** Draws both ends of the range after each result. The height is a logarithm, because a rate can be very
 *  small: 100% is at the top, and all at or below 10 ** floor is at the bottom. `exact` is the rate that
 *  the theory gives, drawn as a broken line, or 0. */
export function drawClosing(svg, steps, exact, rem) {
  const width = svg.clientWidth, height = svg.clientHeight - 1.6 * rem, left = 4.75 * rem;
  const [low, high] = steps.at(-1);
  const least = Math.min(...[low, high, exact].filter((value) => value > 0), 0.1);
  const floor = Math.max(-9, Math.floor(Math.log10(least)) - (low > 0 ? 0 : 1));
  const x = (index) => left + (width - left) * index / Math.max(1, steps.length - 1);
  const y = (value) => (value <= 10 ** floor ? height : height * Math.log10(value) / floor);
  const line = (end) => steps.map((step, index) => `${x(index).toFixed(1)},${y(step[end]).toFixed(1)}`);
  const parts = [];
  for (let power = 0; power >= floor; power -= Math.ceil(-floor / 4)) {
    parts.push(make("line", { x1: left, x2: width, y1: y(10 ** power), y2: y(10 ** power), stroke: "var(--line)" }),
      make("text", { x: left - 0.6 * rem, y: y(10 ** power) + 0.3 * rem, "text-anchor": "end" }, percent(10 ** power)));
  }
  parts.push(make("polygon", { points: [...line(1), ...line(0).reverse()].join(" "), fill: "var(--unknown)" }),
    make("polyline", { points: line(1).join(" "), fill: "none", stroke: "var(--text)", "stroke-width": rem / 8 }),
    make("polyline", { points: line(0).join(" "), fill: "none", stroke: "var(--failed)", "stroke-width": rem / 8 }));
  if (exact > 0) parts.push(make("line", { x1: left, x2: width, y1: y(exact), y2: y(exact), stroke: "var(--running)", "stroke-width": rem / 8, "stroke-dasharray": `${rem / 2} ${rem / 3}` }));
  parts.push(make("text", { x: left, y: height + 1.4 * rem }, "start"),
    make("text", { x: width, y: height + 1.4 * rem, "text-anchor": "end" }, `${(steps.length - 1).toLocaleString("en")} results`));
  svg.setAttribute("aria-label", `After ${steps.length - 1} results the chance of failure is from ${ends(low, high).join(" to ")}`);
  svg.replaceChildren(...parts);
}

/** How many futures failed. It says "so far" while more can come, and names those without a result. */
export function failedWords(failed, open, going) {
  const many = `${failed.toLocaleString("en")} ${failed === 1 ? "copy" : "copies"} failed`;
  if (going) return `${failed ? many : "None failed"} so far.`;
  const rest = open ? ` ${open.toLocaleString("en")} ${open === 1 ? "has" : "have"} no result.` : "";
  return `${failed ? many : "None failed"}.${rest}`;
}
