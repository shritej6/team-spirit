"""States that a server gets into in ordinary work, and that a restart ends.

They were chosen before any of them was tried. docs/LIVE.md lists them, with what we
expected and what came. Every maker checks that the machine really is in the state of
its name. Runs in the machine. A maker returns the downloads that go on in its state.
"""
import hashlib
import os
import subprocess
import time
from http.client import HTTPResponse
from pathlib import Path

import mission as upgrade
from nginx import HOME, Server

PID_FILE = Path("/run/nginx.pid")
DEBS = Path("/opt/live/debs")
CONFIG = Path("/etc/nginx/conf.d")
BIG = Path("/var/www/html/big")
WORKERS, RELOADS, REQUESTS = 2, 50, 5000
# Where an upgrade by the older shield is broken off: the number of the step, its
# name, and what it leaves. Each leaves nginx in service. The numbers are those of
# results/upgrade-killed-before.jsonl.
OLDER = {"older-43": (43, "start a program", "only the main process is changed"),
         "older-50": (50, "write /proc/worker 1/mem", "a worker with its signals blocked"),
         "older-60": (60, "write the stack of worker 1", "a worker that crashed and was replaced"),
         "older-91": (91, "open /var/lib/qshield/master-/1/control", "all changed, not switched on"),
         "older-94": (94, "check connections", "switched on, never checked")}


class NotThatState(SystemExit):
    """The machine is not in the state that it should be in."""


def master():
    """The number of nginx's main process."""
    return int(PID_FILE.read_text())


def draining(pid):
    """Whether this is a worker from before a reload that still has a customer."""
    try:
        return b"shutting down" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (FileNotFoundError, ProcessLookupError):
        return False


class Serving(Server):
    """nginx without its draining workers: they take no new customers."""

    def processes(self):
        first, *workers = super().processes()
        return [first] + [pid for pid in workers if not draining(pid)]


def wait_for(what, ready, seconds=30):
    """Waits until `ready` gives true. Raises NotThatState, with `what`, if it never does."""
    until = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > until:
            raise NotThatState(f"not in {seconds} s: {what}")
        time.sleep(0.02)


def old_files(pid):
    """Files that a process still uses, and that are no longer on the disk."""
    rows = (line.split(maxsplit=5) for line in Path(f"/proc/{pid}/maps").read_text().splitlines())
    return sorted({row[5].removesuffix(" (deleted)") for row in rows
                   if len(row) == 6 and row[5].endswith(" (deleted)") and row[5].startswith("/usr/")})


class Download:
    """A customer who loads a big file, a little at a time."""
    LITTLE = 16384

    def __init__(self):
        self.client = upgrade.Client(("127.0.0.1", 443))
        self.client.socket.sendall(b"GET /big HTTP/1.1\r\nHost: localhost\r\n\r\n")
        self.answer = HTTPResponse(self.client.socket)
        self.answer.begin()
        self.sum, self.got, self.size = hashlib.sha256(), 0, BIG.stat().st_size

    def little(self):
        """Takes the next piece of the file."""
        self._take(self.LITTLE)

    def _take(self, most):
        part = self.answer.read(most)
        self.sum.update(part)
        self.got += len(part)
        return part

    def finish(self):
        """What is wrong, in words, once the whole file should be here."""
        try:
            while self._take(1 << 20):
                pass
        except upgrade.LOST as error:
            return [f"a download was cut off after {self.got} of {self.size} bytes: {error}"]
        if self.sum.hexdigest() != hashlib.sha256(BIG.read_bytes()).hexdigest():
            return [f"a download was wrong: {self.got} of {self.size} bytes"]
        return []


def reload():
    """Reloads nginx, and waits until all its workers are new."""
    before = Serving(master()).processes()[1:]
    subprocess.run(["nginx", "-s", "reload"], check=True, capture_output=True)
    wait_for("new workers after a reload", lambda: len(now := Serving(master()).processes()[1:]) == WORKERS
             and not set(now) & set(before))


def nothing(_):
    """For the state in which nginx has only just started."""
    return []


def updated(state):
    """A package update, by Ubuntu's own packages and their scripts."""
    name = state.partition("-")[0]
    files = sorted(map(str, (DEBS / name).glob("*.deb")))
    subprocess.run(["dpkg", "--force-confold", "-i", *files], check=True, stdout=subprocess.DEVNULL,
                   env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
    wait_for("nginx runs after the update", lambda: PID_FILE.exists() and PID_FILE.read_text().strip()
             and len(Serving(master()).processes()) == WORKERS + 1)
    return []


def config_changed(_):
    """One more site, with the same settings. Not loaded yet."""
    text = (CONFIG / "demo.conf").read_text()
    (CONFIG / "second.conf").write_text(text.replace("listen 443 ssl", "listen 8443 ssl"))
    subprocess.run(["nginx", "-t", "-q"], check=True)
    return []


def config_unfinished(_):
    """Somebody is in the middle of a change: a line has no end yet."""
    with open(CONFIG / "demo.conf", "a", encoding="utf-8") as file:
        file.write("server {\n  listen 8443 ssl\n")
    if subprocess.run(["nginx", "-t", "-q"], capture_output=True, check=False).returncode == 0:
        raise NotThatState("nginx accepts the unfinished configuration")
    return []


def worker_draining(_):
    """A reload while a customer loads a big file: the old worker stays for it."""
    download = Download()
    reload()
    if not any(map(draining, Server(master()).processes()[1:])):
        raise NotThatState("no old worker is draining")
    return [download]


def long_use(_):
    """Many reloads, and many requests."""
    page = None
    for _ in range(RELOADS):
        reload()
        client = upgrade.Client(("127.0.0.1", 443))
        for _ in range(REQUESTS // RELOADS):
            page = page or client.fetch()
            if client.fetch() != page:
                raise NotThatState("a wrong page")
        client.socket.close()
    return []


def older_broken_off(state):
    """An upgrade by the older shield, killed before one of its steps."""
    number, name, _ = OLDER[state]
    done, _ = upgrade.upgrade(master(), "before", number)
    if len(done) != number or done[-1] != name:
        raise NotThatState(f"step {number} is {done[-1]!r}, not {name!r}")
    wait_for("nginx has its workers", lambda: len(Serving(master()).processes()) == WORKERS + 1)
    if not any(HOME.glob("*/*")):
        raise NotThatState("the older shield left nothing")
    return []


MAKERS = {"just-started": nothing, "openssl-updated": updated, "libc-updated": updated,
          "nginx-updated": updated, "config-changed": config_changed, "config-unfinished": config_unfinished,
          "worker-draining": worker_draining, "long-use": long_use,
          **dict.fromkeys(OLDER, older_broken_off)}
NEEDS_OLD_FILE = {"openssl-updated": "libssl.so.3", "libc-updated": "libc.so.6"}


def make(state):
    """Brings this machine into `state`. Returns the downloads that go on in it."""
    downloads = MAKERS[state](state)
    missing = NEEDS_OLD_FILE.get(state)
    if missing and not any(path.endswith(missing) for path in old_files(master())):
        raise NotThatState(f"nginx does not use an older {missing} than the disk has")
    return downloads
