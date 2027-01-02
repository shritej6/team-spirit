"""How F, P and U changed during a run, from the times in its ledger.

F is the chance of what failed, P of what passed, and U of what is not known. This file
only reads, so it also works while the run goes on. A ledger of an older engine has no
times. It gives one point, its last state.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from pathlib import Path

from .ledger import read_only

VERDICTS = ("passed", "failed")
ENDED = (*VERDICTS, "unstable", "silent")


class _Count:
    """The state of every world at one moment of the run, and the sums of them."""

    def __init__(self) -> None:
        self._states: dict[str, str] = {}
        self._counts: Counter[str] = Counter()
        self._begun: set[str] = set()
        self._sums = dict.fromkeys(VERDICTS, Fraction(0))

    def move(self, world: str, state: str, weight: Fraction) -> None:
        """Puts `world` into `state`. Its chance leaves the sum of the state before."""
        before = self._states.get(world)
        if before in self._sums:
            self._sums[before] -= weight
        if state in self._sums:
            self._sums[state] += weight
        if before:
            self._counts[before] -= 1
        self._counts[state] += 1
        self._states[world] = state
        if state == "split":  # its children are counted in its place
            self._begun.discard(world)
        elif state != "planned":
            self._begun.add(world)

    def point(self, seconds: float | None) -> dict[str, object]:
        """One point of the curve. Only a verdict makes U smaller, so a world that ended
        without one stays unknown."""
        failed, passed = self._sums["failed"], self._sums["passed"]
        unknown = 1 - failed - passed
        return {
            "seconds": seconds, "begun": len(self._begun),
            "ended": sum(self._counts[state] for state in ENDED),
            "ended_failed": self._counts["failed"],
            "failed": str(failed), "passed": str(passed), "unknown": str(unknown),
            "failure_rate_at_least": float(failed), "failure_rate_at_most": float(failed + unknown),
        }


def convergence(ledger: Path) -> dict[str, object]:
    """The curve: one point for each time that a world changed its state. Worlds with no
    time in the ledger are counted before the first point."""
    worlds, moves, explorations = _read(ledger)
    count = _Count()
    timed = {(world, state) for _, world, state in moves}
    untimed = [name for name, (state, _) in worlds.items()
               if state != "planned" and (name, state) not in timed]
    for name in untimed:
        count.move(name, *worlds[name])
    first = moves[0][0] if moves else None
    points = [] if moves and not untimed else [count.point(None)]
    for at, world, state in moves:
        count.move(world, state, worlds[world][1])
        points.append(count.point(round(at - first, 3)))
    return {"began": first, "worlds_without_a_time": len(untimed),
            "explorations": explorations, "points": points}


def _read(ledger: Path) -> tuple[dict[str, tuple[str, Fraction]], list[tuple], list[dict]]:
    """The worlds with state and chance, each change of a state, and when engines ran."""
    db = read_only(ledger)
    try:
        db.execute("BEGIN")  # one moment for all that is read
        worlds = {name: (state, Fraction(weight)) for name, state, weight in db.execute(
            "SELECT name, state, weight FROM worlds ORDER BY rowid")}
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'moves'").fetchone():
            return worlds, [], []
        moves = db.execute("SELECT at, world, state FROM moves ORDER BY n").fetchall()
        names = ("began", "ended", "reason", "why")
        explorations = [dict(zip(names, row, strict=True)) for row in db.execute(
            f"SELECT {', '.join(names)} FROM explorations ORDER BY n")]
        return worlds, moves, explorations
    finally:
        db.close()
