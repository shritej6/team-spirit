"""The record of every world, on disk before anything acts on it.

A world is one history of random answers, of a machine or of a group of machines
that send each other messages. `root` has had none yet; `root:1.0` had 1, then 0.
A world that asks for a random answer is split: it ends, and a new world begins
for each answer.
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

# How an export calls the states that only the engine tells apart. Neither has a
# verdict of its own, so both count as unknown.
EXPORTED = {"split": "running", "silent": "running"}


def read_only(path: Path) -> sqlite3.Connection:
    """A ledger that is only looked at: nothing is made, moved or added, also
    when it is from an older engine."""
    if not path.exists():
        raise Unusable(f"there is no ledger {path}")
    # A ledger at rest has no side files, and a reader may not make them.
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
    """One engine's ledger. The caller serialises its use."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)
        for table, column, kind in LATER:
            if column not in {row[1] for row in self._db.execute(f"PRAGMA table_info({table})")}:
                self._db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        self._sums = {state: self._sum(state) for state in ("failed", "passed")}

    @classmethod
    def reading(cls, path: Path) -> Ledger:
        """One to report from or to export."""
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
        """All of what is written inside, or none of it."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def begin(self, *machines: str) -> bool:
        """Makes `machines` the first world: false when there is one already."""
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
        """The world `machine` is in, or was in last; it is then none of its `machines`."""
        return next(self._worlds(
            "name = (SELECT world FROM machines WHERE machine = ?)", machine), None)

    def machines(self) -> set[str]:
        """Every machine that ever ran a world, the one the run began with too."""
        return {machine for (machine,) in self._db.execute("SELECT machine FROM machines")}

    def ended(self) -> set[str]:
        """The machines whose world has ended: they are to be removed."""
        rows = self._db.execute(
            "SELECT machines.machine, worlds.machines FROM machines"
            " JOIN worlds ON worlds.name = machines.world"
        )
        return {machine for machine, there in rows if machine not in json.loads(there)}

    def running(self) -> list[World]:
        return list(self._worlds("state = 'running'"))

    def likeliest(self, begun: bool, newest: bool = False) -> World | None:
        """The next world to run; with `begun`, only one that is to be repeated.
        One that was lost goes first: under a limit, no other takes its place.
        With `newest` the last one planned goes first instead: a tree that is
        finished from its end keeps far fewer points, and every chance stays."""
        which = "state = 'planned' AND runs > 0" if begun else "state = 'planned'"
        order = ("ORDER BY tries > 0 DESC, rowid DESC LIMIT 1" if newest else
                 "ORDER BY tries > 0 DESC, chance DESC, name LIMIT 1")
        return next(self._worlds(f"{which} {order}"), None)

    def begun(self) -> int:
        """How many worlds have run, or run now, that were not split."""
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
        """Whether no child of a split world is to start from its point again."""
        return self.split_of(parent).whole and not self._db.execute(
            "SELECT 1 FROM worlds WHERE parent = ? AND state IN ('planned', 'running') LIMIT 1",
            (parent,),
        ).fetchone()

    def split(self, world: World, split: Split, children: Iterable[tuple[str, Fraction]]) -> None:
        """Ends `world` in its children; its machines go on as the first of them."""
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
        """Lists further children of a split world; `whole` when these are its last."""
        children = list(children)
        with self._whole():
            self._add(world, children)
            self._db.execute(
                "UPDATE splits SET listed = listed + ?, whole = ? WHERE world = ?",
                (len(children), whole, world.name),
            )

    def _add(self, parent: World, children: list[tuple[str, Fraction]]) -> None:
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
        """How many of `parent`'s listed children have not begun."""
        return self._db.execute(
            "SELECT count(*) FROM worlds WHERE parent = ? AND state = 'planned'", (parent,)
        ).fetchone()[0]

    def over(self) -> bool:
        """Whether no world is left to run, however high the limits. With nothing
        unknown there is none, also if nobody asked yet for a next one in vain."""
        return sum(self._sums.values()) == 1 or not self._db.execute(
            "SELECT 1 FROM worlds WHERE state IN ('planned', 'running')"
            " UNION ALL SELECT 1 FROM splits WHERE NOT whole LIMIT 1"
        ).fetchone()

    def starting(self, world: World) -> None:
        self._db.execute(
            "UPDATE worlds SET state = 'running', tries = tries + 1 WHERE name = ?", (world.name,)
        )

    def started(self, world: World, machines: tuple[str, ...], split: Split) -> None:
        """The copies `machines` run as `world`, with what theirs shared when saved."""
        (shared,) = self._db.execute(
            "SELECT shared FROM splits WHERE world = ?", (split.world,)).fetchone()
        with self._whole():
            self._give(machines, Shared(**json.loads(shared)))
            self._run(world.name, machines, split, world.answer)

    def _run(self, name: str, machines: tuple[str, ...], split: Split, value: str) -> None:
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
        last = [self._db.execute("SELECT seq, value, question FROM answers WHERE machine = ?"
                                 " ORDER BY seq DESC LIMIT 1", (machine,)).fetchone()
                for machine in world.machines]
        messages = [[text for (text,) in self._db.execute(
            "SELECT text FROM messages WHERE machine = ? ORDER BY n", (machine,))]
            for machine in world.machines]
        return Shared([list(answer or ()) for answer in last], messages,
                      self.steps(world.machines[0]))

    def _give(self, machines: tuple[str, ...], shared: Shared) -> None:
        """A machine saved before it heard its last answer asks for it again,
        now under its copy's name."""
        for machine, answer, messages in zip(machines, shared.answers, shared.messages,
                                             strict=True):
            if answer:
                self._keep_answer(machine, *answer)
            for text in messages:
                self._send(machine, text)
        for step in shared.steps:
            self._step(machines[0], step)

    def steps(self, first: str) -> list[list]:
        """What was done to the register of the group whose first machine this is."""
        rows = self._db.execute("SELECT step FROM steps WHERE machine = ? ORDER BY n", (first,))
        return [json.loads(step) for (step,) in rows]

    def step(self, world: World, step: list, asked: Asked, value: str) -> None:
        with self._whole():
            self._step(world.machines[0], step)
            self._answered(asked, value)

    def waiting_messages(self, world: World) -> tuple[int, int]:
        """How many messages wait in its group, and how many bytes they have."""
        return self._db.execute(
            "SELECT count(*), coalesce(sum(length(CAST(text AS BLOB))), 0) FROM messages"
            " WHERE machine IN (SELECT value FROM json_each(?))", (json.dumps(world.machines),)
        ).fetchone()

    def send(self, to: str, text: str, asked: Asked) -> None:
        with self._whole():
            self._send(to, text)
            self._answered(asked, "")

    def receive(self, asked: Asked) -> str | None:
        """The next message for who asks, which is then its answer; none if there is none."""
        with self._whole():
            found = self._db.execute("SELECT n, text FROM messages WHERE machine = ?"
                                     " ORDER BY n LIMIT 1", (asked.machine,)).fetchone()
            if found is None:
                return None
            self._db.execute("DELETE FROM messages WHERE n = ?", (found[0],))
            self._answered(asked, found[1])
        return found[1]

    def freeze(self, world: World, machine: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO freezes VALUES (?, ?)", (world.name, machine))

    def frozen_by(self, world: World) -> str | None:
        """The machine for whose question `world` is being saved."""
        found = self._db.execute(
            "SELECT machine FROM freezes WHERE world = ?", (world.name,)).fetchone()
        return found[0] if found else None

    def verdict(self, world: World, asked: Asked, passed: bool, note: str, runs: int) -> None:
        """Records a verdict. It counts once `runs` runs have given the same;
        until then the world is planned again. The first world has no point to
        run from again, so its one verdict counts."""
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
        self._db.execute(
            "UPDATE worlds SET state = 'unstable', note = ?, machines = '[]' WHERE name = ?",
            (note, world.name),
        )

    def again(self, world: World, note: str, most: int) -> None:
        """A world that ended with no verdict is planned once more, or given up."""
        first = world.parent is None
        state = "silent" if first or world.tries - world.excused >= most else "planned"
        with self._whole():  # a world left frozen would never be answered again
            self._db.execute(
                "UPDATE worlds SET state = ?, note = ?, machines = '[]' WHERE name = ?",
                (state, note, world.name),
            )
            self._db.execute("DELETE FROM freezes WHERE world = ?", (world.name,))

    def close_open(self, note: str) -> None:
        """Every world that has no verdict stays unknown: what it would start from is gone."""
        with self._whole():
            self._db.execute("UPDATE worlds SET state = 'silent', note = ?, machines = '[]'"
                             " WHERE state IN ('planned', 'running')", (note,))
            self._db.execute("UPDATE splits SET whole = 1")
            self._db.execute("DELETE FROM freezes")

    def postpone(self, world: World, note: str) -> None:
        """A world that could not start through no fault of its own is planned
        once more, and that try does not count."""
        self._db.execute(
            "UPDATE worlds SET state = 'planned', note = ?, excused = excused + 1, machines = '[]'"
            " WHERE name = ?",
            (note, world.name))

    def exploring(self) -> None:
        self._db.execute("INSERT INTO explorations (began) VALUES (?)", (time.time(),))

    def stopped(self, reason: str, why: str) -> None:
        """Says why the exploration that began last has stopped."""
        self._db.execute(
            "UPDATE explorations SET ended = ?, reason = ?, why = ?"
            " WHERE n = (SELECT max(n) FROM explorations)", (time.time(), reason, why))

    def last_stop(self) -> dict[str, str | None] | None:
        """Why the last exploration stopped; none for a ledger that did not keep it."""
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
    return f"{parent}{'.' if ':' in parent else ':'}{answer}"
