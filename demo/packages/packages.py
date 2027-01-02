"""One instant of Ubuntu's own package update, and its fates.

Runs on the host. apt updates libc, OpenSSL and nginx on a running nginx with customers.
It is held at a step, and the machine is saved there, memory and disk of one instant:
  kill    with its memory: apt and all that it started are killed
  power   from a copy of the point's disk alone: only what was on the disk is there
  end     with its memory: the update goes on to its end
This is done as soon as the step is reached. The first two are done again after it was
held for 8 s: by then Linux has put a part of the writes on the disk.

usage: packages.py FOLDER BASE HOW MOST [PART OF] [PARALLEL]
BASE is a machine in which `guest.py wait` is ready. MOST is how many steps of HOW are
held, over all parts. Writes one line for each machine to FOLDER/HOW-PART.jsonl.
"""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "power")]
import judge  # noqa: E402
import points  # noqa: E402
import power  # noqa: E402

AGES = (0, 8)                             # seconds that the step is held before a save
FATES = {0: ("kill", "power", "end"), 8: ("kill", "power")}
SOON, LONG = 240, 400                     # seconds for one answer, and for all that the owner does


class Update:
    """What is the same for every machine of one run: the base, the kind of update, and the
    versions from before it and after it."""

    def __init__(self, cluster, base, how, ready):
        self.cluster, self.base, self.how = cluster, base, how
        self.boot, self.old, self.newest = ready["boot"], ready["before"]["versions"], ready["newest"]
        if how.startswith("module"):
            # apt updates nginx with its module, and leaves libc and OpenSSL as they are.
            nginx = {name: told for name, told in ready["newest"].items() if name.startswith("nginx")}
            self.newest = {**self.old, **nginx, **ready["module"]}

    def look(self, fate, facts):
        """Judges the facts of one machine, and adds the notes. Returns (passed, words, facts)."""
        wrong = judge.wrong(fate, self.how, facts, self.boot, self.newest)
        facts["notes"] = judge.notes(facts, self.old, self.newest)
        facts["looks_healthy_and_will_not_start"] = judge.healthy_but_not(fate, facts)
        return not wrong, "; ".join(wrong) or "nothing is lost", facts

    def with_memory(self, point, fate, world):
        """A copy of the point that goes on with its memory: fate `kill` or `end`."""
        machine = self.cluster.fork(point, world, False)
        try:
            power.answers(machine)
            power.put(machine, "fate", fate)
            facts = power.note(machine, "result")[0]
        finally:
            self.cluster.remove(machine)
        return self.look(fate, facts)

    def without(self, point, world):
        """A machine from the point's disk alone: fate `power`."""
        machine = self.cluster.boot(point, world)
        try:
            return self.look("power", self.owner(machine))
        finally:
            self.cluster.remove(machine)

    def owner(self, machine):
        """Runs owner.py in a machine that came up from a disk. Returns its facts."""
        power.answers(machine)
        return json.loads(power.inside(machine, "python3", "-B", "/opt/packages/owner.py", self.how, patience=LONG))

    def fate(self, point, fate, world):
        return self.without(point, world) if fate == "power" else self.with_memory(point, fate, world)

    def to_its_end(self, world, then=lambda machine: None):
        """One update that nobody holds: its steps, or what `then` finds in the machine.
        Raises Broken if the update fails, because then a stop proves nothing."""
        machine = self.cluster.fork(self.base, world, False)
        try:
            power.answers(machine)
            power.put(machine, "order", {"how": self.how, "number": 0, "only_steps": True})
            said = power.note(machine, "result")[0]
            if said["ended"]:
                raise power.Broken(f"the update ended with {said['ended']}: {said['said']}")
            return then(machine) or said
        finally:
            self.cluster.remove(machine)


def clean_restart(update, world):
    """The control: the update ends, and the machine is stopped and started."""
    def restarted(machine):
        power.inside(machine, "sync")
        power.vx("machine", "stop", machine, "--wait")
        power.vx("machine", "start", machine, "--wait")
        return update.owner(machine)
    return update.look("restart", update.to_its_end(world, restarted))


def control(update):
    """The row of the control, which has step number 0."""
    return {"how": update.how, "number": 0, "step": "after its end", "time": 1, "age": 0, "fate": "restart",
            **power.verdict("clean restart", lambda world: clean_restart(update, world))}


def one_step(update, number, step, pool):
    """Every row of one step: each age, and each fate of it."""
    name, troubles = f"{update.how} {number}", []
    row = {"how": update.how, "number": number, "step": step[0], "time": step[1]}
    for tried in range(1, power.TRIES + 1):
        try:
            saves, _ = power.held(update.cluster, update.base, update.how, number, f"{name}, try {tried}")
            break
        except (power.ClusterError, power.Broken, power.subprocess.TimeoutExpired) as error:
            troubles.append(str(error)[-600:])
    else:
        return [{**row, "age": age, "fate": fate, "state": "unknown", "words": troubles[-1], "troubles": troubles}
                for age in AGES for fate in FATES[age]]
    rows = []
    for save in saves:
        point, place = save.pop("point"), f"{name} at {save['age']}"
        said = [(fate, pool.submit(power.verdict, f"{place}, {fate}", lambda world, fate=fate: update.fate(point, fate, world)))
                for fate in FATES[save["age"]]]
        rows += [{**row, **save, "fate": fate, "held_again": troubles, **one.result()} for fate, one in said]
        if not power.forgotten(update.cluster, point):
            for one in rows[-len(said):]:
                one["left_over"] = point
    return rows


def prepare(cluster, base, how, most):
    """Learns the steps from one whole update, and puts the chosen ones in the base."""
    begun = time.monotonic()
    first = cluster.capture(base, "first")
    update = Update(cluster, first, how, power.note(base, "ready")[0])
    names = update.to_its_end("count")["names"]
    print(how, f"{len(names)} steps, counted after {time.monotonic() - begun:.0f} s", flush=True)
    chosen = points.chosen(names, int(most))
    power.put(base, "points", chosen)
    update.base = cluster.capture(base, "base")
    return update, names, chosen


def main(folder, base, how, most, part="1", of="1", parallel="8"):
    """Tries the steps of one part. `holders` bring copies to their steps, and `pool` runs the
    fates. They are two pools, so that a step that waits for its fates never blocks them."""
    power.AGES, power.SOON = AGES, SOON
    cluster, lock, left = power.Machines(f"packages-{how}-{part}"), threading.Lock(), set()
    try:
        update, names, chosen = prepare(cluster, base, how, most)
        (Path(folder) / f"{how}-{part}.steps").write_text(json.dumps({"all": names, "chosen": chosen}) + "\n")
        mine = [number for number in range(1, len(chosen) + 1) if number % int(of) == int(part) - 1]
        with open(Path(folder) / f"{how}-{part}.jsonl", "w", encoding="utf-8") as file, \
                ThreadPoolExecutor(int(parallel)) as pool, ThreadPoolExecutor(max(1, int(parallel) // 2)) as holders:
            def work(number):
                rows = one_step(update, number, chosen[number - 1], pool) if number else [control(update)]
                with lock:
                    left.update(row["left_over"] for row in rows if "left_over" in row)
                    file.writelines(json.dumps(row) + "\n" for row in rows)
                    file.flush()
                print(how, number, *(f"{row['age']}s:{row['fate']}:{row['state']}:{row.get('seconds')}" for row in rows), flush=True)
                for row in rows:
                    if row["state"] != "passed":
                        print("  ", row["age"], row["fate"], row["words"][-400:], flush=True)
            controls = [0] if part == "1" and how in judge.REAL else []
            list(holders.map(work, controls + mine))
    finally:
        cluster.clear()
    if left:
        sys.exit(f"FAIL: every verdict is kept, but these points could not be removed after their step: {', '.join(sorted(left))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
