"""What the conductor needs from Virtax. `Cluster` does it on real machines, and the
tests have simulated ones. A point is the saved state of one machine, which copies
start from. Machines and points are named here by the ids that Virtax gives them.
"""

from __future__ import annotations

from typing import Protocol


class Virtax(Protocol):
    """Each call can raise `ClusterError`, except `short`, which then says no."""

    def capture(self, machine: str, world: str) -> str: ...  # saves it, and returns the point
    def fork(self, point: str, world: str, again: bool) -> str: ...  # starts a copy
    def machines(self) -> set[str]: ...  # all that are there, but for the kept ones
    def points(self) -> set[str]: ...
    def short(self) -> bool: ...  # whether the storage pool has little room
    def stopped(self) -> dict[str, str]: ...  # those that will not run again, and why
    def remove(self, machine: str) -> None: ...
    def forget(self, point: str) -> None: ...  # removes a point
    def keep(self, machine: str) -> None: ...  # leaves it for a person to look inside
