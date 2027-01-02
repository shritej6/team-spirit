"""The control: the same trials with a script on Virtax as it is, and no `vx change`.

The script does what a careful person would write: it upgrades a, then b, and if a step fails
it puts back what it changed. Then the script is killed, as any program can be. Nobody runs
it again. What do the clients see from then on? No part of our change is used here.

usage: stock.py FOLDER --place one [words of trial.py]     runs the trials
       stock.py count FOLDER...                            counts mixes in their records
       stock.py upgrade FOLDER A B [C] -- COMMAND          the script itself. C with --all-named, as `vx change` then
The record is that of trial.py with the state "no change", and only the caller is killed. Half
of the kills come when a is done and b is not, the others at a moment by chance.
count prints JSON: in how many trials the last read, after everything, found two versions.
"""
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import kill
import place as places
import record
import trial

HERE = Path(__file__).resolve().parent
BETWEEN = "stock: between"
STAYS = 3     # seconds that the clients go on after the kill, so that a mix is no short moment


def upgrade(folder, machines, command):
    """Upgrades one machine after the other. Undoes all of it when one step fails."""
    vx, done = trial.caller_vx(), []
    for machine in machines:
        done.append(machine)
        if subprocess.run([vx, "machine", "exec", machine, "--no-terminal", "--", *command], check=False).returncode:
            back = [word.replace('"v": 2', '"v": 1') for word in command]
            for one in reversed(done):
                subprocess.run([vx, "machine", "exec", one, "--no-terminal", "--", *back], check=False)
            return 1
        (Path(folder) / f"at-{len(done)}").touch()
    return 0


class Killer(kill.Killer):
    """As that of a change. Its aim is the moment when the first machine is done."""

    def _moment(self):
        if self.plan.aim != BETWEEN:
            return super()._moment()
        while not (self.gate.folder / "at-1").exists():
            if self.cancelled.wait(0.002):
                return False
        return True


class Stock(trial.Trial):
    """A trial whose caller is the script. It is started once, and there is nothing to ask."""
    killer_kind = Killer

    def __init__(self, *words):
        super().__init__(*words)
        self.row["ripple"] = None

    def caller_words(self, who):
        return [sys.executable, "-B", str(HERE / "stock.py"), "upgrade", str(self.work),
                *(self.machines[letter] for letter in ("abc" if self.options.all_named else "ab")), "--", *self.place.change]

    def until_ended(self, began):
        if self.place.caller is None:
            self.call("script", self.place.deadline)
            # The length of an upgrade is without the time in which the clients go on.
            self.took = (time.monotonic_ns() - began) / 1e9
        time.sleep(STAYS)

    def status(self):
        return {"state": "no change"}

    def run(self, length):
        self.place.caller = None
        super().run(length)
        return self.took if self.plan.kind == "none" else None


def plan(seed, number, kinds, never=()):
    """The plan of a change with the same seed, but only the script can be killed."""
    made = kill.plan(seed, number, ("caller",))
    aim = BETWEEN if made.aim else None
    return kill.Plan(number, "commit", made.kind, aim, 1, made.after, wait=made.wait)


def count(folders):
    """How many trials ended with two versions, apart for each way to choose the moment."""
    found = {}
    for folder in map(Path, folders):
        for row in record.read(folder / "trials.jsonl"):
            lines = record.read(folder / f"answers-{row['trial']}.jsonl.gz")
            last = next((one for one in reversed(lines) if one["op"] == "all" and one["ok"]), None)
            way = "not killed" if row["kind"] == "none" else "killed between" if row["aim"] else "killed by chance"
            ending = "no last read" if last is None else "mix" if last["va"] != last["vb"] else \
                "both new" if last["va"] == 2 else "both old"
            found.setdefault(way, Counter())[ending] += 1
    return found


def main(argv):
    if argv[:1] == ["count"] and argv[1:]:
        print(json.dumps(count(argv[1:]), indent=1))
        return 0
    if argv[:1] == ["upgrade"] and "--" in argv:
        split = argv.index("--")
        return upgrade(argv[1], argv[2:split], argv[split + 1:])
    return trial.main(argv, places.PLACES, Stock, plan)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
