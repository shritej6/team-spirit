"""Stands in for Virtax and its `vx`, in this process, and keeps state: a machine has
a memory and a disk, a point holds both as they were at one instant, and the clock
goes on only when somebody waits. No program runs in a machine: what inside.py and
after.py would say comes from the machine's state.

`faults` are words for what goes wrong:
  the kill cuts customers off   in a copy with memory, once the upgrade is killed
  nginx does not start          in a machine that starts from a disk alone
  copies start anew             a copy with memory has a new start of its kernel
  points stay                   no point can be removed
  points stay at first          the same, for the first three times it is asked
"""
import copy
import json
import re
import subprocess
from types import SimpleNamespace
from unittest import mock

import power
import sleep
from engine import cluster

NOTE = re.compile(r"cat /run/power/(.+?) 2>/dev/null")


class Refused(Exception):
    """`vx` ends with an error."""


class Virtax:
    """The whole stand-in: its machines, disks and points, and the clock."""

    def __init__(self, *faults):
        self.faults, self.now, self.count, self.refused = set(faults), 1000.0, 0, 0
        self.machines, self.disks, self.points = {}, {}, {}
        self.ages = []                    # how long the step was held at each save
        self.slept = []                   # seconds of each hibernation
        self.awake = []                   # seconds that a change waited with its machine awake

    def replace(self, test):
        """Everything that `test` asks of `vx`, and its clock, is this one's."""
        clock = SimpleNamespace(monotonic=lambda: self.now, sleep=self.wait)
        for what in (mock.patch.object(subprocess, "run", self.run), mock.patch.object(power, "time", clock),
                     mock.patch.object(sleep, "time", clock), mock.patch.object(cluster, "time", clock)):
            what.start()
            test.addCleanup(what.stop)

    def wait(self, seconds):
        self.now += seconds

    def new(self, kind, things, **thing):
        """Makes a thing with its own id, and keeps it in `things`."""
        self.count += 1
        made = {"id": f"{kind}-{self.count}", "name": "", **thing}
        things[made["id"]] = made
        return made

    def begin(self):
        """The machine that every copy is made of. Its customers are connected."""
        disk = self.new("disk", self.disks)["id"]
        return self.new("machine", self.machines, disk=disk, phase="running", **self.started())["id"]

    def started(self):
        """The memory of a machine that has just started: a new boot id, and the note `ready`."""
        self.count += 1
        boot = f"start {self.count}"
        return {"kernel": boot, "began": self.now, "notes": {"ready": {"boot": boot}}}

    def run(self, words, **_):
        """Takes the place of subprocess.run for `vx`. Each call takes 0.01 s of the clock."""
        assert words[0] == "vx", words
        self.now += 0.01
        given = words[1:]
        command = given[given.index("--") + 1:] if "--" in given else []
        given = given[:given.index("--")] if "--" in given else given
        options = {word: given[at + 1] for at, word in enumerate(given) if word in ("--name", "--point")}
        try:
            said = self.act(given[0], given[1], [word for word in given[2:3] if not word.startswith("--")], options, command)
        except Refused as error:
            return SimpleNamespace(returncode=1, stdout="", stderr=f"error: {error}")
        return SimpleNamespace(returncode=0, stdout=said if isinstance(said, str) else json.dumps(said), stderr="")

    def act(self, kind, verb, names, options, command):
        """Does what one `vx` command does, and returns what it would print."""
        things = {"machine": self.machines, "disk": self.disks, "point": self.points}[kind]
        if verb == "list":
            return {f"{kind}s": list(things.values())}
        if verb == "create":
            return self.create(names[0], **options)
        if names[0] not in things:
            raise Refused(f"no such {kind}: {names[0]}")
        thing, name = things[names[0]], options.get("--name", "")
        if (kind, verb) == ("disk", "copy"):
            return self.new("disk", self.disks, name=name)
        if verb == "capture":
            return self.capture(thing, name)
        if verb == "remove":
            return self.remove(kind, things, thing)
        if verb == "exec":
            return self.inside(thing, command)
        if verb in ("stop", "hibernate", "wake"):
            self.turn(thing, verb)
        return thing

    def create(self, disk, **options):
        """A machine from a point has a copy of its memory. One from a disk alone has only what
        a new start gives, and no notes."""
        name, point = options["--name"], self.points.get(options.get("--point"))
        own = copy.deepcopy(point["memory"]) if point else self.started() | {"notes": {}}
        if point and "copies start anew" in self.faults:
            own["kernel"] = self.started()["kernel"]
        if disk not in self.disks:
            raise Refused(f"no such disk: {disk}")
        return self.new("machine", self.machines, name=name, disk=disk, phase="running", **own)

    def capture(self, machine, name):
        """Saves the memory of the machine, and a new disk, as one point."""
        memory = copy.deepcopy({part: machine[part] for part in ("kernel", "began", "notes")})
        if "held" in memory["notes"]:
            self.ages.append(self.uptime(machine) - memory["notes"]["held"])
        disk = self.new("disk", self.disks)["id"]
        return self.new("point", self.points, name=name, memory=memory, disks=[{"name": "boot", "disk": disk}])

    def remove(self, kind, things, thing):
        """Removes a thing and its disks, unless a fault keeps the point."""
        if kind == "point" and ("points stay" in self.faults or "points stay at first" in self.faults and self.refused < 3):
            self.refused += 1
            raise Refused("the point is busy")
        del things[thing["id"]]
        for disk in [thing.get("disk"), *(one["disk"] for one in thing.get("disks", ()))]:
            self.disks.pop(disk, None)

    def turn(self, machine, verb):
        """Stops, hibernates or wakes a machine. Notes how long it was hibernated."""
        if verb == "hibernate":
            machine["since"] = self.now
        if verb == "wake":
            self.slept.append(self.now - machine["since"])
        machine["phase"] = {"stop": "stopped", "hibernate": "hibernated", "wake": "running"}[verb]

    def uptime(self, machine):
        return self.now - machine["began"]

    def inside(self, machine, command):
        """Answers a command in the machine: after.py, a question for a note, or a new note."""
        if machine["phase"] != "running":
            raise Refused(f"the machine is {machine['phase']}")
        if "/opt/power/after.py" in command:
            return self.after(machine)
        if command[:2] == ["sh", "-c"] and len(command) == 3:
            name = NOTE.search(command[2])[1]
            if name not in machine["notes"]:
                return ""
            return f"{json.dumps(machine['notes'][name])}\n{self.uptime(machine):.2f} 1.0\n"
        if command[:2] == ["sh", "-c"]:
            self.told(machine, command[5], json.loads(command[4]))
        return ""

    def told(self, machine, name, value):
        """What inside.py does with an order, a kill, and the word to go on."""
        notes = machine["notes"]
        notes[name] = value
        if name == "order":
            notes["held"] = round(self.uptime(machine), 2)
        if name == "go on":
            self.awake.append(self.uptime(machine) - notes["held"] if not self.slept else 0)
        if name in ("kill", "go on"):
            cut = name == "kill" and "the kill cuts customers off" in self.faults
            notes["result"] = {"passed": not cut, "words": "4 old connections cut off" if cut else "nobody cut off",
                               "facts": {"boot": notes["ready"]["boot"], "boot_now": machine["kernel"]}}

    def after(self, machine):
        """The facts that after.py would print."""
        runs = "nginx does not start" not in self.faults
        return {"boot": machine["kernel"], "memory_notes": sorted(machine["notes"]), "nginx_runs": runs,
                "nginx_said": "" if runs else "no events", "page": "good", "key_exchange": ["X25519"],
                "shield_says": "old", "again": [], "loose": "absent", "journal": [], "left_over": []}
