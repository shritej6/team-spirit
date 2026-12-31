"""Error models: which errors can happen, and every pattern of them, likeliest first."""

from __future__ import annotations

import heapq
import json
import math
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

NOTHING = "none"


@dataclass(frozen=True)
class Pattern:
    """The errors that happen, by number, and the exact chance of just those."""

    errors: tuple[int, ...]
    chance: Fraction

    @property
    def text(self) -> str:
        return ",".join(map(str, self.errors)) or NOTHING


@dataclass(frozen=True)
class Model:
    """Independent errors, each with its own chance, below one half."""

    chances: tuple[Fraction, ...]

    def __post_init__(self) -> None:
        for number, chance in enumerate(self.chances):
            if not 0 < chance < Fraction(1, 2):
                raise ValueError(f"error {number} has chance {chance}, not between 0 and 1/2")

    def chance(self, errors: tuple[int, ...]) -> Fraction:
        happen = set(errors)
        whole = Fraction(1)
        for number, chance in enumerate(self.chances):
            whole *= chance if number in happen else 1 - chance
        return whole

    def patterns(self) -> Iterator[Pattern]:
        """Every pattern once, never a likelier one after a less likely one.

        With the errors sorted by their odds, each set of them is reached from
        one other: by taking in the next error, or by moving the last one on.
        Neither step can make a pattern likelier, so a heap gives them in order.
        """
        order = sorted(range(len(self.chances)), key=lambda number: -self.chances[number])
        odds = [self.chances[number] / (1 - self.chances[number]) for number in order]
        costs = [-math.log(odd) for odd in odds]
        nothing = self.chance(())
        yield Pattern((), nothing)
        # Ordered by cost, then by place, so that a second run lists the same.
        heap: list[tuple[float, tuple[int, ...]]] = [(costs[0], (0,))] if costs else []
        while heap:
            cost, places = heapq.heappop(heap)
            chance = nothing * math.prod((odds[place] for place in places), start=Fraction(1))
            yield Pattern(tuple(sorted(order[place] for place in places)), chance)
            last = places[-1] + 1
            if last < len(order):
                heapq.heappush(heap, (cost + costs[last], (*places, last)))
                moved = cost - costs[last - 1] + costs[last]
                heapq.heappush(heap, (moved, (*places[:-1], last)))


@dataclass(frozen=True)
class Record:
    """One recorded outcome of a table, by its place there, and its share."""

    number: int
    chance: Fraction

    @property
    def text(self) -> str:
        return str(self.number)


@dataclass(frozen=True)
class Table:
    """Outcomes of which exactly one happens, such as shots of a real chip."""

    chances: tuple[Fraction, ...]

    def __post_init__(self) -> None:
        if not all(chance > 0 for chance in self.chances):
            raise ValueError("an outcome of a table has no chance")
        if sum(self.chances) != 1:
            raise ValueError(f"the chances of a table add to {sum(self.chances)}, not to 1")

    def patterns(self) -> Iterator[Record]:
        """Every outcome once, likeliest first, and in the table's order when equal."""
        order = sorted(range(len(self.chances)), key=lambda number: -self.chances[number])
        return (Record(number, self.chances[number]) for number in order)


def load(path: Path) -> dict[str, Model | Table]:
    """The models of a JSON file: {"name": ["1/1000", ...]} for independent
    errors, {"name": {"one_of": ["3/4", "1/4"]}} for a table."""
    models: dict[str, Model | Table] = {}
    for name, model in json.loads(path.read_text()).items():
        if isinstance(model, dict):
            models[name] = Table(tuple(map(Fraction, model["one_of"])))
        else:
            models[name] = Model(tuple(map(Fraction, model)))
    return models
