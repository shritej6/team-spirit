"""The base of the tests that call the engine's conductor directly.

There is no socket, no process and no Virtax. The test asks the questions of the
machines itself, with `answer`, and the ledger is a real one in a new folder.
"""

import tempfile
import threading
import unittest
from pathlib import Path

from engine.conductor import Conductor
from engine.draws import Model
from engine.ledger import Ledger
from engine.limits import Limits

# The question of a device that measures a qubit with an even chance: 1 in one of 2 parts.
HALF = {"kind": "measure", "one": 1, "of": 2}


def on(word: str, *numbers: object) -> dict:
    """The question for one step on the shared register, such as `on("gate", "H", 0)`."""
    return {"kind": "register", "step": [word, *numbers]}


class NoVirtax:
    """Stands for `engine.cluster.Cluster`, the engine's client of Virtax.

    Each call succeeds at once. Only names come back: nothing is saved or started, and
    the lists of machines and points are empty. `removed` has what the engine ended."""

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
    """Gives each test a ledger of its own, and engines that work on it."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "run.db"

    def conductor(self, *machines: str, models: dict[str, Model] | None = None,
                  **limits: object) -> Conductor:
        """An engine on this test's ledger, with `limits` as in `Limits`. A second call gives
        another engine, which goes on from what the first one wrote."""
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        ledger.begin(*(machines or ("m0",)))
        made = Conductor(ledger, NoVirtax(), models or {}, Limits(**limits))
        self.addCleanup(made._pool.shutdown)
        self.addCleanup(made._members.shutdown)
        return made

    def start(self, one: Conductor, name: str) -> tuple[str, ...]:
        """Starts a planned world as the engine does, in this thread. Returns its machines,
        or none if it did not start."""
        world = one.ledger.world(name)
        one.ledger.starting(world)
        one._start(world)
        return one.ledger.world(name).machines
