"""A quantum register that the machines of a group share: a simulation.

A machine may only touch the qubits it holds. It can give one away, as a real
network would send it, but it learns nothing of another machine's qubits.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Iterator
from contextlib import contextmanager

from .ledger import Ledger
from .limits import STEPS
from .records import Split, World

MOST = 12
ONE = 1 << 40  # chances are rounded to parts of this, as in the machine's own device
_R = 1 / math.sqrt(2)
SINGLE = {
    "H": (_R, _R, _R, -_R), "X": (0, 1, 1, 0), "Y": (0, -1j, 1j, 0), "Z": (1, 0, 0, -1),
    "S": (1, 0, 0, 1j), "T": (1, 0, 0, cmath.exp(0.25j * math.pi)),
}
Step = list  # what happened to a register: a word, then its numbers


class NotAllowed(Exception):
    """What was asked of the register cannot be done, or not by this machine."""


class Register:
    def __init__(self, steps: list[Step]) -> None:
        self._state: list[complex] = []
        self._holder: list[int] = []
        self.steps = 0
        for step in steps:
            self.take(step)

    def take(self, step: Step) -> None:
        """Does one step that `check` has let through."""
        self.steps += 1
        match step:
            case ["reset", who, count]:
                self._state = [1 + 0j] + [0j] * ((1 << count) - 1)
                self._holder = [who] * count
            case ["give", _, qubit, to]:
                self._holder[qubit] = to
            case ["gate", _, "CX", control, target]:
                self._flip(control, target)
            case ["gate", _, name, qubit]:
                self._turn(SINGLE[name], qubit)
            case ["measured", _, qubit, value]:
                self._keep(qubit, value)
            case _:
                raise NotAllowed(f"{step} is no step")

    def after(self, step: Step | None) -> Register:
        """Another register, as this one is after `step`, or as it is now."""
        other = Register([])
        other._state, other._holder, other.steps = self._state[:], self._holder[:], self.steps
        if step:
            other.take(step)
        return other

    def check(self, step: Step) -> None:
        """Raises `NotAllowed` unless this step can be done by who asks for it."""
        word, who, *rest = step
        if word not in ("reset", "gate", "give", "measure"):
            raise NotAllowed(f"{word!r} cannot be asked for")
        if self.steps >= STEPS:
            raise NotAllowed(f"over {STEPS} steps in one history")
        if word == "reset":
            if not 1 <= rest[0] <= MOST:
                raise NotAllowed(f"a register has 1 to {MOST} qubits")
            return
        qubits = rest[:1]
        if word == "gate":
            name, *qubits = rest
            if len(qubits) != (2 if name == "CX" else 1) or name not in (*SINGLE, "CX"):
                raise NotAllowed(f"there is no gate {name} on {len(qubits)} qubits")
        if len(set(qubits)) < len(qubits):
            raise NotAllowed("a gate needs two different qubits")
        for qubit in qubits:
            if not 0 <= qubit < len(self._holder) or self._holder[qubit] != who:
                raise NotAllowed(f"machine {who} does not hold qubit {qubit}")

    def chance(self, qubit: int) -> int:
        """The chance that it is measured as 1, in parts of `ONE`. Of the whole, which
        thousands of gates have moved a little away from 1."""
        sizes = [abs(a) ** 2 for a in self._state]
        return round(ONE * sum(size for i, size in enumerate(sizes) if i >> qubit & 1) / sum(sizes))

    def _turn(self, gate: tuple[complex, ...], qubit: int) -> None:
        bit = 1 << qubit
        for low in range(len(self._state)):
            if not low & bit:
                a, b = self._state[low], self._state[low | bit]
                self._state[low] = gate[0] * a + gate[1] * b
                self._state[low | bit] = gate[2] * a + gate[3] * b

    def _flip(self, control: int, target: int) -> None:
        for low in range(len(self._state)):
            if low >> control & 1 and not low >> target & 1:
                high = low | 1 << target
                self._state[low], self._state[high] = self._state[high], self._state[low]

    def _keep(self, qubit: int, value: int) -> None:
        kept = [a if i >> qubit & 1 == value else 0j for i, a in enumerate(self._state)]
        size = math.sqrt(sum(abs(a) ** 2 for a in kept))
        if not size:
            raise NotAllowed(f"qubit {qubit} cannot be {value}")
        self._state = [a / size for a in kept]


class Registers:
    """The registers in use, in memory. Each is exactly what the ledger's steps
    make, and is made from them when it is not here, as after a restart."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger
        self._used: dict[str, Register] = {}  # by the group's first machine
        self._saved: dict[str, Register] = {}  # by the world whose copies begin from it

    def of(self, world: World) -> Register:
        first = world.machines[0]
        if first not in self._used:
            self._used[first] = Register(self._ledger.steps(first))
        return self._used[first]

    @contextmanager
    def changing(self, world: World) -> Iterator[Register]:
        """For a step that is also written down: when either fails, the ledger is right."""
        try:
            yield self.of(world)
        except BaseException:
            self._used.pop(world.machines[0], None)
            raise

    def split(self, world: World, split: Split, value: str) -> None:
        """Its machines go on with `value`. Copies begin from what is here now."""
        if register := self._used.get(world.machines[0]):
            self._saved[world.name] = register
            self._used[world.machines[0]] = register.after(split.step(value))

    def started(self, world: World, machines: tuple[str, ...], split: Split) -> None:
        if register := self._saved.get(split.world):
            self._used[machines[0]] = register.after(split.step(world.answer))

    def ended(self, world: World) -> None:
        for first in world.machines[:1]:
            self._used.pop(first, None)

    def settled(self, parent: str) -> None:
        self._saved.pop(parent, None)
