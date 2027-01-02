"""The upgrade to quantum-safe encryption, held at each of its steps.

Runs in the machine that is moved. nginx runs, and its customers are in another
machine. The upgrade runs under the stepper of demo/instant. Just before each step
it is held: this program writes down what the half-done upgrade looks like, and the
host may now move the machine. Then it looks again, compares, and lets the step go.

usage: server.py now|cut|slip
now: the upgrade. Its injector gives up by itself when it is held for more than 5 s, so
this test uses one with a longer limit, and no other change (patient.sh). Two planted faults: `cut`, an upgrade that ends a worker process
of nginx, so that customers are cut off; and `slip`, where a process of nginx is
stopped between the two looks, so that the state is not the same.
Notes for the host are in /run/move: held-N and seen-N for each step, and result.
"""
import json
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "instant"), str(HERE.parent / "upgrade")]
import held  # noqa: E402
import look  # noqa: E402
import mission  # noqa: E402

NOTES = Path("/run/move")
PID_FILE = Path("/run/nginx.pid")


def tell(name, value):
    """Writes a note for the host. It is there whole or not at all."""
    (NOTES / "new").write_text(json.dumps(value) + "\n")
    (NOTES / "new").rename(NOTES / name)


def wait_for(name):
    """Waits until the host has left a file of this name."""
    while not (NOTES / name).exists():
        time.sleep(0.01)


def still(one):
    """Whether this process stands still because the upgrade stopped it ("t"). One that is
    only followed, and not stopped yet, goes on with its work."""
    return bool(one and one["held_by"] and one["state"] == "t")


def quiet(state):
    """The state without what goes on by itself: a process of nginx that was not stopped
    serves the customers, so what it is doing changes at any time."""
    nginx = [one if one is None or still(one) else
             {"held_by": one["held_by"], "blocks": one["blocks"], "stopped": one["state"] == "T"} for one in state["nginx"]]
    return {**state, "nginx": nginx}


def at_rest(nginx, upgrade, step):
    """The state once all that is held stands still. As look.at_rest, but with customers."""
    until, last = time.monotonic() + 20, None
    while True:
        now = quiet(look.look(nginx, upgrade))
        busy = any(one and one["state"] == "R" for one in now["upgrade"])
        # nginx runs the call of the upgrade, and stops again at its end.
        busy = busy or step.endswith("runs our call") and not any(one and "state" in one for one in now["nginx"])
        if now == last and not busy:
            return now
        if time.monotonic() > until:
            raise SystemExit("the half-done upgrade does not come to rest")
        last = now
        time.sleep(0.05)


def connections(server):
    """Open connections of each worker process of nginx, counted by their sockets."""
    return [len(mission.sockets(pid)) for pid in server.processes()[1:]]


def command(how, master):
    """The upgrade with our patient injector (patient.sh), or the planted fault of demo/upgrade.
    `slip` runs the fixed upgrade too: its fault is in `at_step`."""
    if how == "cut":
        return mission.command(how, master)
    return mission.python(mission.SHIELD / "shield.py", "apply", "--pid", master,
                          "--build", mission.SHIELD / "build-patient")


def at_step(how, nginx):
    """What to do at each step: two looks, and between them the host has its turn."""
    def at(number, step, processes):
        before = at_rest(nginx, processes, step)
        nginx_held = sum(bool(one and "state" in one) for one in before["nginx"])
        tell(f"held-{number}", {"number": number, "step": step, "nginx_held": nginx_held,
                                "state": look.whole(before), "uptime": time.monotonic()})
        wait_for(f"on-{number}")
        if how == "slip":                 # the last process of nginx, for the second look alone
            os.kill(nginx[-1], signal.SIGSTOP)
            time.sleep(0.05)
        after = quiet(look.look(nginx, processes))
        if how == "slip":
            os.kill(nginx[-1], signal.SIGCONT)
        changed = look.differences(before, after)
        tell(f"seen-{number}", {"changed": changed, "state": look.whole(after), "uptime": time.monotonic()})
        return False                      # nothing is killed here
    return at


def main(how):
    subprocess.run(["nginx"], check=True)
    while not (PID_FILE.exists() and PID_FILE.read_text().strip()):
        time.sleep(0.01)
    master = int(PID_FILE.read_text())
    server = mission.Server(master)
    while len(nginx := server.processes()) != 3:
        time.sleep(0.01)
    boot = Path("/proc/sys/kernel/random/boot_id")
    begun = boot.read_text()
    tell("ready", {"processes": len(nginx)})
    wait_for("begin")
    started_with = connections(server)
    names = {pid: f"worker {n}" if n else "master" for n, pid in enumerate(nginx)}
    done, code = held.run(command(how, master), names, at_step(how, nginx), stdout=subprocess.DEVNULL)
    tell("result", {"code": code, "steps": done, "sockets_of_each_worker": started_with,
                    "main_process": mission.alive(master), "same_start": boot.read_text() == begun,
                    "same_processes": server.processes() == nginx, "ending": look.ending(nginx)})


if __name__ == "__main__":
    NOTES.mkdir(exist_ok=True)
    try:
        main(*sys.argv[1:])
    except BaseException:                 # the host must hear of it: no verdict
        tell("broken", traceback.format_exc()[-1500:])
        raise
    while True:                           # the machine ends with its first program
        time.sleep(60)
