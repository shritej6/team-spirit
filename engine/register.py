"""A quantum register that the machines of a group share. It is simulated.

The state of n qubits is a list of 2 to the power of n complex numbers, the amplitudes.
Bit q of a place in the list is the value of qubit q there. The chance of a place is the
square of the size of its amplitude.

A machine may only touch the qubits that it holds. It can give one to another machine,
as a network would send it, but it learns nothing about the qubits of others.
"""

from __future__ import annotations

import cmath
import math
from collections.abc import Iterator
from contextlib import contextmanager

from .ledger import Ledger
from .limits import STEPS
from .records import Split, World

MOST = 12  # qubits, as in the device of one machine
ONE = 1 << 40  # chances are rounded to parts of this, as in the device of one machine
_R = 1 / math.sqrt(2)
# Gates on one qubit, as the matrix (a, b, c, d) with the rows (a, b) and (c, d).
SINGLE = {
    "H": (_R, _R, _R, -_R), "X": (0, 1, 1, 0), "Y": (0, -1j, 1j, 0), "Z": (1, 0, 0, -1),
    "S": (1, 0, 0, 1j), "T": (1, 0, 0, cmath.exp(0.25j * math.pi)),
}
Step = list  # what happened to a register: a word, the machine that did it, then the rest


class NotAllowed(Exception):
    """The step cannot be done on this register, or not by this machine."""


class Register:
    """One register: the amplitudes, and which machine holds each qubit. It is made by
    doing all its `steps` again, so the same steps always give the same numbers."""

    def __init__(self, steps: list[Step]) -> None:
        self._state: list[complex] = []
        self._holder: list[int] = []
        self.steps = 0
        for step in steps:
            self.take(step)

    def take(self, step: Step) -> None:
        """Does one step. `check` must have allowed it, or the ledger must hold it."""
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
        """A new register: this one after `step`, or as it is now when there is none."""
        other = Register([])
        other._state, other._holder, other.steps = self._state[:], self._holder[:], self.steps
        if step:
            other.take(step)
        return other

    def check(self, step: Step) -> None:
        """Raises `NotAllowed` unless the machine that asks for this step can do it."""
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
        if not qubits:
            raise NotAllowed(f"{word} needs a qubit")
        if len(set(qubits)) < len(qubits):
            raise NotAllowed("a gate needs two different qubits")
        for qubit in qubits:
            if not 0 <= qubit < len(self._holder) or self._holder[qubit] != who:
                raise NotAllowed(f"machine {who} does not hold qubit {qubit}")

    def chance(self, qubit: int) -> int:
        """The chance that `qubit` is measured as 1, in parts of `ONE`. All chances should add
        up to 1, but thousands of gates move the sum a little. So it is divided by the sum."""
        sizes = [abs(a) ** 2 for a in self._state]
        return round(ONE * sum(size for i, size in enumerate(sizes) if i >> qubit & 1) / sum(sizes))

    def _turn(self, gate: tuple[complex, ...], qubit: int) -> None:
        """Does a gate on one qubit: on each pair of places that differ only in its bit."""
        bit = 1 << qubit
        for low in range(len(self._state)):
            if not low & bit:
                a, b = self._state[low], self._state[low | bit]
                self._state[low] = gate[0] * a + gate[1] * b
                self._state[low | bit] = gate[2] * a + gate[3] * b

    def _flip(self, control: int, target: int) -> None:
        """Does `CX`: turns the target qubit over where the control qubit is 1."""
        for low in range(len(self._state)):
            if low >> control & 1 and not low >> target & 1:
                high = low | 1 << target
                self._state[low], self._state[high] = self._state[high], self._state[low]

    def _keep(self, qubit: int, value: int) -> None:
        """Keeps only the places that fit the measured value, and makes their chances add
        up to 1 again."""
        kept = [a if i >> qubit & 1 == value else 0j for i, a in enumerate(self._state)]
        size = math.sqrt(sum(abs(a) ** 2 for a in kept))
        if not size:
            raise NotAllowed(f"qubit {qubit} cannot be {value}")
        self._state = [a / size for a in kept]


class Registers:
    """The registers in use, kept in memory so that not every gate needs all steps again.
    The ledger is what counts: a register that is not here, as after a restart of the
    engine, is made from the steps in it. The caller holds the lock of the conductor."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger = ledger
        self._used: dict[str, Register] = {}  # by the group's first machine
        self._saved: dict[str, Register] = {}  # by the world whose copies begin from it

    def of(self, world: World) -> Register:
        """The register of this group, made from the ledger when it is not in memory."""
        first = world.machines[0]
        if first not in self._used:
            self._used[first] = Register(self._ledger.steps(first))
        return self._used[first]

    @contextmanager
    def changing(self, world: World) -> Iterator[Register]:
        """Use it in `with` for a step that is also written to the ledger. When one of the two
        fails, the register is dropped, and the next use makes it from the ledger."""
        try:
            yield self.of(world)
        except BaseException:
            self._used.pop(world.machines[0], None)
            raise

    def split(self, world: World, split: Split, value: str) -> None:
        """Keeps the register from before the answer, for the copies. The machines themselves
        go on with a new one, in which `value` was measured."""
        if register := self._used.get(world.machines[0]):
            self._saved[world.name] = register
            self._used[world.machines[0]] = register.after(split.step(value))

    def started(self, world: World, machines: tuple[str, ...], split: Split) -> None:
        """Gives a new copy the saved register, after the answer of its own world."""
        if register := self._saved.get(split.world):
            self._used[machines[0]] = register.after(split.step(world.answer))

    def ended(self, world: World) -> None:
        """Drops the register of a world that runs no more."""
        for first in world.machines[:1]:
            self._used.pop(first, None)

    def settled(self, parent: str) -> None:
        """Drops the saved register of a split world that no copy will start from."""
        self._saved.pop(parent, None)
