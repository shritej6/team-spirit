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
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import islice
from typing import Protocol

from .cluster import ClusterError, NoRoom
from .draws import Model, Table
from .ledger import Ledger
from .limits import MESSAGE_BYTES, MESSAGES, Limits, Stop
from .records import Answer, Asked, Split, Totals, World
from .register import ONE, NotAllowed, Registers

log = logging.getLogger("engine")
UNKNOWN_FOR = 30.0


class Virtax(Protocol):
    def capture(self, machine: str, world: str) -> str: ...
    def fork(self, point: str, world: str, again: bool) -> str: ...
    def machines(self) -> set[str]: ...
    def points(self) -> set[str]: ...
    def remove(self, machine: str) -> None: ...
    def forget(self, point: str) -> None: ...
    def keep(self, machine: str) -> None: ...


class Refused(Exception):
    """A question that will not be answered, however often it is asked."""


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
        self._registers = Registers(self.ledger)
        self._kept = 0
        self._left: list[str] = []  # what was to be removed, and could not be
        self._full_since: float | None = None  # no start has found room since
        self._full_until = 0.0
        self._error: BaseException | None = None
        self._began = time.monotonic()

    # Answering

    def answer(self, machine: str, seq: int, question: dict[str, object]) -> str | None:
        """The answer to a machine's question: `None` when it is to ask again."""
        asked = Asked(machine, seq, question)
        with self._changed:
            while True:
                world = self._world_asking(machine)
                # Looked up after the world: a machine that asked before the
                # engine knew it is given its answer as it becomes known.
                known = self.ledger.answer(machine, seq)
                if known is not None and known.is_to(question):
                    return known.value
                if world is None or self._error or world.name in self._ending:
                    return None
                if machine not in world.machines:
                    raise Refused("this world has had its verdict")
                if (world.name not in self._saving
                        and self.ledger.frozen_by(world) in (None, machine)):
                    with self._ending_if_refused(world):
                        said = self._settle(world, asked, known)
                        if isinstance(said, Asked):
                            asked, outcomes = said, self._begin_save(world, said)
                            break
                    if said is not None:
                        return said
                self._changed.wait(1)
        try:
            return self._split(world, asked, outcomes)
        finally:
            with self._changed:
                self._saving.discard(world.name)
                self._changed.notify_all()

    @contextmanager
    def _ending_if_refused(self, world: World) -> Iterator[None]:
        try:
            yield
        except Refused as refused:
            self._give_up(world, str(refused))
            raise

    def _begin_save(self, world: World, asked: Asked) -> Iterator[tuple[str, Fraction]]:
        """Holds the whole world for a random question; its possible answers."""
        outcomes = self._outcomes(asked.question)
        if world.runs:
            raise Refused(f"it {world.seen} before, and now asks for more")
        if world.depth >= self.limits.depth:
            raise Refused(f"over {self.limits.depth} random questions in one history")
        self._saving.add(world.name)
        self.ledger.freeze(world, asked.machine)
        return outcomes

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

    def _settle(self, world: World, asked: Asked, known: Answer | None) -> str | Asked | None:
        """Answers what is not random, with none for a message that is still to
        come. What is random is given back, as a question with its chances.
        `known` is the answer to another question that had this number: a
        device counts anew when its machine restarts."""
        if known is not None:
            raise Refused(f"question {asked.seq} was another before: the machine has restarted")
        match asked.question.get("kind"):
            case "verdict":
                return self._verdict(world, asked)
            case "send":
                return self._send(world, asked)
            case "receive":
                return self.ledger.receive(asked)
            case "register":
                return self._register(world, asked)
        return asked

    def _send(self, world: World, asked: Asked) -> str:
        to, text = asked.question.get("to"), asked.question.get("text")
        if not (isinstance(to, int) and 0 <= to < len(world.machines) and isinstance(text, str)):
            raise Refused(f"there is no machine {to!r} to send to")
        count, size = self.ledger.waiting_messages(world)
        if count >= MESSAGES:
            raise Refused(f"{MESSAGES} messages wait in this group, and no more are taken")
        if size + len(text.encode()) > MESSAGE_BYTES:
            raise Refused(f"over {MESSAGE_BYTES} bytes of messages would wait in this group")
        self.ledger.send(world.machines[to], text, asked)
        self._changed.notify_all()
        return ""

    def _register(self, world: World, asked: Asked) -> str | Asked:
        me = world.machines.index(asked.machine)
        try:
            said: list = asked.question["step"]  # type: ignore[assignment]
            word, rest = said[0], said[1:]
            step = [word, me, *rest]
            with self._registers.changing(world) as register:
                register.check(step)
                if word != "measure":
                    if word == "give" and not 0 <= rest[1] < len(world.machines):
                        raise NotAllowed(f"there is no machine {rest[1]}")
                    register.take(step)
                    self.ledger.step(world, step, asked, "")
                    return ""
        except (NotAllowed, KeyError, TypeError, ValueError, IndexError) as error:
            raise Refused(f"not on this register: {error}") from error
        one = register.chance(rest[0])
        if 0 < one < ONE:
            return replace(asked, question={"kind": "measure", "one": one, "of": ONE, "qubit": rest[0]})
        value = int(one > 0)
        with self._registers.changing(world) as register:
            register.take(["measured", me, rest[0], value])
            self.ledger.step(world, ["measured", me, rest[0], value], asked, str(value))
        return str(value)

    def _verdict(self, world: World, asked: Asked) -> str:
        result = asked.question.get("result")
        if result not in ("pass", "fail"):
            raise Refused(f"{result!r} is no verdict")
        self.ledger.verdict(world, asked, result == "pass", str(asked.question.get("note", "")),
                            1 + self.limits.repeat)
        self._ended(world)
        # With repeats, a world that failed is to run again under the same name.
        keep = result == "fail" and not self.limits.repeat and self._kept < self.limits.keep
        self._kept += keep
        self._remove(world, self.virtax.keep if keep else self.virtax.remove)
        return ""

    def _remove(self, world: World, how: Callable[[str], None] | None = None) -> None:
        for machine in world.machines:
            self._pool.submit(self._guard, self._clean, how or self.virtax.remove, machine)

    def _clean(self, do: Callable[[str], None], thing: str) -> bool:
        """Ends what no world needs any more; whether it did. What stays changes no
        result, so the run goes on and names it. But it takes the room of others:
        more of them than worlds run at once stop the run."""
        try:
            do(thing)
        except ClusterError as error:
            log.warning("%s could not be removed: %s", thing, error)
            with self._changed:
                self._left += [thing] if thing not in self._left else []
                if len(self._left) > self.limits.parallel:
                    raise
            return False
        return True

    def _freed(self, machines: Collection[str]) -> bool:
        """Removes them; whether all are gone. While one stays, its world cannot start
        again: the next machines of it have these names."""
        return all([self._clean(self.virtax.remove, machine) for machine in machines])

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
        self._registers.ended(world)
        if world.parent is not None:
            self._forget_settled(world.parent)
        self._changed.notify_all()

    def _forget_settled(self, name: str) -> None:
        """The points of a split world go once no world is to start from them again."""
        if self.ledger.settled(name):
            self._registers.settled(name)
            for point in self.ledger.split_of(name).points:
                self._pool.submit(self._guard, self._clean, self.virtax.forget, point)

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

    def _split(self, world: World, asked: Asked, outcomes: Iterator[tuple[str, Fraction]]) -> str:
        points = self._each(self.virtax.capture, world.machines,
                            _names(world.name, len(world.machines)))
        first = list(islice(outcomes, 2))
        with self._changed:
            whole = asked.question["kind"] == "measure" or len(first) < 2
            split = Split(world.name, asked.seq, asked.question, points, len(first), whole,
                          world.machines.index(asked.machine))
            self.ledger.split(world, split, first)
            self._registers.split(world, split, first[0][0])
            if not whole:
                self._listings[world.name] = outcomes
            self._since.pop(world.name, None)
            self._changed.notify_all()
        log.info("split %s at question %d", world.name, asked.seq)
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
        try:
            self._take_up()
            self._begin_all()
        except BaseException:  # nothing may be at work when the lock on the ledger goes
            self._pool.shutdown(wait=True, cancel_futures=True)
            raise
        self._pool.shutdown(wait=True)
        if self._error:
            raise self._error

    def _begin_all(self) -> None:
        with self._changed:
            while not self._error:
                self._watch()
                held_back = time.monotonic() < self._full_until  # before: it can end meanwhile
                begun = self._begin_next()
                if not begun and not held_back and not self.ledger.running():
                    break
                if not begun:
                    self._changed.wait(0.5)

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
            stays = f"not removed: {', '.join(self._left)}" if self._left else ""
            self.ledger.stopped(reason, "; ".join(part for part in (left, more, stays) if part))

    def _take_up(self) -> None:
        """Goes on from what an engine before this one left."""
        there, points = self.virtax.machines(), self.virtax.points()
        with self._changed:  # inside a split, a machine is in no world for a moment
            ended = there & self.ledger.ended()
        for machine in ended:
            self._clean(self.virtax.remove, machine)
        with self._changed:
            for world in self.ledger.running():
                if not world.machines:
                    self.ledger.postpone(world, "its start was interrupted")
                elif not there.issuperset(world.machines):
                    tries = self.limits.tries if self._freed(world.machines) else 0
                    self.ledger.again(world, "a machine of it is gone", tries)
            for split in self.ledger.splits("NOT whole"):
                outcomes = self._outcomes(split.question)
                self._listings[split.world] = islice(outcomes, split.listed, None)
            for split in self.ledger.splits("whole"):
                if not points.isdisjoint(split.points):
                    self._forget_settled(split.world)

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
                self._forget_settled(name)  # its last world may have ended before this

    def _start(self, world: World) -> None:
        with self._changed:
            world = self.ledger.world(world.name)  # with this try counted
            assert world.parent is not None
            split = self.ledger.split_of(world.parent)
        began: list[str] = []

        def fork(point: str, name: str, again: bool) -> str:
            began.append(self.virtax.fork(point, name, again))
            return began[-1]

        try:
            names = _names(world.run, len(split.points))
            machines = self._each(fork, split.points, names, [world.tries > 1] * len(names))
        except ClusterError as error:
            # Part of a group stays for the next try, which then starts only the rest. But
            # it would hold the room that others need, and after the last try nobody needs it.
            last = world.tries - world.excused >= self.limits.tries
            gone = self._freed(began) if last or isinstance(error, NoRoom) else True
            with self._changed:
                log.warning("%s did not start: %s", world.name, error)
                why = f"it did not start: {error}"
                # Room comes as others end. That is no fault of this world.
                if gone and isinstance(error, NoRoom) and self._room_may_come():
                    self.ledger.postpone(world, why)
                else:
                    self.ledger.again(world, why, self.limits.tries if gone else 0)
                self._ended(world)
            return
        with self._changed:
            self._full_since = None
            self.ledger.started(world, machines, split)
            self._registers.started(world, machines, split)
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
        """Ends worlds that have been without a split or a verdict for too long."""
        now = time.monotonic()
        for world in self.ledger.running():
            if not world.machines or world.name in self._saving | self._ending:
                continue
            if now - self._since.setdefault(world.name, now) < self.limits.world_seconds:
                continue
            log.warning("%s gave no verdict in %g s", world.name, self.limits.world_seconds)
            self._ending.add(world.name)
            self._pool.submit(self._guard, self._end_silent, world)

    def _end_silent(self, world: World) -> None:
        """Without the lock: on a lost server it takes long, and others go on."""
        gone = self._freed(world.machines)
        with self._changed:
            self._ending.discard(world.name)
            self.ledger.again(world, "it gave no verdict in time", self.limits.tries if gone else 0)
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
