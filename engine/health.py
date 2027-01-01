"""Whether Virtax still does what a run needs: saves that end, and room in its pool.

With no room in the storage pool Virtax waits for some, without an end and without
an error. So the engine sets the end itself, and says what the pool had then.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

from .records import World
from .virtax import Virtax

log = logging.getLogger("engine")
GIB = 1 << 30
LOOK = 2.0  # seconds between two looks for machines that Virtax gave up
NO_MEMORY = ("the host has too little memory", "the host has no room for its memory")
WAITS = 20  # times that a world may wait for the memory of its host


def stopped_for_good(machine: dict[str, Any]) -> str | None:
    """Why a listed machine will never run again, or nothing. One that is only being
    made is not running either, but it is wanted to be."""
    if machine.get("phase") != "stopped" or machine.get("wanted") != "stopped":
        return None
    off = machine.get("calledOff")
    return f"Virtax gave it up: {off['why']}" if off else "its machine has stopped"


def dead(worlds: Iterable[World], stopped: dict[str, str]) -> Iterator[tuple[World, str]]:
    """The worlds that cannot go on, and why."""
    for world in worlds:
        if why := next((stopped[machine] for machine in world.machines if machine in stopped), None):
            yield world, why


def waits_for_memory(world: World, why: str) -> bool:
    """Whether its host was only full: that is no fault of this world, up to a limit."""
    return world.parent is not None and world.excused < WAITS and any(words in why for words in NO_MEMORY)


class Members(ThreadPoolExecutor):
    """Works for the machines of one group at once."""

    def each(self, do: Callable[..., str], *lists: Iterable) -> tuple[str, ...]:
        """Does it for every machine of a group. All have ended, well or not, before
        an error is raised, so that a second try meets none of them."""
        tasks = [self.submit(do, *words) for words in zip(*lists, strict=True)]
        wait(tasks)
        return tuple(task.result() for task in tasks)


class Looks:
    """One look at Virtax each LOOK seconds, and never two at a time."""

    def __init__(self) -> None:
        self._one = threading.Lock()
        self._next = 0.0
        self.short = False  # of room in the pool, at the last look

    def due(self) -> bool:
        return time.monotonic() >= self._next and not self._one.locked()

    def take(self, virtax: Virtax) -> dict[str, str]:
        """The machines that will never run again, and why."""
        with self._one:
            self._next = time.monotonic() + LOOK
            before, self.short = self.short, virtax.short()
            if before != self.short:
                log.info("the pool %s: the %s world starts next", *(
                    ("fills up", "newest") if self.short else ("has room again", "likeliest")))
            return virtax.stopped()


class Saves:
    """Counts saves that did not end in time since the last one that did."""

    def __init__(self, parallel: int) -> None:
        self._parallel = parallel
        self._late = 0

    def ended(self) -> None:
        self._late = 0

    def late(self, full: bool) -> bool:
        """Whether no other save would end either, and the run must stop: there is no
        room in the pool, or more were late in a row than worlds run at once."""
        self._late += 1
        return full or self._late > self._parallel


def is_short(said: dict[str, Any]) -> bool:
    """Whether an eighth of what disks can have is in use. So early, because worlds that
    run by then may still be saved many times each before one of them ends."""
    size, used = sums(said)
    return used >= (size - int(said["reserve"])) / 8


def sums(said: dict[str, Any]) -> tuple[int, int]:
    """The size of the pool and what is in use. Virtax writes some large numbers as text."""
    return tuple(sum(int(volume[what]) for volume in said["volumes"]) for what in ("size", "used"))


def room(said: dict[str, Any], points: int) -> tuple[bool, str]:
    """From the answer of `vx cluster pool`: whether the pool is full but for what
    Virtax keeps back from disks, and that in words."""
    size, used = sums(said)
    free, kept = size - used, int(said["reserve"])
    return free <= kept, (f"the pool has {free / GIB:.1f} of {size / GIB:.1f} GiB free, {points} points"
                          f" are kept, and Virtax holds the last {kept / GIB:.1f} GiB back from disks")
