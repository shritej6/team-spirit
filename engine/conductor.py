"""Decides every random answer, and which world runs next.

A machine's question is held until its answer is on disk. For a new random
question that means: save the machine, record its possible answers as worlds,
let the machine itself go on as the likeliest, and start the others from the
saved point as room allows.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import islice
from typing import Protocol

from .cluster import ClusterError
from .draws import Model, Table
from .ledger import Ledger, Split, Totals, World

log = logging.getLogger("engine")
UNKNOWN_FOR = 30.0


class Virtax(Protocol):
    def capture(self, machine: str, world: str) -> str: ...
    def fork(self, point: str, world: str, again: bool) -> str: ...
    def machines(self) -> set[str]: ...
    def remove(self, machine: str) -> None: ...
    def forget(self, point: str) -> None: ...


class Refused(Exception):
    """A question that will not be answered, however often it is asked."""


@dataclass(frozen=True)
class Limits:
    parallel: int = 4
    worlds: int = 1000
    unknown: Fraction = Fraction(0)
    world_seconds: float = 60.0
    tries: int = 3
    repeat: int = 0  # how often each verdict must come again before it counts
    depth: int = 48  # random questions in one history: each one saves the machine


@dataclass
class Conductor:
    ledger: Ledger
    virtax: Virtax
    models: dict[str, Model | Table]
    limits: Limits = field(default_factory=Limits)

    def __post_init__(self) -> None:
        self._changed = threading.Condition(threading.RLock())
        self._saving: set[str] = set()
        self._ending: set[str] = set()  # silent machines that are being removed
        self._since: dict[str, float] = {}
        self._listings: dict[str, Iterator[tuple[str, Fraction]]] = {}
        self._pool = ThreadPoolExecutor(self.limits.parallel + 2, "engine")
        self._error: BaseException | None = None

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
                if world is None or self._error or machine in self._ending:
                    return None
                if world.machine is None:
                    raise Refused("this world has had its verdict")
                if machine not in self._saving:
                    break
                self._changed.wait(1)
            try:
                if question.get("kind") == "verdict":
                    return self._verdict(world, seq, question)
                children = self._outcomes(question)
                if world.runs:
                    raise Refused(f"it {world.seen} before, and now asks for more")
                if world.depth >= self.limits.depth:
                    raise Refused(f"over {self.limits.depth} random questions in one history")
            except Refused as refused:
                self._give_up(world, str(refused))
                raise
            self._saving.add(machine)
        try:
            return self._split(world, seq, question, children)
        finally:
            with self._changed:
                self._saving.discard(machine)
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

    def _verdict(self, world: World, seq: int, question: dict[str, object]) -> str:
        result = question.get("result")
        if result not in ("pass", "fail"):
            raise Refused(f"{result!r} is no verdict")
        assert world.machine is not None
        self.ledger.verdict(world, seq, result == "pass", str(question.get("note", "")),
                            1 + self.limits.repeat)
        self._ended(world)
        self._pool.submit(self._guard, self.virtax.remove, world.machine)
        return ""

    def _give_up(self, world: World, why: str) -> None:
        """Ends a world that would only ask the same again: it stays unknown."""
        if world.runs:
            self.ledger.unstable(world, why)
        else:
            self.ledger.again(world, why, 0)
        self._ended(world)
        self._pool.submit(self._guard, self.virtax.remove, world.machine)

    def _ended(self, world: World) -> None:
        self._since.pop(world.name, None)
        if world.parent is not None and self.ledger.settled(world.parent):
            point = self.ledger.split_of(world.parent).point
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

    def _split(self, world: World, seq: int, question: dict[str, object],
               outcomes: Iterator[tuple[str, Fraction]]) -> str:
        assert world.machine is not None
        point = self.virtax.capture(world.machine, world.name)
        first = list(islice(outcomes, 2))
        with self._changed:
            whole = question["kind"] == "measure" or len(first) < 2
            split = Split(world.name, seq, question, point, len(first), whole)
            self.ledger.split(world, split, first)
            if not whole:
                self._listings[world.name] = outcomes
            self._since.pop(world.name, None)
            self._changed.notify_all()
        log.info("split %s at question %d", world.name, seq)
        return first[0][0]

    # Running

    def explore(self) -> Totals:
        """Runs worlds until all are run or a limit is met."""
        self._take_up()
        with self._changed:
            while not self._error:
                self._watch()
                begun = self._begin_next()
                if not begun and not self.ledger.running():
                    break
                if not begun:
                    self._changed.wait(0.5)
        self._pool.shutdown(wait=True)
        if self._error:
            raise self._error
        return self.ledger.totals()

    def _take_up(self) -> None:
        """Goes on from what an engine before this one left."""
        there = self.virtax.machines()
        for machine in there & self.ledger.ended():
            self.virtax.remove(machine)
        with self._changed:
            for world in self.ledger.running():
                if world.machine is None:
                    self.ledger.again(world, "its start was interrupted", world.tries + 1)
                elif world.machine not in there:
                    self.ledger.again(world, "its machine is gone", self.limits.tries)
            for split in self.ledger.splits("NOT whole"):
                outcomes = self._outcomes(split.question)
                self._listings[split.world] = islice(outcomes, split.listed, None)

    def _begin_next(self) -> bool:
        """Starts the likeliest world there is room for; whether it did."""
        if len(self.ledger.running()) >= self.limits.parallel:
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
        try:
            machine = self.virtax.fork(split.point, world.run, world.tries > 0)
        except ClusterError as error:
            with self._changed:
                log.warning("%s did not start: %s", world.name, error)
                self.ledger.again(world, f"it did not start: {error}", self.limits.tries)
                self._ended(world)
            return
        with self._changed:
            self.ledger.started(world, machine, split.seq)
            self._since[world.name] = time.monotonic()
            self._changed.notify_all()

    def _watch(self) -> None:
        """Ends worlds that have said nothing for too long."""
        now = time.monotonic()
        for world in self.ledger.running():
            if world.machine is None or world.machine in self._saving | self._ending:
                continue
            if now - self._since.setdefault(world.name, now) < self.limits.world_seconds:
                continue
            log.warning("%s said nothing in %g s", world.name, self.limits.world_seconds)
            self._ending.add(world.machine)
            self._pool.submit(self._guard, self._end_silent, world)

    def _end_silent(self, world: World) -> None:
        """Without the lock: on a lost server it takes long, and others go on."""
        assert world.machine is not None
        # Before the world can start again: its next machine has this one's name.
        self.virtax.remove(world.machine)
        with self._changed:
            self._ending.discard(world.machine)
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
