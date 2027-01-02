"""Changes the two machines of the site again and again, and kills the program that does it.

usage: trials.py script|change FOLDER --a M --b M --client M --site HOST:PORT...
                [--trials N] [--seed S] [--runner NAME]
`script` runs switch.sh, the ordinary way, which must end in a mix when it is killed between
the two machines. `change` runs together.sh, which must never do so. Both do the same work,
get the same customers and are killed at the same kind of moments:
  whole    not killed: the first trial. Its length is the measure for `any`
  between  killed at once when it has said that the first machine is changed
  any      killed at a moment by chance, from the start up to 1.2 times that length
FOLDER gets trials.jsonl, a line for each trial that began, and for each trial what its
customers wrote: answers-TRIAL, visits-TRIAL and others-TRIAL.jsonl.gz. plan.jsonl gets a line before
each change begins, with what it promises. All times are of the customers' clock, which is
never set back (time.monotonic_ns). `verdict` stays null: that is for checker/whole.py. Exit code 0: each
trial ended as this test wants it; 1: one did not; 2: for one it is not known.
"""
import argparse
import gzip
import json
import os
import random
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import mix

HERE = Path(__file__).resolve().parent
NOTES, BOOK = "/var/lib/customers", "/var/lib/orders"
SHIELD = 'exec python3 -B /opt/shield/shield.py "$1" --pid "$(cat /run/nginx.pid)"'
BEFORE, AFTER = 1.5, 2.5                  # seconds that the customers go on before the change and after its end
SETTLES = 30                              # seconds in which Virtax may remove what it no longer needs
PATIENCE = 180                            # seconds for one call, and for a change to come to its end
# What the customers must have seen at the end.
WANTED = {("script", "whole"): {"all"}, ("script", "between"): {"mix"}, ("script", "any"): {"none", "mix", "all"},
          ("change", "whole"): {"all"}, ("change", "between"): {"none", "all"}, ("change", "any"): {"none", "all"}}


class Failed(Exception):
    """A step of the test itself did not work, so the trial says nothing."""


def vx(*words, codes=(0,)):
    """The finished `vx` command. Raises Failed when its exit code is another one."""
    done = subprocess.run(["vx", *words], capture_output=True, text=True, timeout=PATIENCE)
    if done.returncode not in codes:
        raise Failed(f"vx {' '.join(words[:3])}: {done.returncode} {(done.stderr + done.stdout).strip()[-300:]}")
    return done


def inside(machine, *words, codes=(0,)):
    return vx("machine", "exec", machine, "--no-terminal", "--", *words, codes=codes)


def shield(machine, command):
    """The reply of the shield in a machine."""
    return json.loads(inside(machine, "sh", "-c", SHIELD, "x", command).stdout)


def make_old(machines):
    """Puts each machine back to the start: the old key exchange, and no orders."""
    for machine in machines:
        if shield(machine, "status")["state"] != "old":
            shield(machine, "undo")
        inside(machine, "rm", "-f", BOOK)
    for machine in machines:
        inside(machine, "pkill", "-KILL", "-f", "shield/behind[.]py")
    until = time.monotonic() + PATIENCE
    while True:                           # until an order would get through both machines
        found = inside(machines[0], "python3", "-B", "/opt/change/shield/behind.py", "orders", codes=(0, 1)).stdout
        if found and json.loads(found)["a"] == json.loads(found)["b"] == []:
            return
        if time.monotonic() > until:
            raise Failed(f"the site does not begin empty: {found[:200]}")
        time.sleep(0.2)


def ended_inside(machines):
    """Waits until no upgrade runs in a machine any more: one can go on when its caller is killed."""
    until = time.monotonic() + PATIENCE
    for machine in machines:
        while inside(machine, "pgrep", "-f", "shield[.]py apply", codes=(0, 1)).returncode == 0:
            if time.monotonic() > until:
                raise Failed("an upgrade does not end")
            time.sleep(0.1)


class Customers:
    """customers.py in a machine of its own, steered from here."""

    def __init__(self, machine, sites):
        self.machine = machine
        inside(machine, "sh", "-ec", 'rm -rf "$1"; mkdir "$1"', "x", NOTES)
        self.process = subprocess.Popen(
            ["vx", "machine", "exec", machine, "--no-terminal", "--input", "--", "python3", "-B", "/opt/change/shield/customers.py",
             NOTES, *sites], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self._answer("ready")

    def _answer(self, wanted=None):
        """The next line that it prints."""
        line = self.process.stdout.readline().strip()
        if not line or wanted not in (None, line):
            self.process.kill()
            raise Failed(f"the customers said {line!r}")
        return line

    def mark(self, words):
        """Notes a moment in their log, and returns it in ns of their clock."""
        self.process.stdin.write(f"mark {words}\n")
        self.process.stdin.flush()
        return int(self._answer())

    def close(self):
        """Sends them away, also when the trial went wrong."""
        if self.process.poll() is None:
            self.process.kill()

    def end(self, folder, name):
        """Lets them take their last look, and saves their files here. Returns the lines."""
        try:
            self.process.communicate("end\n", timeout=PATIENCE)
        except subprocess.TimeoutExpired:
            self.process.kill()
            raise Failed("the customers do not end") from None
        files = []
        for kind in ("answers", "visits", "others"):
            with tempfile.TemporaryDirectory() as here:
                vx("machine", "fs", "read", self.machine, f"{NOTES}/{kind}.jsonl", "--output", f"{here}/notes")
                files.append(folder / f"{kind}-{name}.jsonl.gz")
                files[-1].write_bytes(gzip.compress(Path(here, "notes").read_bytes(), mtime=0))
        return mix.read(*files[:2])


class Caller:
    """The program that changes the machines, and what it said until it ended or was killed."""

    def __init__(self, words):
        self.said, self.killed = [], False
        # A group of its own, so that a kill takes the `vx` that it waits for too.
        self.process = subprocess.Popen(words, stdout=subprocess.PIPE, text=True, start_new_session=True)

    def kill(self):
        self.killed = self.process.poll() is None
        if self.killed:
            os.killpg(self.process.pid, signal.SIGKILL)
            print("  the caller is killed", flush=True)

    def run(self, kind, after):
        """Waits for its end, and kills it as `kind` says. Returns its exit code."""
        timer = threading.Timer(after if kind == "any" else PATIENCE, self.kill)
        timer.start()
        for line in self.process.stdout:
            self.said.append(line.strip())
            print(" ", line.strip(), flush=True)
            if kind == "between" and line.startswith("changed "):
                self.kill()
                break
        code = self.process.wait()
        timer.cancel()
        return code


def settle(key, machines, said):
    """Brings a change whose caller died to its end, as an operator would. Returns its status.

    The same key finds the change again. When it is not decided yet, it is cancelled."""
    name = next((line.split()[1] for line in said if line.startswith("change ")), None) or \
        json.loads(vx("change", "begin", *machines, "--key", key, "--json").stdout)["id"]
    until = time.monotonic() + PATIENCE
    while True:
        status = json.loads(vx("change", "status", name, "--json", codes=(0, 1, 2)).stdout)
        if status["state"] in ("aborted", "done"):
            return status
        if time.monotonic() > until:
            raise Failed(f"the change is still {status['state']}")
        if status["state"] in ("holding", "open"):
            vx("change", "abort", name, codes=(0, 1, 2))
        time.sleep(0.2)


def promised(folder, name, promise, now):
    """Writes down what a trial promises, before it begins: afterwards it cannot be changed."""
    with (folder / "plan.jsonl").open("a") as file:
        file.write(json.dumps({"trial": name, "promise": promise, "at_ns": now}) + "\n")
        file.flush()
        os.fsync(file.fileno())


def there():
    """How many things of each kind the cluster has."""
    return Counter({kind: len(json.loads(vx(kind, "list", "--json").stdout).get(f"{kind}s", ()))
                    for kind in ("machine", "disk", "point", "network")})


def left_over(before):
    """What is there now and was not before, in words. Virtax may need a moment to remove it. A
    change swaps disks, so they are counted and not named."""
    until = time.monotonic() + SETTLES
    while (more := there() - before) and time.monotonic() < until:
        time.sleep(0.3)
    return [f"{number} more: {kind}" for kind, number in sorted(more.items())]


def letters(status, args):
    """The machines of a change, as the record names them. "?" is one that was not asked for."""
    known = {args.a: "a", args.b: "b"}
    return sorted(known.get(one["machine"], known.get(one.get("name"), "?")) for one in status.get("members", ()))


def ended(caller, code, now):
    """What the record says of the caller, which ended or was killed at `now`."""
    if not caller.killed:
        return {"caller_exit": code, "said_done_ns": None if code else now}
    return {"kind": "caller", "target": "caller", "hit_ns": now, "step_at_hit": " ".join(caller.said[-1:]).split(" ")[0]}


def one(args, name, kind, after):
    """One trial: its line for trials.jsonl."""
    machines = [args.a, args.b]
    line = {"format": "whole 1", "trial": name, "seed": args.seed, "shape": "1 server", "way": args.way,
            "kind": "none", "aim": kind, "target": None, "hit_ns": None, "step_at_hit": None, "said_done_ns": None,
            "caller_exit": None, "state": "no change" if args.way == "script" else "unknown",
            "promise": "memory", "members": None, "left_over": None, "verdict": None, "as_wanted": None, "why": "", "seen": None}
    try:
        make_old(machines)
        before = there()
        with closing(Customers(args.client, args.site)) as customers:
            time.sleep(BEFORE)
            promised(args.folder, name, line["promise"], customers.mark("planned"))
            line["began_ns"] = customers.mark("begin")
            key = f"{name}-{secrets.token_hex(4)}"   # a key finds its change for ever, so no run may use it again
            begun, caller = time.monotonic(), Caller(
                [str(HERE / "switch.sh"), *machines] if args.way == "script" else
                [str(HERE / "together.sh"), key, *machines])
            code = caller.run(kind, after)
            line.update(ended(caller, code, customers.mark("the caller has ended")), took_s=round(time.monotonic() - begun, 3))
            if args.way == "change":
                status = settle(key, machines, caller.said)
                line.update(state=status["state"], members=letters(status, args))
                if caller.killed and status["state"] == "done":     # now it was said, by `status`
                    line["said_done_ns"] = customers.mark("done")
            ended_inside(machines)               # after `settle`: a machine that is held cannot be asked
            time.sleep(AFTER)
            customers.mark("end")
            line["seen"] = mix.facts(customers.end(args.folder, name), "begin", "end")
        line["left_over"] = left_over(before)
    except (Failed, mix.Unclear, subprocess.TimeoutExpired, OSError, KeyError, ValueError) as error:
        line["why"] = f"{type(error).__name__} {error}"
    return line


def judged(way, line):
    """Notes whether the trial ended as this test wants it."""
    seen = line["seen"]
    if seen is None or seen["ended"] == "unknown":
        line["why"] = line["why"] or "the end is not clear"
        return line
    wrong = [] if seen["ended"] in WANTED[way, line["aim"]] else [f"it ended as {seen['ended']}"]
    if seen["failed"]:
        wrong.append(f"{seen['failed']} customers got no answer")
    if line["aim"] == "whole" and line["said_done_ns"] is None:
        wrong.append("nobody killed it, and it did not say done")
    if way == "change":
        wrong += [f"{seen[name]} {words}" for name, words in
                  (("old_after_new", "old answers after a new one"), ("orders_in_a_mix", "orders in a mix")) if seen[name]]
    return {**line, "as_wanted": not wrong, "why": "; ".join(wrong)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("way", choices=["script", "change"])
    parser.add_argument("folder", type=Path)
    for name in ("--a", "--b", "--client"):
        parser.add_argument(name, required=True)
    parser.add_argument("--site", action="append", required=True, help="of a, b, and d, which nobody may change")
    parser.add_argument("--trials", type=int, default=11)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--runner", default="r1")
    args = parser.parse_args()
    args.folder.mkdir(parents=True, exist_ok=True)
    chance, length, good = random.Random(args.seed), 0, []
    for number in range(args.trials):
        kind = "whole" if number == 0 else "between" if number % 2 else "any"
        after = round(chance.uniform(0, 1.2 * length), 3)
        line = judged(args.way, one(args, f"{args.runner}-{args.way}-{number:03}", kind, after))
        length = length or line.get("took_s", 0)
        with (args.folder / "trials.jsonl").open("a") as file:
            file.write(json.dumps(line) + "\n")
        good.append(line["as_wanted"])
        seen = line["seen"] or {}
        print(line["trial"], kind, "ended:", seen.get("ended"), "| orders in a mix:", seen.get("orders_in_a_mix"),
              "| no answer:", seen.get("failed"), "| as wanted:", line["as_wanted"], line["why"], flush=True)
    return 1 if False in good else 0 if good and all(good) else 2


if __name__ == "__main__":
    sys.exit(main())
