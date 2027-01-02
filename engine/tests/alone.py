"""A conductor alone: no socket, no processes, and a cluster that does all at once."""

import tempfile
import threading
import unittest
from pathlib import Path

from engine.conductor import Conductor
from engine.draws import Model
from engine.ledger import Ledger
from engine.limits import Limits

HALF = {"kind": "measure", "one": 1, "of": 2}


def on(word: str, *numbers: object) -> dict:
    return {"kind": "register", "step": [word, *numbers]}


class NoVirtax:
    def __init__(self) -> None:
        self.removed: list[str] = []
        self.copies = 0
        self.one_by_one = threading.Lock()  # the machines of a group start at once

    def capture(self, machine: str, world: str) -> str:
        return f"point-{machine}"

    def fork(self, point: str, world: str, again: bool) -> str:
        with self.one_by_one:
            self.copies += 1
            return f"copy-{self.copies}"

    def machines(self) -> set[str]:
        return set()

    def short(self) -> bool:
        return False

    def stopped(self) -> dict[str, str]:
        return {}

    def points(self) -> set[str]:
        return set()

    def remove(self, machine: str) -> None:
        self.removed.append(machine)

    def forget(self, point: str) -> None: ...

    def keep(self, machine: str) -> None: ...


class Alone(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "run.db"

    def conductor(self, *machines: str, models: dict[str, Model] | None = None,
                  **limits: object) -> Conductor:
        """The engine on this test's ledger. A second one goes on from the first."""
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        ledger.begin(*(machines or ("m0",)))
        made = Conductor(ledger, NoVirtax(), models or {}, Limits(**limits))
        self.addCleanup(made._pool.shutdown)
        self.addCleanup(made._members.shutdown)
        return made

    def start(self, one: Conductor, name: str) -> tuple[str, ...]:
        """Starts a planned world as the engine does; its machines, if it runs."""
        world = one.ledger.world(name)
        one.ledger.starting(world)
        one._start(world)
        return one.ledger.world(name).machines
