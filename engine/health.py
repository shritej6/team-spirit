"""Whether Virtax still does what a run needs: saves that end, and room in its pool.

With no room in the storage pool Virtax waits for some, without an end and without
an error. So the engine sets the end itself, and says what the pool had then.
"""

from __future__ import annotations

from typing import Any

GIB = 1 << 30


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


def room(said: dict[str, Any], points: int) -> tuple[bool, str]:
    """From the answer of `vx cluster pool`: whether the pool is full but for what
    Virtax keeps back from disks, and that in words."""
    # Virtax writes some large numbers as text.
    size, used = (sum(int(volume[what]) for volume in said["volumes"]) for what in ("size", "used"))
    free, kept = size - used, int(said["reserve"])
    return free <= kept, (f"the pool has {free / GIB:.1f} of {size / GIB:.1f} GiB free, {points} points"
                          f" are kept, and Virtax holds the last {kept / GIB:.1f} GiB back from disks")
