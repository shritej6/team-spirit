// The steps of an upgrade as a row of squares, in the order in which it takes them. Each copy colours the
// square of the step before which it was killed. Below it are the parts of the work.
import { told } from "/story.js";

const node = (kind, text, name = "") => Object.assign(document.createElement(kind), { textContent: text, className: name });

/** The parts of the upgrade as {name, from, to}, from the steps' own names. While our tool holds a process
 *  of nginx, that process is the part. A part with a step that is not known yet is left out, and the first and the last part wait for all. */
export function parts(names, count) {
  const found = [];
  for (const [step, name] of names) {
    const who = name.match(/^take hold of (.*)$/)?.[1];
    const end = who && [...names].find(([, other]) => other === `let go of ${who}`)?.[0];
    if (end) found.push({ name: who === "master" ? "nginx's main process" : `nginx ${who}`, from: step, to: end });
  }
  found.sort((a, b) => a.from - b.from);
  if (!found.length || names.size < count) return found;
  return [{ name: "copy our files", from: 1, to: found[0].from - 1 }, ...found, { name: "switch on", from: found.at(-1).to + 1, to: count }]
    .filter(({ from, to }) => from <= to);
}

/** Draws the row into `box`, and below each part how many of its copies failed. `worlds` are those to show now, and `all` are those that the page knows. */
export function drawSteps(box, worlds, all, count, chosen) {
  const states = new Map(), names = new Map();
  for (const world of all) { const { step, name } = told(world.note) ?? {}; if (step) names.set(step, name); }
  for (const world of worlds) { const step = Number(world.answer); if (step) states.set(step, world); }
  const row = node("div", "", "squares"), under = node("div", "", "parts");
  for (const one of [row, under]) one.style.gridTemplateColumns = `repeat(${count}, minmax(0, 1fr))`;
  for (let step = 1; step <= count; step++) {
    const world = states.get(step);
    row.append(Object.assign(node("i", "", `${world?.state ?? "planned"}${world && world.name === chosen ? " chosen" : ""}`), { title: `Step ${step}${names.has(step) ? `: ${names.get(step)}` : ""}` }));
  }
  for (const { name, from, to } of parts(names, count)) {
    const part = node("span", name, to === count ? "last" : ""), failed = [...states].filter(([step, { state }]) => step >= from && step <= to && state === "failed").length;
    if (failed) part.append(" ", node("b", `${failed} failed`));
    part.style.gridColumn = `${from} / ${to + 1}`; under.append(part);
  }
  box.replaceChildren(node("p", `The ${count} steps of the upgrade, in order. In each copy the upgrade is killed before one of them, and in one copy never.`), row, under);
}
