"""CRIU at the same instants: it saves running processes on ordinary Linux, and
is the nearest thing to what this test does with a whole machine. At each step
of the upgrade, while it is held there, CRIU is asked to save nginx and to
leave it running. First and last it saves nginx with nobody holding it, and puts
it back from that: this shows that CRIU works here.
Runs in a container, as root. Prints a line of JSON for each try.
usage: rival.py HOW FOLDER
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import held  # noqa: E402
import look  # noqa: E402
from instant import Upgrade, command  # noqa: E402


def criu(what, folder, *options):
    """(worked, seconds, what CRIU says is wrong)"""
    folder.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    done = subprocess.run(["criu", what, "--images-dir", str(folder), "--log-file", f"{what}.log", "-v4",
                           "--tcp-established", "--ext-unix-sk", *options], capture_output=True, text=True)
    log = folder / f"{what}.log"
    lines = log.read_text(errors="replace").splitlines() if log.exists() else done.stderr.splitlines()
    wrong = [line.partition(") ")[2] or line for line in lines if "Error" in line]
    return done.returncode == 0, round(time.monotonic() - began, 3), wrong[:4]


def save(master, folder, *options):
    """Saves nginx, all its processes, to `folder`. Without more options CRIU then ends it."""
    return criu("dump", folder, "--tree", str(master), *options)


def put_back(upgrade, folder):
    """nginx is ended by the save, and comes back from it. What its customers see."""
    worked, seconds, wrong = save(upgrade.master, folder)
    if worked:
        worked, more, wrong = criu("restore", folder, "--restore-detached")
        seconds += more
    customers = upgrade.customers.cut_off() if worked else ["not put back"]
    return {"try": "saved, ended and put back", "worked": worked, "seconds": round(seconds, 3),
            "says": wrong, "customers": customers}


def main(how, folder):
    """Tries a save before the upgrade, at each of its steps and after it, and then the way back."""
    folder, lines = Path(folder), []
    upgrade = Upgrade(how, None)

    def one(name, number=0):
        # Before the save, so that CRIU is not what is seen here.
        states = [look.process(pid) for pid in upgrade.nginx]
        worked, seconds, wrong = save(upgrade.master, folder / f"{number}-{name.split()[0]}", "--leave-running")
        lines.append({"how": how, "step": number, "name": name, "worked": worked, "seconds": seconds,
                      "held": [bool(state and state["held_by"]) for state in states], "says": wrong})

    def at(number, name, _processes):
        one(name, number)
        return False

    one("before the upgrade")
    done, code = held.run(command(how, upgrade.master), upgrade.names, at, stdout=subprocess.DEVNULL)
    one("after the upgrade", len(done) + 1)
    for line in lines:
        print(json.dumps(line))
    print(json.dumps({"how": how, "try": "the upgrade itself", "steps": len(done), "code": code,
                      "customers": upgrade.judge()}))
    fresh = {"how": how, **put_back(upgrade, folder / "back")}
    print(json.dumps(fresh))


if __name__ == "__main__":
    main(*sys.argv[1:])
