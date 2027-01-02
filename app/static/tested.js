// The window "What is this?". Its text is in index.html. This adds the other tests of the project, which app/tested.py reads from the published results.

const node = (kind, text) => Object.assign(document.createElement(kind), { textContent: text });

/** The tests by group, as [group, tests], in the order in which they came. */
export function groups(tests) {
  const found = new Map();
  for (const test of tests) found.set(test.group, [...(found.get(test.group) ?? []), test]);
  return [...found];
}

/** `get` asks the app for the tests. `watch` shows a recorded run from its beginning. */
export class Tested {
  constructor(get, watch) {
    Object.assign(this, { get, box: document.getElementById("tested") });
    document.getElementById("done").addEventListener("click", () => this.box.close());
    this.tour = document.getElementById("tour");
    document.getElementById("first").addEventListener("click", () => { this.box.close(); watch(this.first); });
  }

  /** `runs` are the names of the runs that the page has. Without the first run of the tour there is no tour. */
  async open(runs) {
    this.first = runs.find((name) => name.startsWith(`${this.tour.dataset.run}-`));
    this.tour.hidden = !this.first;
    document.getElementById("others").replaceChildren(
      node("h3", "What else we tested"),
      node("p", "These tests ran on 31 December 2026 and 1 January 2027, and have no picture on this page. Almost all ran on GitHub's free runners, where machines run inside another virtual machine."),
      ...groups(await this.get()).flatMap(([group, tests]) => [node("h3", group), ...tests.flatMap(shown)]));
    this.box.showModal();
    document.getElementById("each").scrollTop = 0;
  }
}

function shown({ asked, found, link }) {
  const line = node("p", `${found} `);
  line.append(Object.assign(node("a", "Details"), { href: link }));
  return [node("h4", asked), line];
}
