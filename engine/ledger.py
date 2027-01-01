"""The record of every world, on disk before anything acts on it.

A world is one history of random answers, of a machine or of a group of machines
that send each other messages. `root` has had none yet; `root:1.0` had 1, then 0. A world that asks for a random answer is split: it ends,
and a new world begins for each answer.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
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
  note TEXT NOT NULL DEFAULT '', tries INTEGER NOT NULL DEFAULT 0,
  machines TEXT NOT NULL DEFAULT '[]',
  runs INTEGER NOT NULL DEFAULT 0, seen TEXT,
  UNIQUE (parent, answer));
CREATE INDEX IF NOT EXISTS next ON worlds (state, chance DESC, name);
CREATE TABLE IF NOT EXISTS splits (
  world TEXT PRIMARY KEY REFERENCES worlds(name), seq INTEGER NOT NULL,
  question TEXT NOT NULL, points TEXT NOT NULL, listed INTEGER NOT NULL,
  whole INTEGER NOT NULL, asker INTEGER NOT NULL, shared TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS machines (
  machine TEXT PRIMARY KEY, world TEXT NOT NULL REFERENCES worlds(name));
CREATE TABLE IF NOT EXISTS answers (
  machine TEXT NOT NULL, seq INTEGER NOT NULL, value TEXT NOT NULL,
  PRIMARY KEY (machine, seq));
-- A world that is being saved. Nobody in it is answered until it is split, so
-- that no machine is saved with news that another was saved without.
CREATE TABLE IF NOT EXISTS freezes (
  world TEXT PRIMARY KEY REFERENCES worlds(name), machine TEXT NOT NULL);
-- Messages under way, by the machine that is to receive them.
CREATE TABLE IF NOT EXISTS messages (
  n INTEGER PRIMARY KEY AUTOINCREMENT, machine TEXT NOT NULL, text TEXT NOT NULL);
-- What was done to a group's register, by the group's first machine.
CREATE TABLE IF NOT EXISTS steps (
  n INTEGER PRIMARY KEY AUTOINCREMENT, machine TEXT NOT NULL, step TEXT NOT NULL);
-- When each world changed its state, by this computer's clock, in seconds since
-- 1970. Written with the change itself: neither is on disk without the other.
CREATE TABLE IF NOT EXISTS moves (
  n INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, world TEXT NOT NULL,
  state TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS begun AFTER INSERT ON worlds WHEN NEW.state != 'planned' BEGIN
  INSERT INTO moves (at, world, state)
    VALUES ((julianday('now') - 2440587.5) * 86400, NEW.name, NEW.state); END;
CREATE TRIGGER IF NOT EXISTS moved AFTER UPDATE OF state ON worlds
WHEN NEW.state != OLD.state BEGIN
  INSERT INTO moves (at, world, state)
    VALUES ((julianday('now') - 2440587.5) * 86400, NEW.name, NEW.state); END;
-- Each time an engine ran on this ledger, and why it stopped. One that was
-- killed could not say: its `ended` and `reason` stay empty.
CREATE TABLE IF NOT EXISTS explorations (
  n INTEGER PRIMARY KEY AUTOINCREMENT, began REAL NOT NULL, ended REAL, reason TEXT, why TEXT);
"""


@dataclass(frozen=True)
class World:
    name: str
    parent: str | None
    answer: str
    weight: Fraction
    state: str
    tries: int
    machines: tuple[str, ...]  # none while it does not run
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
    points: tuple[str, ...]  # one for each machine
    listed: int
    whole: bool
    asker: int = 0  # which machine asked


@dataclass(frozen=True)
class Shared:
    """What a group's machines share, as it was when they were saved."""

    answers: list[list]  # each machine's last answer, [seq, value], or []
    messages: list[list[str]]
    steps: list[list]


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

    def likeliest(self, begun: bool) -> World | None:
        """The next world to run; with `begun`, only one that is to be repeated.
        One that was lost goes first: under a limit, no other takes its place."""
        which = "state = 'planned' AND runs > 0" if begun else "state = 'planned'"
        return next(self._worlds(f"{which} ORDER BY tries > 0 DESC, chance DESC, name LIMIT 1"), None)

    def begun(self) -> int:
        """How many worlds have run, or run now, that were not split."""
        return self._db.execute(
            "SELECT count(*) FROM worlds WHERE state NOT IN ('planned', 'split')"
            " OR (state = 'planned' AND runs > 0)"
        ).fetchone()[0]

    def _worlds(self, which: str, *values: object) -> Iterator[World]:
        rows = self._db.execute(
            "SELECT name, parent, answer, weight, state, tries, machines, runs, seen"
            f" FROM worlds WHERE {which}",
            values,
        )
        for name, parent, answer, weight, state, tries, machines, *rest in rows.fetchall():
            yield World(name, parent, answer, Fraction(weight), state, tries,
                        tuple(json.loads(machines)), *rest)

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
        self._answered(machines[split.asker], split.seq, value)
        if "qubit" in split.question:
            step = ["measured", split.asker, split.question["qubit"], int(value)]
            self._step(machines[0], step)

    # What a group shares

    def _answered(self, machine: str, seq: int, value: str) -> None:
        self._db.execute("INSERT INTO answers VALUES (?, ?, ?)", (machine, seq, value))

    def _step(self, first: str, step: list) -> None:
        self._db.execute("INSERT INTO steps (machine, step) VALUES (?, ?)",
                         (first, json.dumps(step)))

    def _send(self, machine: str, text: str) -> None:
        self._db.execute("INSERT INTO messages (machine, text) VALUES (?, ?)", (machine, text))

    def _shared(self, world: World) -> Shared:
        last = [self._db.execute("SELECT seq, value FROM answers WHERE machine = ?"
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
                self._answered(machine, *answer)
            for text in messages:
                self._send(machine, text)
        for step in shared.steps:
            self._step(machines[0], step)

    def steps(self, first: str) -> list[list]:
        """What was done to the register of the group whose first machine this is."""
        rows = self._db.execute("SELECT step FROM steps WHERE machine = ? ORDER BY n", (first,))
        return [json.loads(step) for (step,) in rows]

    def step(self, world: World, step: list, asker: str, seq: int, value: str) -> None:
        with self._whole():
            self._step(world.machines[0], step)
            self._answered(asker, seq, value)

    def send(self, to: str, text: str, asker: str, seq: int) -> None:
        with self._whole():
            self._send(to, text)
            self._answered(asker, seq, "")

    def receive(self, machine: str, seq: int) -> str | None:
        """The next message for `machine`, which is then its answer; none if there is none."""
        with self._whole():
            found = self._db.execute("SELECT n, text FROM messages WHERE machine = ?"
                                     " ORDER BY n LIMIT 1", (machine,)).fetchone()
            if found is None:
                return None
            self._db.execute("DELETE FROM messages WHERE n = ?", (found[0],))
            self._answered(machine, seq, found[1])
        return found[1]

    def freeze(self, world: World, machine: str) -> None:
        self._db.execute("INSERT OR IGNORE INTO freezes VALUES (?, ?)", (world.name, machine))

    def frozen_by(self, world: World) -> str | None:
        """The machine for whose question `world` is being saved."""
        found = self._db.execute(
            "SELECT machine FROM freezes WHERE world = ?", (world.name,)).fetchone()
        return found[0] if found else None

    def verdict(self, world: World, asker: str, seq: int, passed: bool, note: str,
                runs: int) -> None:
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
                " machines = '[]' WHERE name = ?",
                (state, note, result, world.name),
            )
            self._answered(asker, seq, "")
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
        state = "silent" if first or world.tries >= most else "planned"
        self._db.execute(
            "UPDATE worlds SET state = ?, note = ?, machines = '[]' WHERE name = ?",
            (state, note, world.name),
        )
        self._db.execute("DELETE FROM freezes WHERE world = ?", (world.name,))

    def exploring(self) -> None:
        self._db.execute("INSERT INTO explorations (began) VALUES (?)", (time.time(),))

    def stopped(self, reason: str, why: str) -> None:
        """Says why the exploration that began last has stopped."""
        self._db.execute(
            "UPDATE explorations SET ended = ?, reason = ?, why = ?"
            " WHERE n = (SELECT max(n) FROM explorations)", (time.time(), reason, why))

    def last_stop(self) -> dict[str, str | None] | None:
        """Why the last exploration stopped; none for a ledger that did not keep it."""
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
