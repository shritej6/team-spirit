"""Every limit in one place: those of a run, and those of what a guest can do to its host."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction


class Stop(StrEnum):
    """Why an exploration stopped. Only the first says that nothing is unknown."""

    ALL = "all explored"
    NARROW = "narrow enough"
    FAILURES = "too many failures"
    FUTURES = "futures used up"
    TIME = "time used up"
    NO_RESULT = "no result from some"
    PERSON = "stopped by a person"
    INFRASTRUCTURE = "infrastructure failed"
    ENGINE = "engine failed"


@dataclass(frozen=True)
class Limits:
    parallel: int = 4
    worlds: int = 1000
    unknown: Fraction = Fraction(0)
    world_seconds: float = 60.0
    tries: int = 3
    repeat: int = 0  # how often each verdict must come again before it counts
    keep: int = 0  # failed worlds whose machines stay, for a person to look inside
    depth: int = 48  # random questions in one history: each one saves the machine
    failed: Fraction | None = None  # no copy starts once more than this has failed
    seconds: float | None = None  # no copy starts after this time
