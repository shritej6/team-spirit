"""A planted race, made for this test and called that: it is nobody's fault in
real software. Two threads start together. One sleeps, the other counts for
about as long, and the one that ends first wins. It is run before the machine is
saved, or after. The test of many copies from one instant must tell which.
Runs in the machine. usage: race.py before|after
"""
import json
import statistics
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
SLEEP = 0.002


def count(turns):
    """Counts, and does nothing else: the work of the second thread."""
    for _ in range(turns):
        pass


def ending_times(turns):
    """When the sleeper and the counter ended, in seconds after the start."""
    ended, ready = {}, threading.Barrier(2)

    def sleeper():
        ready.wait()
        time.sleep(SLEEP)
        ended["sleeper"] = time.perf_counter()

    thread = threading.Thread(target=sleeper)
    thread.start()
    ready.wait()
    began = time.perf_counter()
    count(turns)
    ended["counter"] = time.perf_counter()
    thread.join()
    return ended["sleeper"] - began, ended["counter"] - began


def fair_turns():
    """As many turns as make the race about even on this computer."""
    turns = 50_000
    for _ in range(40):
        slept, counted = map(statistics.median, zip(*(ending_times(turns) for _ in range(9))))
        turns = max(100, round(turns * (slept / counted) ** 0.5))
    return turns


def race(turns):
    """Whether the sleeper ended first."""
    slept, counted = ending_times(turns)
    return slept < counted


def main(when):
    """Runs the race before or after the save, and tells the device who won. `place` is a
    machine of its own, and `copy` is one of many from the same instant."""
    from instant import Device, own_randomness
    device = Device()
    place = device.draw("place")
    own_randomness(place)
    won = race(fair_turns()) if when == "before" else None
    copy = device.draw("copy")            # the machine is saved and copied here
    won = race(fair_turns()) if when == "after" else won
    facts = {"place": place, "copy": {"answer": copy, "state": f"{place}", "changed": []}}
    device.qpu.verdict(won, f"planted race, run {when} the save: {'won' if won else 'lost'}\n{json.dumps(facts)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
