"""The ledger: the record of every world, in one SQLite file.

A world is one history of random answers, of a machine or of a group of machines
that send each other messages. `root` has had none yet; `root:1.0` had 1, then 0.
A world that asks a random question is split: it ends, and a new world begins
for each answer. The chances of the answers of one split add up to 1.

Each change is on disk before the engine acts on it. An engine that was killed
can thus go on from this file. Chances are exact fractions, kept as text,
because a number in SQLite would be rounded.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from .records import LATER, ROOT, SCHEMA, Answer, Asked, Shared, Split, Totals, Unusable, World, plain

# The export has no name of its own for these two states of the engine. `silent` is a
# world that was given up without a verdict. Neither has a verdict of its own.
EXPORTED = {"split": "running", "silent": "running"}


def read_only(path: Path) -> sqlite3.Connection:
    """Opens a ledger to read it alone. The file does not change, also when an older
    engine made it. Raises `Unusable` when there is no ledger at `path`."""
    if not path.exists():
        raise Unusable(f"there is no ledger {path}")
    # SQLite keeps new changes in a side file, `-wal`. Without one, nobody writes to the
    # ledger. Then `immutable` stops SQLite from making side files only to read.
    at_rest = not path.with_name(path.name + "-wal").exists()
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro{'&immutable=1' if at_rest else ''}",
                         uri=True, isolation_level=None)
    try:
        db.execute("SELECT 1 FROM worlds LIMIT 1")
    except sqlite3.DatabaseError as error:
        db.close()
        raise Unusable(f"{path} is no ledger: {error}") from error
    return db


class Ledger:
    """One engine's ledger. All threads share one connection, and a transaction holds what
    any of them writes. So the caller must let only one thread at a time use it."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        # With WAL, a report can read while the engine writes. With FULL, a change is on
        # disk when its transaction ends, so also a loss of power does not take it back.
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)
        for table, column, kind in LATER:
            if column not in {row[1] for row in self._db.execute(f"PRAGMA table_info({table})")}:
                self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        # Kept in memory: to add up thousands of fractions at each look would be slow.
        self._sums = {state: self._sum(state) for state in ("failed", "passed")}

    @classmethod
    def reading(cls, path: Path) -> Ledger:
        """A ledger to report from or to export. It cannot be written."""
        made = cls.__new__(cls)
        made._db = read_only(path)
        made._sums = {state: made._sum(state) for state in ("failed", "passed")}
        return made

    def _sum(self, state: str) -> Fraction:
        rows = self._db.execute("SELECT weight FROM worlds WHERE state = ?", (state,))
        return sum((Fraction(weight) for (weight,) in rows), Fraction(0))

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _whole(self) -> Iterator[None]:
        """A transaction: all that is written inside reaches the disk, or none of it."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def begin(self, *machines: str) -> bool:
        """Makes `machines` the first world, `root`. False when the ledger has one already."""
        with self._whole():
            if self._db.execute("SELECT 1 FROM worlds").fetchone():
                return False
            self._db.execute(
                "INSERT INTO worlds (name, answer, p, weight, chance, state, machines)"
                " VALUES (?, '', '1', '1', 1.0, 'running', ?)",
                (ROOT, json.dumps(machines)),
            )
            self._db.executemany("INSERT INTO machines VALUES (?, ?)",
                                 [(machine, ROOT) for machine in machines])
        return True

    def world(self, name: str) -> World:
        (found,) = self._worlds("name = ?", name)
        return found

    def of_machine(self, machine: str) -> World | None:
        """The world that `machine` is in, or was in last. In the second case, the
        `machines` of that world do not name it."""
        return next(self._worlds(
            "name = (SELECT world FROM machines WHERE machine = ?)", machine), None)

    def machines(self) -> set[str]:
        """Every machine that ever ran a world, with those that the run began with."""
        return {machine for (machine,) in self._db.execute("SELECT machine FROM machines")}

    def ended(self) -> set[str]:
        """The machines whose world has ended. They must be removed."""
        rows = self._db.execute(
            "SELECT machines.machine, worlds.machines FROM machines"
            " JOIN worlds ON worlds.name = machines.world"
        )
        return {machine for machine, there in rows if machine not in json.loads(there)}

    def running(self) -> list[World]:
        return list(self._worlds("state = 'running'"))

    def likeliest(self, begun: bool, newest: bool = False) -> World | None:
        """The next world to run. With `begun`, only one that must repeat its verdict.
        A world whose try was lost goes first, so that no other takes its place
        under a limit. Then the likeliest, which makes the unknown part small soon.
        With `newest`, the world planned last goes before the likeliest. The engine
        then ends one branch before the next, and keeps far fewer points."""
        which = "state = 'planned' AND runs > 0" if begun else "state = 'planned'"
        order = ("ORDER BY tries > 0 DESC, rowid DESC LIMIT 1" if newest else
                 "ORDER BY tries > 0 DESC, chance DESC, name LIMIT 1")
        return next(self._worlds(f"{which} {order}"), None)

    def begun(self) -> int:
        """How many worlds have run or run now, without those that were split."""
        return self._db.execute(
            "SELECT count(*) FROM worlds WHERE state NOT IN ('planned', 'split')"
            " OR (state = 'planned' AND runs > 0)"
        ).fetchone()[0]

    def _worlds(self, which: str, *values: object) -> Iterator[World]:
        rows = self._db.execute(
            "SELECT name, parent, answer, weight, state, tries, machines, runs, seen, excused"
            f" FROM worlds WHERE {which}",
            values,
        )
        for name, parent, answer, weight, state, tries, machines, *rest in rows.fetchall():
            yield World(name, parent, answer, Fraction(weight), state, tries,
                        tuple(json.loads(machines)), *rest)

    def answer(self, machine: str, seq: int) -> Answer | None:
        row = self._db.execute(
            "SELECT value, question FROM answers WHERE machine = ? AND seq = ?", (machine, seq)
        ).fetchone()
        return Answer(*row) if row else None

    def settled(self, parent: str) -> bool:
        """Whether no child of a split world will start from its points again: all
        answers are listed, and no child waits or runs."""
        return self.split_of(parent).whole and not self._db.execute(
            "SELECT 1 FROM worlds WHERE parent = ? AND state IN ('planned', 'running') LIMIT 1",
            (parent,),
        ).fetchone()

    def split(self, world: World, split: Split, children: Iterable[tuple[str, Fraction]]) -> None:
        """Ends `world` and adds `children`. Its machines go on as the first child.
        This is one transaction. After a crash, either the question is still open
        and the machine asks again, or the answer is there to be read."""
        children = list(children)
        shared = self._shared(world)
        with self._whole():
            self._db.execute(
                "UPDATE worlds SET state = 'split', machines = '[]' WHERE name = ?", (world.name,)
            )
            self._db.execute(
                "INSERT INTO splits VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (world.name, split.seq, json.dumps(split.question), json.dumps(split.points),
                 split.listed, split.whole, split.asker, json.dumps(asdict(shared))),
            )
            self._db.execute("DELETE FROM freezes WHERE world = ?", (world.name,))
            self._add(world, children)
            self._run(child(world.name, children[0][0]), world.machines, split, children[0][0])

    def more(self, world: World, children: Iterable[tuple[str, Fraction]], whole: bool) -> None:
        """Adds more children to a split world. `whole` says that these are the last."""
        children = list(children)
        with self._whole():
            self._add(world, children)
            self._db.execute(
                "UPDATE splits SET listed = listed + ?, whole = ? WHERE world = ?",
                (len(children), whole, world.name),
            )

    def _add(self, parent: World, children: list[tuple[str, Fraction]]) -> None:
        """Plans the children. `weight` is the exact chance of the whole history, and
        `chance` the same, rounded: SQLite sorts by it, and no result uses it."""
        for answer, p in children:
            weight = parent.weight * p
            self._db.execute(
                "INSERT INTO worlds (name, parent, answer, p, weight, chance, state)"
                " VALUES (?, ?, ?, ?, ?, ?, 'planned')",
                (child(parent.name, answer), parent.name, answer, str(p), str(weight),
                 float(weight)),
            )

    def splits(self, which: str = "1", *values: object) -> list[Split]:
        rows = self._db.execute(
            "SELECT world, seq, question, points, listed, whole, asker"
            f" FROM splits WHERE {which}",
            values,
        )
        return [
            Split(world, seq, json.loads(question), tuple(json.loads(points)), listed,
                  bool(whole), asker)
            for world, seq, question, points, listed, whole, asker in rows
        ]

    def split_of(self, world: str) -> Split:
        (found,) = self.splits("world = ?", world)
        return found

    def waiting(self, parent: str) -> int:
        """How many listed children of `parent` wait to be started."""
        return self._db.execute(
            "SELECT count(*) FROM worlds WHERE parent = ? AND state = 'planned'", (parent,)
        ).fetchone()[0]

    def over(self) -> bool:
        """Whether no world is left to run, also without limits. When F and P add up
        to 1, none is left, even if a split is not yet marked as `whole`."""
        return sum(self._sums.values()) == 1 or not self._db.execute(
            "SELECT 1 FROM worlds WHERE state IN ('planned', 'running')"
            " UNION ALL SELECT 1 FROM splits WHERE NOT whole LIMIT 1"
        ).fetchone()

    def starting(self, world: World) -> None:
        """Counts the try before Virtax is asked. After a crash in between, the next
        try then knows that it must look for a machine that was already made."""
        self._db.execute(
            "UPDATE worlds SET state = 'running', tries = tries + 1 WHERE name = ?", (world.name,)
        )

    def started(self, world: World, machines: tuple[str, ...], split: Split) -> None:
        """Writes that the copies `machines` run as `world`. They get the messages,
        register steps and last answers that the saved machines had."""
        (shared,) = self._db.execute(
            "SELECT shared FROM splits WHERE world = ?", (split.world,)).fetchone()
        with self._whole():
            self._give(machines, Shared(**json.loads(shared)))
            self._run(world.name, machines, split, world.answer)

    def _run(self, name: str, machines: tuple[str, ...], split: Split, value: str) -> None:
        """Has `machines` run the world `name`. The machine that asked finds `value`
        as the answer to its open question, under its own id."""
        self._db.execute("UPDATE worlds SET state = 'running', machines = ? WHERE name = ?",
                         (json.dumps(machines), name))
        self._db.executemany("INSERT OR REPLACE INTO machines VALUES (?, ?)",
                             [(machine, name) for machine in machines])
        self._answered(Asked(machines[split.asker], split.seq, split.question), value)
        if step := split.step(value):
            self._step(machines[0], step)

    # What a group shares

    def _answered(self, asked: Asked, value: str) -> None:
        self._keep_answer(asked.machine, asked.seq, value, plain(asked.question))

    def _keep_answer(self, machine: str, seq: int, value: str, question: str | None = None) -> None:
        self._db.execute("INSERT INTO answers (machine, seq, value, question) VALUES (?, ?, ?, ?)",
                         (machine, seq, value, question))

    def _step(self, first: str, step: list) -> None:
        self._db.execute("INSERT INTO steps (machine, step) VALUES (?, ?)",
                         (first, json.dumps(step)))

    def _send(self, machine: str, text: str) -> None:
        self._db.execute("INSERT INTO messages (machine, text) VALUES (?, ?)", (machine, text))

    def _shared(self, world: World) -> Shared:
        """What every copy of this group must begin with. One last answer for each
        machine is enough: a device has one question open at a time."""
        last = [self._db.execute("SELECT seq, value, question FROM answers WHERE machine = ?"
                                 " ORDER BY seq DESC LIMIT 1", (machine,)).fetchone()
                for machine in world.machines]
        messages = [[text for (text,) in self._db.execute(
            "SELECT text FROM messages WHERE machine = ? ORDER BY n", (machine,))]
            for machine in world.machines]
        return Shared([list(answer or ()) for answer in last], messages,
                      self.steps(world.machines[0]))

    def _give(self, machines: tuple[str, ...], shared: Shared) -> None:
        """Gives the copies what the saved machines shared. A machine can be saved
        after its last answer was written but before it heard it. Its copy then
        asks again under its own id, and must find that answer."""
        for machine, answer, messages in zip(machines, shared.answers, shared.messages,
                                             strict=True):
            if answer:
                self._keep_answer(machine, *answer)
            for text in messages:
                self._send(machine, text)
        for step in shared.steps:
            self._step(machines[0], step)

    def steps(self, first: str) -> list[list]:
        """The steps done on the register of the group whose first machine is `first`."""
        rows = self._db.execute("SELECT step FROM steps WHERE machine = ? ORDER BY n", (first,))
        return [json.loads(step) for (step,) in rows]

    def step(self, world: World, step: list, asked: Asked, value: str) -> None:
        """Writes a step and its answer together. So a question that is asked again
        gets the answer, and the step is not done twice."""
        with self._whole():
            self._step(world.machines[0], step)
            self._answered(asked, value)

    def waiting_messages(self, world: World) -> tuple[int, int]:
        """How many messages wait in the group, and how many bytes they have together."""
        return self._db.execute(
            "SELECT count(*), coalesce(sum(length(CAST(text AS BLOB))), 0) FROM messages"
            " WHERE machine IN (SELECT value FROM json_each(?))", (json.dumps(world.machines),)
        ).fetchone()

    def send(self, to: str, text: str, asked: Asked) -> None:
        """Queues a message. It is written with the answer, so it is sent only once."""
        with self._whole():
            self._send(to, text)
            self._answered(asked, "")

    def receive(self, asked: Asked) -> str | None:
        """Takes the next message for the machine that asks, and writes it as the answer.
        `None` when no message waits."""
        with self._whole():
            found = self._db.execute("SELECT n, text FROM messages WHERE machine = ?"
                                     " ORDER BY n LIMIT 1", (asked.machine,)).fetchone()
            if found is None:
                return None
            self._db.execute("DELETE FROM messages WHERE n = ?", (found[0],))
            self._answered(asked, found[1])
        return found[1]

    def freeze(self, world: World, machine: str) -> None:
        """Writes that `world` is being saved for a question of `machine`. It is on
        disk so that the next engine also answers no other machine of the group."""
        self._db.execute("INSERT OR IGNORE INTO freezes VALUES (?, ?)", (world.name, machine))

    def frozen_by(self, world: World) -> str | None:
        """The machine whose question `world` is being saved for, or `None`."""
        found = self._db.execute(
            "SELECT machine FROM freezes WHERE world = ?", (world.name,)).fetchone()
        return found[0] if found else None

    def verdict(self, world: World, asked: Asked, passed: bool, note: str, runs: int) -> None:
        """Records a verdict. It counts once `runs` runs have given the same one. Until
        then the world is planned again. A different one makes the world unstable, so
        it stays unknown. `root` has no point to start from again: its one verdict counts."""
        result = "passed" if passed else "failed"
        if world.seen not in (None, result):
            state, note = "unstable", f"{world.seen} before, now {result}: {note}"
        elif world.runs + 1 < runs and world.parent is not None:
            state = "planned"
        else:
            state = result
        with self._whole():
            self._db.execute(
                "UPDATE worlds SET state = ?, note = ?, seen = ?, runs = runs + 1, tries = 0,"
                " excused = 0, machines = '[]' WHERE name = ?",
                (state, note, result, world.name),
            )
            self._answered(asked, "")
        if state in self._sums:
            self._sums[state] += world.weight

    def unstable(self, world: World, note: str) -> None:
        """Ends a world that had a verdict before and did not repeat it."""
        self._db.execute(
            "UPDATE worlds SET state = 'unstable', note = ?, machines = '[]' WHERE name = ?",
            (note, world.name),
        )

    def again(self, world: World, note: str, most: int) -> None:
        """Plans a world that ended with no verdict once more. After `most` tries that
        count it is given up, as `silent`. So is `root`, which has no point."""
        first = world.parent is None
        state = "silent" if first or world.tries - world.excused >= most else "planned"
        with self._whole():  # a world left frozen could not be answered by its next machines
            self._db.execute(
                "UPDATE worlds SET state = ?, note = ?, machines = '[]' WHERE name = ?",
                (state, note, world.name),
            )
            self._db.execute("DELETE FROM freezes WHERE world = ?", (world.name,))

    def close_open(self, note: str) -> None:
        """Gives up every world that waits or runs, because its points are removed."""
        with self._whole():
            self._db.execute("UPDATE worlds SET state = 'silent', note = ?, machines = '[]'"
                             " WHERE state IN ('planned', 'running')", (note,))
            self._db.execute("UPDATE splits SET whole = 1")
            self._db.execute("DELETE FROM freezes")

    def postpone(self, world: World, note: str) -> None:
        """Plans a world once more when the fault was not its own, such as no room.
        `excused` counts these tries, and they do not use up its tries."""
        self._db.execute(
            "UPDATE worlds SET state = 'planned', note = ?, excused = excused + 1, machines = '[]'"
            " WHERE name = ?",
            (note, world.name))

    def exploring(self) -> None:
        self._db.execute("INSERT INTO explorations (began) VALUES (?)", (time.time(),))

    def stopped(self, reason: str, why: str) -> None:
        """Writes why the last exploration stopped."""
        self._db.execute(
            "UPDATE explorations SET ended = ?, reason = ?, why = ?"
            " WHERE n = (SELECT max(n) FROM explorations)", (time.time(), reason, why))

    def last_stop(self) -> dict[str, str | None] | None:
        """Why the last exploration stopped. `None` when an older engine did not keep it."""
        if not self._db.execute("SELECT 1 FROM sqlite_master WHERE name = 'explorations'").fetchone():
            return None
        row = self._db.execute(
            "SELECT reason, why FROM explorations ORDER BY n DESC LIMIT 1").fetchone()
        return dict(zip(("reason", "why"), row, strict=True)) if row else None

    def totals(self) -> Totals:
        counts = dict(self._db.execute("SELECT state, count(*) FROM worlds GROUP BY state"))
        return Totals(self._sums["failed"], self._sums["passed"], counts)

    def export(self) -> Iterator[str]:
        """One line of JSON for each world, a parent before its children."""
        for name, parent, answer, p, state, note in self._db.execute(
            "SELECT name, parent, answer, p, state, note FROM worlds ORDER BY rowid"
        ):
            yield json.dumps({"world": name, "parent": parent, "answer": answer or None, "p": p,
                              "state": EXPORTED.get(state, state), "note": note})


def child(parent: str, answer: str) -> str:
    """The name of a child: `root` and 1 give `root:1`, and `root:1` and 0 give `root:1.0`."""
    return f"{parent}{'.' if ':' in parent else ':'}{answer}"
