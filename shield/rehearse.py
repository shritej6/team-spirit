#!/usr/bin/env python3
"""Tries an upgrade plan on a copy of a live Virtax machine, and only then on
the machine itself, if that is still as it was when it was copied.

usage: rehearse.py PLAN.json --machine ID [--dry-run]
The machine must hold this folder, with its build, in /opt/shield.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import signal
import sys
import time
from pathlib import Path

import judge
import shield
from nginx import HOME, PARTS as BUILT, Refused, Server, _maps
from plan import parse
from probe import NoAnswer, accepted
from virtax import Machine

GUEST = "/opt/shield"
INSIDE = "--in-machine"
LOOKS, PAUSE = 4, 0.5  # a worker that just started has not loaded all of its code yet
MISSING = "no such file"
TITLE = "nginx: master process "
# The settings that name another file which nginx reads when it loads its configuration.
NAMES_A_FILE = re.compile(r"\b(include|\w*ssl_(?:\w*certificate(?:_key)?|dhparam|crl|password_file"
                          r"|session_ticket_key|stapling_file))\s+([^;{}]+);")
# What must be the same. Numbers and the count of workers are not in it: a reload changes them.
OURS = ("answers", "state of the shield")  # the upgrade itself changes these
PARTS = ("main process", "code of the main process", "code of the workers", "configuration",
         "files of the shield", *OURS)


# --- In the live machine: what it is now, and the upgrade if that is still the same.

def _digest(path):
    """Of a file. One that is not there is said, one that cannot be read is a refusal."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return MISSING
    except OSError as error:
        raise Refused(f"{path} cannot be read: {error.strerror}") from None


def _code(pid, known):
    """Each program and library that the process runs: as it is in use, and as it is on
    the disk now. An update of a package changes the second one only."""
    found = {}
    for row in _maps(pid).splitlines():
        place, rights, _, device, inode, *name = row.split(maxsplit=5)
        if "x" not in rights or inode == "0":
            continue
        path, file = name[0].removesuffix(" (deleted)"), (device, inode, name[0])
        if file not in known:
            place = "-".join(f"{int(end, 16):x}" for end in place.split("-"))
            used = _digest(f"/proc/{pid}/map_files/{place}")
            if used == MISSING:  # the process ended, or let the file go
                continue
            known[file] = f"in use {used}, on the disk {_digest(path)}"
        found[path] = sorted({*found.get(path, ()), known[file]})
    return found


def _main_file(pid):
    """Where nginx's configuration begins: from its command line, or as it was built."""
    words = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    built = Path(f"/proc/{pid}/exe").read_bytes()
    found = {}
    for short, name in (("c", "conf-path"), ("p", "prefix")):
        given = re.search(rf"\s-{short}\s*(\S+)", words.removeprefix(TITLE.rstrip()))
        default = re.search(rf"--{name}=([^\s'\"\0]+)".encode(), built)
        found[name] = given[1] if given else default and default[1].decode()
    if not found["conf-path"]:
        raise Refused("it is not known where the configuration of nginx is")
    return os.path.join(found["prefix"] or "/", found["conf-path"])


def _configuration(main):
    """The main file, and each file that it or an included one names."""
    found, todo = {}, [main]
    if not Path(main).is_file():
        raise Refused(f"the configuration of nginx is not there: {main}")
    while todo:
        path = todo.pop()
        if path in found:
            continue
        found[path] = _digest(path)
        text = re.sub(r"(?m)(^|\s)#.*$", "", Path(path).read_text(errors="replace"))
        for setting, value in NAMES_A_FILE.findall(text):
            name = os.path.join(os.path.dirname(main), value.strip().strip("'\""))
            if setting == "include":
                todo += glob.glob(name)
            else:
                found.setdefault(name, _digest(name))
    return found


def _files(folder, names):
    return {str(path.relative_to(folder)): _digest(path) for path in names if path.is_file()}


def look(pid_file):
    """What decides whether a rehearsal still holds, by its parts. Changes nothing."""
    try:
        pid = Path(pid_file).read_text().strip()
        if not pid.isascii() or not pid.isdigit():
            raise Refused(f"no process number in {pid_file}")
        server = Server(int(pid))
        speaking, silent = shield.tls_ports(server)     # the slow part comes first
        answers = {f"{host}:{port}": accepted((host, port)) for host, port in speaking}
        known, workers = {}, {}
        for worker in server.processes()[1:]:
            for path, digests in _code(worker, known).items():
                workers[path] = sorted({*workers.get(path, ()), *digests})
        here = Path(__file__).resolve().parent
        return dict(zip(PARTS, (
            {"pid": pid, "start": server.base.name.partition("-")[2]}, _code(pid, known), workers,
            _configuration(_main_file(pid)),
            _files(here, [*here.glob("*.py"), *(here / "build" / name for name in BUILT)]),
            {**answers, **{f"{host}:{port}": "no TLS 1.3" for host, port in silent}},
            _files(HOME, server.base.rglob("*"))), strict=True))
    except (FileNotFoundError, ProcessLookupError) as error:
        raise Refused(f"no running nginx: {error.filename or error}") from None


def changes(before, now, upgraded=False):
    """What is not the same, in words. `upgraded`: without what the upgrade changes."""
    found = []
    for part in PARTS:
        if upgraded and part in OURS:
            continue
        names = sorted(name for name in {*before[part], *now[part]}
                       if before[part].get(name) != now[part].get(name)
                       and not (upgraded and name.startswith(f"{HOME}/")))
        if names:
            found.append(f"{part} ({', '.join(names)})")
    return found


def _mark(part):
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def _settled(pid_file, same):
    """(a look, whether it is the same). Looks again for a worker that is just starting."""
    for tried in range(LOOKS):
        if tried:
            time.sleep(PAUSE)
        begin, now = time.monotonic(), look(pid_file)
        if same(now):
            return now, begin
    return now, None


def apply_if_same(pid_file, groups, marks):
    """Looks, upgrades at once, and looks again. A change in between is undone."""
    now, begin = _settled(pid_file, lambda now: {part: _mark(now[part]) for part in PARTS} == marks)
    if begin is None:
        return {"changed": now}
    start, server = time.monotonic(), Server(int(now["main process"]["pid"]))
    reply = shield.apply(server, groups)
    end = time.monotonic()
    try:
        after, same = _settled(pid_file, lambda after: not changes(now, after, upgraded=True))
        why = "" if same else ", ".join(changes(now, after, upgraded=True))
    except (Refused, OSError) as error:
        why = str(error)
    if why:
        try:
            shield.undo(server)
        except (Refused, NoAnswer, OSError) as error:
            raise Refused(f"the server changed during the upgrade: {why}. "
                          f"It could not be switched back: {error}") from None
        raise Refused(f"the server changed during the upgrade, and was switched back: {why}")
    return {**reply, "took_ms": round((end - start) * 1000, 1),
            "looked_ms_before": round((start - begin) * 1000, 1)}


def in_machine(command, pid_file, groups="", marks=""):
    try:
        reply = look(pid_file) if command == "look" else \
            apply_if_same(pid_file, groups.split(":"), json.loads(marks))
    except (Refused, NoAnswer, OSError) as error:
        reply = {"error": str(error)}
    print(json.dumps(reply))
    return int("error" in reply or "changed" in reply)


# --- From any place that has `vx`.

def _json(done, what):
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Refused(f"{what} gave no answer: {done.stderr.strip()[-300:]}") from None


def _look(machine, pid_file):
    seen = _json(machine.run("python3", f"{GUEST}/rehearse.py", INSIDE, "look", pid_file),
                 "the look at the server")
    if "error" in seen:
        raise Refused(seen["error"])
    if set(seen) != set(PARTS):
        raise Refused("the look at the server is not whole")
    return seen


def rehearse(machine, plan, pid):
    """(facts, reasons to refuse). The real machine is copied, never changed."""
    with machine.copy() as copy:
        done = copy.run("python3", f"{GUEST}/trial.py", pid, ":".join(plan["groups"]))
        facts = _json(done, "the rehearsal")
    return facts, judge.problems(facts, plan)


def _apply(machine, plan, pid_file, seen):
    """The reply of the shield. The machine itself checks that it did not change."""
    marks = json.dumps({part: _mark(seen[part]) for part in PARTS})
    try:
        reply = _json(machine.run("python3", f"{GUEST}/rehearse.py", INSIDE, "apply", pid_file,
                                  ":".join(plan["groups"]), marks), "the shield")
    except Refused as error:
        raise Refused(f"{error}. It is not known whether the server was upgraded: "
                      "ask it with shield.py status") from None
    if "changed" in reply:
        raise Refused("the server is not as it was when it was copied, so nothing was done: "
                      f"{', '.join(changes(seen, reply['changed']))}. Rehearse again")
    return reply


def carry_out(machine, text, dry_run=False, pid_file="/run/nginx.pid"):
    """Check, look, rehearse, judge, apply. Returns a report; `applied` says how it ended."""
    report = {"applied": False, "rehearsed": False}
    try:
        plan = parse(text)
        seen = _look(machine, pid_file)     # before the copy: what changes from now on is seen
        report["facts"], report["refused"] = rehearse(machine, plan, seen["main process"]["pid"])
        report["rehearsed"] = True
        if report["refused"] or dry_run:
            return report
        report["reply"] = _apply(machine, plan, pid_file, seen)
        report["applied"] = report["reply"].get("state") == "new"
        if not report["applied"]:
            report["refused"] = [report["reply"].get("error", "unknown reply")]
    except Refused as error:
        report["refused"] = [str(error)]
    return report


def _stop(number, _frame):
    """So that the copy is removed when somebody ends this program."""
    raise SystemExit(128 + number)


def main():
    if sys.argv[1:2] == [INSIDE]:
        return in_machine(*sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("plan", help="file with the plan, - for standard input")
    parser.add_argument("--machine", required=True)
    parser.add_argument("--pid-file", default="/run/nginx.pid")
    parser.add_argument("--dry-run", action="store_true", help="stop after the rehearsal")
    args = parser.parse_args()
    for name in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(name, _stop)
    with (sys.stdin if args.plan == "-" else open(args.plan)) as f:
        report = carry_out(Machine(args.machine), f.read(), args.dry_run, args.pid_file)
    print(json.dumps(report, indent=1))
    return 0 if report["applied"] or (args.dry_run and not report["refused"]) else 1


if __name__ == "__main__":
    sys.exit(main())
