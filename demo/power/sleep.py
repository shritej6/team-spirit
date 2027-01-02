"""The machine hibernates in the middle of a change, and wakes.

Runs on the host. A change is held at each step. Then Virtax hibernates the whole
machine for some seconds and wakes it, or, to compare, nothing but the wait happens.
The change goes on to its end, and the customers in the machine look.

usage: sleep.py FOLDER BASE HOW STEPS [PART OF] [PARALLEL] [SECONDS...]
Writes one line for each machine to FOLDER/sleep-HOW-PART.jsonl.
"""
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import rules
import power

WAYS, SECONDS = ("hibernate", "pause"), (1, 10, 60)


def asleep(machine, seconds):
    """Hibernates the machine for so many seconds and wakes it. Returns how long both took,
    and the phase that Virtax reported in between: slept.py checks it."""
    begun = time.monotonic()
    power.vx("machine", "hibernate", machine, "--wait")
    away = time.monotonic()
    phase = json.loads(power.vx("machine", "get", machine, "--json"))["phase"]
    time.sleep(seconds)
    waking = time.monotonic()
    power.vx("machine", "wake", machine, "--wait")
    return {"phase_then": phase, "hibernate_s": round(away - begun, 2),
            "wake_s": round(time.monotonic() - waking, 2)}


def one(cluster, base, world, how, number, way, seconds):
    """One machine: held at the step, away or only paused, and then on to its end.
    Returns (passed, words, facts). Raises Broken if the machine lost its memory."""
    machine = cluster.fork(base, world, False)
    try:
        power.answers(machine)
        power.put(machine, "order", {"how": how, "number": number, "goes_on": True})
        power.note(machine, "held")
        begun, slept = time.monotonic(), {}
        if way == "hibernate":
            slept = asleep(machine, seconds)
        else:
            time.sleep(seconds)
        power.put(machine, "go on", True)
        outside = round(time.monotonic() - begun, 2)
        said, _ = power.note(machine, "result")
    finally:
        cluster.remove(machine)
    if not rules.kept_memory(said["facts"]):
        raise power.Broken("this machine did not keep its memory")
    return said["passed"], said["words"], {**said["facts"], **slept, "held_outside_s": outside}


def main(folder, base, how, steps, part="1", of="1", parallel="8", *seconds):
    """Tries every step, both ways, for each length of time. Both ways of one step are always
    in the same part, so that one runner does the two that are compared."""
    names = ["after its last step", *json.loads(Path(steps).read_text())]
    plan = [(number, way, int(wait)) for wait in seconds or SECONDS for number in range(len(names)) for way in WAYS]
    mine = [one for at, one in enumerate(plan) if at // len(WAYS) % int(of) == int(part) - 1]
    cluster, lock = power.Machines(f"sleep-{how}-{part}"), threading.Lock()
    point = cluster.capture(base, "base")
    with open(Path(folder) / f"sleep-{how}-{part}.jsonl", "w", encoding="utf-8") as file:
        def work(planned):
            number, way, wait = planned
            name = f"{how} {number}, {way} {wait}"
            said = power.verdict(name, lambda world: one(cluster, point, world, how, number, way, wait))
            row = {"how": how, "number": number, "step": names[number], "way": way, "seconds_away": wait, **said}
            with lock:
                file.write(json.dumps(row) + "\n")
                file.flush()
            print(name, row["state"], row["words"], flush=True)
        try:
            with ThreadPoolExecutor(int(parallel)) as pool:
                list(pool.map(work, mine))
        finally:
            cluster.clear()


if __name__ == "__main__":
    main(*sys.argv[1:])
