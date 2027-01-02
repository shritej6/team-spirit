"""Stands for `vx`, the command of Virtax, in the tests of the shell scripts.

These tests ask what a script leaves behind, so this file only keeps a list of the
machines, disks and networks that were made. Nothing runs in a machine, there are no
points and no time passes. `exec` succeeds and does nothing, but for the driver (see
`device`). engine/tests/fake_vx.py is another program, in which machines do run.

Files in the folder FAKE_VX:
things  the list of what there is, as JSON
calls   every call, one on a line
fail    written by a test: "machine exec 2" has the second `vx machine exec` refused
hang    the same, but the thing is made, and then the call does not answer for 30 s
hangs   made when such a call begins to hang, so that the test knows the moment
device  written by a test: the path here that stands for /dev/qpu0 in a machine. Then
        the words that load the driver are run here, with the tools of stage.py
"""
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

FOLDER = Path(os.environ["FAKE_VX"])
KINDS = ("machine", "disk", "network")


def option(words, name):
    """Every value that was given for this option."""
    return [words[at + 1] for at, word in enumerate(words) if word == name]


def refuse(why):
    sys.exit(f"error: {why}")


def planned(what, words):
    """Whether this call is the one that is to fail or to hang."""
    path = FOLDER / what
    if not path.exists():
        return False
    *wanted, number = path.read_text().split()
    calls = [line.split()[:2] for line in (FOLDER / "calls").read_text().splitlines()]
    return words[:2] == wanted and calls.count(wanted) == int(number)


def make(things, kind, words, **more):
    """Adds one thing. Ids count up over all kinds: disk-3 is followed by machine-4."""
    labels = dict(one.split("=", 1) for one in option(words, "--label"))
    number = max([int(one["id"].partition("-")[2]) + 1 for one in things], default=0)
    thing = {"id": f"{kind}-{number}", "kind": kind, "name": (option(words, "--name") or [""])[0], "labels": labels, **more}
    things.append(thing)
    return thing


def remove(things, kind, words):
    """Removes one thing. As Virtax does, it refuses a machine that runs, and a disk or a
    network that a machine has."""
    found = next((thing for thing in things if thing["id"] == words[2]), None) or refuse(f"no such {kind}: {words[2]}")
    if kind == "machine" and found["phase"] == "running":
        refuse("the machine cannot do this in the phase it is in")
    if any(found["id"] in (other.get("disk"), other.get("net")) for other in things):
        refuse(f"a machine has this {kind}")
    things.remove(found)
    if "--disks" in words:
        things[:] = [thing for thing in things if thing["id"] != found["disk"]]


def load_driver(words):
    """Runs the words that load the driver, if a test has written `device`. It refuses as `vx`
    would when they fail, for example when there is no /dev/qpu0 afterwards."""
    device = FOLDER / "device"
    script = next((word for word in words if "insmod" in word), None)
    if script and device.exists():
        path = device.read_text()
        done = subprocess.run(["sh", "-ec", script.replace("/dev/qpu0", path)], capture_output=True, text=True)
        if done.returncode:
            refuse(done.stderr.strip().replace(path, "/dev/qpu0"))


def act(things, words):
    """Does one command. Returns what `--json` prints, or nothing."""
    kind, verb = words[:2]
    if kind == "node":
        return {"members": [{"architecture": "x86-64"}]}
    if verb == "list":
        wanted = dict(one.split("=", 1) for one in option(words, "--label"))
        return {f"{kind}s": [one for one in things if one["kind"] == kind and wanted.items() <= one["labels"].items()]}
    if (kind, verb) == ("machine", "create"):
        net = (option(words, "--net") or ["="])[0].partition("=")[2]
        return make(things, kind, words, disk=words[2], net=net, phase="running")
    if verb in ("from-image", "copy", "create"):
        return make(things, kind, words)
    if verb == "remove":
        return remove(things, kind, words)
    there = {one["id"]: one for one in things}.get(words[3] if verb == "fs" else words[2])
    if there is None:
        refuse(f"no such {kind}")
    if verb == "exec":
        load_driver(words)
    if verb == "stop":
        there["phase"] = "stopped"
    return None


def main():
    words = sys.argv[1:]
    path = FOLDER / "things"
    with open(FOLDER / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with open(FOLDER / "calls", "a") as calls:
            calls.write(" ".join(words).replace("\n", " ") + "\n")
        if planned("fail", words):
            refuse("planned")
        things = json.loads(path.read_text()) if path.exists() else []
        answer = act(things, words)
        # Whole or not at all: Ctrl-C can come at any moment.
        (FOLDER / "things.part").write_text(json.dumps(things))
        os.replace(FOLDER / "things.part", path)
    if planned("hang", words):
        (FOLDER / "hangs").touch()
        time.sleep(30)
    if answer is not None and "--json" in words:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()
