"""Tells whether Virtax can still do what a run needs: machines that run, saves that
end, and room in its storage pool.

With no room in the pool, Virtax waits for some, without an end and without an error
(docs/POINTS.md). So the engine sets an end itself, and says how full the pool was.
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
# What Virtax says when a host (a server of the cluster) had no memory for the machine.
NO_MEMORY = ("the host has too little memory", "the host has no room for its memory")
WAITS = 20  # tries without memory that do not count for one world. Later ones do


def stopped_for_good(machine: dict[str, Any]) -> str | None:
    """Why a machine of Virtax's list will never run again, or `None`. A machine that
    still starts is not running either, but Virtax wants it to run."""
    if machine.get("phase") != "stopped" or machine.get("wanted") != "stopped":
        return None
    off = machine.get("calledOff")
    return f"Virtax gave it up: {off['why']}" if off else "its machine has stopped"


def dead(worlds: Iterable[World], stopped: dict[str, str]) -> Iterator[tuple[World, str]]:
    """The worlds that cannot go on, and why. One stopped machine ends its whole group."""
    for world in worlds:
        if why := next((stopped[machine] for machine in world.machines if machine in stopped), None):
            yield world, why


def waits_for_memory(world: World, why: str) -> bool:
    """Whether the world ended because its host was full. That is no fault of the world.
    After `WAITS` times the answer is no, so that the run ends."""
    return world.parent is not None and world.excused < WAITS and any(words in why for words in NO_MEMORY)


class Members(ThreadPoolExecutor):
    """Threads that do one thing for all machines of a group at the same time."""

    def each(self, do: Callable[..., str], *lists: Iterable) -> tuple[str, ...]:
        """Calls `do` for each machine, and returns what each call gave. An error is raised
        only when all calls have ended, so that the next try does not meet one of them."""
        tasks = [self.submit(do, *words) for words in zip(*lists, strict=True)]
        wait(tasks)
        return tuple(task.result() for task in tasks)


class Looks:
    """One look at Virtax each `LOOK` seconds, and never two at a time."""

    def __init__(self) -> None:
        self._one = threading.Lock()
        self._next = 0.0
        self.short = False  # of room in the pool, at the last look

    def due(self) -> bool:
        return time.monotonic() >= self._next and not self._one.locked()

    def take(self, virtax: Virtax) -> dict[str, str]:
        """The machines that will never run again, and why. Also sets `short`."""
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
        """Counts one late save, and says whether the run must stop. It must when the pool
        is `full`, or when more saves in a row were late than worlds run at once: then the
        cause is not one machine, and other saves would not end either."""
        self._late += 1
        return full or self._late > self._parallel


def is_short(said: dict[str, Any]) -> bool:
    """Whether an eighth of the room for disks is in use. `reserve` is what Virtax holds
    back from them. The limit is this low because each world that runs by then can be
    saved many more times before one of them ends."""
    size, used = sums(said)
    return used >= (size - int(said["reserve"])) / 8


def sums(said: dict[str, Any]) -> tuple[int, int]:
    """The size of the pool and what is in use, in bytes. Virtax writes some large numbers
    as text, so each goes through `int`."""
    return tuple(sum(int(volume[what]) for volume in said["volumes"]) for what in ("size", "used"))


def room(said: dict[str, Any], points: int) -> tuple[bool, str]:
    """Whether the pool is full, and how full in words. `said` is the answer of
    `vx cluster pool`. Full means that only the part is free which Virtax holds back."""
    size, used = sums(said)
    free, kept = size - used, int(said["reserve"])
    return free <= kept, (f"the pool has {free / GIB:.1f} of {size / GIB:.1f} GiB free, {points} points"
                          f" are kept, and Virtax holds the last {kept / GIB:.1f} GiB back from disks")
