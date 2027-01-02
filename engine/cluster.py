"""What the engine asks of Virtax, through its `vx` command.

The engine gives each machine a name that comes from its world, and each point a name
that comes from its world and its machine. An engine can be killed after Virtax made a
thing and before the ledger knows it. The next engine then finds the thing by its name.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import subprocess
import time
from collections.abc import Collection
from typing import Any

from .health import is_short, room, stopped_for_good

# Times are in seconds.
PATIENCE = 60  # for one call of vx
STOPPING = 10  # for a machine to stop. A lost server never says that its machine stopped
CLEARING = 15  # for points and disks that are still held when a run is cleared
REMOVING = 150  # so long because Virtax first has to give a lost server up
TRIES = 3  # for a call that is safe to repeat
SAVING = 120  # for one save, with its wait for room in the pool
LOOK = 10  # for one question to Virtax about a save or the pool. A save is then asked about again
KEPT = "kept-"  # begins the names of machines and disks that no run removes
# Words in the errors of Virtax that the engine acts on.
HELD = "has not let the disk go"  # a disk on a server that Virtax cannot reach
USED = "a machine has the disk as a block"  # the disk of a machine that is still there
LOST = "never becomes ready"  # a point that failed. It can only be removed
log = logging.getLogger("engine")


class ClusterError(Exception):
    """Virtax did not do what was asked, also after the tries that are safe."""


class Slow(ClusterError):
    """Virtax has not answered in time. It may still do what was asked."""


class Late(ClusterError):
    """A save did not end in time. `full`: the pool has no room for one more."""

    def __init__(self, why: str, full: bool) -> None:
        super().__init__(why)
        self.full = full


class Missing(ClusterError):
    """Virtax knows no such machine, point or disk."""


class NoRoom(ClusterError):
    """No server has room for one more machine now."""


class Cluster:
    """A Virtax cluster, as one run uses it. `run` is part of every name that it gives, so
    that several runs can share the cluster. It does what `virtax.Virtax` lists."""

    def __init__(self, run: str, vx: str = "vx", saving: float = SAVING) -> None:
        self._prefix = f"qf-{run}-"
        self._vx = vx
        self._saving = saving
        self._held: set[str] = set()  # disks that stayed when their machine went
        self._boots: dict[str, str] = {}  # each point's frozen boot disk

    def _name(self, world: str) -> str:
        """A short name of fixed length: the name of a world can be very long."""
        return self._prefix + hashlib.sha256(world.encode()).hexdigest()[:20]

    def _once(self, *words: str, patience: float = PATIENCE) -> Any:
        """Calls `vx` once and returns its JSON. What makes a thing goes through here and is
        not repeated: when only the answer was lost, a second call would make two things."""
        try:
            done = subprocess.run([self._vx, *words, "--json"], capture_output=True, text=True,
                                  timeout=patience, check=False)
        except subprocess.TimeoutExpired as error:
            raise Slow(f"vx {' '.join(words[:2])} took over {patience:g} s") from error
        if done.returncode:
            kind = (NoRoom if '"failure":"exhausted"' in done.stderr else
                    Missing if '"failure":"missing"' in done.stderr else ClusterError)
            raise kind(f"vx {' '.join(words[:2])}: {done.stderr.strip()[-500:]}")
        return json.loads(done.stdout) if done.stdout.strip() else None

    def _ask(self, *words: str) -> Any:
        """Calls `vx` up to `TRIES` times, for what is safe to ask twice."""
        for tried in range(1, TRIES + 1):
            try:
                return self._once(*words)
            except ClusterError:
                if tried == TRIES:
                    raise
                time.sleep(0.2 * 2**tried)
        raise AssertionError("unreachable")

    def _drop(self, kind: str, thing: str) -> None:
        """Removes a point or a disk. It is no error when it is gone: an earlier try can have
        removed it, with only the answer lost."""
        with contextlib.suppress(Missing):
            self._ask(kind, "remove", thing)

    def _all(self, kind: str) -> list[dict[str, Any]]:
        return self._ask(kind, "list")[f"{kind}s"]

    def _named(self, kind: str, name: str) -> list[dict[str, Any]]:
        return [thing for thing in self._all(kind) if thing.get("name") == name]

    def capture(self, machine: str, world: str) -> str:
        """Saves `machine` for `world`, and returns the point when it is complete. A point that
        was asked for before is found by its name. The machine is part of that name: a
        world that starts again has a new machine, and an old point would hold the old one."""
        name = self._name(f"{world}@{machine}")
        found = self._named("point", name)
        point = found[0]["id"] if found else self._once(
            "machine", "capture", machine, "--name", name)["id"]
        try:
            self._wait_for(point, machine)
        except ClusterError as error:
            if LOST in str(error):  # the machine asks again, and is saved anew
                self.forget(point)
            raise
        return point

    def _wait_for(self, point: str, machine: str) -> None:
        """Waits until `point` is complete. With no room in the pool, Virtax waits without an
        end and without an error. So this raises `Late` after the time for a save."""
        until, tried = time.monotonic() + self._saving, 0
        while True:
            try:
                self._once("point", "wait", point,
                           patience=min(LOOK, max(0.1, until - time.monotonic())))
                return
            except Slow:
                if time.monotonic() >= until:
                    full, pool = self._pool()
                    raise Late(f"a save did not end in {self._saving:g} s: {pool}"
                               f"{self._waits(machine)}", full) from None
            except ClusterError:
                tried += 1
                if tried == TRIES:
                    raise
                time.sleep(0.2 * 2**tried)

    def _pool(self) -> tuple[bool, str]:
        """Whether the pool is full, and how full in words. Without an answer: not full."""
        try:
            said = self._once("cluster", "pool", patience=LOOK)
            points = len(self.points())
        except ClusterError as error:
            return False, f"how full the pool is was not said: {error}"
        return room(said, points)

    def short(self) -> bool:
        """Whether the pool has so little room that points must go soon."""
        try:
            return is_short(self._once("cluster", "pool", patience=LOOK))
        except ClusterError as error:
            log.info("how full the pool is was not said: %s", error)
            return False

    def _waits(self, machine: str) -> str:
        """What `machine` waits for, in the words of Virtax. Empty when it does not say."""
        try:
            waiting = self._once("machine", "get", machine, patience=LOOK).get("waiting")
        except ClusterError as error:
            log.info("%s did not say what it waits for: %s", machine, error)
            return ""
        return f"; the machine waits: {waiting}" if waiting else ""

    def fork(self, point: str, world: str, again: bool) -> str:
        """Starts a machine for `world` from `point`, with a copy of the saved boot disk.
        `again` says that an earlier try was made. Its machine or disk is then used, if it
        is there. A machine that has stopped for good is removed first."""
        name = self._name(world)
        found = self._named("machine", name) if again else []
        if found and not stopped_for_good(found[0]):
            return found[0]["id"]
        for dead in found:
            self.remove(dead["id"])
        boot = self._boots.get(point) or self._boot_disk(point)
        for copied in self._named("disk", name) if again else []:
            try:
                return self._start(copied["id"], point, name)
            except ClusterError as error:
                if HELD not in str(error):  # a lost server never lets it go
                    raise
        return self._start(self._once("disk", "copy", boot, "--name", name)["id"], point, name)

    def _start(self, disk: str, point: str, name: str) -> str:
        self._ask("disk", "wait", disk)
        return self._once("machine", "create", disk, "--point", point, "--name", name)["id"]

    def _boot_disk(self, point: str) -> str:
        (boot,) = [disk["disk"] for disk in self._ask("point", "get", point)["disks"]
                   if disk["name"] == "boot"]
        self._boots[point] = boot
        return boot

    def machines(self) -> set[str]:
        """The machines of all runs that are there, without those kept for a person."""
        return {machine["id"] for machine in self._all("machine")
                if not (machine.get("name") or "").startswith(KEPT)}

    def stopped(self) -> dict[str, str]:
        """The machines of all runs that will never run again, and why."""
        return {machine["id"]: why for machine in self._all("machine")
                if (why := stopped_for_good(machine))}

    def points(self) -> set[str]:
        """The points of all runs."""
        return {point["id"] for point in self._all("point")}

    def remove(self, machine: str) -> None:
        """Removes `machine` and its disks, and returns when Virtax lists it no more. It is no
        error when the machine is gone already, or goes by another hand at the same time.
        The disks are read first: nobody can ask for them once the machine is gone."""
        until, why, disks = time.monotonic() + REMOVING, "", None
        while machine in self.machines():
            disks = self._disks(machine) if disks is None else disks
            if why and time.monotonic() > until:
                raise ClusterError(f"{machine} is still there: {why}")
            if why:
                log.info("%s is not removed yet: %s", machine, why)
                time.sleep(0.5)
            try:
                self._once("machine", "stop", machine, "--force", "--wait", patience=STOPPING)
            except ClusterError as error:
                log.info("%s did not say that it stopped: %s", machine, error)
            try:
                self._once("machine", "remove", machine, "--disks", "all")
                why, disks = "Virtax said that it was removed", []
            except ClusterError as error:
                # A busy server can answer the wait while the machine still runs. It then
                # refuses to remove the machine until that has stopped.
                why = str(error)
        for disk in disks or ():
            self._drop_disk(disk)

    def _disks(self, machine: str) -> list[str]:
        try:
            found = self._ask("machine", "get", machine)
        except Missing:  # something else removed it just now
            return []
        return [device["disk"] for device in found.get("shape", {}).get("devices", ())
                if device["kind"] == "block"]

    def _drop_disk(self, disk: str) -> None:
        """Removes a disk whose machine is gone. Virtax can still refuse this. A disk that is
        held stays for now: `clear` tries again, and names it if it still stays."""
        try:
            self._drop("disk", disk)
        except ClusterError as error:
            if HELD not in str(error) and USED not in str(error):
                raise
            log.info("the disk %s stays for now: %s", disk, error)
            self._held.add(disk)

    def keep(self, machine: str) -> None:
        """Leaves `machine` running for a person. Its new name takes it out of this run. The
        disks get theirs first: after a stop halfway, the machine still belongs to the run."""
        found, disks = self._ask("machine", "get", machine), self._disks(machine)
        name = KEPT + found["name"].removeprefix(self._prefix)
        for disk in disks:
            self._ask("disk", "update", disk, "--name", name)
        self._ask("machine", "update", machine, "--name", name)

    def forget(self, point: str) -> None:
        """Removes `point`, if it is still there."""
        self._boots.pop(point, None)
        if any(found["id"] == point for found in self._all("point")):
            self._drop("point", point)

    def clear(self, known: Collection[str] = ()) -> None:
        """Removes all that is left of this run: what has its name, and the machines `known`
        to its ledger. Machines kept for a person stay. So do points and disks that a lost
        server holds: the log names them, and no result depends on them. Raises an error
        when a machine stays, but only after all else was tried."""
        stay = []
        for machine in self._all("machine"):
            name = machine.get("name") or ""
            if name.startswith(self._prefix) or machine["id"] in known and not name.startswith(KEPT):
                try:
                    self.remove(machine["id"])
                except ClusterError as error:
                    stay.append(f"{machine['id']} ({error})")
        until = time.monotonic() + CLEARING
        for kind in ("point", "disk"):
            held = self._clear_kind(kind)
            while held and time.monotonic() < until:
                time.sleep(1)
                held = self._clear_kind(kind)
            if held:
                log.warning("a lost server or a machine still holds %s: clear again once it is back or gone", ", ".join(held))
        if stay:
            raise ClusterError(f"not removed: {', '.join(stay)}")

    def _clear_kind(self, kind: str) -> list[str]:
        """Removes the points or disks of this run. Returns those that are still held."""
        held = []
        for thing in self._all(kind):
            if not (thing.get("name") or "").startswith(self._prefix) and thing["id"] not in self._held:
                continue
            try:
                self._drop(kind, thing["id"])
            except ClusterError as error:
                if HELD not in str(error) and USED not in str(error):
                    raise
                held.append(thing["id"])
        return held
