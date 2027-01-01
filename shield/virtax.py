"""A Virtax machine: run a command in it, and make a sealed copy of it."""
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager

from nginx import Refused


def _run(*words, timeout):
    """Runs `vx`. Not being there or not answering is a refusal, not a crash."""
    try:
        return subprocess.run(["vx", *words], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Refused("the program vx is not installed here") from None
    except subprocess.TimeoutExpired:
        raise Refused(f"vx {' '.join(words[:2])} gave no answer in {timeout} s") from None


def vx(*words, timeout=300):
    done = _run(*words, timeout=timeout)
    if done.returncode:
        raise Refused(f"vx {' '.join(words[:2])}: {done.stderr.strip()}")
    return done.stdout


def _id(*words):
    return json.loads(vx(*words, "--json"))["id"]


class Machine:
    def __init__(self, name):
        self.name = name

    def run(self, *words, timeout=120):
        return _run("machine", "exec", self.name, "--no-terminal", "--", *words, timeout=timeout)

    def _wait(self):
        until = time.monotonic() + 30
        while self.run("true").returncode:
            if time.monotonic() > until:
                raise Refused("the copy does not answer")
            time.sleep(0.2)

    @contextmanager
    def copy(self):
        """A copy made from memory, alone on its own network and with no way out.

        It holds the same keys and the same random state as the real machine,
        so it must never meet a real client. It is removed in every case.
        """
        prefix = f"{os.environ.get('AGENT', 'claude')}-rehearsal-{os.getpid()}"
        undo = []
        try:
            point = _id("machine", "capture", self.name, "--name", prefix)
            undo.append(("point", "remove", point))
            vx("point", "wait", point)
            disks = json.loads(vx("point", "get", point, "--json"))["disks"]
            if [d["name"] for d in disks] != ["boot"]:
                raise Refused("only machines with one disk can be rehearsed")
            net = _id("network", "create", "--name", prefix)
            undo.append(("network", "remove", net))
            disk = _id("disk", "copy", disks[0]["disk"], "--name", prefix)
            undo.append(("disk", "remove", disk))
            vx("disk", "wait", disk)
            machine = _id("machine", "create", disk, "--point", point, "--name", prefix,
                          "--net", f"eth0={net}", "--egress", "eth0=none", "--wait")
            undo += [("machine", "remove", machine),
                     ("machine", "stop", machine, "--force", "--wait")]
            copy = Machine(machine)
            copy._wait()
            yield copy
        finally:
            for words in reversed(undo):
                try:
                    vx(*words)
                except Refused as error:
                    print(f"left over: {error}", file=sys.stderr)
