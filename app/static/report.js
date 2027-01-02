// The window with the report of one failed future, which app/incident.py makes. Each statement says how
// well it is known.

const node = (kind, text, name = "") => Object.assign(document.createElement(kind), { textContent: text, className: name });
const TITLES = { work: "The work", expected: "What should happen", observed: "What happened", killed_before: "Killed before",
  last_step_done: "Last step done", process_state: "The processes", second_try: "The second try", cause: "Cause", not_known: "Not known" };
const MEANS = { observed: "In the records", calculated: "Worked out from the records", suspected: "Suspected, not proven", "confirmed cause": "Confirmed cause" };

/** The records and the command line say "future" for a copy and what happened in it. The page says copy. */
export const asCopy = (text) => text.replace(/futures/g, "copies").replace(/Futures/g, "Copies").replace(/future/g, "copy").replace(/Future/g, "Copy");

/** What to show, as [title, statements]. Parts that say nothing are left out. */
export function parts(report) {
  const found = Object.entries(TITLES).map(([name, title]) => [title, [report[name] ?? []].flat()]);
  const more = [["The nearest copy that passed", report.nearest_passed?.said], ["The same copy after the fix", report.fixed_version?.said]];
  found.splice(-2, 0, ...more.map(([title, said]) => [title, [said ?? []].flat()]));
  return found.filter(([, said]) => said.length);
}

/** `get` asks the app for a report, by the run and the world. */
export class Report {
  constructor(get) {
    Object.assign(this, { get, box: document.getElementById("report") });
    document.getElementById("shut").addEventListener("click", () => this.box.close());
  }

  async open(run, world) {
    const report = await this.get(run, world);
    document.getElementById("whole").replaceChildren(...parts(report).flatMap(([title, said]) => [node("h3", title), ...said.map(statement)]),
      node("h3", "To repeat it"), node("pre", report.repeat.command), ...report.repeat.needs.map((need) => node("p", asCopy(need.text ?? need))));
    document.getElementById("about-report").textContent = `${report.title}, copy ${report.future.replace("root:", "")}`;
    this.box.showModal();
    document.getElementById("whole").scrollTop = 0;
  }
}

function statement({ kind, text }) {
  const line = node("p", asCopy(text));
  line.append(node("span", MEANS[kind], `kind ${kind.split(" ")[0]}`));
  return line;
}
