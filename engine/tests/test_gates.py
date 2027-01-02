"""Each gate of the simulated register does what its textbook says.

The tests compare `engine.register` with a second simulation in this file, written in
another way, so that the two do not share one mistake. Here a state is a dictionary: the
bits of all qubits, and the amplitude of that row. An amplitude is a complex number,
and the square of its size is the chance of the row.
"""

import math
import random
import unittest

from engine.register import ONE, SINGLE, Register

EIGHTH = complex(math.sqrt(0.5), math.sqrt(0.5))  # a turn of 45 degrees
# What a gate multiplies the amplitude by where its qubit is 1. Where it is 0, nothing changes.
TURNS = {"Z": -1, "S": 1j, "T": EIGHTH}


def moved(bits: tuple, qubit: int) -> tuple:
    """The row with this one bit flipped."""
    return (*bits[:qubit], 1 - bits[qubit], *bits[qubit + 1:])


def after(name: str, qubits: list[int], state: dict) -> dict:
    """The state after one gate, by what the gate does to each row of bits."""
    made: dict = {}
    for bits, size in state.items():
        at, one = qubits[-1], bits[qubits[-1]]
        if name == "CX":
            rows = [(moved(bits, at) if bits[qubits[0]] else bits, 1)]
        elif name == "H":
            rows = [(bits, math.sqrt(0.5) * (-1 if one else 1)), (moved(bits, at), math.sqrt(0.5))]
        elif name in ("X", "Y"):
            rows = [(moved(bits, at), 1 if name == "X" else -1j if one else 1j)]
        else:
            rows = [(bits, TURNS[name] if one else 1)]
        for row, times in rows:
            made[row] = made.get(row, 0) + size * times
    return made


def chance(qubit: int, state: dict) -> float:
    """The chance that the qubit is measured as 1."""
    return sum(abs(size) ** 2 for bits, size in state.items() if bits[qubit])


class Gates(unittest.TestCase):
    def test_a_controlled_flip_flips_only_when_its_control_is_1(self) -> None:
        for control, target in ((0, 1), (1, 0), (0, 2), (2, 1)):
            for first, second in ((0, 0), (0, 1), (1, 0), (1, 1)):
                begin = [["gate", 0, "X", qubit] for qubit, value in ((control, first), (target, second)) if value]
                register = Register([["reset", 0, 3], *begin, ["gate", 0, "CX", control, target]])
                self.assertEqual((register.chance(control), register.chance(target)), (ONE * first, ONE * (first ^ second)))

    def test_any_row_of_gates_gives_the_chances_of_the_reference(self) -> None:
        dice, used = random.Random(1), set()
        for _ in range(60):
            register, state = Register([["reset", 0, 3]]), {(0, 0, 0): 1}
            for _ in range(25):
                name = dice.choice((*SINGLE, "CX", "H"))
                qubits = dice.sample(range(3), 2 if name == "CX" else 1)
                register.take(["gate", 0, name, *qubits])
                state = after(name, qubits, state)
                used.add(name)
                for qubit in range(3):
                    self.assertAlmostEqual(register.chance(qubit) / ONE, chance(qubit, state), 9)
        self.assertEqual(used, {*SINGLE, "CX"})

    def test_what_was_measured_stays_and_the_rest_keeps_its_chances(self) -> None:
        pair = [["reset", 0, 2], ["gate", 0, "H", 0], ["gate", 0, "CX", 0, 1]]
        for value in (0, 1):
            register = Register([*pair, ["measured", 0, 0, value]])
            self.assertEqual([register.chance(qubit) for qubit in (0, 1)], [ONE * value] * 2)


if __name__ == "__main__":
    unittest.main()
