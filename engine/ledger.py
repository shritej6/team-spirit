"""The record of every world, on disk before anything acts on it.

A world is one machine's history of random answers. `root` has had none yet;
`root:1.0` had 1, then 0. A world that asks for a random answer is split: it ends,
and a new world begins for each answer.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

ROOT = "root"
# How an export calls the states that only the engine tells apart. Neither has a
# verdict of its own, so both count as unknown.
EXPORTED = {"split": "running", "silent": "running"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS worlds (
  name TEXT PRIMARY KEY, parent TEXT REFERENCES worlds(name), answer TEXT NOT NULL,
  p TEXT NOT NULL, weight TEXT NOT NULL, chance REAL NOT NULL,
  state TEXT NOT NULL CHECK (state IN
    ('planned','running','split','passed','failed','silent','unstable')),
  note TEXT NOT NULL DEFAULT '', tries INTEGER NOT NULL DEFAULT 0, machine TEXT,
  runs INTEGER NOT NULL DEFAULT 0, seen TEXT,
  UNIQUE (parent, answer));
CREATE INDEX IF NOT EXISTS next ON worlds (state, chance DESC, name);
CREATE TABLE IF NOT EXISTS splits (
  world TEXT PRIMARY KEY REFERENCES worlds(name), seq INTEGER NOT NULL,
  question TEXT NOT NULL, point TEXT NOT NULL, listed INTEGER NOT NULL,
  whole INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS machines (
  machine TEXT PRIMARY KEY, world TEXT NOT NULL REFERENCES worlds(name));
CREATE TABLE IF NOT EXISTS answers (
  machine TEXT NOT NULL, seq INTEGER NOT NULL, value TEXT NOT NULL,
  PRIMARY KEY (machine, seq));
"""


@dataclass(frozen=True)
class World:
    name: str
    parent: str | None
    answer: str
    weight: Fraction
    state: str
    tries: int
    machine: str | None
    runs: int  # how many verdicts it has given
    seen: str | None  # the verdict of those before, when it is to be repeated

    @property
    def run(self) -> str:
        """A name for this run of it alone."""
        return f"{self.name}#{self.runs}"

    @property
    def depth(self) -> int:
        """How many random answers it has had."""
        return self.name.count(".") + 1 if ":" in self.name else 0


@dataclass(frozen=True)
class Split:
    world: str
    seq: int
    question: dict[str, object]
    point: str
    listed: int
    whole: bool


@dataclass(frozen=True)
class Totals:
    """F, P and U: what failed, what passed, and what is not known."""

    failed: Fraction
    passed: Fraction
    counts: dict[str, int]

    @property
    def unknown(self) -> Fraction:
        return 1 - self.failed - self.passed


class Ledger:
    """One engine's ledger. The caller serialises its use."""

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)
        self._sums = {state: self._sum(state) for state in ("failed", "passed")}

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

    def begin(self, machine: str) -> bool:
        """Makes `machine` the first world: false when there is one already."""
        with self._whole():
            if self._db.execute("SELECT 1 FROM worlds").fetchone():
                return False
            self._db.execute(
                "INSERT INTO worlds (name, answer, p, weight, chance, state, machine)"
                " VALUES (?, '', '1', '1', 1.0, 'running', ?)",
                (ROOT, machine),
            )
            self._db.execute("INSERT INTO machines VALUES (?, ?)", (machine, ROOT))
        return True

    def world(self, name: str) -> World:
        (found,) = self._worlds("name = ?", name)
        return found

    def of_machine(self, machine: str) -> World | None:
        """The world `machine` is in, or was in last; its `machine` is then none."""
        return next(self._worlds(
            "name = (SELECT world FROM machines WHERE machine = ?)", machine), None)

    def ended(self) -> set[str]:
        """The machines whose world has ended: they are to be removed."""
        rows = self._db.execute(
            "SELECT machines.machine FROM machines JOIN worlds ON worlds.name = machines.world"
            " WHERE worlds.machine IS NOT machines.machine"
        )
        return {machine for (machine,) in rows}

    def running(self) -> list[World]:
        return list(self._worlds("state = 'running'"))

    def likeliest(self, begun: bool) -> World | None:
        """The next world to run; with `begun`, only one that is to be repeated."""
        which = "state = 'planned' AND runs > 0" if begun else "state = 'planned'"
        return next(self._worlds(f"{which} ORDER BY chance DESC, name LIMIT 1"), None)

    def begun(self) -> int:
        """How many worlds have run, or run now, that were not split."""
        return self._db.execute(
            "SELECT count(*) FROM worlds WHERE state NOT IN ('planned', 'split')"
            " OR (state = 'planned' AND runs > 0)"
        ).fetchone()[0]

    def _worlds(self, which: str, *values: object) -> Iterator[World]:
        rows = self._db.execute(
            "SELECT name, parent, answer, weight, state, tries, machine, runs, seen"
            f" FROM worlds WHERE {which}",
            values,
        )
        for name, parent, answer, weight, *rest in rows.fetchall():
            yield World(name, parent, answer, Fraction(weight), *rest)

    def answer(self, machine: str, seq: int) -> str | None:
        row = self._db.execute(
            "SELECT value FROM answers WHERE machine = ? AND seq = ?", (machine, seq)
        ).fetchone()
        return row[0] if row else None

    def settled(self, parent: str) -> bool:
        """Whether no child of a split world is to start from its point again."""
        return self.split_of(parent).whole and not self._db.execute(
            "SELECT 1 FROM worlds WHERE parent = ? AND state IN ('planned', 'running') LIMIT 1",
            (parent,),
        ).fetchone()

    def split(self, world: World, split: Split, children: Iterable[tuple[str, Fraction]]) -> None:
        """Ends `world` in its children; its machine goes on as the first of them."""
        children = list(children)
        with self._whole():
            self._db.execute(
                "UPDATE worlds SET state = 'split', machine = NULL WHERE name = ?", (world.name,)
            )
            self._db.execute(
                "INSERT INTO splits VALUES (?, ?, ?, ?, ?, ?)",
                (world.name, split.seq, json.dumps(split.question), split.point,
                 split.listed, split.whole),
            )
            self._add(world, children)
            self._run(child(world.name, children[0][0]), world.machine, split.seq, children[0][0])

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
            f"SELECT world, seq, question, point, listed, whole FROM splits WHERE {which}",
            values,
        )
        return [
            Split(world, seq, json.loads(question), point, listed, bool(whole))
            for world, seq, question, point, listed, whole in rows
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
        """Whether no world is left to run, however high the limits."""
        return not self._db.execute(
            "SELECT 1 FROM worlds WHERE state IN ('planned', 'running')"
            " UNION ALL SELECT 1 FROM splits WHERE NOT whole LIMIT 1"
        ).fetchone()

    def starting(self, world: World) -> None:
        self._db.execute(
            "UPDATE worlds SET state = 'running', tries = tries + 1 WHERE name = ?", (world.name,)
        )

    def started(self, world: World, machine: str, seq: int) -> None:
        with self._whole():
            self._run(world.name, machine, seq, world.answer)

    def _run(self, name: str, machine: str | None, seq: int, value: str) -> None:
        self._db.execute(
            "UPDATE worlds SET state = 'running', machine = ? WHERE name = ?", (machine, name)
        )
        self._db.execute("INSERT OR REPLACE INTO machines VALUES (?, ?)", (machine, name))
        self._db.execute("INSERT INTO answers VALUES (?, ?, ?)", (machine, seq, value))

    def verdict(self, world: World, seq: int, passed: bool, note: str, runs: int) -> None:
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
                " machine = NULL WHERE name = ?",
                (state, note, result, world.name),
            )
            self._db.execute("INSERT INTO answers VALUES (?, ?, '')", (world.machine, seq))
        if state in self._sums:
            self._sums[state] += world.weight

    def unstable(self, world: World, note: str) -> None:
        self._db.execute(
            "UPDATE worlds SET state = 'unstable', note = ?, machine = NULL WHERE name = ?",
            (note, world.name),
        )

    def again(self, world: World, note: str, most: int) -> None:
        """A world that ended with no verdict is planned once more, or given up."""
        first = world.parent is None
        state = "silent" if first or world.tries >= most else "planned"
        self._db.execute(
            "UPDATE worlds SET state = ?, note = ?, machine = NULL WHERE name = ?",
            (state, note, world.name),
        )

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
