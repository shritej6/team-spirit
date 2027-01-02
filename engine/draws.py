"""Error models: which errors can happen, and every pattern of them, likeliest first.

A pattern is a set of errors that happen together. Each has an exact chance, and the
chances of all patterns of a model add up to exactly 1. The conductor makes one world
of each pattern. A table is a list of recorded outcomes, of which exactly one happens.
"""

from __future__ import annotations

import heapq
import json
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .records import Refused

NOTHING = "none"


@dataclass(frozen=True)
class Pattern:
    """The numbers of the errors that happen, and the exact chance of these and no others."""

    errors: tuple[int, ...]
    chance: Fraction

    @property
    def text(self) -> str:
        """The answer that the program reads, such as `3,17`."""
        return ",".join(map(str, self.errors)) or NOTHING


@dataclass(frozen=True)
class Model:
    """Independent errors, each with its own chance. Below one half, because only then does
    one more error always make a pattern less likely, as `patterns` needs."""

    chances: tuple[Fraction, ...]

    def __post_init__(self) -> None:
        for number, chance in enumerate(self.chances):
            if not 0 < chance < Fraction(1, 2):
                raise ValueError(f"error {number} has chance {chance}, not between 0 and 1/2")

    def chance(self, errors: tuple[int, ...]) -> Fraction:
        """The chance that all of `errors` happen and no other error does."""
        happen = set(errors)
        whole = Fraction(1)
        for number, chance in enumerate(self.chances):
            whole *= chance if number in happen else 1 - chance
        return whole

    def patterns(self) -> Iterator[Pattern]:
        """Every pattern once, the likeliest first. Makes each only when it is asked for.

        The odds of an error are p / (1 - p). To add an error to a pattern multiplies the
        chance by its odds. The errors are sorted, the likeliest first. Each pattern comes
        from exactly one other: by adding the error after its last one, or by replacing
        its last one with the error after it. Neither makes it likelier. So the heap, which
        gives the likeliest pattern it holds, never gives one too late.
        """
        order = sorted(range(len(self.chances)), key=lambda number: -self.chances[number])
        odds = [self.chances[number] / (1 - self.chances[number]) for number in order]
        nothing = self.chance(())
        yield Pattern((), nothing)
        # The chances are negative because a heap gives the smallest first. They are exact:
        # rounded ones could change the order of two that are nearly equal. Equal ones go by
        # place, so each run lists the same order. An engine that goes on after a crash skips
        # as many patterns as the ledger has, and needs that.
        heap: list[tuple[Fraction, tuple[int, ...]]] = [(-odds[0], (0,))] if odds else []
        while heap:
            less, places = heapq.heappop(heap)
            yield Pattern(tuple(sorted(order[place] for place in places)), nothing * -less)
            last = places[-1] + 1
            if last < len(order):
                heapq.heappush(heap, (less * odds[last], (*places, last)))
                moved = less / odds[last - 1] * odds[last]
                heapq.heappush(heap, (moved, (*places[:-1], last)))


@dataclass(frozen=True)
class Record:
    """One outcome of a table: its place in the table, from 0, and its chance."""

    number: int
    chance: Fraction

    @property
    def text(self) -> str:
        return str(self.number)


@dataclass(frozen=True)
class Table:
    """Outcomes of which exactly one happens, such as the recorded shots of a real chip."""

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


def answers_to(question: dict[str, object], models: dict[str, Model | Table]
               ) -> Iterator[tuple[str, Fraction]]:
    """The possible answers to a random question with their chances, likeliest first. Raises
    `Refused` for a question that is not random, or has no chances."""
    if question.get("kind") == "measure":
        one, parts = question.get("one"), question.get("of")
        if not (isinstance(one, int) and isinstance(parts, int) and 0 < one < parts):
            raise Refused("a measurement's chance is not between 0 and 1")
        p = Fraction(one, parts)
        both = [("0", 1 - p), ("1", p)]
        return iter(sorted(both, key=lambda outcome: -outcome[1]))
    if question.get("kind") == "draw":
        model = models.get(str(question.get("model")))
        if model is None:
            raise Refused(f"there is no error model {question.get('model')!r}")
        return ((pattern.text, pattern.chance) for pattern in model.patterns())
    raise Refused(f"{question.get('kind')!r} is no question")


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
