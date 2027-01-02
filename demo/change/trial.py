"""Tries to break a change, again and again, and writes down what happened.

One trial: machines a and b, c that b asks, and d that nobody asks. A client outside asks
them all the time. A caller begins a change of a and b, changes the copies, then commits or
aborts. Something is killed by the plan of the seed (kill.py). New callers ask again with the
same key until the change has ended. Then the client reads all once more.

This program never says if a trial was right. checker/whole.py does, from the record alone.
A trial that went wrong in itself keeps its line, with `why`, and no number is used twice.

usage: trial.py FOLDER --place one|two [--prefix r1] [--seed 1] [--trials N] [--minutes M]
                [--kinds caller,worker,...] [--book FILE] [--client FILE] [--image IMAGE]
                [--all-named | --asleep] [--no-reset] [--moment any|early|late]
--moment early: each kill before the decision of a commit. late: while it is carried out.
With --all-named the caller names a, b and c, and Ripple is off. --kinds none kills nothing.
With --asleep machine c is hibernated before the change, and each copy calls it and goes on
without an answer. Such a change must be cancelled: c cannot join, and it was called. Kills come during that call.
Before each trial, and never in one, systemd's count of the worker's restarts is set back: it
makes systemd wait longer after each, and a trial stands for one failure. --no-reset leaves it.
Exit code: 0 when every trial could be watched to its end. That is NOT a verdict. 1 when one
could not. 2 for wrong words.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import kill
import place as places
import record

HERE = Path(__file__).resolve().parent


# Each customer asks about every 0.05 s. They go on for this long after the change has ended:
# a connection that says nothing after the end cannot be judged.
MORE = 0.5      # seconds


def caller_vx():
    """The name of the program `vx`, for those who call it."""
    return os.environ.get("VX", "vx")


def plain(said, letters):
    """Why Virtax cancelled, without ids and addresses: a kept record has none."""
    said = re.sub(r"mch_\w+", lambda found: letters.get(found[0], "a copy"), said or "")
    return re.sub(r"\d+(?:\.\d+){3}", "an address", said) or None


def called_off(off, since, letters):
    """Why the worker did not hold a machine since the trial began, with the machine's letter.
    One that we did not make is a copy: nothing else runs beside a trial."""
    return [f"{letters.get(machine, 'a copy')}: {plain(why, letters)}" for at, _, why, machine in off if at >= since]


def forgot(members, letters):
    """The members whose memory Virtax itself calls lost. None when it does not say so of each."""
    if not members or any(type(one.get("memoryKept")) is not bool for one in members):
        return None
    return sorted(letters.get(one.get("machine"), "?") for one in members if not one["memoryKept"])


class Trial:
    killer_kind = kill.Killer

    def __init__(self, folder, name, plan, place, options):
        self.folder, self.name, self.plan, self.place, self.options = folder, name, plan, place, options
        self.row = {**record.empty(name, ""), "seed": options.seed, "shape": place.shape, "asked": plan.asked,
                    "planned": plan.kind, "aim": plan.aim, "ripple": not options.all_named,
                    "promise": plan.promise, "asleep": options.asleep, "reset": not options.no_reset}
        self.work = Path(tempfile.mkdtemp(prefix="change-trial-"))
        self.why, self.machines = [], {}
        self.client = self.steps = self.killer = self.gate = None

    # The client outside

    def start_client(self, doors):
        self.client = subprocess.Popen(
            [*self.place.client, sys.executable, "-B", *([str(HERE / "quiet.py")] if self.options.asleep else []),
             str(self.options.client), str(self.work),
             *(doors[letter] for letter in places.OUTSIDE)], stdin=subprocess.DEVNULL)
        end = time.monotonic() + 60
        while not (self.work / "ready").exists():
            if time.monotonic() > end or self.client.poll() is not None:
                raise places.Broken("the client outside gets no answers")
            time.sleep(0.05)

    def stop_client(self):
        """Lets the client wait for the answers that are due, and read all once."""
        (self.work / "stop").touch()
        try:
            if self.client.wait(150):
                self.why.append("the client ended with an error")
        except subprocess.TimeoutExpired:
            self.why.append("the client did not end: answers are still due")
            self.place.stop_outside(self.client)

    # The callers

    def caller_words(self, who):
        return [sys.executable, "-B", str(HERE / "caller.py"), str(self.work), who, self.name,
                self.plan.asked, *(("named",) if self.options.all_named else ("ripple",)), str(self.place.limit),
                *(self.machines[letter] for letter in ("abc" if self.options.all_named else "ab")), "--", *self.place.change]

    def call(self, who, seconds):
        """Starts a caller in a session of its own, so that it can be killed with its `vx`."""
        self.place.caller = subprocess.Popen(self.caller_words(who), start_new_session=True, stdin=subprocess.DEVNULL)
        try:
            self.place.caller.wait(max(1, seconds))
        except subprocess.TimeoutExpired:
            self.place.hit_caller(0)
            self.why.append(f"{who} had no answer in time and was stopped")

    def calls(self):
        """The calls so far, each once: with its end when it had one."""
        path, found = self.work / "calls", {}
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
            try:
                row = json.loads(line)
            except ValueError:
                continue                       # the caller was killed while it wrote
            found[row["who"], row["t0"]] = {"t1": None, "exit": None, **row}
        return list(found.values())

    def until_ended(self, began):
        """Asks again with the same key until the change has ended, or the time is over."""
        end, number = began / 1e9 + self.place.deadline, 1
        while True:
            self.call(f"caller-{number}", end - time.monotonic())
            number += 1
            if self.status().get("ended"):
                return
            if time.monotonic() > end:
                self.why.append("the change has not ended in time")
                return
            time.sleep(self.plan.wait if number == 2 else 0.5)

    def status(self):
        """What Virtax tells of the change now. {} when it cannot be asked, or knows none."""
        ids = {row["id"] for row in self.calls() if row["call"] == "begin" and row.get("id")}
        return self.place.status(sorted(ids)[-1]) if ids else {}

    # One trial

    def run(self, length):
        """Does all of it. Returns how long the change took, when nothing was hit."""
        helped = self.place.helped()
        self.row["limit_s"] = self.place.limit
        self.row["build"] = self.place.build()
        self.row["restarts"] = self.place.rest(not self.options.no_reset)
        self.machines, doors = self.place.start(self.name, self.plan.target)
        self.steps = kill.Steps(self.place.logs(), set(self.machines.values()))
        self.start_client(doors)
        if self.options.asleep:
            self.place.put_to_sleep(self.machines["c"])
        self.gate = kill.Gate(self.work, self.plan)
        began = self.row["began_ns"] = time.monotonic_ns()
        self.killer = self.killer_kind(self.plan, self.steps, self.place, began, length, self.gate,
                                       self.status)
        self.killer.start()
        self.until_ended(began)
        took = (time.monotonic_ns() - began) / 1e9
        self.after_the_end(took, length)
        last = self.status()
        letters = {machine: letter for letter, machine in self.machines.items()}
        self.row["state"], self.row["because"] = last.get("state") or "unknown", plain(last.get("why"), letters)
        self.row["ended"], self.row["ends_within_s"] = last.get("ended"), self.place.deadline
        if "members" in last:
            self.row["members"] = sorted(letters.get(one.get("machine"), "?") for one in last["members"])
            self.row["memory_lost"] = forgot(last["members"], letters)
        if self.options.asleep:
            self.place.wake(self.machines["c"])
        time.sleep(MORE)
        self.stop_client()
        self.row["left_over"] = self.look_for_rest()
        self.row["helped"] = sorted({*helped, *self.place.helped()})      # also when it was done in between
        return took if self.plan.kind == "none" and self.row["state"] == "done" else None

    def after_the_end(self, took, length):
        """Lets a kill happen that is still to come: a moment after the end is a moment too.
        After every kill it is asked again until the change has ended, also when it had."""
        if not self.killer.hit_ns and self.plan.kind != "none":
            self.killer.back.wait(0.5 if self.plan.aim else max(0.0, self.plan.after * length - took) + 1)
        self.killer.cancelled.set()
        self.killer.back.wait(300)                 # a server that was lost is back and healthy
        if self.killer.hit_ns:
            self.until_ended(time.monotonic_ns())

    def look_for_rest(self):
        """What is left over. Virtax may need a moment to remove things."""
        end, left = time.monotonic() + self.place.settles, None
        while left != [] and time.monotonic() < end:
            try:
                left = self.place.left_over(self.machines)
            except (places.Broken, ValueError) as error:
                self.why.append(f"nobody could look for what is left: {error}")
                return None
            time.sleep(0.3)
        return left

    def settle(self):
        """Fills the line from what was noted, and writes the files of the trial."""
        row, calls = self.row, self.calls()
        row["calls"] = [{key: one.get(key) for key in ("who", "call", "t0", "t1", "exit", "state")} for one in calls]
        commits = [one for one in calls if one["call"] == "commit" and one["exit"] is not None]
        known = [one["exit"] for one in commits if one["exit"] in (0, 1)]
        # Any other code than 0 and 1 says nothing about the change.
        row["caller_exit"] = known[0] if known else 2 if commits else None
        row["said_done_ns"] = next((one["t1"] for one in commits if one["exit"] == 0), None)
        ids = [one["id"] for one in calls if one["call"] == "begin" and one.get("id")]
        row["same_change"] = len(set(ids)) == 1 if len(ids) > 1 else None
        if self.killer:
            row["hit_ns"], row["step_at_hit"], row["target"] = self.killer.hit_ns, self.killer.step, self.killer.target
            row["kind"] = self.plan.kind if self.killer.hit_ns else "none"
            self.why += filter(None, [self.killer.error])
        letters = {machine: letter for letter, machine in self.machines.items()}
        steps = self.steps.lines(row["began_ns"], letters, self.name, set(ids)) if self.steps and row["began_ns"] else ""
        row["called_off"] = called_off(self.steps.off, row["began_ns"], letters) if self.steps and row["began_ns"] else None
        (self.folder / f"steps-{self.name}.txt").write_text(steps, encoding="utf-8")
        for name in ("answers", "others"):
            source = self.work / f"{name}.jsonl"
            with gzip.open(self.folder / f"{name}-{self.name}.jsonl.gz", "wb") as file:
                file.write(source.read_bytes() if source.exists() else b"")
        row["why"] = "; ".join(self.why)[:2000]
        record.append(self.folder / "trials.jsonl", row)

    def end(self):
        """Stops what still runs, and writes the line."""
        if self.killer:
            self.killer.cancelled.set()
            self.killer.back.wait(300)
        if self.client and self.client.poll() is None:
            self.stop_client()
        if self.steps:
            self.steps.stop()
        self.settle()
        shutil.rmtree(self.work, ignore_errors=True)


def one(folder, name, plan, place, options, length, made=Trial):
    """Runs one trial and always writes its line. Returns (length or None, whether it was watched,
    whether the next trial would stand for its own failure alone)."""
    record.begin(folder, name, plan.promise)
    print(f"== {name} begins", flush=True)
    trial, took, good = made(folder, name, plan, place, options), None, False
    try:
        took = trial.run(length)
        good = True
    except (places.Broken, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        trial.why.append(f"the trial itself went wrong: {error}")
        traceback.print_exc()
    finally:
        trial.end()
    row = trial.row
    print(f"{name}: {row['asked']}, planned {row['planned']}{f' at {plan.aim}' if plan.aim else ''}, hit {row['target']} "
          f"after {row['step_at_hit']}, state {row['state']}, calls {len(row['calls'])}, left {row['left_over']}"
          f"{', ' + row['why'] if row['why'] else ''}", flush=True)
    try:
        if still := place.clean():
            print(f"{name}: new, and still there: {still}", flush=True)
    except (places.Broken, ValueError, KeyError) as error:
        print(f"{name}: nothing more was removed: {error}", flush=True)
    return took, good, row.get("ended") is not False


def several(folder, place, options, made=Trial, planned=kill.plan):
    """Runs trials until the number or the time is reached. Returns how many were not watched to the end."""
    end = time.monotonic() + options.minutes * 60
    kinds = tuple(options.kinds.split(",")) if options.kinds else place.kinds
    kinds = () if kinds == ("none",) else kinds
    if unknown := set(kinds) - set(place.kinds):
        raise SystemExit(f"this place has no {', '.join(sorted(unknown))}")
    length, lost = 5.0, 0
    for number in range(1, options.trials + 1):
        if time.monotonic() > end:
            break                              # no new one. The one that ran has ended by itself
        plan = planned(options.seed, number, kinds, never=("joined",) if options.all_named else ())
        took, good, free = one(folder, f"{options.prefix}-{number:03}", plan, place, options, length, made)
        length, lost = took or length, lost + (not good)
        if not free:
            # The server of a machine that never starts cannot say that later changes are in force
            # there. So each later change would hang too, by this failure and not by its own.
            print("STOPPED: a change hangs, so no later trial here would stand for one failure", flush=True)
            break
    return lost


MOMENTS = {"any": kill.plan, "early": kill.early, "late": kill.late, "none": kill.undisturbed}


def words(argv, names):
    parser = argparse.ArgumentParser(prog="trial.py", description="Trials of vx change. It gives no verdict.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--place", choices=names, required=True)
    parser.add_argument("--prefix", default="r1")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--trials", type=int, default=999)
    parser.add_argument("--minutes", type=float, default=50)
    parser.add_argument("--kinds", default="")
    parser.add_argument("--book", type=Path, default=HERE / "book.py")
    parser.add_argument("--client", type=Path, default=HERE / "client.py")
    parser.add_argument("--image")
    parser.add_argument("--moment", choices=MOMENTS, default="any")
    ways = parser.add_mutually_exclusive_group()
    ways.add_argument("--all-named", action="store_true")
    ways.add_argument("--asleep", action="store_true")
    parser.add_argument("--no-reset", action="store_true")
    return parser.parse_args(argv)


def main(argv=None, known=places.PLACES, made=Trial, planned=None):
    """Runs the trials that the words ask for. The control (stock.py) gives its own kind of trial."""
    options = words(argv, sorted(known))
    planned = kill.undisturbed if options.moment == "none" else planned or (kill.while_called if options.asleep else MOMENTS[options.moment])
    options.folder.mkdir(parents=True, exist_ok=True)
    print(f"seed {options.seed}, prefix {options.prefix}", flush=True)
    place = known[options.place](options)
    place.prepare()
    try:
        lost = several(options.folder, place, options, made, planned)
    finally:
        if (options.folder / "plan.jsonl").exists():
            record.close(options.folder)
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
