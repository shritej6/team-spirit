"""The limits of a run, and the limits of what a guest can do to its host.

A guest is the program in a machine, with its Linux. The engine does not trust it.
Time limits for single calls of Virtax are in `cluster.py` and `health.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction

from .records import Refused

# What one guest can ask of its host. Over the limit for messages or steps, its own world
# ends as unknown. A question that is too long gets no answer, and its world runs out of time.
QUESTION_BYTES = 1 << 20  # one question, as docs/INTERFACES.md has it
MESSAGES = 1000  # that wait in one group. Each copy of the group stores them again
MESSAGE_BYTES = 1 << 20  # of all waiting messages together
STEPS = 5000  # on one shared register in one history. Each copy stores them again


def check_message(to: object, text: object, machines: int, waiting: int, size: int) -> None:
    """Raises `Refused` when there is no machine `to`, or no room for one more message.
    `waiting` messages with `size` bytes wait in the group already."""
    if not (isinstance(to, int) and 0 <= to < machines and isinstance(text, str)):
        raise Refused(f"there is no machine {to!r} to send to")
    if waiting >= MESSAGES:
        raise Refused(f"{MESSAGES} messages wait in this group, and no more are taken")
    if size + len(text.encode()) > MESSAGE_BYTES:
        raise Refused(f"over {MESSAGE_BYTES} bytes of messages would wait in this group")


class Stop(StrEnum):
    """Why an exploration stopped. Only with `ALL` is nothing unknown."""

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
    """The limits of one exploration. A person sets most of them on the command line."""

    parallel: int = 4  # worlds that run at once
    worlds: int = 1000  # worlds that run in all, without those that are split
    unknown: Fraction = Fraction(0)  # the run ends once no more than this is unknown
    world_seconds: float = 60.0  # for a world to ask a random question or give a verdict
    tries: int = 3  # for a world that gives no verdict. Then it stays unknown
    repeat: int = 0  # how often each verdict must come again before it counts
    keep: int = 0  # failed worlds whose machines stay, for a person to look inside
    depth: int = 48  # random questions in one history. Each one saves the machine
    failed: Fraction | None = None  # no copy starts once more than this has failed
    seconds: float | None = None  # no copy starts after this time
