"""Decides every random answer, and which world runs next.

A machine's question is held until its answer is on disk. For a new random
question that means: save the machine, record its possible answers as worlds,
let the machine itself go on as the likeliest, and start the others from the
saved point as room allows.

A world can be a group of machines. They share nothing but messages and a
quantum register, and both pass through here. When one of them asks a random
question, none is answered until all are saved: so the saved machines agree
on every message that was sent and received.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from enum import StrEnum
from fractions import Fraction
from itertools import islice
from typing import Protocol

from .cluster import ClusterError, NoRoom
from .draws import Model, Table
from .ledger import Ledger, Split, Totals, World
from .register import ONE, NotAllowed, Register

log = logging.getLogger("engine")
UNKNOWN_FOR = 30.0


class Virtax(Protocol):
    def capture(self, machine: str, world: str) -> str: ...
    def fork(self, point: str, world: str, again: bool) -> str: ...
    def machines(self) -> set[str]: ...
    def remove(self, machine: str) -> None: ...
    def forget(self, point: str) -> None: ...
    def keep(self, machine: str) -> None: ...


class Refused(Exception):
    """A question that will not be answered, however often it is asked."""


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


@dataclass
class Conductor:
    ledger: Ledger
    virtax: Virtax
    models: dict[str, Model | Table]
    limits: Limits = field(default_factory=Limits)

    def __post_init__(self) -> None:
        self._changed = threading.Condition(threading.RLock())
        self._saving: set[str] = set()
        self._ending: set[str] = set()  # silent worlds whose machines are being removed
        self._since: dict[str, float] = {}
        self._listings: dict[str, Iterator[tuple[str, Fraction]]] = {}
        self._pool = ThreadPoolExecutor(self.limits.parallel + 2, "engine")
        # Apart from the other pool, whose tasks wait for these.
        self._members = ThreadPoolExecutor(2 * self.limits.parallel + 2, "member")
        self._kept = 0
        self._full_since: float | None = None  # no start has found room since
        self._full_until = 0.0
        self._error: BaseException | None = None
        self._began = time.monotonic()

    # Answering

    def answer(self, machine: str, seq: int, question: dict[str, object]) -> str | None:
        """The answer to a machine's question: `None` when it is to ask again."""
        with self._changed:
            while True:
                world = self._world_asking(machine)
                # Looked up after the world: a machine that asked before the
                # engine knew it is given its answer as it becomes known.
                known = self.ledger.answer(machine, seq)
                if known is not None:
                    return known
                if world is None or self._error or world.name in self._ending:
                    return None
                if machine not in world.machines:
                    raise Refused("this world has had its verdict")
                if (world.name not in self._saving
                        and self.ledger.frozen_by(world) in (None, machine)):
                    try:
                        settled, value = self._settle(world, machine, seq, question)
                    except Refused as refused:
                        self._give_up(world, str(refused))
                        raise
                    if not settled:
                        question = value or question
                        break
                    if value is not None:
                        return value
                self._changed.wait(1)
            try:
                children = self._outcomes(question)
                if world.runs:
                    raise Refused(f"it {world.seen} before, and now asks for more")
                if world.depth >= self.limits.depth:
                    raise Refused(f"over {self.limits.depth} random questions in one history")
            except Refused as refused:
                self._give_up(world, str(refused))
                raise
            self._saving.add(world.name)
            self.ledger.freeze(world, machine)
        try:
            return self._split(world, machine, seq, question, children)
        finally:
            with self._changed:
                self._saving.discard(world.name)
                self._changed.notify_all()

    def _world_asking(self, machine: str) -> World | None:
        """The world `machine` is in, or was in last. One just started may ask
        before the engine knows it, so an unknown one is given a moment."""
        until = time.monotonic() + UNKNOWN_FOR
        while True:
            world = self.ledger.of_machine(machine)
            if world:
                return world
            left = until - time.monotonic()
            if left <= 0:
                return None
            self._changed.wait(min(left, 1))

    def _settle(self, world: World, machine: str, seq: int, question: dict[str, object]
                ) -> tuple[bool, str | dict[str, object] | None]:
        """Answers what is not random: (True, answer), with none for a message
        that is still to come. Else (False, the question with its chances)."""
        me = world.machines.index(machine)
        match question.get("kind"):
            case "verdict":
                return True, self._verdict(world, machine, seq, question)
            case "send":
                to, text = question.get("to"), question.get("text")
                if not (isinstance(to, int) and 0 <= to < len(world.machines)
                        and isinstance(text, str)):
                    raise Refused(f"there is no machine {to!r} to send to")
                self.ledger.send(world.machines[to], text, machine, seq)
                self._changed.notify_all()
                return True, ""
            case "receive":
                return True, self.ledger.receive(machine, seq)
            case "register":
                return self._register(world, me, machine, seq, question.get("step"))
        return False, None

    def _register(self, world: World, me: int, machine: str, seq: int, asked: object
                  ) -> tuple[bool, str | dict[str, object] | None]:
        try:
            word, *rest = asked  # type: ignore[misc]
            step = [word, me, *rest]
            register = Register(self.ledger.steps(world.machines[0]))
            register.check(step)
            if word != "measure":
                if word == "give" and not 0 <= rest[1] < len(world.machines):
                    raise NotAllowed(f"there is no machine {rest[1]}")
                register.take(step)
                self.ledger.step(world, step, machine, seq, "")
                return True, ""
        except (NotAllowed, TypeError, ValueError, IndexError) as error:
            raise Refused(f"not on this register: {error}") from error
        one = register.chance(rest[0])
        if 0 < one < ONE:
            return False, {"kind": "measure", "one": one, "of": ONE, "qubit": rest[0]}
        value = int(one > 0)
        self.ledger.step(world, ["measured", me, rest[0], value], machine, seq, str(value))
        return True, str(value)

    def _verdict(self, world: World, machine: str, seq: int, question: dict[str, object]) -> str:
        result = question.get("result")
        if result not in ("pass", "fail"):
            raise Refused(f"{result!r} is no verdict")
        self.ledger.verdict(world, machine, seq, result == "pass", str(question.get("note", "")),
                            1 + self.limits.repeat)
        self._ended(world)
        # With repeats, a world that failed is to run again under the same name.
        keep = result == "fail" and not self.limits.repeat and self._kept < self.limits.keep
        self._kept += keep
        self._remove(world, self.virtax.keep if keep else self.virtax.remove)
        return ""

    def _remove(self, world: World, how: Callable[[str], None] | None = None) -> None:
        for machine in world.machines:
            self._pool.submit(self._guard, how or self.virtax.remove, machine)

    def _give_up(self, world: World, why: str) -> None:
        """Ends a world that would only ask the same again: it stays unknown."""
        if world.runs:
            self.ledger.unstable(world, why)
        else:
            self.ledger.again(world, why, 0)
        self._ended(world)
        self._remove(world)

    def _ended(self, world: World) -> None:
        self._since.pop(world.name, None)
        if world.parent is not None and self.ledger.settled(world.parent):
            for point in self.ledger.split_of(world.parent).points:
                self._pool.submit(self._guard, self.virtax.forget, point)
        self._changed.notify_all()

    def _outcomes(self, question: dict[str, object]) -> Iterator[tuple[str, Fraction]]:
        """The possible answers to a question, likeliest first."""
        if question.get("kind") == "measure":
            one, parts = question.get("one"), question.get("of")
            if not (isinstance(one, int) and isinstance(parts, int) and 0 < one < parts):
                raise Refused("a measurement's chance is not between 0 and 1")
            p = Fraction(one, parts)
            both = [("0", 1 - p), ("1", p)]
            return iter(sorted(both, key=lambda outcome: -outcome[1]))
        if question.get("kind") == "draw":
            model = self.models.get(str(question.get("model")))
            if model is None:
                raise Refused(f"there is no error model {question.get('model')!r}")
            return ((pattern.text, pattern.chance) for pattern in model.patterns())
        raise Refused(f"{question.get('kind')!r} is no question")

    def _each(self, do, *lists) -> tuple[str, ...]:
        """Does it for every machine of a group at once. All have ended, well or
        not, before an error is raised, so that a second try meets none of them."""
        tasks = [self._members.submit(do, *words) for words in zip(*lists, strict=True)]
        wait(tasks)
        return tuple(task.result() for task in tasks)

    def _split(self, world: World, machine: str, seq: int, question: dict[str, object],
               outcomes: Iterator[tuple[str, Fraction]]) -> str:
        points = self._each(self.virtax.capture, world.machines,
                            _names(world.name, len(world.machines)))
        first = list(islice(outcomes, 2))
        with self._changed:
            whole = question["kind"] == "measure" or len(first) < 2
            split = Split(world.name, seq, question, points, len(first), whole,
                          world.machines.index(machine))
            self.ledger.split(world, split, first)
            if not whole:
                self._listings[world.name] = outcomes
            self._since.pop(world.name, None)
            self._changed.notify_all()
        log.info("split %s at question %d", world.name, seq)
        return first[0][0]

    # Running

    def explore(self) -> Totals:
        """Runs worlds until all are run or a limit is met, and records why it stopped."""
        self._began = time.monotonic()
        self.ledger.exploring()
        try:
            self._run_all()
        except BaseException as error:
            reason = (Stop.PERSON if isinstance(error, KeyboardInterrupt) else
                      Stop.INFRASTRUCTURE if isinstance(error, ClusterError) else Stop.ENGINE)
            self._record(reason, str(error)[:500])
            raise
        self._record(self._why_over())
        return self.ledger.totals()

    def _run_all(self) -> None:
        self._take_up()
        with self._changed:
            while not self._error:
                self._watch()
                begun = self._begin_next()
                held_back = time.monotonic() < self._full_until
                if not begun and not held_back and not self.ledger.running():
                    break
                if not begun:
                    self._changed.wait(0.5)
        self._pool.shutdown(wait=True)
        if self._error:
            raise self._error

    def _why_over(self) -> Stop:
        """Why nothing more was begun, when nothing went wrong."""
        unknown = self.ledger.totals().unknown
        if unknown == 0:
            return Stop.ALL
        if self._too_many_failed():
            return Stop.FAILURES
        if unknown <= self.limits.unknown:
            return Stop.NARROW
        if self.ledger.over():
            return Stop.NO_RESULT
        return Stop.FUTURES if self.ledger.begun() >= self.limits.worlds else Stop.TIME

    def _record(self, reason: Stop, more: str = "") -> None:
        with self._changed:
            unknown = self.ledger.totals().unknown
            left = f"{float(unknown):.3g} of the chance is unknown" if unknown else "nothing is unknown"
            self.ledger.stopped(reason, f"{left}; {more}" if more else left)

    def _take_up(self) -> None:
        """Goes on from what an engine before this one left."""
        there = self.virtax.machines()
        for machine in there & self.ledger.ended():
            self.virtax.remove(machine)
        with self._changed:
            for world in self.ledger.running():
                if not world.machines:
                    self.ledger.again(world, "its start was interrupted", world.tries + 1)
                elif not there.issuperset(world.machines):
                    for machine in world.machines:
                        self.virtax.remove(machine)
                    self.ledger.again(world, "a machine of it is gone", self.limits.tries)
            for split in self.ledger.splits("NOT whole"):
                outcomes = self._outcomes(split.question)
                self._listings[split.world] = islice(outcomes, split.listed, None)

    def _begin_next(self) -> bool:
        """Starts the likeliest world there is room for; whether it did."""
        if (len(self.ledger.running()) >= self.limits.parallel
                or time.monotonic() < self._full_until or self._one_tries_for_room()
                or self._too_many_failed() or self._time_is_up()):
            return False
        enough = self._enough()
        if not enough:
            self._list_more()
        world = self.ledger.likeliest(begun=enough)
        if world is None:
            return False
        self.ledger.starting(world)
        self._pool.submit(self._guard, self._start, world)
        return True

    def _too_many_failed(self) -> bool:
        return self.limits.failed is not None and self.ledger.totals().failed > self.limits.failed

    def _time_is_up(self) -> bool:
        return (self.limits.seconds is not None
                and time.monotonic() - self._began >= self.limits.seconds)

    def _enough(self) -> bool:
        return (self.ledger.begun() >= self.limits.worlds
                or self.ledger.totals().unknown <= self.limits.unknown)

    def _list_more(self) -> None:
        """Keeps one more pattern listed than can be started at once."""
        for name, outcomes in list(self._listings.items()):
            if self.ledger.waiting(name):
                continue
            some = list(islice(outcomes, self.limits.parallel))
            whole = len(some) < self.limits.parallel
            self.ledger.more(self.ledger.world(name), some, whole)
            if whole:
                del self._listings[name]

    def _start(self, world: World) -> None:
        assert world.parent is not None
        with self._changed:
            split = self.ledger.split_of(world.parent)
        began: list[str] = []

        def fork(*words: object) -> str:
            began.append(self.virtax.fork(*words))
            return began[-1]

        try:
            names = _names(world.run, len(split.points))
            machines = self._each(fork, split.points, names, [world.tries > 0] * len(names))
        except ClusterError as error:
            if isinstance(error, NoRoom):  # part of a group would hold the room that others need
                for machine in began:
                    self.virtax.remove(machine)
            with self._changed:
                log.warning("%s did not start: %s", world.name, error)
                # Room comes as others end. That is no fault of this world.
                waits = isinstance(error, NoRoom) and self._room_may_come()
                self.ledger.again(world, f"it did not start: {error}",
                                  world.tries + 1 if waits else self.limits.tries)
                self._ended(world)
            return
        with self._changed:
            self._full_since = None
            self.ledger.started(world, machines, split)
            self._since[world.name] = time.monotonic()
            self._changed.notify_all()

    def _room_may_come(self) -> bool:
        """Holds the next start back a second; false after a world's time of that."""
        now = time.monotonic()
        self._full_since = self._full_since or now
        self._full_until = now + 1
        return now - self._full_since < self.limits.world_seconds

    def _one_tries_for_room(self) -> bool:
        """Whether room is short and a world is starting. Two groups that start
        at once then could each take a part of the room, time after time."""
        return self._full_since is not None and any(
            not world.machines for world in self.ledger.running())

    def _watch(self) -> None:
        """Ends worlds that have said nothing for too long."""
        now = time.monotonic()
        for world in self.ledger.running():
            if not world.machines or world.name in self._saving | self._ending:
                continue
            if now - self._since.setdefault(world.name, now) < self.limits.world_seconds:
                continue
            log.warning("%s said nothing in %g s", world.name, self.limits.world_seconds)
            self._ending.add(world.name)
            self._pool.submit(self._guard, self._end_silent, world)

    def _end_silent(self, world: World) -> None:
        """Without the lock: on a lost server it takes long, and others go on."""
        # Before the world can start again: its next machines have these names.
        for machine in world.machines:
            self.virtax.remove(machine)
        with self._changed:
            self._ending.discard(world.name)
            self.ledger.again(world, "it gave no verdict in time", self.limits.tries)
            self._ended(world)

    def _guard(self, do, *words) -> None:
        """Has `explore` raise what goes wrong in another thread."""
        try:
            do(*words)
        except BaseException as error:  # noqa: BLE001 - raised again by explore
            log.error("%s%r failed: %s", getattr(do, "__name__", do), words, error)
            with self._changed:
                self._error = self._error or error
                self._changed.notify_all()


def _names(world: str, count: int) -> list[str]:
    """What the points or copies of a world's machines are named after."""
    return [world, *(f"{world}/{number}" for number in range(1, count))]
