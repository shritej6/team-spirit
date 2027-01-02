"""Starts nginx and its customers, then runs one future of the upgrade mission
(demo/upgrade/mission.py), and takes the time of each part. The same program
runs as a plain process, in a fresh machine and in a copy.

usage: timed.py given HOW NUMBER   prints the verdict as JSON
       timed.py draw HOW           asks /dev/qpu0 for the number, and tells it the verdict
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "upgrade"))
import mission  # noqa: E402

PID_FILE = Path("/run/nginx.pid")
PROCESSES = 3                             # the main one and two workers, as setup.sh sets it
PATIENCE = 30                             # seconds for nginx to start


def with_times(note, times):
    """The times go behind the note as JSON: a verdict has no other place for them."""
    return f"{note} {json.dumps(times)}"


def one(customers, master, known, number, how):
    """One future: (passed, note, the seconds of the killed upgrade and of the checks)."""
    ended, upgrade = [], mission.upgrade  # `future` calls it, so a stand-in can take the time

    def watched(*words):
        try:
            return upgrade(*words)
        finally:
            ended.append(time.monotonic())

    mission.upgrade, began = watched, time.monotonic()
    try:
        passed, note = mission.future(customers, master, known, number, how)
    finally:
        mission.upgrade = upgrade
    return passed, note, {"run": round(ended[0] - began, 4),
                          "check": round(time.monotonic() - ended[0], 4)}


def start_nginx():
    """Starts nginx, and waits for its workers. The process number of the main one."""
    subprocess.run(["nginx"], check=True)
    until = time.monotonic() + PATIENCE
    while time.monotonic() < until:
        text = PID_FILE.read_text().strip() if PID_FILE.exists() else ""
        if text and len(mission.Server(int(text)).processes()) == PROCESSES:
            return int(text)
        time.sleep(0.002)
    raise SystemExit("nginx did not start")


def main(what, how, number=None):
    known = json.loads((HERE.parent / "upgrade" / f"steps-{how}").read_text())
    began = time.monotonic()
    master = start_nginx()
    started = time.monotonic()
    customers = mission.Customers(mission.Server(master))
    ready = {"nginx": round(started - began, 4), "customers": round(time.monotonic() - started, 4)}
    if what == "given":
        passed, note, times = one(customers, master, known, int(number), how)
        print(json.dumps({"passed": passed, "note": note, "times": {**ready, **times}}))
        return
    from qpu import Qpu                   # only in a machine with the device
    qpu = Qpu()
    (number,) = qpu.draw("kill")
    passed, note, times = one(customers, master, known, number, how)
    qpu.verdict(passed, with_times(note, {**ready, **times}))


if __name__ == "__main__":
    main(*sys.argv[1:])
