"""One instant of a change, two fates: its program is killed, or the power goes.

Runs on the host. A change on a running nginx is held at a step, and the machine is
saved there, memory and disk of one instant. From that one point start two machines:
  kill    with its memory: the change is killed, and the customers look
  power   from a copy of the point's disk alone: nginx must come up by itself
This is done for each step, and for each step at some ages: a write stays in
the machine's memory for a while before Linux puts it on the disk.

usage: power.py FOLDER BASE HOW STEPS [PART OF] [PARALLEL]
BASE is a machine in which `inside.py wait` is ready. STEPS is the file with the
steps of HOW. Writes one line for each machine to FOLDER/HOW-PART.jsonl.
"""
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import rules  # noqa: E402
from engine.cluster import Cluster, ClusterError  # noqa: E402

AGES = (0, 8, 50)                         # seconds that the step is held before a save
ONCE = ("undo",)                          # saved at the first age only
SOON, TRIES = 120, 3
NOTES = "/run/power"


class Broken(Exception):
    """A machine gave no verdict. Unknown is never passed."""


def vx(*words, patience=60):
    """Runs Virtax's command line program. Returns what it prints, or raises ClusterError."""
    done = subprocess.run(["vx", *words], capture_output=True, text=True, timeout=patience, check=False)
    if done.returncode:
        raise ClusterError(f"vx {' '.join(words[:2])}: {done.stderr.strip()[-500:]}")
    return done.stdout


class Machines(Cluster):
    """The engine's client of Virtax, and a start from a point's disk alone."""

    def boot(self, point, world):
        """As after a power cut: the same start command, and nothing of the memory."""
        name = self._name(world)
        disk = self._once("disk", "copy", self._boot_disk(point), "--name", name)["id"]
        self._ask("disk", "wait", disk)
        return json.loads(vx("machine", "create", disk, "--name", name, "--cpus", "1", "--memory", "512M",
                             "--json", "--", "sh", "/opt/power/boot.sh"))["id"]


def inside(machine, *words, patience=60):
    """Runs a command in the machine, and returns what it prints."""
    return vx("machine", "exec", machine, "--no-terminal", "--", *words, patience=patience)


def answers(machine):
    """Waits until the machine runs commands. One that was just started needs a moment."""
    until = time.monotonic() + SOON
    while True:
        try:
            return inside(machine, "true")
        except ClusterError:
            if time.monotonic() > until:
                raise
            time.sleep(0.2)


def put(machine, name, value):
    """Leaves a note for the program in the machine. The rename at the end makes the
    note appear whole: that program looks for it at any time."""
    inside(machine, "sh", "-c", 'printf %s "$1" >/run/power/put && mv /run/power/put "/run/power/$2"',
           "x", json.dumps(value), name)


def note(machine, name):
    """Waits for a note of the program in the machine. Returns the note, and the uptime of
    the machine at the time of reading. Raises Broken if that program failed or is silent."""
    look = f"cat {NOTES}/{name} 2>/dev/null && cat /proc/uptime || cat {NOTES}/broken 2>/dev/null || true"
    until = time.monotonic() + SOON
    while time.monotonic() < until:
        said = inside(machine, "sh", "-c", look)
        words, _, clock = said.strip().rpartition("\n")
        if words:
            return json.loads(words), float(clock.split()[0])
        if said.strip():
            raise Broken(json.loads(said))
        time.sleep(0.05)
    raise Broken(f"no {name} in {SOON} s")


def killed(cluster, point, world):
    """The first fate: a copy with memory, in which the change is killed at its step.
    Returns (passed, words, facts). The program in the machine gives the verdict."""
    machine = cluster.fork(point, world, False)
    try:
        answers(machine)
        put(machine, "kill", True)
        said, _ = note(machine, "result")
    finally:
        cluster.remove(machine)
    if not rules.kept_memory(said["facts"]):
        raise Broken("this copy did not keep its memory")
    return said["passed"], said["words"], said["facts"]


def power_cut(cluster, point, world, how, boot_before):
    """The second fate: a machine from the point's disk alone. after.py collects the facts
    there, and rules.py gives the verdict. Returns (passed, words, facts)."""
    machine = cluster.boot(point, world)
    try:
        answers(machine)
        facts = json.loads(inside(machine, "python3", "-B", "/opt/power/after.py", how, patience=SOON))
    finally:
        cluster.remove(machine)
    wrong = rules.wrong(facts, boot_before)
    return not wrong, "; ".join(wrong) or "back in the old state, and the upgrade works again", facts


def verdict(name, call):
    """Calls `call` until it gives a verdict, up to TRIES times, each in a new machine.
    Returns the row for the record. Without any verdict its state is "unknown"."""
    begun, troubles = time.monotonic(), []
    for tried in range(1, TRIES + 1):
        try:
            passed, words, facts = call(f"{name}, try {tried}")
            return {"state": "passed" if passed else "failed", "words": words, "facts": facts,
                    "troubles": troubles, "seconds": round(time.monotonic() - begun, 1)}
        except (ClusterError, Broken, ValueError, subprocess.TimeoutExpired) as error:
            troubles.append(str(error)[-600:])
    return {"state": "unknown", "words": troubles[-1], "facts": None, "troubles": troubles,
            "seconds": round(time.monotonic() - begun, 1)}


def ages(how):
    """The ages at which a step of this change is saved."""
    return AGES[:1] if how in ONCE else AGES


def held(cluster, base, how, number, name):
    """Brings a copy of the base to the step and saves it there at each age.
    Returns the saves, and the boot id of that machine: Linux draws a new one at each start."""
    machine, saves = cluster.fork(base, name, False), []
    try:
        answers(machine)
        put(machine, "order", {"how": how, "number": number})
        at, now = note(machine, "held")
        reached = time.monotonic() - (now - at)
        for age in ages(how):
            # `reached` is on the clock of this host: the note also tells how long ago it was.
            time.sleep(max(0, reached + age - time.monotonic()))
            before = time.monotonic() - reached
            point = cluster.capture(machine, f"{name} at {age}")
            saves.append({"age": age, "point": point,
                          "saved_between": [round(before, 2), round(time.monotonic() - reached, 2)]})
        return saves, note(machine, "ready")[0]["boot"]
    finally:
        cluster.remove(machine)


def forgotten(cluster, point):
    """Removes a point whose two verdicts are known. They count also if it stays:
    the point is named, and `main` ends with an error."""
    try:
        cluster.forget(point)
        return True
    except ClusterError as error:
        print(f"left over: point {point}: {error}", file=sys.stderr, flush=True)
        return False


def one_step(cluster, base, how, number, step):
    """Every row of one step: each age, and both fates of it."""
    name, troubles = f"{how} {number}", []
    row = {"how": how, "number": number, "step": step}
    for tried in range(1, TRIES + 1):
        try:
            saves, boot = held(cluster, base, how, number, f"{name}, try {tried}")
            break
        except (ClusterError, Broken, subprocess.TimeoutExpired) as error:
            troubles.append(str(error)[-600:])
    else:
        return [{**row, "age": age, "fate": fate, "state": "unknown", "words": troubles[-1], "troubles": troubles}
                for age in ages(how) for fate in ("kill", "power")]
    rows = []
    for save in saves:
        point, place = save.pop("point"), f"{name} at {save['age']}"
        for fate, call in (("kill", lambda world: killed(cluster, point, world)),
                           ("power", lambda world: power_cut(cluster, point, world, how, boot))):
            rows.append({**row, **save, "fate": fate, **verdict(f"{place}, {fate}", call)})
        if not forgotten(cluster, point):
            for one in rows[-2:]:
                one["left_over"] = point
    return rows


def main(folder, base, how, steps, part="1", of="1", parallel="6"):
    """Tries the steps of one part, several at a time. Number 0 is the change that was not
    stopped: it is held after its last step."""
    names = ["after its last step", *json.loads(Path(steps).read_text())]
    mine = [number for number in range(len(names)) if number % int(of) == int(part) - 1]
    cluster, lock, left = Machines(f"power-{how}-{part}"), threading.Lock(), set()
    point = cluster.capture(base, "base")
    with open(Path(folder) / f"{how}-{part}.jsonl", "w", encoding="utf-8") as file:
        def work(number):
            rows = one_step(cluster, point, how, number, names[number])
            with lock:
                left.update(row["left_over"] for row in rows if "left_over" in row)
                file.writelines(json.dumps(row) + "\n" for row in rows)
                file.flush()
            print(how, number, *(f"{row['age']}s:{row['fate']}:{row['state']}" for row in rows), flush=True)
        try:
            with ThreadPoolExecutor(int(parallel)) as pool:
                list(pool.map(work, mine))
        finally:
            cluster.clear()
    if left:
        sys.exit(f"FAIL: every verdict is kept, but these points could not be removed after their step: {', '.join(sorted(left))}")


if __name__ == "__main__":
    main(*sys.argv[1:])
