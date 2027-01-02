#!/usr/bin/env python3
"""Stands in for `vx`: machines are processes, a point is a copy of a memory.

It outlives the engine, as Virtax does, so an engine can be killed under it.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

FOLDER = Path(os.environ["FAKE_VIRTAX"])
CONFLICT = "the machine cannot do this in the phase it is in"
LOST_ANSWER = "the connection ended before the answer came"
HELD = "a worker has not let the disk go yet"
UNKEPT = "the point could not be kept, and never becomes ready"
NOT_YET = "the point is still being kept"
NO_ANSWER = "the server of this machine is lost"
WAITS = "it waits for room, without an end and without an error"
USED = "a machine has the disk as a block"
FULL = '{"failure":"exhausted","reason":"no worker has room for the machine"}'
ROOM = int(os.environ.get("FAKE_ROOM", 1000))
PIECES = int(os.environ.get("FAKE_PIECES", 1000))  # of the pool: each point takes two
PIECE = 64 << 20
HANGS = range(*map(int, os.environ.get("FAKE_HANGS", "0 0").split()))  # saves that never end, by number
STUCK = int(os.environ.get("FAKE_STUCK", 0))  # so many copies, the first ones, are never removed
MISSING = '{"failure":"missing","reason":"no such thing"}'
UNHEARD = os.environ.get("FAKE_UNHEARD")  # the first removal of this kind works, and its answer is lost
REFUSES = int(os.environ.get("FAKE_REFUSES", 0))  # so many removals of disks are refused, the first ones
# Copies that Virtax gives up as they start, by number, and what it says then.
DIES = range(*map(int, os.environ.get("FAKE_DIES", "0 0").split()))
DIES_OF = os.environ.get("FAKE_DIES_OF", "its monitor ended again and again")
ROOT = Path(__file__).resolve().parents[2]


def boot(machine: str) -> int:
    return subprocess.Popen(
        [sys.executable, "-m", "engine.tests.guest", str(FOLDER), machine],
        cwd=ROOT, start_new_session=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).pid


def make(things: dict, kind: str, name: str, **more: object) -> dict:
    thing = {"id": f"{kind}_{uuid.uuid4().hex[:12]}", "name": name, **more}
    things[kind].append(thing)
    return thing


def memory(identity: str) -> Path:
    return FOLDER / f"{identity}.json"


def lost(things: dict) -> set[str]:
    """The machines that never say they stopped: each one started from a point."""
    return {machine["id"] for machine in things["machine"] if "disk" in machine} if "FAKE_LOST" in os.environ else set()


def capture(things: dict, machine: str, name: str) -> dict:
    """A new point. The one of number FAKE_SLOW is still being kept when its
    machine is removed, and has then failed. Each is ready only after it was
    waited for FAKE_WAITS times. FAKE_UNKEPT: no copy of a machine can be saved."""
    with open(FOLDER / "captures", "a+") as captures:
        captures.write(".")
        number = captures.tell()
        slow = number == int(os.environ.get("FAKE_SLOW", 0))
    waits = int(os.environ.get("FAKE_WAITS", 0))
    copied = any(found["id"] == machine and "disk" in found for found in things["machine"])
    state = ("failed" if copied and "FAKE_UNKEPT" in os.environ
             else "being kept" if slow or waits else "ready")
    point = make(things, "point", name, of=machine, state=state, waits=-1 if slow else waits, number=number)
    point["disks"] = [{"name": "boot", "disk": "disk_of_point"}]
    shutil.copy(memory(machine), memory(point["id"]))
    return point


def wait_for(things: dict, point: str) -> object:
    place, found = next(there for there in enumerate(things["point"]) if there[1]["id"] == point)
    if found["number"] in HANGS or 2 * (place + 1) > PIECES:
        return WAITS
    if found["state"] == "being kept" and found["waits"] == 0:
        found["state"] = "ready"
    found["waits"] -= 1
    return {"ready": None, "being kept": NOT_YET, "failed": UNKEPT}[found["state"]]


def pool(things: dict) -> dict:
    """Large numbers come as text from Virtax in some answers, and not in others."""
    used = min(PIECES, 2 * len(things["point"])) * PIECE
    return {"reserve": PIECES // 4 * PIECE,
            "volumes": [{"volume": "local", "size": str(PIECES * PIECE), "used": used, "by": []}]}


def create(things: dict, disk: str, point: str, name: str) -> object:
    if disk == os.environ.get("FAKE_HELD"):
        return HELD
    if len(things["machine"]) >= ROOM:
        return FULL
    machine = make(things, "machine", name, disk=disk)
    if STUCK:
        things["copies"] = things.get("copies", 0) + 1
        machine["stuck"] = things["copies"] <= STUCK
    shutil.copy(memory(point), memory(machine["id"]))
    if DIES and counted("copies") in DIES:
        gone = {"phase": "stopped", "wanted": "stopped", "calledOff": {"doing": "start", "why": DIES_OF}}
        ended = subprocess.Popen(["true"])
        ended.wait()
        return machine.update(pid=ended.pid, **gone) or machine
    machine["pid"] = boot(machine["id"])
    return machine


def remove(things: dict, kind: str, identity: str) -> object:
    gone = next((found for found in things[kind] if found["id"] == identity), None)
    if gone is None:
        return MISSING
    if gone.get("stuck"):
        return CONFLICT
    if kind == "machine" and gone.setdefault("busy", int(os.environ.get("FAKE_BUSY", 0))):
        gone["busy"] -= 1
        return CONFLICT
    things[kind].remove(gone)
    if kind == "machine":
        with contextlib.suppress(ProcessLookupError):  # its program had ended
            os.kill(gone["pid"], signal.SIGKILL)
        for point in things["point"]:
            if point["of"] == identity and point["state"] == "being kept":
                point["state"] = "failed"
        # As in Virtax: the machine goes first, and a refusal for its disk comes after that.
        return remove_disk(things, gone["disk"]) if "disk" in gone else None
    if kind == UNHEARD and counted("unheard") == 1:
        return LOST_ANSWER
    return None


def counted(what: str) -> int:
    """How often this was asked for by now."""
    with open(FOLDER / what, "a+") as times:
        times.write(".")
        return times.tell()


def remove_disk(things: dict, disk: str) -> str | None:
    used = any(machine.get("disk") == disk for machine in things["machine"])
    if used or REFUSES and counted("refused") <= REFUSES:
        return USED
    return remove(things, "disk", disk)


def act(things: dict, words: list[str], name: str) -> object:
    match words:
        case ["machine" | "point" | "disk" as kind, "list"]:
            return {f"{kind}s": things[kind]}
        case ["machine", "stop", machine] if machine in lost(things):
            return NO_ANSWER
        case ["point", "wait", point]:
            return wait_for(things, point)
        case ["cluster", "pool"]:
            return pool(things)
        case ["disk", "wait", _] | ["machine", "stop", _]:
            return None
        case ["machine", "boot", program]:
            machine = make(things, "machine", name)
            if "FAKE_BOOT_DISK" in os.environ:
                machine["disk"] = make(things, "disk", "of the user")["id"]
            memory(machine["id"]).write_text(json.dumps({"program": program, "answers": []}))
            machine["pid"] = boot(machine["id"])
            return machine
        case ["machine", "capture", machine]:
            return capture(things, machine, name)
        case ["machine", "get", machine]:
            found = next(found for found in things["machine"] if found["id"] == machine)
            disks = [found["disk"]] if "disk" in found else []
            return found | {"shape": {"devices": [{"kind": "block", "disk": disk} for disk in disks]}}
        case ["machine" | "disk" as kind, "update", identity]:
            next(found for found in things[kind] if found["id"] == identity)["name"] = name
            return None
        case ["point", "get", point]:
            return next(found for found in things["point"] if found["id"] == point)
        case ["disk", "copy", _]:
            return make(things, "disk", name)
        case ["machine", "create", disk, point]:
            return create(things, disk, point, name)
        case ["disk", "remove", disk]:
            return HELD if "FAKE_HELD" in os.environ else remove_disk(things, disk)
        case ["machine" | "point" as kind, "remove", identity]:
            return remove(things, kind, identity)
    raise SystemExit(f"fake vx knows no {words}")


def asked(words: list[str], name: str) -> object:
    """One question to Virtax: nobody else is answered at the same time."""
    with open(FOLDER / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = FOLDER / "things"
        things = json.loads(path.read_text()) if path.exists() else {
            "machine": [], "point": [], "disk": []}
        answer = act(things, words, name)
        path.with_suffix(".new").write_text(json.dumps(things))
        path.with_suffix(".new").rename(path)
    return answer


def main() -> None:
    if os.environ.get("FAKE_DOWN") in sys.argv:
        sys.exit("no way to the cluster")
    words, options = [], {}
    given = iter(sys.argv[1:])
    for word in given:
        if word in ("--name", "--disks", "--point"):
            options[word] = next(given)
        elif not word.startswith("--"):
            words.append(word)
    if "--point" in options:
        words.append(options["--point"])
    if words[:2] == ["machine", "capture"]:  # the machines of a group at different times
        time.sleep(random.uniform(0, float(os.environ.get("FAKE_SPREAD", "0"))))
    while (answer := asked(words, options.get("--name", ""))) is WAITS:
        time.sleep(0.05)
    if answer is NO_ANSWER:
        time.sleep(60)
    if answer in (CONFLICT, FULL, HELD, LOST_ANSWER, MISSING, NOT_YET, UNKEPT, USED):
        sys.exit(answer)
    # A machine runs, and asks, before whoever started it hears its name.
    if words[:2] == ["machine", "create"]:
        time.sleep(float(os.environ.get("FAKE_LATE", "0")))
    if answer is not None:
        print(json.dumps(answer))


if __name__ == "__main__":
    main()
