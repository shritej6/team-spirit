"""Runs in the machine: customers of nginx, and a change that is held at a step.

The machine is saved first while this program waits for its order, so each
change begins in a copy of the same machine. Held at its step, the change waits,
and that instant is saved once or more. In a copy with memory the change is then
killed, and demo/upgrade/mission.py judges what the customers see.

All notes are in /run/power, which is memory: the disk does not change for them.
usage: inside.py count HOW   write down the steps of a planted fault
       inside.py wait        get the customers, wait for the order, obey it
HOW is now, before or cut, as in demo/upgrade; or config, page or part (torn.py);
or undo: the fixed upgrade, and `shield.py undo` is tried after it was stopped.
"""
import json
import secrets
import subprocess
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "upgrade"))
import mission  # noqa: E402
import torn  # noqa: E402

NOTES = Path("/run/power")
LOOSE = Path("/var/lib/power-loose")      # written at the held step, never synced
LOOSE_TEXT = "written just before the save, and never synced\n"
PID_FILE = Path("/run/nginx.pid")


def steps_file(how):
    """The file with the steps of this change. `undo` has those of the fixed upgrade."""
    how = "now" if how == "undo" else how
    return (HERE if how in torn.TARGETS else HERE.parent / "upgrade") / f"steps-{how}"


def tell(name, value):
    """Writes a note for the host. It is there whole or not at all: the host looks at any time."""
    (NOTES / "new").write_text(json.dumps(value) + "\n")
    (NOTES / "new").rename(NOTES / name)


def wait_for(name):
    """Waits until a note is there, and returns it."""
    while not (NOTES / name).exists():
        time.sleep(0.02)
    return json.loads((NOTES / name).read_text())


def boot_id():
    """The name that Linux draws at each start. A copy with memory keeps it."""
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def uptime():
    """Seconds since this machine started."""
    return float(Path("/proc/uptime").read_text().split()[0])


def hold(_seconds=0):
    """Holds the change at its step until the host says to kill it. Also leaves the unsynced file."""
    LOOSE.write_text(LOOSE_TEXT)
    tell("held", uptime())
    wait_for("kill")


def undo(master):
    """Runs `shield.py undo`, as a person who finds the upgrade stopped halfway and wants to
    go back. Returns what goes wrong, in words."""
    done = subprocess.run(mission.python(mission.SHIELD / "shield.py", "undo", "--pid", master),
                          capture_output=True, text=True)
    if done.returncode == 0 and json.loads(done.stdout)["state"] == "old":
        return []
    return [f"undo does not work: {(done.stdout.strip() or done.stderr.strip())[-200:]}"]


def extend_mission():
    """Changes demo/upgrade/mission.py for this test. The mission kills a change at a
    step. Here the change first waits at that step until the host tells it, and one that
    is not killed waits after its last step. The planted faults of torn.py are added."""
    run, command, again = mission.steps.run, mission.command, mission.again

    def held_run(words, names, kill_at=None, late=0, **options):
        """Without a step to kill at, the change runs to its end and is held there."""
        done = run(words, names, kill_at, late, **options)
        if kill_at is None:
            hold()
        return done

    def any_command(how, master):
        if how in torn.TARGETS:
            return mission.python(HERE / "torn.py", how)
        return command("now" if how == "undo" else how, master)

    def any_again(customers, master, how):
        # After a planted fault the second upgrade is the fixed shield, as after `cut`.
        wrong = undo(master) if how == "undo" else []
        return wrong + again(customers, master, how if how in ("now", "before") else "cut")

    # steps.run sleeps just before it kills: that sleep is now the wait for the host.
    mission.steps.time = SimpleNamespace(sleep=hold)
    mission.steps.run, mission.command, mission.again = held_run, any_command, any_again


def count(how):
    """Writes down the steps of a planted fault. Ends with an error if the change fails."""
    done, code = mission.steps.run(mission.python(HERE / "torn.py", how), {})
    if code:
        raise SystemExit(f"{how} ended with {code}")
    steps_file(how).write_text(json.dumps(done, indent=0) + "\n")


def wait():
    """The life of one copy: connect the customers, wait for the order, obey it, and leave
    the verdict as the note `result`. The base is saved between `ready` and `order`."""
    master = int(PID_FILE.read_text())
    customers = mission.Customers(mission.Server(master))
    customers.ask_before()
    me = {"marker": secrets.token_hex(8), "boot": boot_id(), "customers": len(customers.old)}
    tell("ready", me)
    order = wait_for("order")
    known, more = json.loads(steps_file(order["how"]).read_text()), {}
    if order.get("goes_on"):
        import asleep                     # it needs this file first
        passed, words, more = asleep.run(customers, master, order, known)
    else:
        extend_mission()
        passed, words = mission.future(customers, master, known, order["number"], order["how"])
    tell("result", {"passed": passed, "words": words, "facts": {**me, "boot_now": boot_id(), **more}})


def main(what, *words):
    if what == "count":
        return count(*words)
    try:
        wait()
    except BaseException:                 # the host must hear of it: no verdict
        tell("broken", traceback.format_exc()[-1500:])
        raise


if __name__ == "__main__":
    sys.modules["inside"] = sys.modules["__main__"]     # asleep.py uses this one
    main(*sys.argv[1:])
