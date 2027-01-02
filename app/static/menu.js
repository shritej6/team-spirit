// The entries of the lists: recorded runs, and missions to start.

/** The name of a run in the list. Its time is there only when another run has the same title: a visitor
 *  would take the times of two versions for their order. The date of a run is at the bottom of the page. */
export const label = (run, runs) => (runs.filter(({ title }) => title === run.title).length === 1 ? run.title
  : `${run.title}, ${new Date(run.began * 1000).toLocaleTimeString("en", { timeStyle: "short" })}`);

/** The groups of a list: the missions of the main story, and the others. */
export function grouped(things, option, main = (thing) => thing.main) {
  return [["The main story", things.filter(main)], ["More examples of the same engine", things.filter((thing) => !main(thing))]]
    .filter(([, some]) => some.length).map(([label, some]) => {
      const group = Object.assign(document.createElement("optgroup"), { label });
      group.append(...some.map(option)); return group;
    });
}
