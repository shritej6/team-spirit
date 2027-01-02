// The page itself: reads a run from the app, and draws every part of the screen from it.
// A run is one exploration of a mission, and a world is one future of it: a copy of the
// machine with the random answers that it got. The exported page (app/export.py) holds its
// runs inside, so there the same code asks no server.
import { checkerSays, closing, drawClosing, ends, failedWords, percent } from "/closing.js";
import { Comparison } from "/compare.js";
import { MANY, Picture, colours, layout, mark, nearest } from "/draw.js";
import { Report } from "/report.js";
import { Terminal } from "/terminal.js";
import { Tested } from "/tested.js";

const $ = (id) => document.getElementById(id);
const canvas = $("canvas"), picture = new Picture(canvas);
const key = document.querySelector("meta[name=key]").content;
// The states of a world in the ledger, in the words of the page.
const WORDS = { passed: "This future passed", failed: "This future failed", running: "Running now", planned: "Not known yet",
  split: "The running machine", silent: "No answer, so not known", unstable: "Two answers, so not known" };
const LEGEND = { split: "The running machine", passed: "A future that passed", failed: "A future that failed", running: "Running now", planned: "Not known yet" };
// What the page shows now. `chosen` is the name of a world. `replay` is null, or the number of
// the last copy that has begun at this moment of a replay. `health` is the health of each
// server by name, `view` is the last layout, and `seats` is the place of each copy in it.
const state = { run: null, chosen: null, replay: null, canStart: false, second: null, health: new Map(), view: null, seats: new Map() };

/** Reads the runs that an exported page holds: what the app would have answered, by path. */
async function unpack(packed) {
  const bytes = Uint8Array.from(atob(packed), (letter) => letter.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
}
const recorded = $("recorded") && await unpack($("recorded").textContent);

/** The app's JSON answer, or an error with the text that the app gave. */
const get = async (path, options) => {
  if (recorded) return recorded[path];
  const reply = await fetch(path, options);
  const value = await reply.json();
  if (!reply.ok) throw new Error(value.error);
  return value;
};
/** A request that changes something. The app accepts it only with the key of this page. */
const post = (path, value = {}) => get(path, { method: "POST", headers: { "X-Key": key }, body: JSON.stringify(value) });
const terminal = new Terminal((asked) => post("/api/inside", asked));
const comparison = new Comparison((name) => get(`/api/compare/${encodeURIComponent(name)}`));
const reportOf = (run, world) => `/api/report/${encodeURIComponent(run)}/${encodeURIComponent(world)}`;
const report = new Report((run, world) => get(reportOf(run, world)));
const tested = new Tested(() => get("/api/tests"), watch);
const node = (kind, text, name = "") => Object.assign(document.createElement(kind), { textContent: text, className: name });
const count = (value) => value.toLocaleString("en");
const remOf = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
const ended = (world) => world.state === "passed" || world.state === "failed";
/** The number of an exact fraction such as "1/8". */
const valueOf = (fraction) => { const [a, b = 1] = fraction.split("/").map(Number); return a / b; };

/** The worlds to show: those of the run, or those that had begun at this moment of a replay. */
function shown() {
  const lost = cut()?.server;
  // A copy on the server that lost its power has stopped, also when the ledger does not say so yet.
  const worlds = (state.run?.worlds ?? []).map((world) => (lost && world.state === "running" && world.server === lost ? { ...world, state: "silent" } : world));
  // The ledger lists some copies before they start. In a large run they are left out until then.
  if (state.replay === null) return worlds.length > MANY ? worlds.filter((world) => world.order !== null || world.state === "split") : worlds;
  return worlds.filter((world) => world.state === "split" || (world.order ?? Infinity) <= state.replay);
}

/** Draws every part of the screen from `state`. */
function render() {
  if (!canvas.clientWidth) return; // hidden: the ResizeObserver below draws it once it has a size
  const { run } = state, worlds = shown(), rem = remOf();
  $("empty").textContent = worlds.length ? "" : emptyWords();
  $("rate").hidden = !run?.worlds;
  state.view = layout(worlds, { width: canvas.clientWidth, height: canvas.clientHeight, rem, servers: run?.servers ?? [],
    most: run?.active ? run.about.most : (run?.worlds ?? []).filter((world) => world.state !== "split").length }, state.seats);
  picture.show(worlds, state.view, state.chosen, rem, serverName);
  renderHead(); renderStory(worlds); renderSides(worlds); renderRate(worlds, rem); renderRelease(); renderFuture(); renderFacts(worlds); renderCut();
}

/** Lets the picture begin anew, for another run or a replay. */
const forget = () => { picture.forget(); state.seats.clear(); };

function emptyWords() {
  if (state.run?.active) return "The machine is starting. Its futures appear here.";
  return state.canStart ? "Choose a mission and press Start." : "No recorded run was found.";
}

function renderHead() {
  const about = state.run?.about, live = state.run?.active;
  $("mode").textContent = !state.run ? "" : live ? "Live now" : "Recorded run";
  $("mode").className = live ? "live" : "";
  $("title").textContent = about?.title ?? "Mission Control";
  $("about").textContent = about?.question ?? "Try a risky change on copies of a running machine, and see which of them fail.";
}

/** For a chance below 1%, also "1 in N", with N rounded to two digits. */
const rare = (value) => (value > 0 && value < 0.01 ? `, 1 in ${count(Number((1 / value).toPrecision(2)))}` : "");
const some = (number, thing) => `${count(number)} ${thing}${number === 1 ? "" : "s"}`;

/** The power cut of this run, or null while it has not happened yet. `order` is how many machines had started. */
function cut() {
  const found = state.run?.about.cut;
  return found && (state.replay === null || state.replay >= found.order) ? found : null;
}

/** What the power cut did. "No result is missing" needs a verdict for every future that the run was to have. */
function cutWords(worlds) {
  const lost = cut();
  if (!lost) return "";
  const again = worlds.filter((world) => world.tries > 1).length, { active, about } = state.run;
  const all = !active && state.replay === null && worlds.filter(ended).length >= Math.min(about.most, about.worlds);
  return ` ${serverName(lost.server)} lost its power halfway${again ? `, and ${some(again, "future")} started again` : ""}.`
    + (all ? " No result is missing." : "");
}

/** The button that cuts the power. Only in a live run, once, and when a copy has begun. */
function renderCut() {
  const { run, second } = state, begun = run?.worlds?.some((world) => world.order !== null);
  $("cut").hidden = !(run?.active && second && begun && !run.about.cut && run.servers.includes(second));
  if (!$("cut").hidden) $("cut").textContent = `Cut the power of ${serverName(second)}`;
}

/** The sentence above the picture: what happened in this run. */
function renderStory(worlds) {
  const futures = worlds.filter((world) => world.state !== "split" && world.order !== null);
  const failed = worlds.filter((world) => world.state === "failed").length, servers = state.run?.servers.length;
  const going = state.run?.active || state.replay !== null;
  $("story").textContent = futures.length ? `We copied 1 running machine into ${some(futures.length, "possible future")}`
    + `${servers ? ` on ${some(servers, "server")}` : ""}${state.run.about.steps ? ", and killed its upgrade at a different step in each" : ""}.${cutWords(worlds)} ${failedWords(failed, futures.length - futures.filter(ended).length, going)}` : "";
}

/** The servers are called "Server A", "Server B" and so on, in the order of their names. */
const serverName = (server) => server && `Server ${String.fromCharCode(65 + state.run.servers.indexOf(server))}`;

/** The name of each server over its half of the picture, and how many futures ran there. */
function renderSides(worlds) {
  const servers = state.run?.servers ?? [];
  $("sides").className = state.view.field ? "" : "together";
  $("sides").replaceChildren(...servers.map((server) => {
    const on = worlds.filter((world) => world.server === server).length;
    const health = state.run.active ? state.health.get(server) ?? "alive" : "alive";
    const how = cut()?.server === server ? "lost its power" : health === "alive" ? "" : `is ${health}`;
    const box = node("div", "", how ? "lost" : "");
    box.append(node("b", `${serverName(server)} ${how}`), node("span", `${count(on)} futures ran here (${server})`));
    return box;
  }));
}

/** The range of the chance of failure, and the graph of how it became narrower. */
function renderRate(worlds, rem) {
  if (!state.run?.worlds) return;
  const steps = closing(worlds), { about, exact } = state.run;
  $("measure").textContent = about.steps ? "Futures that failed" : "Chance of failure";
  $("closing").toggleAttribute("hidden", about.steps);
  if (about.steps) return renderSteps(worlds, about);
  let [low, high] = steps.at(-1);
  // The app adds exact fractions. The sums of a replay are made here, from rounded numbers.
  if (state.replay === null) { low = state.run.failed; high = low + state.run.unknown; }
  const settled = state.replay === null ? exact.unknown === "0" : high - low < 1e-12;
  const [least, most] = ends(low, high);
  $("range").className = settled ? "settled" : least.length + most.length > 12 ? "long" : "";
  const words = settled ? [document.createTextNode(percent(low)), node("small", " exactly")]
    : [document.createTextNode(least), node("small", " to "), document.createTextNode(most)];
  $("range").replaceChildren(...words);
  drawClosing($("closing"), steps, about.exact ? valueOf(about.exact) : 0, rem);
  $("exact").textContent = about.exact ? `The right answer, known from theory: ${percent(valueOf(about.exact))}${rare(valueOf(about.exact))}` : "";
  $("meaning").textContent = `${settled ? "Every future has a result, so this is exact, not an estimate."
    : "The true chance is always inside this range. Each new result makes it narrower."} ${about.caution ?? ""}`.trim();
}

/** A mission that is killed at each step. Every step has the same share, so the page shows a count
 *  and no chance of failure. */
function renderSteps(worlds, { most }) {
  const failed = worlds.filter((world) => world.state === "failed").length;
  $("range").className = "settled";
  $("range").replaceChildren(document.createTextNode(count(failed)), node("small", ` of ${count(worlds.filter(ended).length)}`));
  $("exact").textContent = "";
  $("meaning").textContent = `The upgrade has ${count(most - 1)} steps. We kill it before each one, and once not at all. `
    + "This counts steps. It is not how often an upgrade is killed in real life.";
}

// Plain words for checks that were not done, and the sentence for each release decision.
const CHECKS = { repeated: "to repeat it without Virtax", chances: "the chance of each future" };
const DECIDED = { PASS: ({ passed }) => `Yes: all ${count(passed)} futures passed.`,
  BLOCK: ({ failed, passed }) => `No: ${count(failed)} of ${count(failed + passed)} futures failed, and none may.`,
  REVIEW: () => "Not clear: a person must look at the evidence." };

/** May this version be released? Shows the decision about the run on GitHub, if there is one, and then
 *  also what this run says alone. Not shown during a replay or a live run. */
function renderRelease() {
  const { own, reference } = state.run?.release ?? {}, made = reference ?? own;
  $("release").hidden = !made || state.replay !== null || state.run.active;
  if (!made) return;
  $("decision").textContent = $("decision").className = made.decision;
  $("reason").textContent = made.futures ? DECIDED[made.decision](made.futures) : sentence(made.reasons[0]);
  const from = reference ? Object.assign(node("a", "a second run of this test, on GitHub"), { href: made.link }) : "this run";
  $("basis").replaceChildren("Decided from ", from, `. Checks of its evidence: ${made.done.length} passed`
    + `${made.not_done.length ? `, ${made.not_done.length} not done (${made.not_done.map((name) => CHECKS[name] ?? name).join(", ")})` : ""}.`);
  $("alone").hidden = !reference && own.decision !== "REVIEW";
  $("alone").replaceChildren(...(reference ? ["This run alone: ", node("b", own.decision), `. ${sentence(own.reasons[0])}`] : [sentence(own.reasons[0])]));
}

/** The facts at the bottom of the page. */
function renderFacts(worlds) {
  const { run } = state;
  if (!run?.worlds) return $("facts").replaceChildren();
  const { about, active, now } = run;
  const facts = [[active ? "Live" : "Recorded run", active ? "now" : new Date(about.began * 1000).toLocaleString("en", { dateStyle: "long", timeStyle: "short" })],
    ["Futures with a result", count(worlds.filter(ended).length)],
    ["Time with set-up", `${((about.ended ?? now) - about.began).toFixed(0)} s`],
    ["Independent checker", checkerSays(run)]];
  if (state.replay !== null) facts.unshift(["Replay", "not at the real speed"]);
  $("facts").replaceChildren(...facts.map(([name, value]) => {
    const pair = node("div", ""); pair.append(node("dt", name), node("dd", value)); return pair;
  }));
}

/** The chosen future: its verdict, each thing that happened on the way to it, its chance and its machine. */
function renderFuture() {
  const { run, chosen } = state, box = $("future");
  const world = run?.worlds?.find((some) => some.name === chosen);
  $("enter").hidden = !world?.kept && !world?.seen;
  $("full").hidden = world?.state !== "failed" || run.active || Boolean(recorded && !recorded[reportOf(run.name, world.name)]);
  $("enter").textContent = world?.kept ? "Step inside this failed machine" : "See inside this failed machine";
  $("gone").hidden = world?.state !== "failed" || world.kept || world.seen || !run.worlds.some((some) => some.kept);
  if (run?.output) return box.replaceChildren(node("h2", "The run did not finish", "failed"), node("pre", run.output));
  if (!world) return box.replaceChildren(...(run?.worlds ? [node("p", "Click a dot to see what happened in that future.")] : []));
  const byName = new Map(run.worlds.map((some) => [some.name, some]));
  const steps = []; // from the beginning to this world
  for (let at = world; at?.parent != null; at = byName.get(at.parent)) steps.unshift(at);
  const list = node("ol", "");
  const { events, because } = run.about, happened = steps.filter((step) => !eventOf(step, byName) || step.answer !== "none");
  if (steps.length && !happened.length) list.append(node("li", "Nothing went wrong on the way."));
  for (const step of happened) {
    const item = node("li", events[eventOf(step, byName)] ?? `${question(byName.get(step.parent)?.asked)} ${answer(step.answer)}`);
    item.append(node("br"), node("span", `A chance of ${odds(step.p)}`)); list.append(item);
  }
  if (run.about.steps && world.note) return renderStep(world);
  const why = world.state === "failed" && (because || sentence(world.note));
  if (world.note && why !== sentence(world.note)) list.append(node("li", `The program reported: ${world.note}`));
  box.replaceChildren(node("h2", WORDS[world.state] ?? world.state, world.state === "failed" ? "failed" : ""), ...(why ? [node("p", why, "why")] : []), list,
    node("p", `Chance of this whole future: ${percent(world.chance)}`),
    ...(world.machine ? [node("p", `Machine ${world.machine}${world.server ? ` on ${serverName(world.server)}` : ""}`)] : []),
    ...(world.tries > 1 ? [node("p", `Started ${world.tries} times`)] : []));
}

/** A note of a program as a sentence. */
const sentence = (text) => text && `${text[0].toUpperCase()}${text.slice(1)}.`;

/** A future of the upgrade. Its note is "killed before step 3, STEP: RESULT" or "not killed: RESULT". */
function renderStep(world) {
  const [, when, came] = world.note.match(/^(.*?): (.*)$/s) ?? [null, "", world.note];
  const plain = Object.entries(state.run.about.means).find(([part]) => came.includes(part))?.[1];
  $("future").replaceChildren(node("h2", WORDS[world.state] ?? world.state, world.state === "failed" ? "failed" : ""),
    node("p", plain ?? sentence(came), "why"), node("p", `The upgrade was ${when}.`),
    ...(world.machine ? [node("p", `Machine ${world.machine}${world.server ? ` on ${serverName(world.server)}` : ""}`)] : []),
    ...(world.tries > 1 ? [node("p", `Started ${world.tries} times`)] : []));
}

/** The model of the one error that this step asked about, if the mission has words for it. */
function eventOf(step, byName) {
  const { model } = JSON.parse(byName.get(step.parent)?.asked ?? "{}");
  return state.run.about.events[model] && model;
}

/** The words before an answer, by the kind of the random question. */
function question(asked) {
  const { kind } = asked ? JSON.parse(asked) : {};
  return kind === "draw" ? state.run.about.draw : kind === "measure" ? "A qubit is measured as" : "Answer:";
}
/** "1/4" stays as it is, and "8.37e-07" becomes "about 1 in 1,200,000". */
const odds = (p) => (p.includes("e-") ? `about 1 in ${count(Number((1 / Number(p)).toPrecision(2)))}` : p);
const answer = (text) => (text.length > 60 ? `${text.slice(0, 60)}…` : text);

/** The meaning of each mark, drawn by the same code as the picture. */
function renderLegend() {
  const scale = devicePixelRatio || 1, rem = remOf();
  $("legend").replaceChildren(...["split", "passed", "failed", "running", "planned"].map((which) => {
    const dot = document.createElement("canvas"), item = node("li", "");
    dot.width = dot.height = rem * scale; dot.setAttribute("aria-hidden", "true");
    Object.assign(dot.style, { position: "static", width: "1rem", height: "1rem", marginRight: ".5rem", verticalAlign: "-.15rem" });
    const pen = dot.getContext("2d"); pen.scale(scale, scale);
    mark(pen, which, { x: rem / 2, y: rem / 2, r: rem * 0.36 }, colours(), false);
    item.append(dot, LEGEND[which]); return item;
  }));
}

/** The failed future to show first. In this order: one whose machine still runs, one that never passed
 *  when it ran again, one whose machine was asked, the likeliest. app/export.py uses the same order. */
const likeliestFailure = (worlds = []) => worlds.filter((world) => world.state === "failed")
  .sort((a, b) => b.kept - a.kept || Boolean(a.again?.passed) - Boolean(b.again?.passed) || Boolean(b.seen) - Boolean(a.seen) || b.chance - a.chance)[0]?.name ?? null;

/** Reads a run and shows it. The same run again keeps the chosen future and the places of the copies. */
async function open(name) {
  const run = await get(`/api/runs/${encodeURIComponent(name)}`);
  const seen = (run.worlds ?? []).map((world) => world.server).filter(Boolean);
  run.servers = [...new Set([...seen, ...(run.active ? state.health.keys() : [])])].sort();
  if (state.run?.name !== run.name) { state.chosen = null; state.replay = null; forget(); terminal.at && terminal.close(); }
  if (state.run?.name !== run.name) comparison.close();
  state.run = run;
  $("versions").hidden = !run.comparable || run.active;
  // A failed future is chosen at once, so its reason is seen without a click.
  if (!run.active) state.chosen ??= likeliestFailure(run.worlds);
  $("replay").disabled = run.active || !run.worlds;
  render();
}

/** The name of a run in the list. Its time is there only when another run has the same title: a visitor
 *  would take the times of two versions for their order. The date of a run is at the bottom of the page. */
const label = (run, runs) => (runs.filter(({ title }) => title === run.title).length === 1 ? run.title
  : `${run.title}, ${new Date(run.began * 1000).toLocaleTimeString("en", { timeStyle: "short" })}`);

/** The groups of a list: the missions of the main story, and the others. */
function grouped(things, option, main = (thing) => thing.main) {
  return [["The main story", things.filter(main)], ["More examples of the same engine", things.filter((thing) => !main(thing))]]
    .filter(([, some]) => some.length).map(([label, some]) => {
      const group = Object.assign(document.createElement("optgroup"), { label });
      group.append(...some.map(option)); return group;
    });
}

/** Reads which runs and missions there are, and opens one: `choose`, or the one that is open, or the
 *  live one, or the first. */
async function list(choose) {
  const { runs, active, can_start, second, programs } = await get("/api/runs");
  state.canStart = can_start; state.second = second;
  $("start").hidden = !can_start;
  $("go").disabled = Boolean(active);
  $("record").hidden = runs.length === 0;
  $("runs").replaceChildren(...grouped(runs, (run) => new Option(label(run, runs), run.name)));
  const select = $("start").elements.program;
  if (!select.options.length) select.append(...grouped(Object.entries(programs), ([id, program]) => new Option(program.title, id), ([, program]) => program.main));
  select.onchange = () => { $("futures").hidden = programs[select.value].steps; $("start").elements.worlds.value = programs[select.value].futures; };
  if (can_start && !select.dataset.set) { select.dataset.set = "yes"; select.onchange(); }
  const name = choose ?? state.run?.name ?? active ?? runs[0]?.name;
  if (name) { $("runs").value = name; await open(name); } else render();
}

/** Whether the visitor asks the system for less motion. */
const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
let played = 0; // how many replays have begun: a newer one ends the older

/** Shows a recorded run from its beginning, its copies in the order in which they began. It takes up to
 *  14 seconds, which is not the real speed. */
function replay() {
  comparison.close();
  const most = Math.max(...state.run.worlds.map((world) => world.order ?? 0));
  const began = performance.now(), lasts = Math.min(14000, 1500 + most * 40), name = state.run.name, mine = ++played;
  state.chosen = null; forget();
  const step = (now) => {
    if (state.run.name !== name || mine !== played) return;
    const part = (now - began) / lasts, at = part >= 1 ? null : Math.floor(part * (most + 1));
    if (at !== state.replay) { state.replay = at; render(); }
    if (part < 1) return requestAnimationFrame(step);
    state.chosen = likeliestFailure(state.run.worlds); render();
  };
  state.replay = -1; render(); requestAnimationFrame(step);
}

/** Opens a run that a visitor chose. A recorded one plays at once, unless the visitor asks for less motion. */
async function watch(name) {
  try {
    $("runs").value = name; await open(name);
    if (state.run.name === name && state.run.worlds && !state.run.active && !still()) replay();
  } catch (error) { $("said").textContent = error.message; }
}

/** Reads a live run again 0.4 seconds after each answer, until it has ended. */
async function follow() {
  try {
    if (state.run?.active) { await open(state.run.name); if (!state.run.active) await list(); }
  } catch (error) { $("said").textContent = error.message; }
  setTimeout(follow, state.run?.active ? 400 : 1500);
}

/** Asks for the health of the servers 1.5 seconds after each answer, when this app can start runs. */
async function health() {
  try {
    if (state.canStart) state.health = new Map((await get("/api/servers")).map(({ name, health: how }) => [name, how]));
  } catch (error) { $("said").textContent = error.message; }
  setTimeout(health, 1500);
}

/** Arrow keys: failed futures first, then the likeliest. */
function walk(event) {
  const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
  if (!by) return;
  event.preventDefault();
  const all = shown().filter((world) => world.state !== "split")
    .sort((a, b) => (b.state === "failed") - (a.state === "failed") || b.chance - a.chance);
  const at = all.findIndex((world) => world.name === state.chosen);
  state.chosen = all[at < 0 ? 0 : (at + by + all.length) % all.length]?.name ?? null;
  render();
}

$("runs").addEventListener("change", (event) => watch(event.target.value));
$("replay").addEventListener("click", replay);
$("versions").addEventListener("click", async () => {
  try { await comparison.toggle(state.run.name, state.run.about); } catch (error) { $("said").textContent = error.message; }
});
$("tests").addEventListener("click", async () => {
  try { await tested.open([...$("runs").options].map(({ value }) => value)); } catch (error) { $("said").textContent = error.message; }
});
canvas.addEventListener("keydown", walk);
canvas.addEventListener("click", (event) => { state.chosen = nearest(state.view, event.offsetX, event.offsetY, remOf()); render(); });
$("cut").addEventListener("click", async () => {
  $("cut").disabled = true;
  try { await post("/api/cut"); } catch (error) { $("said").textContent = error.message; }
  $("cut").disabled = false;
});
$("enter").addEventListener("click", () => {
  const world = state.run.worlds.find((one) => one.name === state.chosen);
  terminal.open(state.run.name, world.name, serverName(world.server), state.run.about.look, world.kept ? null : world.seen);
});
$("full").addEventListener("click", async () => {
  try { await report.open(state.run.name, state.chosen); } catch (error) { $("said").textContent = error.message; }
});
$("start").addEventListener("submit", async (event) => {
  event.preventDefault();
  const { program, worlds, parallel } = event.target.elements;
  try {
    $("said").textContent = "";
    const { name } = await post("/api/runs", { program: program.value, worlds: Number(worlds.value), parallel: Number(parallel.value) });
    await list(name);
  } catch (error) { $("said").textContent = error.message; }
});
new ResizeObserver(() => requestAnimationFrame(() => { renderLegend(); render(); })).observe(canvas);
await list();
if (recorded && !still()) replay();
follow(); health();
