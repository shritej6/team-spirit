"""The Virtax side: machines with a program of ours, one saved point, and copies
that reach nothing. All that is made here is removed at the end. Runs on the host."""
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "shield"))
from nginx import Refused  # noqa: E402
from virtax import Machine, vx  # noqa: E402

GUEST = "/opt/live/guest.py"
RUN = "/run/live"
PATIENCE = 240


class Failed(Exception):
    """A part of the experiment did not work. That is no result."""


def made(kind, verb, *words):
    """Makes a thing with `vx`, and returns its id."""
    # The mark comes first: after "--" it would be a word of the machine's command.
    return json.loads(vx(kind, verb, "--json", *words))["id"]


def address_of(machine):
    """Its address on its one net, wherever `vx` puts it in the answer."""
    def every(value):
        if isinstance(value, dict):
            for name, one in value.items():
                if name == "address" and isinstance(one, str) and one.count(".") == 3:
                    yield one.partition("/")[0]
                yield from every(one)
        elif isinstance(value, list):
            for one in value:
                yield from every(one)
    found = json.loads(vx("machine", "get", machine, "--json"))
    for address in every(found):
        return address
    raise Failed(f"no address in {json.dumps(found)[:800]}")


class Guest(Machine):
    """A machine with demo/live in it."""

    def must(self, *words):
        """Runs a command in the machine and returns what it prints. Raises Failed if it fails."""
        done = self.run(*words)
        if done.returncode:
            raise Failed(f"{' '.join(words)[:80]}: {(done.stderr or done.stdout).strip()[-400:]}")
        return done.stdout

    def ask(self, what):
        """What guest.py answers to `look` or `door`."""
        return json.loads(self.must("python3", "-B", GUEST, what))

    def read(self, name):
        return json.loads(self.must("cat", f"{RUN}/{name}"))

    def put(self, name, text):
        """The file is there whole, or not at all."""
        path = shlex.quote(name if name.startswith("/") else f"{RUN}/{name}")
        self.must("sh", "-ec", f'printf %s "$1" >{path}.part; mv {path}.part {path}', "sh", text)

    def wait_for(self, name):
        """The note, once it is there. None when the program has ended without it. Raises Failed
        after PATIENCE seconds."""
        until = time.monotonic() + PATIENCE
        while time.monotonic() < until:
            there = self.run("sh", "-c", f"cd {RUN} && ls").stdout.split()
            if name in there:
                return self.read(name)
            if "ended" in there:
                return None
            time.sleep(0.3)
        raise Failed(f"no {name} in {PATIENCE} s: {self.log()}")

    def log(self):
        return self.run("tail", "-c", "1500", f"{RUN}/log").stdout.strip()


class Lab:
    """All that one experiment makes. `_undo` has the command that removes each thing, and
    they run in the reverse order."""

    def __init__(self):
        self.name = f"{os.environ.get('PREFIX', 'quantum-ready')}-live-{os.getpid()}"
        self._undo = []

    def _later(self, *words):
        """Notes how to remove a thing. Returns its id, the last word."""
        self._undo.append(words)
        return words[-1]

    def network(self):
        return self._later("network", "remove", made("network", "create", "--name", self.name))

    def _machine(self, *words):
        machine = made("machine", "create", *words, "--name", self.name, "--wait")
        self._later("machine", "remove", "--disks", "all", machine)
        self._later("machine", "stop", "--force", "--wait", machine)
        return Guest(machine)

    def _disk(self, source):
        disk = made("disk", "copy", source, "--name", self.name)
        vx("disk", "wait", disk)
        return disk

    def start(self, source, command, net=None):
        """A new machine from a copy of the disk `source`."""
        nets = ["--net", f"eth0={net}"] if net else []
        return self._machine(self._disk(source), "--cpus", "1", "--memory", "512M", *nets, "--", *command)

    def save(self, machine):
        """Saves the memory and disk of the machine at one instant. The machine stands still
        only for this."""
        point = self._later("point", "remove", made("machine", "capture", machine.name, "--name", self.name))
        vx("point", "wait", point)
        return point

    @staticmethod
    def disk_of(point):
        """The boot disk that was saved with this point."""
        (boot,) = [one["disk"] for one in json.loads(vx("point", "get", point, "--json"))["disks"]
                   if one["name"] == "boot"]
        return boot

    def copy(self, point, has_net):
        """A machine that goes on from `point`, on an empty network with no way out,
        and then without a net at all. So its own copies have none either."""
        nets = ["--net", f"eth0={self.network()}", "--egress", "eth0=none"] if has_net else []
        copy = self._machine(self._disk(self.disk_of(point)), "--point", point, *nets)
        copy._wait()
        if has_net:
            vx("machine", "unplug", copy.name, "eth0")
        return copy

    def stopped(self):
        """How the program of each machine that stands still ended, as Virtax tells it."""
        ours = {words[-1] for words in self._undo if words[:2] == ("machine", "remove")}
        told = [json.loads(vx("machine", "get", name, "--json")) for name in sorted(ours)]
        return [{key: one.get(key) for key in ("phase", "wanted", "ended", "waiting")}
                for one in told if one.get("phase") != "running"]

    def remove(self, machine):
        """Removes one machine now."""
        for words in [one for one in reversed(self._undo) if one[-1] == machine.name]:
            vx(*words)
            self._undo.remove(words)

    def close(self):
        """Removes all that is left. A machine that the engine removed before is gone: that is no
        error. What cannot be removed is named, and does not stop the rest."""
        there = {machine["id"] for machine in json.loads(vx("machine", "list", "--json"))["machines"]}
        for words in reversed(self._undo):
            if words[0] == "machine" and words[-1] not in there:
                continue
            try:
                vx(*words)
            except Refused as error:
                print(f"left over: {error}", file=sys.stderr)
        self._undo = []


def explore(machine, folder, name, shares):
    """The engine copies `machine` once more for each answer to its one question. Returns what
    the independent checker said. Raises Failed if the engine ended without that."""
    models = folder / f"{name}.models"
    models.write_text(json.dumps({"kill": {"one_of": shares}}))
    done = subprocess.run([str(REPO / "scripts/explore.sh"), machine.name, str(folder), name,
                           "--models", str(models), "--parallel", "4", "--world-seconds", "90"],
                          capture_output=True, text=True, check=False)
    checked = folder / f"{name}.checked"
    if done.returncode and not checked.exists():
        raise Failed(f"the engine: {done.stderr.strip()[-800:]}")
    return json.loads(checked.read_text() or "{}")
