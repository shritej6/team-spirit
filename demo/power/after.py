"""Runs in a machine that was started from a disk alone: what is there now?

Prints facts as one JSON object, and no verdict: rules.py gives that. It first
looks, and only then upgrades nginx again. usage: after.py HOW
"""
import hashlib
import json
import struct
import subprocess
import sys
import time
from pathlib import Path

import inside
from inside import mission

WAIT = 10                                 # seconds for nginx to start by itself
HOME = Path("/var/lib/qshield")
PAGE = b"a page\n"                        # as demo/upgrade/setup.sh wrote it


def nginx_by_itself():
    """The nginx that the machine's start command brought up, or None after WAIT seconds.
    It counts as started when it has a worker process and listens."""
    until = time.monotonic() + WAIT
    while time.monotonic() < until:
        try:
            server = mission.Server(int(inside.PID_FILE.read_text()))
            if len(server.processes()) > 1 and server.listening():
                return server
        except (OSError, ValueError, mission.Refused):
            pass
        time.sleep(0.1)
    return None


def compared(words, whole):
    """A file that was being written: how much of it is there? Linux can note
    its length before its words are on the disk. It then reads as zeros."""
    if words == whole:
        return "whole"
    if not words:
        return "empty"
    if not any(words):
        return "zeros"
    return "short" if whole.startswith(words) else "wrong bytes"


def left_over(server):
    """What the change left in the folder of the shield on the disk: one row for each file.
    A control file tells if the upgrade was switched on, a library how much of it is there."""
    found = []
    for base in sorted(HOME.glob("*-*")):
        for path in sorted(base.rglob("*")):
            one = {"file": "/".join(path.relative_to(base).parts), "has_name_of_this_nginx":
                   server is not None and server.base == base}
            if path.name == "control":
                words = path.read_bytes()
                # 256 bytes when it is whole. The second number in it is 1 once it is switched on.
                one["is"] = "whole" if len(words) == 256 else "empty" if not words else "short"
                one["says_upgraded"] = len(words) >= 8 and struct.unpack("II", words[:8])[1] == 1
            elif path.is_file() and path.suffix == ".so":
                one["is"] = compared(path.read_bytes(), (mission.SHIELD / "build" / path.name).read_bytes())
            found.append(one)
    return found


def loose():
    """How much is there of the file that was written at the save and never synced."""
    if not inside.LOOSE.exists():
        return "absent"
    return compared(inside.LOOSE.read_bytes(), inside.LOOSE_TEXT.encode())


def journal():
    """What the kernel said of the file system when it came up, such as "recovery complete"."""
    said = subprocess.run(["dmesg"], capture_output=True, text=True).stdout.splitlines()
    return [line.partition("] ")[2] for line in said if "EXT4-fs" in line]


def claims(server, address):
    """The key exchange that new customers get, and the state that the shield reports."""
    try:
        said = mission.shield.status(server)["state"]
        seen = sorted({mission.chosen(address) for _ in range(8)})
    except (mission.Refused, mission.NoAnswer) as error:
        said, seen = f"no answer: {error}", []
    return {"key_exchange": seen, "shield_says": said}


def again(server, how):
    """New customers come, and the upgrade runs once more. Returns what goes wrong, in words."""
    try:
        customers = mission.Customers(server)
        customers.ask_before()
        wrong = inside.undo(server.master) if how == "undo" else []
        how = "cut" if how not in ("now", "before") else how     # `cut`: then the fixed one
        return wrong + mission.again(customers, server.master, how) + customers.main_process()
    except (*mission.LOST, SystemExit) as error:
        return [f"after the start: {error}"]


def main(how):
    """Prints all facts. `left_over` is read before the second upgrade changes the folder."""
    server = nginx_by_itself()
    facts = {"boot": inside.boot_id(), "uptime": inside.uptime(),
             "memory_notes": sorted(path.name for path in inside.NOTES.glob("*") if path.name != "nginx"),
             "journal": journal(), "loose": loose(), "left_over": left_over(server),
             "nginx_runs": server is not None, "nginx_said": (inside.NOTES / "nginx").read_text()[-400:]}
    if server:
        address = server.listening()[0]
        facts["page"] = mission.ask_new(address, page_expected())
        facts |= claims(server, address)
        facts["again"] = again(server, how)
        facts["left_over_then"] = left_over(server)
    print(json.dumps(facts))


def page_expected():
    """The status and hash of the right page, in the form in which a customer reports it."""
    return f"200 {hashlib.sha256(PAGE).hexdigest()}"


if __name__ == "__main__":
    main(*sys.argv[1:])
