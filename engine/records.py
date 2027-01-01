"""What a ledger holds: its tables, and what is read from them."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from fractions import Fraction

ROOT = "root"
SCHEMA = """
CREATE TABLE IF NOT EXISTS worlds (
  name TEXT PRIMARY KEY, parent TEXT REFERENCES worlds(name), answer TEXT NOT NULL,
  p TEXT NOT NULL, weight TEXT NOT NULL, chance REAL NOT NULL,
  state TEXT NOT NULL CHECK (state IN
    ('planned','running','split','passed','failed','silent','unstable')),
  note TEXT NOT NULL DEFAULT '', tries INTEGER NOT NULL DEFAULT 0,
  machines TEXT NOT NULL DEFAULT '[]',
  runs INTEGER NOT NULL DEFAULT 0, seen TEXT,
  excused INTEGER NOT NULL DEFAULT 0, -- tries that failed through no fault of its own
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
  question TEXT, -- what it was the answer to; none from an engine that did not keep it
  PRIMARY KEY (machine, seq));
-- A world that is being saved. Nobody in it is answered until it is split, so
-- that no machine is saved with news that another was saved without.
CREATE TABLE IF NOT EXISTS freezes (
  world TEXT PRIMARY KEY REFERENCES worlds(name), machine TEXT NOT NULL);
-- Messages under way, by the machine that is to receive them.
CREATE TABLE IF NOT EXISTS messages (
  n INTEGER PRIMARY KEY AUTOINCREMENT, machine TEXT NOT NULL, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS waiting ON messages (machine, n);
-- What was done to a group's register, by the group's first machine.
CREATE TABLE IF NOT EXISTS steps (
  n INTEGER PRIMARY KEY AUTOINCREMENT, machine TEXT NOT NULL, step TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS done ON steps (machine, n);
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
# Columns that ledgers from before lack: (table, column, what it holds).
LATER = (("answers", "question", "TEXT"), ("worlds", "excused", "INTEGER NOT NULL DEFAULT 0"))
PLAIN = 200  # a longer question is kept as its SHA-256


def plain(question: dict[str, object]) -> str:
    """A question without who asks it: the same text each time it is asked. On a
    shared register the engine works the chances out, so they are left out too."""
    if "qubit" in question:
        question = {"kind": "register", "step": ["measure", question["qubit"]]}
    text = json.dumps({word: said for word, said in question.items() if word not in ("machine", "seq")},
                      sort_keys=True)
    return text if len(text) <= PLAIN else hashlib.sha256(text.encode()).hexdigest()


class Refused(Exception):
    """A question that will not be answered, however often it is asked."""


class Unusable(Exception):
    """The engine cannot work on what it was given; the words say why."""


@dataclass(frozen=True)
class Asked:
    """A machine's question, by the number that its device gave it."""

    machine: str
    seq: int
    question: dict[str, object]


@dataclass(frozen=True)
class Answer:
    value: str
    question: str | None  # as `plain` has it; none when it was not kept

    def is_to(self, question: dict[str, object]) -> bool:
        return self.question in (None, plain(question))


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
    excused: int = 0  # how many of its tries count for nothing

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

    def step(self, value: str) -> list | None:
        """What an answer does to the group's register, if it was measured."""
        if "qubit" not in self.question:
            return None
        return ["measured", self.asker, self.question["qubit"], int(value)]


@dataclass(frozen=True)
class Shared:
    """What a group's machines share, as it was when they were saved."""

    answers: list[list]  # each machine's last answer, [seq, value, question], or []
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


def names(world: str, count: int) -> list[str]:
    """What the points or copies of a world's machines are named after."""
    return [world, *(f"{world}/{number}" for number in range(1, count))]
