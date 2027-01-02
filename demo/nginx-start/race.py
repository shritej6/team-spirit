"""The rivals of copies: runs every future of an upgrade with a start of its own,
AT_ONCE at a time, and prints one JSON line for each.

usage: race.py plain HOW FUTURES AT_ONCE ROOT SPACE   plain processes, as root
       race.py fresh HOW FUTURES AT_ONCE DISK         a new Virtax machine each
FUTURES is how many there are, or NUMBERxTIMES to repeat one.
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRIES = 3                                 # as the engine: then it has no verdict
PATIENCE = 90                             # seconds for one command
MEMORY = "512M"                           # as the machine that is copied


class NoVerdict(Exception):
    """The future ended without an answer, or not in time."""


def call(*words):
    """What the command printed, read as JSON, or {}. NoVerdict if it fails or is late."""
    try:
        done = subprocess.run(words, capture_output=True, text=True, timeout=PATIENCE, check=False)
    except subprocess.TimeoutExpired as error:
        raise NoVerdict(f"{' '.join(words[:3])} took over {PATIENCE} s") from error
    if done.returncode:
        raise NoVerdict(f"{' '.join(words[:3])}: {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout) if done.stdout.strip() else {}


def plain(root, space):
    """The way `plain`: a function that runs one future as processes, by alone.sh."""
    return lambda how, number: call("sh", str(HERE / "alone.sh"), root, space, how, str(number))


def fresh(installed):
    """The way `fresh`: a function that runs one future in a new machine, from a copy of
    the disk `installed`. It removes the machine at the end, also after an error."""
    def way(how, number):
        marks = [time.time()]
        name = f"fresh-{how}-{number}-{time.time_ns()}"
        disk = call("vx", "disk", "copy", installed, "--name", name, "--json")["id"]
        call("vx", "disk", "wait", disk, "--json")
        marks.append(time.time())
        machine = call("vx", "machine", "create", disk, "--name", name, "--cpus", "1", "--memory", MEMORY,
                       "--wait", "--json", "--", "sh", "-c", "while :; do sleep 5; done")["id"]
        marks.append(time.time())
        try:
            found = call("vx", "machine", "exec", machine, "--",
                         "python3", "-B", "/opt/nginx-start/timed.py", "given", how, str(number))
        finally:
            marks.append(time.time())
            call("vx", "machine", "stop", machine, "--force", "--wait", "--json")
            call("vx", "machine", "remove", machine, "--disks", "all", "--json")
        parts = ("copy the disk", "start the machine", "program", "clean up")
        spent = [after - before for before, after in zip(marks, [*marks[1:], time.time()])]
        found["times"].update({part: round(seconds, 4) for part, seconds in zip(parts, spent)})
        return found
    return way


def chosen(text):
    """The numbers of the futures: "95" is all of 95, "30x200" number 30, 200 times."""
    number, times, count = text.partition("x")
    return [int(number)] * int(count) if times else range(int(number))


def run(way, how, numbers, at_once):
    """A line for each number, in the order given. A future without a verdict runs again.
    After TRIES it stays unknown: `passed` is None, and `why` has each reason."""
    def one(number):
        began, why = time.time(), []
        for tried in range(1, TRIES + 1):
            try:
                found = way(how, number)
                break
            except NoVerdict as error:
                why.append(str(error))
                found = {"passed": None, "note": str(error), "times": {}}
        return {"number": number, **found, "tries": tried, "why": why,
                "began": began, "seconds": round(time.time() - began, 4)}

    with ThreadPoolExecutor(at_once) as pool:
        return list(pool.map(one, numbers))


def main(what, how, futures, at_once, *more):
    way = {"plain": plain, "fresh": fresh}[what](*more)
    for line in run(way, how, chosen(futures), int(at_once)):
        print(json.dumps(line))


if __name__ == "__main__":
    main(*sys.argv[1:])
