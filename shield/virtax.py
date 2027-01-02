"""A Virtax machine: run a command in it, and make a sealed copy of it.

Everything goes through `vx`, the command line of Virtax. A copy begins from a
point: the memory and the disk of a running machine, saved at one moment.
rehearse.py uses this module, and each failure here is a Refused.
"""
import json
import os
import secrets
import signal
import subprocess
import sys
import time
from contextlib import contextmanager

from nginx import Refused

PATIENCE = 300  # seconds that one call of `vx` may take
STOPPING = 30  # seconds for one call that stops or removes something
CLEARING = 120  # seconds in which all of a rehearsal must be gone
PAUSE = 2  # seconds between two looks at what is left
LABEL = "team-spirit-rehearsal"
# The order of removal. A machine uses its disk and network, so it goes first.
KINDS = ("machine", "disk", "network", "point")


def _run(*words, timeout):
    """Runs `vx` and returns the finished process, also when it failed.
    Raises Refused when `vx` is not installed or does not answer in time."""
    try:
        return subprocess.run(["vx", *words], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Refused("the program vx is not installed here") from None
    except subprocess.TimeoutExpired:
        raise Refused(f"vx {' '.join(words[:2])} gave no answer in {timeout} s") from None


def vx(*words, timeout=None):
    """The output of a `vx` command. Raises Refused when the command fails."""
    done = _run(*words, timeout=timeout or PATIENCE)
    if done.returncode:
        raise Refused(f"vx {' '.join(words[:2])}: {done.stderr.strip()}")
    return done.stdout


def _answer(*words):
    """The reply of a `vx` command, read as JSON."""
    try:
        return json.loads(vx(*words, "--json"))
    except ValueError:
        raise Refused(f"vx {' '.join(words[:2])} gave no answer that can be read") from None


def _marked(mark):
    """([(kind, id)] of what carries the label, the kinds for which that is not known)."""
    name, _, value = mark.partition("=")
    found, unknown = [], []
    for kind in KINDS:
        try:
            # The label is checked here again: what does not carry it is never removed.
            found += [(kind, one["id"]) for one in _answer(kind, "list", "--label", mark)[f"{kind}s"]
                      if (one.get("labels") or {}).get(name) == value]
        except (Refused, KeyError) as error:
            unknown.append(f"it is not known whether a {kind} is left ({error}), "
                           f"see: vx {kind} list --label {mark}")
    return found, unknown


def _clear(mark, looks):
    """Removes all that carries the label, until `looks` looks in a row find nothing.
    Returns what is left, in words.

    Virtax makes a thing first and waits for it afterwards, so a call that failed or
    gave no answer can have made one, and it can even appear a little later.
    """
    until, clean, why = time.monotonic() + CLEARING, 0, {}
    while True:
        found, unknown = _marked(mark)
        clean = 0 if found or unknown else clean + 1
        if clean == looks:
            return []
        if time.monotonic() > until:
            return [f"still there: {kind} {name} ({why.get(name, 'found too late')})" for kind, name in found] + unknown
        for kind, name in found:
            try:
                if kind == "machine":
                    _run(kind, "stop", name, "--force", "--wait", timeout=STOPPING)
            except Refused:
                pass  # the removal says whether it stopped
            try:
                vx(kind, "remove", name, timeout=STOPPING)
            except Refused as error:
                why[name] = error
        if clean or unknown or why:
            time.sleep(PAUSE)


@contextmanager
def _not_stopped():
    """Holds back Ctrl-C and other stop signals, so that a removal is not left half done.
    Gives the list of the signals that came, so that the caller can obey them afterwards."""
    came = []
    before = {name: signal.signal(name, lambda number, _: came.append(number))
              for name in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        yield came
    finally:
        for name, handler in before.items():
            signal.signal(name, handler)


class Machine:
    """One machine of the cluster, by its name or id."""

    def __init__(self, name):
        self.name = name

    def run(self, *words, timeout=120):
        """Runs a command in the machine. Returns the finished process with its output."""
        return _run("machine", "exec", self.name, "--no-terminal", "--", *words, timeout=timeout)

    def _wait(self):
        """Waits up to 30 seconds until the machine runs commands."""
        until = time.monotonic() + 30
        while self.run("true").returncode:
            if time.monotonic() > until:
                raise Refused("the copy does not answer")
            time.sleep(0.2)

    @contextmanager
    def copy(self):
        """A copy made from memory, alone on its own network and with no way out.

        It holds the same keys and the same random state as the real machine,
        so it must never meet a real client. All that is made for it carries a label
        of this rehearsal alone. In every case, what carries that label is removed at
        the end. If something stays, that is a refusal which names it.
        """
        # Three empty looks in a row: after a call that failed, a thing can still appear.
        mark, looks, first = f"{LABEL}={secrets.token_hex(12)}", 3, ""
        print(f"what this rehearsal makes has the label {mark}", file=sys.stderr)
        try:
            yield self._copied(mark)
            looks = 1  # every call has answered, so nothing can appear later
        except Refused as error:
            first = f"{error}; "
            raise
        finally:
            with _not_stopped() as stopped:
                left = _clear(mark, looks)
            if left:
                raise Refused(first + "the copy holds the keys of the server, and not all of it is removed. "
                              + "; ".join(left))
            if stopped:
                raise SystemExit(128 + stopped[0])

    def _copied(self, mark):
        """Saves the live machine as a point, and starts a machine from it. Each thing gets the label."""
        more = ("--label", mark, "--name", f"{os.environ.get('PREFIX', 'quantum-ready')}-rehearsal-{os.getpid()}")
        point = _answer("machine", "capture", self.name, *more)["id"]
        vx("point", "wait", point)
        disks = _answer("point", "get", point)["disks"]
        if [d["name"] for d in disks] != ["boot"]:
            raise Refused("only machines with one disk can be rehearsed")
        net = _answer("network", "create", *more)["id"]
        disk = _answer("disk", "copy", disks[0]["disk"], *more)["id"]
        vx("disk", "wait", disk)
        copy = Machine(_answer("machine", "create", disk, "--point", point, *more,
                               "--net", f"eth0={net}", "--egress", "eth0=none", "--wait")["id"])
        copy._wait()
        return copy
