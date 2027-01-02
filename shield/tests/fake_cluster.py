"""Stands in for a Virtax cluster: what `vx` makes is kept, with its labels, and nothing runs.
A test puts Cluster.run in the place of subprocess.run, and plants faults.
As the real one, it makes a thing first and waits for it afterwards (cli/src/machine.rs, 0.1.29)."""
import json
import subprocess
from types import SimpleNamespace

# What each of these verbs makes. None: the kind that the command names.
MADE = {"capture": "point", "copy": "disk", "create": None}


def _options(words, name):
    """Each value that follows this option."""
    return [words[at + 1] for at, word in enumerate(words) if word == name]


class Cluster:
    """`faults` maps two words, such as "machine create", to what goes wrong:

    fail    the thing is made, then the call ends with an error
    hang    the thing is made, then the call never answers
    late    never answers, and the thing is there only after two more lists of its kind
    never   nothing is made or removed, and the call ends with an error
    an exception is raised after the thing is made

    With `filters` false, a list ignores the label that was asked for.
    """

    def __init__(self, disks=("boot",), filters=True, **faults):
        self.faults = {name.replace("_", " "): fault for name, fault in faults.items()}
        self.calls, self.number, self.late, self.filters = [], 0, [], filters
        self.things = {}
        self.live = self._make("machine", {"labels": {"of": "somebody"}, "phase": "running"})
        self._make("disk", {"labels": {"of": "somebody"}, "by": self.live})
        self.disks = disks
        self.before = dict(self.things)

    def _make(self, kind, more):
        self.number += 1
        name = f"{kind}-{self.number}"
        self.things[name] = {"id": name, "kind": kind, "labels": {}, **more}
        return name

    def run(self, words, timeout=None, **_):
        """Takes the place of subprocess.run for one call of `vx`."""
        words = [str(word) for word in words[1:]]
        self.calls.append(" ".join(words))
        fault = self.faults.get(" ".join(words[:2]))
        if fault == "never":
            return self._said(error="planted")
        if fault == "late":
            self.late.append([3, words])
            raise subprocess.TimeoutExpired("vx", timeout)
        answer = self._act(words)
        if isinstance(fault, BaseException):
            raise fault
        if fault == "hang":
            raise subprocess.TimeoutExpired("vx", timeout)
        return self._said(error="planted") if fault == "fail" else answer

    @staticmethod
    def _said(answer=None, error=""):
        """A finished process with this answer, or with this error."""
        return SimpleNamespace(returncode=int(bool(error)), stdout=json.dumps(answer), stderr=error)

    def _act(self, words):
        kind, verb = words[:2]
        if verb in MADE:
            return self._said({"id": self._created(words)})
        if verb == "list":
            return self._said({f"{kind}s": self._listed(kind, words)})
        if verb == "remove":
            return self._removed(kind, words[2])
        if (kind, verb) == ("point", "get"):
            return self._said({"disks": [{"name": name, "disk": "frozen"} for name in self.disks]})
        if verb == "stop":
            self.things[words[2]]["phase"] = "stopped"
        return self._said()

    def _created(self, words):
        """Makes the thing. A new machine also holds its disk and its network."""
        kind = MADE[words[1]] or words[0]
        labels = dict(one.split("=", 1) for one in _options(words, "--label"))
        name = self._make(kind, {"labels": labels, "phase": "running"})
        if kind == "machine":
            self.things[words[2]]["by"] = name
            self.things[_options(words, "--net")[0].partition("=")[2]]["by"] = name
        return name

    def _listed(self, kind, words):
        """The things of this kind. A late one comes into being here, at the third list."""
        for one in self.late:
            one[0] -= one[1][0] == kind or MADE.get(one[1][1]) == kind
            if one[0] == 0:
                self._created(one[1])
        wanted = dict(one.split("=", 1) for one in _options(words, "--label")) if self.filters else {}
        return [one for one in self.things.values()
                if one["kind"] == kind and wanted.items() <= one["labels"].items()]

    def _removed(self, kind, name):
        """Refuses, as Virtax does, a machine that runs and a thing that a machine still uses."""
        thing = self.things.get(name)
        if thing is None:
            return self._said(error=f"no such {kind}")
        if kind == "machine" and thing["phase"] == "running":
            return self._said(error="the machine cannot do this in the phase it is in")
        if thing.get("by") in self.things:
            return self._said(error=f"a machine has this {kind}")
        del self.things[name]
        return self._said({"removed": name})

    def left(self):
        """What a rehearsal made and did not remove."""
        return sorted(set(self.things) - set(self.before))
