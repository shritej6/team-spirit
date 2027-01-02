#!/usr/bin/env python3
"""Stands for `vx change`, the command that changes several machines or none, in tests.

  vx change begin MACHINE... [--ripple] [--key TEXT] [--limit 30] [--most 8] [--wait 30s] --json
  vx change exec ID MACHINE -- COMMAND
  vx change commit ID | abort ID [--wait 30s] | status ID --json

Everything is in the folder FAKE_CHANGE. A machine is a folder of files, a copy is a copy
of that folder, and the log is a list in the file `things`. Each entry of the log is
written whole before the next one. So a call may be killed anywhere, as the real one.
The servers do not need the caller: what it left undone goes on at the next call.

It has no memory of a machine, no network, no packets and no time of its own. It shows
what a caller sees. It proves nothing about Virtax.

These words exist only here, to set up a test:
  machine boot NAME [--on SERVER]    machine list    machine exec MACHINE -- COMMAND
  server lose SERVER     it is silent from now on      server back SERVER
  call MACHINE -- COMMAND     inside `change exec`: the copy reaches another machine
  log                    the entries of the log

  FAKE_DIES=N         kills this call when it has written N entries, 0 is before the first
  FAKE_LOSES="N S"    server S is silent once this call has written N entries
  FAKE_LIMIT_MS       the time limit of a change, in place of --limit
  FAKE_WAIT           seconds that a call waits for the servers, 1 unless given. It stands
                      for --wait, which the fake takes and does not use
  FAKE_PLANT          wrong on purpose. `early-done`: success while a server is silent.
                      `one-by-one`: each machine is decided alone
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

# The states of a change, and what the command ends with. Nobody has signed them yet, so
# they are named here and nowhere else. `shown` has the fields of the answer.
HOLDING, OPEN, CLOSING = "holding", "open", "closing"
COMMITTED, ABORTED, DONE = "committed", "aborted", "done"
CANCELLED, NOT_KNOWN = 1, 2  # and 0 is done
# Virtax's own codes for a call that it refuses: cli/src/failure.rs in version 0.1.29.
REFUSED = {"invalid": 2, "missing": 3, "conflict": 4, "exhausted": 5, "unavailable": 7}
NOT_RUN = 125  # an exec whose command was not run

FOLDER = Path(os.environ.get("FAKE_CHANGE", "."))
MOST, LIMIT = 8, 30  # machines in one change, and the seconds it may take to its decision
INGRESS = "ingress-0"
SERVERS = ("worker-0", "worker-1", INGRESS)
PLANT = os.environ.get("FAKE_PLANT")
written = 0  # entries, by this call


class Refused(Exception):
    """A call that changed nothing, with the kind and the reason that `vx` prints."""


def new_things() -> dict:
    """An empty cluster. `confirmed` is the last entry that is in force on a server."""
    return {"machines": {}, "changes": {}, "log": [],
            "servers": {name: {"silent": False, "confirmed": 0} for name in SERVERS}}


@contextlib.contextmanager
def cluster():
    """The state, under a lock. It is saved whole, and only if nothing was refused."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    with open(FOLDER / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = FOLDER / "things"
        things = json.loads(path.read_text()) if path.exists() else new_things()
        yield things
        path.with_suffix(".new").write_text(json.dumps(things))
        path.with_suffix(".new").rename(path)


def log(things: dict, entry: str, change: dict, **fields: object) -> None:
    """Adds an entry. FAKE_LOSES takes its server away in the same moment."""
    global written
    written += 1
    things["log"].append({"position": len(things["log"]) + 1, "entry": entry, "id": change["id"], **fields})
    when, server = (os.environ.get("FAKE_LOSES") or "-1 none").split()
    if written == int(when):
        things["servers"][server]["silent"] = True


def die_if_asked() -> None:
    """Kills this call as FAKE_DIES says. The state is saved and the lock is free."""
    if written == int(os.environ.get("FAKE_DIES", -1)):
        os.kill(os.getpid(), signal.SIGKILL)


def copied(files: str) -> str:
    """A copy of the files of a machine, in a folder with a new name."""
    new = f"files-{uuid.uuid4().hex[:12]}"
    shutil.copytree(FOLDER / files, FOLDER / new, symlinks=True)
    return new


def silent(things: dict, server: str) -> bool:
    """Whether nothing is heard from the server."""
    return things["servers"][server]["silent"]


def swap(things: dict, member: dict) -> None:
    """The copy's files become those of the machine, which keeps its id, name and address."""
    things["machines"][member["machine"]]["files"] = member["files"]


def abort(things: dict, change: dict, why: str) -> None:
    """Cancels a change that is not decided. The originals are as they were."""
    change.update(state=ABORTED, why=why)
    log(things, "AbortChange", change, why=why)


def copy_one(things: dict, change: dict) -> bool:
    """Holds and copies the next machine, if its server answers."""
    for member in change["members"]:
        machine = things["machines"][member["machine"]]
        if member["state"] == "holding" and not silent(things, machine["on"]):
            member.update(state="copied", files=copied(machine["files"]))
            log(things, "CopyChange", change, machine=member["machine"], copy=member["copy"])
            if all(other["state"] == "copied" for other in change["members"]):
                change["state"] = OPEN
            return True
    return False


def save_one(things: dict, change: dict) -> bool:
    """Notes that the save of one more copy is whole. The last of these entries decides,
    and swaps all machines at once."""
    left = [member for member in change["members"] if member["state"] == "copied"]
    for member in left:
        if silent(things, things["machines"][member["machine"]]["on"]):
            continue
        member["state"] = "saved"
        log(things, "Saved", change, machine=member["machine"])
        if PLANT == "one-by-one":
            swap(things, member)
        if len(left) == 1:
            change["state"] = COMMITTED
            for each in change["members"]:
                swap(things, each)
        return True
    return False


def open_one(things: dict, change: dict) -> bool:
    """Lets the next machine run: on its server, or on another one if that is silent and
    has no ticket. It has lost its memory if it was never saved."""
    for member in change["members"]:
        machine = things["machines"][member["machine"]]
        if member["state"] == "opened":
            continue
        if not silent(things, machine["on"]):
            token = uuid.uuid4().hex[:12]
            log(things, "OpenMember", change, machine=member["machine"], on=machine["on"], token=token)
            member["state"] = "opened"
            machine.update(state="running", change=None, opening=token)
            return True
        others = [name for name in SERVERS if name != INGRESS and not silent(things, name)]
        if others:
            log(things, "TakeOver", change, machine=member["machine"], **{"from": machine["on"]},
                lives=others[0], why=f"{machine['on']} is silent")
            member["memory_kept"] = member["state"] != "holding"
            machine["on"] = others[0]
            return True
    return False


def waiting_for(things: dict, change: dict) -> list[str]:
    """The servers that this change waits for, by name."""
    state, members = change["state"], change["members"]
    if change["ended"] or state == OPEN:
        return []
    if state in (HOLDING, CLOSING):
        late = [one for one in members if one["state"] == ("holding" if state == HOLDING else "copied")]
    else:
        late = [one for one in members if one["state"] != "opened"]
    if late or state != COMMITTED:
        return sorted({things["machines"][one["machine"]]["on"] for one in late})
    position = change.get("opened_at", len(things["log"]))
    return [name for name in change["servers"] if things["servers"][name]["confirmed"] < position]


def end(things: dict, change: dict) -> bool:
    """Ends a change whose machines all run. A commit is done only when each server that
    matters has said that the entries are in force there."""
    now_on = {things["machines"][one["machine"]]["on"] for one in change["members"]}
    change["servers"] = sorted({*change["servers"], *now_on})
    change.setdefault("opened_at", len(things["log"]))
    for server in things["servers"].values():
        if not server["silent"]:
            server["confirmed"] = len(things["log"])
    if waiting_for(things, change):
        return False
    log(things, "EndChange", change)
    change["ended"] = True
    if change["state"] == COMMITTED:
        change["state"] = DONE
    return True


def go_on(things: dict, change: dict) -> bool:
    """Writes the next entry that the servers would write by themselves. False if there is
    none: the change has ended, waits for its caller, or waits for a silent server."""
    if change["ended"]:
        return False
    if change["state"] in (HOLDING, OPEN, CLOSING) and time.time() > change["until"]:
        abort(things, change, "the time limit has passed")
        return True
    if change["state"] in (COMMITTED, ABORTED):
        return open_one(things, change) or (
            all(one["state"] == "opened" for one in change["members"]) and end(things, change))
    return save_one(things, change) if change["state"] == CLOSING else copy_one(things, change)


def settle(identity: str, until: tuple[str, ...] = ()) -> dict:
    """Lets the servers work until the change has ended or is in one of these states, or
    until FAKE_WAIT is over. Returns the change as the answer shows it."""
    limit = time.monotonic() + float(os.environ.get("FAKE_WAIT", 1))
    while True:
        with cluster() as things:
            change = found(things, identity)
            moved = go_on(things, change)
            answer, over = shown(things, change), change["ended"] or change["state"] in until
        die_if_asked()
        if over or not moved and time.monotonic() > limit:
            return answer
        if not moved:
            time.sleep(0.02)


def shown(things: dict, change: dict) -> dict:
    """What `--json` prints, in the form of Virtax: what does not apply is left out."""
    answer = {
        "id": change["id"], "state": change["state"], "ended": change["ended"], "why": change["why"],
        "key": change["key"], "ripple": change["ripple"], "membership": len(change["members"]),
        "waitingFor": waiting_for(things, change),
        "members": [{
            "machine": one["machine"], "name": things["machines"][one["machine"]]["name"], "copy": one["copy"],
            "on": things["machines"][one["machine"]]["on"], "state": one["state"], "memoryKept": one["memory_kept"],
            **({"askedBy": one["asked_by"]} if one["asked_by"] else {})} for one in change["members"]]}
    return {name: value for name, value in answer.items() if value is not None}


def found(things: dict, identity: str) -> dict:
    """The change with this id."""
    if identity not in things["changes"]:
        raise Refused("missing", f"there is no change {identity}")
    return things["changes"][identity]


def machine_of(things: dict, word: str) -> dict:
    """The machine with this id or name."""
    for machine in things["machines"].values():
        if word in (machine["id"], machine["name"]):
            return machine
    raise Refused("missing", f"there is no machine {word}")


def join(change: dict, machine: dict, asked_by: str | None) -> None:
    """Holds one more machine for this change."""
    if machine["change"]:
        raise Refused("conflict", f"{machine['name']} is in the change {machine['change']}")
    change["members"].append({"machine": machine["id"], "copy": f"machine_{uuid.uuid4().hex[:12]}",
                              "asked_by": asked_by, "state": "holding", "memory_kept": True})
    change["servers"] = sorted({*change["servers"], machine["on"]})
    machine.update(state="hibernated", change=change["id"], opening=None)


def number(options: dict, name: str, most: int, unless: int) -> int:
    """The value of an option that is a number from 1 to `most`."""
    given = options.get(name, str(unless))
    if not given.isdecimal() or not 1 <= int(given) <= most:
        raise Refused("invalid", f"{name} is a number from 1 to {most}")
    return int(given)


def begin(words: list[str], options: dict) -> tuple[dict, int]:
    """Holds and copies the machines. It returns when all originals are saved whole. The same
    key finds the same change again. Without one the command makes a key of its own."""
    ripple, key = "--ripple" in options, options.get("--key") or uuid.uuid4().hex
    most, limit = number(options, "--most", MOST, MOST), number(options, "--limit", 600, LIMIT)
    with cluster() as things:
        machines = [machine_of(things, word) for word in words]
        names = {machine["id"] for machine in machines}
        if not machines or len(names) != len(machines):
            raise Refused("invalid", "name each machine once, and at least one")
        if len(machines) > most:
            raise Refused("exhausted", f"this change has at most {most} machines")
        change = next((one for one in things["changes"].values() if one["key"] == key), None)
        if change and (names != set(change["first"]) or ripple != change["ripple"]):
            raise Refused("conflict", "this key belongs to a change of other machines")
        if change is None:
            limit_ms = int(os.environ.get("FAKE_LIMIT_MS", 1000 * limit))
            change = {"id": f"change_{uuid.uuid4().hex[:12]}", "state": HOLDING, "key": key, "ripple": ripple,
                      "first": sorted(names), "most": most, "members": [], "servers": [INGRESS], "why": None, "ended": False,
                      "until": time.time() + limit_ms / 1000}
            for machine in machines:
                join(change, machine, None)
            things["changes"][change["id"]] = change
            log(things, "BeginChange", change, machines=[one["id"] for one in machines], ripple=ripple,
                limit_ms=limit_ms, most=most, key=key)
    die_if_asked()
    answer = settle(change["id"], (OPEN,))
    return answer, 0 if answer["state"] == OPEN else code(answer)


def code(answer: dict) -> int:
    """What `commit` and `status` end with. Only a change that is done is a success."""
    if answer["state"] == DONE or PLANT == "early-done" and answer["state"] == COMMITTED:
        return 0
    return CANCELLED if answer["state"] == ABORTED else NOT_KNOWN


def commit(identity: str) -> tuple[dict, int]:
    """Decides for the copies. Asking again never decides again."""
    settle(identity, (OPEN, CLOSING, COMMITTED))
    with cluster() as things:
        change = found(things, identity)
        if change["state"] == OPEN and all(one["state"] == "copied" for one in change["members"]):
            change["state"] = CLOSING
            log(things, "CommitChange", change, membership=len(change["members"]))
    die_if_asked()
    answer = settle(identity)
    return answer, code(answer)


def cancel(identity: str) -> tuple[dict, int]:
    """Cancels a change. Ends with 0 when it is cancelled and all originals run again."""
    with cluster() as things:
        change = found(things, identity)
        if change["state"] in (COMMITTED, DONE):
            raise Refused("conflict", "the change is decided, and can no longer be cancelled")
        if change["state"] != ABORTED:
            abort(things, change, "asked")
    die_if_asked()
    answer = settle(identity)
    return answer, 0 if answer["ended"] else NOT_KNOWN


def member_files(identity: str, word: str) -> tuple[str, str]:
    """The id of a member, and the files of its copy, while the change is open."""
    with cluster() as things:
        change, machine = found(things, identity), machine_of(things, word)
        if change["state"] != OPEN:
            raise Refused("conflict", f"the change is {change['state']}, and not open")
        member = next((one for one in change["members"] if one["machine"] == machine["id"]), None)
        if member is None:
            raise Refused("missing", f"{word} is not in the change {identity}")
        return machine["id"], member["files"]


def run(files: str, command: list[str], **more: str) -> int:
    """Runs a command in the folder of a machine. Returns its exit code, as `vx` does."""
    if not command:
        raise Refused("invalid", "a command must follow --")
    return subprocess.run(command, cwd=FOLDER / files, env=os.environ | more, check=False).returncode


def execute(identity: str, word: str, command: list[str]) -> int:
    """Runs a command in the copy of a member."""
    settle(identity, (OPEN,))
    machine, files = member_files(identity, word)
    return run(files, command, FAKE_ID=identity, FAKE_FROM=machine)


def call(word: str, command: list[str]) -> int:
    """A copy reaches another machine. With --ripple that one is held, copied and joins.
    Without it nobody answers. Above the limit the whole change is cancelled."""
    identity = os.environ["FAKE_ID"]
    with cluster() as things:
        change, machine = found(things, identity), machine_of(things, word)
        if machine["change"] != identity:
            if not change["ripple"]:
                raise Refused("unavailable", f"{word} has no copy, and nothing leaves the change")
            if change["state"] != OPEN:
                raise Refused("conflict", f"the change is {change['state']}, and not open")
            if len(change["members"]) == change["most"]:
                abort(things, change, f"it reaches more than {change['most']} machines")
            else:
                join(change, machine, os.environ["FAKE_FROM"])
                change["state"] = HOLDING
                log(things, "JoinChange", change, machine=machine["id"],
                    asked_by=os.environ["FAKE_FROM"], address=machine["address"])
    die_if_asked()
    settle(identity, (OPEN,))
    return run(member_files(identity, word)[1], command, FAKE_FROM=machine["id"])


def boot(name: str, server: str) -> dict:
    """Makes a machine with an empty folder."""
    with cluster() as things:
        if server not in SERVERS or server == INGRESS:
            raise Refused("missing", f"there is no worker {server}")
        if any(machine["name"] == name for machine in things["machines"].values()):
            raise Refused("conflict", f"the name {name} is used")
        machine = {"id": f"machine_{uuid.uuid4().hex[:12]}", "name": name, "on": server, "state": "running",
                   "address": f"10.0.0.{len(things['machines']) + 2}", "change": None, "opening": None,
                   "files": f"files-{uuid.uuid4().hex[:12]}"}
        (FOLDER / machine["files"]).mkdir()
        things["machines"][machine["id"]] = machine
        return machine


def execute_outside(word: str, command: list[str]) -> int:
    """Runs a command in a machine itself, as its clients see it."""
    with cluster() as things:
        machine = machine_of(things, word)
        if machine["state"] != "running" or silent(things, machine["on"]):
            raise Refused("unavailable", f"{word} does not answer now")
    return run(machine["files"], command)


def server(name: str, is_silent: bool) -> dict:
    """Takes a server away, or brings it back."""
    with cluster() as things:
        if name not in things["servers"]:
            raise Refused("missing", f"there is no server {name}")
        things["servers"][name]["silent"] = is_silent
        return things["servers"][name]


def act(words: list[str], options: dict, command: list[str]) -> tuple[object, int]:
    """Does one command. Returns what it prints, or None, and its exit code."""
    match words:
        case ["change", "begin", *machines]:
            return begin(machines, options)
        case ["change", "exec", identity, machine]:
            return None, execute(identity, machine, command)
        case ["change", "commit", identity]:
            return commit(identity)
        case ["change", "abort", identity]:
            return cancel(identity)
        case ["change", "status", identity]:
            answer = settle(identity, (OPEN,))
            return answer, code(answer)
        case ["machine", "boot", name]:
            return boot(name, options.get("--on", SERVERS[0])), 0
        case ["machine", "list"]:
            with cluster() as things:
                return {"machines": list(things["machines"].values())}, 0
        case ["machine", "exec", machine]:
            return None, execute_outside(machine, command)
        case ["server", "lose" | "back" as what, name]:
            return server(name, what == "lose"), 0
        case ["call", machine]:
            return None, call(machine, command)
        case ["log"]:
            with cluster() as things:
                return {"log": things["log"]}, 0
    raise Refused("invalid", f"fake vx knows no {' '.join(words)}")


def read(given: list[str]) -> tuple[list[str], dict, list[str]]:
    """The words, the options and the command after `--`."""
    place = given.index("--") if "--" in given else len(given)
    words, options, before = [], {}, iter(given[:place])
    for word in before:
        if word in ("--key", "--on", "--wait", "--limit", "--most"):
            options[word] = next(before, None)
            if options[word] is None:
                raise Refused("invalid", f"{word} needs a value")
        elif word in ("--json", "--ripple"):
            options[word] = True
        elif word.startswith("--"):
            raise Refused("invalid", f"fake vx knows no {word}")
        else:
            words.append(word)
    return words, options, given[place + 1:]


def main() -> int:
    """Prints the answer as JSON, with or without --json. A refusal goes to stderr."""
    die_if_asked()
    try:
        answer, ends_with = act(*read(sys.argv[1:]))
    except Refused as refused:
        kind, reason = refused.args
        print(json.dumps({"failure": kind, "reason": reason}), file=sys.stderr)
        return NOT_RUN if "exec" in sys.argv[2:3] else REFUSED[kind]
    if answer is not None:
        print(json.dumps(answer))
    return ends_with


if __name__ == "__main__":
    sys.exit(main())
