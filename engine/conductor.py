"""Gives every random answer, and chooses which world runs next.

A world is one possible future: a machine, or a group of machines, with the random answers it had.
For a new random question, the engine saves the machine with the question still open. It writes each
possible answer to the ledger as a new world. The machine goes on as the likeliest one, and copies of
the saved point run the others. The order is save, write, answer: after a crash at any step, the next
engine finds in Virtax and in the ledger what it needs to go on.

One lock, `_changed`, guards the ledger and the fields of `Conductor`. Once the run has begun, no
thread holds it while it waits for Virtax. `_saving` and `_ending` name the worlds that wait.
When a machine of a group asks a random question, no machine of it is answered until all are saved.
So the saved machines agree on every message that was sent and received.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Collection, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from fractions import Fraction
from itertools import islice

from .cluster import ClusterError, Late, NoRoom
from .draws import Model, Table, answers_to
from .health import Looks, Members, Saves, dead, waits_for_memory
from .ledger import Ledger
from .limits import Limits, Stop, check_message
from .records import Answer, Asked, Refused, Split, Totals, World, names
from .register import ONE, NotAllowed, Registers
from .virtax import Virtax

log = logging.getLogger("engine")
UNKNOWN_FOR = 30.0  # seconds that a machine may ask before the ledger knows it


@dataclass
class Conductor:
    """Runs one exploration. `answer` is called by the server's threads, `explore` by the main one."""

    ledger: Ledger
    virtax: Virtax
    models: dict[str, Model | Table]
    limits: Limits = field(default_factory=Limits)

    def __post_init__(self) -> None:
        self._changed = threading.Condition(threading.RLock())
        self._saving: set[str] = set()  # worlds whose machines are being saved
        self._ending: set[str] = set()  # silent worlds whose machines are being removed
        self._since: dict[str, float] = {}  # when each world began to run, for its time limit
        self._listings: dict[str, Iterator[tuple[str, Fraction]]] = {}  # answers not yet in the ledger
        self._pool = ThreadPoolExecutor(self.limits.parallel + 2, "engine")
        self._members = Members(2 * self.limits.parallel + 2, "member")  # apart: _pool waits for these
        self._registers = Registers(self.ledger)
        self._saves = Saves(self.limits.parallel)
        self._looks = Looks()
        self._kept = 0  # failed worlds whose machines were left for a person
        self._left: list[str] = []  # what was to be removed, and could not be
        self._full_since: float | None = None  # no start has found room since
        self._full_until = 0.0  # no world starts before this time
        self._error: BaseException | None = None  # the first error of any thread: it ends the run
        self._began = time.monotonic()

    def answer(self, machine: str, seq: int, question: dict[str, object]) -> str | None:
        """The answer to a machine's question. `None` means that its device must ask again."""
        asked = Asked(machine, seq, question)
        with self._changed:
            while True:
                world = self._world_asking(machine)
                # Read after the world: `_world_asking` can wait, and the answer can come meanwhile.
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
        except Late as late:
            self._save_was_late(world, late)
            return None
        finally:
            with self._changed:
                self._saving.discard(world.name)
                self._changed.notify_all()

    @contextmanager
    def _ending_if_refused(self, world: World) -> Iterator[None]:
        """A refused question also ends its world, which then stays unknown."""
        try:
            yield
        except Refused as refused:
            self._give_up(world, str(refused))
            raise

    def _begin_save(self, world: World, asked: Asked) -> Iterator[tuple[str, Fraction]]:
        """Holds all machines of the world for a random question, and returns the possible answers."""
        outcomes = self._outcomes(asked.question)
        if world.runs:
            raise Refused(f"it {world.seen} before, and now asks for more")
        if world.depth >= self.limits.depth:
            raise Refused(f"over {self.limits.depth} random questions in one history")
        self._saving.add(world.name)
        self.ledger.freeze(world, asked.machine)
        return outcomes

    def _save_was_late(self, world: World, late: Late) -> None:
        """Ends this try of the world, or the whole run when other saves would not end either."""
        log.warning("%s was not saved: %s", world.name, late)
        with self._changed:
            if self._saves.late(late.full):
                self._error = self._error or late
            else:
                self._end(world, str(late))

    def finish_saves(self) -> None:
        """Waits for all saves, so that none makes a point after the points are removed."""
        self._members.shutdown(wait=True)

    def _world_asking(self, machine: str) -> World | None:
        """The world of `machine`, now or last. A new copy can ask before `_start` has written it: wait."""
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
        """Answers what is not random: `None` while no message has come. Returns a random question
        with its chances. `known` is the answer to another question with this number. That means that
        the machine has restarted, so this question is refused."""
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
        check_message(to, text, len(world.machines), *self.ledger.waiting_messages(world))
        self.ledger.send(world.machines[to], text, asked)
        self._changed.notify_all()
        return ""

    def _register(self, world: World, asked: Asked) -> str | Asked:
        """Does one step on the group's register. A measurement with two possible results is returned
        as a random question. With only one possible result, it is answered here."""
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
        # With repeats, a failed world runs again, and its new machine needs the same name.
        keep = result == "fail" and not self.limits.repeat and self._kept < self.limits.keep
        self._kept += keep
        self._remove(world, self.virtax.keep if keep else self.virtax.remove)
        return ""

    def _remove(self, world: World, how: Callable[[str], None] | None = None) -> None:
        for machine in world.machines:
            self._pool.submit(self._guard, self._clean, how or self.virtax.remove, machine)

    def _clean(self, do: Callable[[str], None], thing: str) -> bool:
        """Removes a machine or point that no world needs. Returns whether it is gone. What stays does
        not change a result, so the run goes on and names it at the end. But it uses room: when more
        things stay than worlds run at once, the run stops."""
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
        """Removes them, and returns whether all are gone. While one stays, its world cannot start
        again, because its next machines get the same names."""
        return all([self._clean(self.virtax.remove, machine) for machine in machines])

    def _give_up(self, world: World, why: str) -> None:
        """Ends a world for good, as unknown. A new try would only ask the same again."""
        if world.runs:
            self.ledger.unstable(world, why)
        else:
            self.ledger.again(world, why, 0)
        self._ended(world)
        self._remove(world)

    def _ended(self, world: World) -> None:
        """Forgets a world that runs no more, and the points that only it still needed."""
        self._since.pop(world.name, None)
        self._registers.ended(world)
        if world.parent is not None:
            self._forget_settled(world.parent)
        self._changed.notify_all()

    def _forget_settled(self, name: str) -> None:
        """Removes the points of a split world once no world will start from them again."""
        if self.ledger.settled(name):
            self._registers.settled(name)
            for point in self.ledger.split_of(name).points:
                self._pool.submit(self._guard, self._clean, self.virtax.forget, point)

    def _outcomes(self, question: dict[str, object]) -> Iterator[tuple[str, Fraction]]:
        return answers_to(question, self.models)

    def _split(self, world: World, asked: Asked, outcomes: Iterator[tuple[str, Fraction]]) -> str:
        """Saves each machine, then writes the split, then returns the likeliest answer. The save is
        outside the lock. After a crash before the write, `capture` finds the saved points by name."""
        points = self._members.each(self.virtax.capture, world.machines,
                            names(world.name, len(world.machines)))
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
            self._saves.ended()
            if world.parent is not None:  # this world starts from its own point now
                self._forget_settled(world.parent)
            self._changed.notify_all()
        log.info("split %s at question %d", world.name, asked.seq)
        return first[0][0]

    def explore(self) -> Totals:
        """Runs worlds until none is left or a limit is met, and records why it stopped."""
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
        except BaseException:  # no thread may work after the ledger is unlocked
            self._pool.shutdown(wait=True, cancel_futures=True)
            raise
        self._pool.shutdown(wait=True)
        if self._error:
            raise self._error

    def _begin_all(self) -> None:
        with self._changed:
            while not self._error:
                self._watch()
                held_back = time.monotonic() < self._full_until  # read first: it can end meanwhile
                begun = self._begin_next()
                if not begun and not held_back and not self.ledger.running():
                    break
                if not begun:
                    self._changed.wait(0.5)

    def _why_over(self) -> Stop:
        """Why no more worlds began, when nothing went wrong."""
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
        """Goes on from what the engine before this one left, also when it was killed."""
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
        """Starts the next world if the limits allow it, and returns whether it did."""
        if (len(self.ledger.running()) >= self.limits.parallel
                or time.monotonic() < self._full_until or self._one_tries_for_room()
                or self._too_many_failed() or self._time_is_up()):
            return False
        enough = self._enough()  # if so, only worlds that must repeat a verdict start
        if not enough:
            self._list_more()
        world = self.ledger.likeliest(begun=enough, newest=self._looks.short)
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
        """Lists the next answers of each split that has none waiting. A model can have too many at once."""
        for name, outcomes in list(self._listings.items()):
            if self.ledger.waiting(name):
                continue
            some = list(islice(outcomes, self.limits.parallel))
            whole = len(some) < self.limits.parallel
            self.ledger.more(self.ledger.world(name), some, whole)
            if whole:
                del self._listings[name]
                self._forget_settled(name)  # its last world may have ended before this line

    def _start(self, world: World) -> None:
        """Starts a copy from each point of the parent, then writes them as the machines of `world`."""
        with self._changed:
            world = self.ledger.world(world.name)  # with this try counted
            assert world.parent is not None
            split = self.ledger.split_of(world.parent)
        began: list[str] = []

        def fork(point: str, name: str, again: bool) -> str:
            machine = self.virtax.fork(point, name, again)
            began.append(machine)  # others of the group do this at the same time
            return machine

        try:
            called = names(world.run, len(split.points))
            machines = self._members.each(fork, split.points, called, [world.tries > 1] * len(called))
        except ClusterError as error:
            # The machines that did start stay for the next try, which starts only the rest. They go
            # when room is short, because others need it, and after the last try.
            last = world.tries - world.excused >= self.limits.tries
            gone = self._freed(began) if last or isinstance(error, NoRoom) else True
            with self._changed:
                log.warning("%s did not start: %s", world.name, error)
                why = f"it did not start: {error}"
                if gone and isinstance(error, NoRoom) and self._room_may_come():  # no fault of this world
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
        """Holds the next start back for a second. False when no start found room for `world_seconds`."""
        now = time.monotonic()
        self._full_since = self._full_since or now
        self._full_until = now + 1
        return now - self._full_since < self.limits.world_seconds

    def _one_tries_for_room(self) -> bool:
        """Whether room is short and a world is starting now. Two groups that start together could
        each take a part of the room, and neither could ever start whole."""
        return self._full_since is not None and any(
            not world.machines for world in self.ledger.running())

    def _watch(self) -> None:
        """Ends worlds that gave no random question and no verdict for too long."""
        if self._looks.due():
            self._pool.submit(self._guard, self._look)
        now = time.monotonic()
        for world in self.ledger.running():
            if not world.machines or world.name in self._saving | self._ending:
                continue
            if now - self._since.setdefault(world.name, now) < self.limits.world_seconds:
                continue
            log.warning("%s gave no verdict in %g s", world.name, self.limits.world_seconds)
            self._end(world, "it gave no verdict in time")

    def _look(self) -> None:
        """Ends worlds with a machine that will not run again, with the reason that Virtax gives."""
        try:
            stopped = self._looks.take(self.virtax)
        except ClusterError as error:
            log.info("the machines were not listed: %s", error)
            return
        with self._changed:  # a world that has had its verdict by now runs no more
            for world, why in dead(self.ledger.running(), stopped):
                if world.name not in self._saving | self._ending:
                    log.warning("%s ends: %s", world.name, why)
                    self._end(world, why)

    def _end(self, world: World, why: str) -> None:
        if world.name not in self._ending:
            self._ending.add(world.name)
            self._pool.submit(self._guard, self._end_silent, world, why)

    def _end_silent(self, world: World, why: str) -> None:
        """Removes the machines without the lock, because that takes long on a lost server."""
        gone = self._freed(world.machines)
        with self._changed:
            self._ending.discard(world.name)
            if gone and waits_for_memory(world, why):
                self._full_until = time.monotonic() + 1
                self.ledger.postpone(world, why)
            else:
                self.ledger.again(world, why, self.limits.tries if gone else 0)
            self._ended(world)

    def _guard(self, do, *words) -> None:
        """Keeps an error of another thread, so that `explore` raises it."""
        try:
            do(*words)
        except BaseException as error:  # noqa: BLE001 - raised again by explore
            log.error("%s%r failed: %s", getattr(do, "__name__", do), words, error)
            with self._changed:
                self._error = self._error or error
                self._changed.notify_all()
