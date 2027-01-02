"""How each change ended that was held at a step, with the machine hibernated or
only the change paused. Checks the test itself too.

Exit code 0: each machine gave a verdict, really hibernated when it should, the
planted fault was found, and each hibernated change of the fixed upgrade passed.
A plain pause is the comparison: how it ends is a result and no condition.
usage: slept.py FOLDER [LINK]
"""
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

WAYS, SECONDS = ("hibernate", "pause"), (1, 10, 60)
LIMITS = [
    "The customers are programs in the same machine. They sleep with it. Customers outside would wait, and could give up.",
    "One server: the machine wakes where it slept. Nothing moved between servers.",
    "Nested: a GitHub runner. The times to hibernate and wake are of this runner, not of Virtax on a server of its own.",
    "The plain pause stops only the program that makes the change, and the process of nginx that it holds at that step.",
]


def read(folder):
    """Every row that sleep.py wrote to this folder."""
    return [json.loads(line) for file in sorted(folder.glob("sleep-*.jsonl")) for line in file.read_text().splitlines()]


def spread(values):
    """The middle and the largest value, or None without values."""
    values = sorted(values)
    return {"median": round(statistics.median(values), 2), "most": round(values[-1], 2)} if values else None


def clock_moved(row, clock):
    """How far a clock of the machine went on while the step was held: `uptime` or `hour`."""
    seen = row["facts"]["clocks"]
    return seen["after"][clock] - seen["before"][clock]


def table(rows):
    """One row for each change, way and length of time: how the machines ended, and the times."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["how"], row["way"], row["seconds_away"]].append(row)
    made = []
    for (how, way, seconds), some in sorted(groups.items()):
        told = [row for row in some if row["facts"]]
        made.append({
            "how": how, "way": way, "seconds": seconds, "machines": len(some),
            **Counter(row["state"] for row in some), "ended": dict(Counter(row["facts"]["end"] for row in told)),
            "longest_answer_s": spread([row["facts"]["traffic"]["longest_s"] for row in told]),
            "machine_clock_went_on_s": spread([clock_moved(row, "uptime") for row in told]),
            "machine_hour_went_on_s": spread([clock_moved(row, "hour") for row in told]),
            **{name: spread([row["facts"][name] for row in told if name in row["facts"]])
               for name in ("hibernate_s", "wake_s")}})
    return made


def checks(rows, count):
    """Whether the test itself is whole. `count` is the number of steps of the fixed upgrade."""
    real = [row for row in rows if row["how"] == "now"]
    planted = [row for row in rows if row["how"] == "cut"]
    asked = {(row["number"], row["way"], row["seconds_away"]) for row in real}
    slept = [row for row in rows if row["way"] == "hibernate" and row["facts"]]
    return {
        "every_step_was_tried": len(real) == len(asked) == (count + 1) * len(WAYS) * len(SECONDS),
        "every_machine_has_a_verdict": all(row["state"] in ("passed", "failed") for row in rows),
        "the_machines_did_hibernate": bool(slept) and all(row["facts"].get("phase_then") == "hibernated" for row in slept),
        "fixed_upgrade_passes_hibernated": all(row["state"] == "passed" for row in real if row["way"] == "hibernate"),
        "planted_fault_found": any(row["state"] == "failed" and "cut off" in row["words"]
                                   for row in planted if row["way"] == "hibernate"),
    }


def summarize(folder, link=None):
    """The whole result as one object. `link` is the address of the run."""
    rows = read(folder)
    said = checks(rows, len(json.loads((folder / "now.steps").read_text())))
    bad = [{key: row[key] for key in ("how", "number", "step", "way", "seconds_away", "state", "words")}
           for row in rows if row["state"] != "passed"]
    return {"format": "power-sleep 1", "run": link, "ok": all(said.values()), "checks": said,
            "table": table(rows), "not_passed": bad, "limits": LIMITS}


if __name__ == "__main__":
    SAID = summarize(Path(sys.argv[1]), *sys.argv[2:3])
    print(json.dumps(SAID, indent=1))
    sys.exit(0 if SAID["ok"] else 1)
