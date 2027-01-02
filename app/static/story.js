// How a recorded run is told: when its copies appear, where the replay stops for a moment, and the
// sentence for each part. It uses only what was recorded, and never draws. A live run has no stops.
const BRANCH = 250, TREE = 1700; // ms for each of the first copies, and to look at all of them
const OPENING = 3000, FAILURE = 4000, CUT = 3500; // ms in which the picture stands still
const READ = 3000; // ms to read the sentence about the copies, before the first stop
const GROUP = 3500, SUM = 5000, MOST_GROUPS = 4; // the same for an upgrade: ms for a group of failures and for their sum
const MOST_FAILURES = 2; // stops at the first failure of a kind, for at most this many kinds

/** The note of an upgrade in parts: {step, name, came}. "killed before step 3, STEP: RESULT" or
 *  "not killed: RESULT". Null for any other note. */
export function told(note) {
  const found = note?.match(/^(?:killed before step (\d+), (.*?)|not killed): (.*)$/s);
  return found && { step: Number(found[1] ?? 0), name: found[2] ?? "", came: found[3] };
}

/** Why a future failed, in words that can follow a colon. */
export function reason({ because, means }, world) {
  const came = told(world.note)?.came ?? world.note;
  const said = because || Object.entries(means).find(([part]) => came.includes(part))?.[1] || came;
  return said ? `${said[0].toLowerCase()}${said.slice(1).replace(/\.$/, "")}.` : "it gave a wrong result.";
}

const begun = (worlds) => worlds.filter((world) => world.order !== null && world.state !== "split").sort((a, b) => a.order - b.order);

/** The failures of an upgrade by their reason, the first to begin first: {words, worlds}. */
export function groups({ about, worlds }) {
  const found = new Map();
  for (const world of begun(worlds).filter(({ state }) => state === "failed")) {
    const words = reason(about, world).replace(/, so .*$/s, ".");
    found.set(words, [...(found.get(words) ?? []), world]);
  }
  return [...found].map(([words, failed]) => ({ words, worlds: failed }));
}

/** One sentence that counts every failure of an upgrade. Reasons that differ only in a number are added up. */
export function summary(run) {
  const sums = new Map();
  for (const { words, worlds } of groups(run)) {
    const same = words.replace(/^\d+ of \d+ /, "").replace("old connections cut off", "customers were cut off").replace(/\.$/, "");
    sums.set(same, (sums.get(same) ?? 0) + worlds.length);
  }
  const all = [...sums.values()].reduce((sum, one) => sum + one, 0);
  return all ? `All ${all} failures: ${[...sums].map(([same, count]) => `in ${count}, ${same}`).join("; ")}.` : "";
}

/** The stops of an upgrade: the first copy of each group of failures, and at the end the sum of all. */
function stepStops(run) {
  const found = groups(run).slice(0, MOST_GROUPS).map(({ words, worlds: [first, ...more] }) => ({ at: first.order, lasts: GROUP, world: first.name,
    words: `${more.length ? `${more.length + 1} copies fail like this one` : "This copy failed"}, killed before step ${told(first.note)?.step}: ${words}` }));
  return found.length ? [...found, { at: begun(run.worlds).at(-1).order, lasts: SUM, world: null, words: summary(run) }] : [];
}

/** Where the replay stops, in order: {at, lasts, words, world}. `at` is the number of the last copy
 *  that has begun. `lost` is the name of the server that lost its power, and
 *  `other` that of the only other one. A run with a power cut is about the cut, so it stops only there. */
export function stops({ about, worlds }, lost, other = "another server") {
  if (about.steps && !about.cut) return stepStops({ about, worlds });
  const kinds = new Set(), found = [];
  for (const world of about.cut ? [] : begun(worlds).filter(({ state }) => state === "failed")) {
    const words = reason(about, world), kind = words.replace(/\d+/g, "");
    if (kinds.has(kind) || kinds.size === MOST_FAILURES) continue;
    kinds.add(kind);
    const { step } = told(world.note) ?? {};
    found.push({ at: world.order, lasts: FAILURE, world: world.name,
      words: `${kinds.size === 1 ? "This copy failed" : "Another way to fail"}${step ? `, killed before step ${step}` : ""}: ${words.replace(/, so .*$/s, ".")}` });
  }
  if (about.cut) {
    const again = worlds.filter((world) => world.tries > 1).length;
    found.push({ at: about.cut.order, lasts: CUT, world: null,
      words: `${lost} loses its power here.${again ? ` ${again} ${again === 1 ? "unfinished copy starts" : "unfinished copies start"} again on ${other}.` : ""}` });
  }
  return found.sort((a, b) => a.at - b.at);
}

/** What a replay shows after `passed` ms: {at, words, world, stop}, or null at its end. The `first` copies appear
 *  one by one, as a tree. The others appear evenly in `runs` ms, and the stops come on top. `words` is null when
 *  the page says its own sentence. */
export function moment(passed, { last, runs, about, stops: all, first = 0 }) {
  let left = passed - OPENING;
  if (left < 0) return { at: -1, words: `Virtax saves ${about.machine}: the white dot.`, world: null };
  const tree = first ? first * BRANCH + TREE : 0;
  if (left < tree) return { at: Math.min(first, Math.floor(left / BRANCH)) - 1, words: about.each, world: null };
  left -= tree;
  const starts = (at) => runs * (at + 1 - first) / (last + 1 - first);
  // The first copy waits alone when the first stop comes too soon to read the sentence.
  const wait = all.length ? Math.max(0, READ - tree - starts(all[0].at)) : 0;
  if (left < starts(first) + wait) return { at: left < starts(first) ? first - 1 : first, words: about.each, world: null };
  left -= wait;
  let words = about.each;
  for (const stop of all) {
    if (left < starts(stop.at)) break;
    if (left < starts(stop.at) + stop.lasts) return { at: stop.at, words: stop.words, world: stop.world, stop };
    left -= stop.lasts; words = null;
  }
  return left >= runs ? null : { at: Math.min(last, first + Math.floor(left / runs * (last + 1 - first)) - 1), words, world: null };
}
