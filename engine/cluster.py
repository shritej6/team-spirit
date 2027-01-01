"""What the engine asks of Virtax, through its `vx` command.

Every machine is named after the world it is for, and every point after its
world and the machine it is of. An engine that stopped halfway finds by that
name what it had already asked for.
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

PATIENCE = 60
STOPPING = 10  # a server that was lost never says that its machine stopped
CLEARING = 15
REMOVING = 150  # Virtax lets a lost server's machines be removed once it is given up
TRIES = 3
SAVING = 120  # most seconds for one save, with its wait for room in the pool
LOOK = 10  # seconds after which a save that is still waited for is asked about again
KEPT = "kept-"  # the names of machines and disks that no run removes
HELD = "has not let the disk go"  # Virtax, of a disk on a server it cannot reach
USED = "a machine has the disk as a block"  # Virtax, of the disk of a machine that is still there
LOST = "never becomes ready"  # Virtax, of a point that failed: it can only be removed
log = logging.getLogger("engine")


class ClusterError(Exception):
    """Virtax did not do what was asked, however often it was asked."""


class Slow(ClusterError):
    """Virtax has not answered in time. What was asked for may still come."""


class Late(ClusterError):
    """A save did not end in time. `full`: the pool has no room for one more."""

    def __init__(self, why: str, full: bool) -> None:
        super().__init__(why)
        self.full = full


class Missing(ClusterError):
    """There is no such thing."""


class NoRoom(ClusterError):
    """No server has room for one more machine now."""


class Cluster:
    def __init__(self, run: str, vx: str = "vx", saving: float = SAVING) -> None:
        self._prefix = f"qf-{run}-"
        self._vx = vx
        self._saving = saving
        self._held: set[str] = set()  # disks that stayed when their machine went
        self._boots: dict[str, str] = {}  # each point's frozen boot disk

    def _name(self, world: str) -> str:
        return self._prefix + hashlib.sha256(world.encode()).hexdigest()[:20]

    def _once(self, *words: str, patience: float = PATIENCE) -> Any:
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
        """For what is safe to ask twice."""
        for tried in range(1, TRIES + 1):
            try:
                return self._once(*words)
            except ClusterError:
                if tried == TRIES:
                    raise
                time.sleep(0.2 * 2**tried)
        raise AssertionError("unreachable")

    def _drop(self, kind: str, thing: str) -> None:
        """Removes a point or a disk. One that is gone is no error: the answer to the
        try before may have been lost."""
        with contextlib.suppress(Missing):
            self._ask(kind, "remove", thing)

    def _all(self, kind: str) -> list[dict[str, Any]]:
        return self._ask(kind, "list")[f"{kind}s"]

    def _named(self, kind: str, name: str) -> list[dict[str, Any]]:
        return [thing for thing in self._all(kind) if thing.get("name") == name]

    def capture(self, machine: str, world: str) -> str:
        """The point of `machine` for `world`, taken now unless it was before.
        A world that starts over has a new machine, which the point of the one
        before does not hold; that one fails if its machine went too early."""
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
        """Until `point` is kept. With no room in the pool Virtax waits for some,
        without an end and without an error, so the end is set here."""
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
        """Whether the pool is full, and how full in words."""
        try:
            said = self._once("cluster", "pool", patience=LOOK)
            points = len(self.points())
        except ClusterError as error:
            return False, f"how full the pool is was not said: {error}"
        return room(said, points)

    def short(self) -> bool:
        """Whether room in the pool is so short that points must go soon."""
        try:
            return is_short(self._once("cluster", "pool", patience=LOOK))
        except ClusterError as error:
            log.info("how full the pool is was not said: %s", error)
            return False

    def _waits(self, machine: str) -> str:
        """What Virtax says that `machine` waits for, if it says so."""
        try:
            waiting = self._once("machine", "get", machine, patience=LOOK).get("waiting")
        except ClusterError as error:
            log.info("%s did not say what it waits for: %s", machine, error)
            return ""
        return f"; the machine waits: {waiting}" if waiting else ""

    def fork(self, point: str, world: str, again: bool) -> str:
        """The machine of `world`, started from `point`. `again` says that this
        was tried before, so that what came of it is looked for first."""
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
        """Those of any run that still are there, but for the ones kept for a person."""
        return {machine["id"] for machine in self._all("machine")
                if not (machine.get("name") or "").startswith(KEPT)}

    def stopped(self) -> dict[str, str]:
        """The machines of any run that will never run again, and why."""
        return {machine["id"]: why for machine in self._all("machine")
                if (why := stopped_for_good(machine))}

    def points(self) -> set[str]:
        """Those of any run."""
        return {point["id"] for point in self._all("point")}

    def remove(self, machine: str) -> None:
        """Ends `machine` and its disks; one already gone is no error, nor is
        one that something else removes at the same time."""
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
                # A busy server has answered the wait while the machine still
                # ran, and refuses to remove it until it has stopped.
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
        """Virtax removes a machine before its disks, and may refuse a disk then.
        One that is still held is tried again, and named, when the run is cleared."""
        try:
            self._drop("disk", disk)
        except ClusterError as error:
            if HELD not in str(error) and USED not in str(error):
                raise
            log.info("the disk %s stays for now: %s", disk, error)
            self._held.add(disk)

    def keep(self, machine: str) -> None:
        """Leaves `machine` to run on. By its new name it is no longer this run's."""
        found, disks = self._ask("machine", "get", machine), self._disks(machine)
        name = KEPT + found["name"].removeprefix(self._prefix)
        for disk in disks:
            self._ask("disk", "update", disk, "--name", name)
        self._ask("machine", "update", machine, "--name", name)

    def forget(self, point: str) -> None:
        self._boots.pop(point, None)
        if any(found["id"] == point for found in self._all("point")):
            self._drop("point", point)

    def clear(self, known: Collection[str] = ()) -> None:
        """Removes whatever of this run is left: what has its name, and the
        machines `known` to its ledger, unless one is kept for a person. What a
        lost server still holds stays, and is named: no result depends on it.
        A machine that stays still runs: that is an error, after all else is gone."""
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
        """Removes this run's points or disks; those a server still holds are returned."""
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
