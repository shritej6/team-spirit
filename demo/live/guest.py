"""Runs in the machine: customers of a running nginx, and the killed upgrade.

The customers work all the time. So a machine that is copied is copied in the
middle of its work. In a copy, a file tells this program what the copy is for. The
live machine never gets such a file: there the customers just go on.

usage: guest.py driver                    loads the driver of /dev/qpu0
       guest.py serve STATE HOW           HOW is the upgrade: now, or cut (planted)
       guest.py look                      what runs now, and what is on the disk
       guest.py door                      can this machine reach the one outside?
"""
import ctypes
import hashlib
import json
import os
import socket
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import mission as upgrade  # noqa: E402
import states  # noqa: E402
from nginx import HOME, Server  # noqa: E402

RUN = Path("/run/live")
ASKED = Path("/go")                       # scripts/explore.sh makes it
DISK = ("/etc/nginx", "/usr/sbin/nginx", "/usr/lib/x86_64-linux-gnu/libssl.so.3",
        "/usr/lib/x86_64-linux-gnu/libcrypto.so.3", "/usr/lib/x86_64-linux-gnu/libc.so.6")


def write(name, facts):
    """At once: a reader never sees half of it."""
    new = RUN / f"{name}.new"
    new.write_text(json.dumps(facts))
    new.rename(RUN / name)


def read(name):
    """A note from the folder of this experiment, which is in memory."""
    return json.loads((RUN / name).read_text())


def load_driver():
    """Loads the driver of the simulated quantum device. Ubuntu's small image has no insmod,
    so this makes the same system call: number 313 on x86-64, finit_module."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.syscall(313, os.open(HERE / "qpu.ko", os.O_RDONLY), b"", 0):
        raise SystemExit(f"the driver: {os.strerror(ctypes.get_errno())}")


def on_disk():
    """A hash over the files that a new start of nginx would use: their names, inode numbers,
    sizes and times, not their contents. A file that was replaced has another inode."""
    found = []
    for name in map(Path, DISK):
        for path in sorted(name.rglob("*")) if name.is_dir() else [name.resolve()]:
            stat = path.stat()
            found.append((str(path), stat.st_ino, stat.st_size, stat.st_mtime_ns))
    return hashlib.sha256(repr(found).encode()).hexdigest()[:16]


def process(pid):
    """Its number, when it started, and the program files that it uses."""
    started = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
    files = {line.split(maxsplit=5)[5] for line in Path(f"/proc/{pid}/maps").read_text().splitlines()
             if len(line.split(maxsplit=5)) == 6 and line.split(maxsplit=5)[5].startswith("/")}
    return {"process": pid, "started": started, "draining": states.draining(pid),
            "files": hashlib.sha256(repr(sorted(files)).encode()).hexdigest()[:16]}


def look():
    """Which server this is, and how it is now. Two equal looks: nothing changed."""
    master = states.master()
    server = Server(master)
    address = upgrade.shield.tls_ports(states.Serving(master))[0][0]
    boot = Path("/proc/sys/kernel/random/boot_id").read_text()
    return {"kernel": hashlib.sha256(boot.encode()).hexdigest()[:16],
            "processes": [process(pid) for pid in server.processes()],
            "disk": on_disk(),
            "old_files": [Path(name).name for name in states.old_files(master)],
            "shield_files": sorted(str(path.relative_to(HOME)) for path in HOME.rglob("*")),
            "key_exchange": upgrade.chosen(address)}


def door_is_open():
    """Whether this machine can reach the one outside. The live machine can. A copy has the
    same keys and the same connections as the live machine, so it must not."""
    host, port = read("door")
    try:
        with socket.create_connection((host, port), 2):
            return True
    except OSError:
        return False


def customers_of(master, tries=5):
    """Connects customers to nginx. Its processes are read one after the other, and one can end
    meanwhile. That is no state of a server, so it is looked at again."""
    for left in reversed(range(tries)):
        try:
            return upgrade.Customers(states.Serving(master))
        except FileNotFoundError:
            if not left:
                raise
            time.sleep(0.2)
    raise AssertionError("unreachable")


class Work:
    """The customers of this machine, at work, in the state that was asked for."""

    def __init__(self, state):
        self.downloads = states.make(state)
        self.master = states.master()
        self.customers = customers_of(self.master)
        self.old, self.new, self.rounds = Counter(), Counter(), 0

    def round(self):
        """Every customer asks once, a new one comes, and each download gets a little further."""
        customers = self.customers
        self.old += upgrade.together(lambda one: upgrade.ask(one[0], customers.page, one[1]),
                                     zip(customers.old, customers.ports))
        self.new[upgrade.ask_new(customers.address, customers.page)] += 1
        for download in self.downloads:
            download.little()
        self.rounds += 1

    def report(self, **more):
        """Writes down what the customers got until now."""
        write("served", {"rounds": self.rounds, "connections": len(self.customers.old),
                         "old": self.old, "new": self.new,
                         "downloaded": [download.got for download in self.downloads], **more})

    def finish_downloads(self):
        return [wrong for download in self.downloads for wrong in download.finish()]


def count(work, how):
    """One whole upgrade, in a copy made for this: its steps, and how it ends."""
    done, code = upgrade.upgrade(work.master, how)
    wrong = work.customers.cut_off()
    write("counted", {"steps": done, "code": code, "wrong": wrong,
                      "reply": upgrade.again(work.customers, work.master, how) if code else []})


def not_killed(work, steps, code, how):
    """An upgrade that is refused. The mission knows only those that end well."""
    done, ended = upgrade.upgrade(work.master, how)
    if done != steps or ended != code:
        raise SystemExit(f"the upgrade took other steps, or ended with {ended}: {done}")
    customers = work.customers
    wrong = (customers.cut_off() or upgrade.again(customers, work.master, how)
             or [f"the upgrade ended with {code}"]) + customers.main_process()
    return False, f"not killed: {'; '.join(wrong)} ({customers.counts()})"


def future(work, number, how):
    """One future, with the checks of demo/upgrade and the downloads besides. `number` is the
    step before which the upgrade is killed, and 0 is not killed. Returns (passed, words)."""
    known = read("steps")
    if number or not known["code"]:
        passed, words = upgrade.future(work.customers, work.master, known["steps"], number, how)
    else:
        passed, words = not_killed(work, known["steps"], known["code"], how)
    wrong = work.finish_downloads()
    return passed and not wrong, "; ".join([words, *wrong])


def question(work, how):
    """What the root of the kill test does: it asks the device once. At that question the engine
    copies the machine, once for every step of the upgrade, and each copy goes on from here."""
    from qpu import Qpu                   # only in a machine with the device
    work.customers.ask_before()
    qpu = Qpu()
    (number,) = qpu.draw("kill")
    facts = {"future": number, "closed": not door_is_open(), "look": look()}
    passed, words = future(work, number, how)
    qpu.verdict(passed, f"{words}\n{json.dumps(facts)}")


def serve(state, how):
    """Keeps the customers at work until a file says what this machine is for: `count`, the
    question of the kill test, or `finish` on the live machine."""
    work = Work(state)
    work.report()
    write("ready", {"state": state})
    while True:
        work.round()
        work.report()
        if (RUN / "count").exists():
            return count(work, how)
        if ASKED.exists():
            return question(work, how)
        if (RUN / "finish").exists():
            return work.report(finished=True, downloads_wrong=work.finish_downloads())
        time.sleep(0.02)


def main(what, *words):
    if what == "driver":
        load_driver()
    elif what == "serve":
        serve(*words)
    elif what == "look":
        print(json.dumps(look()))
    elif what == "door":
        print(json.dumps(door_is_open()))


if __name__ == "__main__":
    main(*sys.argv[1:])
