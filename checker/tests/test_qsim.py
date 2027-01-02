"""Compares the exact simulator with textbook values and with a separate one that uses matrices."""
import cmath
import math
import random
import unittest
from fractions import Fraction as F

from checker.qsim import State, as_fraction

W, R = cmath.exp(1j * math.pi / 4), math.sqrt(0.5)
MATRIX = {"H": ((R, R), (R, -R)), "X": ((0, 1), (1, 0)), "Y": ((0, -1j), (1j, 0)),
          "Z": ((1, 0), (0, -1)), "S": ((1, 0), (0, 1j)), "T": ((1, 0), (0, W))}


def matrix_entry(name, qubits, row, col):
    """One entry of the full matrix of a gate, straight from its definition."""
    target = qubits[-1]
    if (row ^ col) & ~(1 << target):
        return 0
    r, c = row >> target & 1, col >> target & 1
    if name == "CX":
        name = "X" if col >> qubits[0] & 1 else None
    return MATRIX[name][r][c] if name else int(r == c)


def apply(vector, name, qubits):
    """Multiplies the whole matrix of a gate with a state."""
    size = range(len(vector))
    return [sum(matrix_entry(name, qubits, r, c) * vector[c] for c in size) for r in size]


def run(text, qubits=1):
    """The state after gates written as 'H-0 CX-0-1'. Without a number, the gate is on qubit 0."""
    state = State(qubits)
    for word in text.split():
        name, *targets = word.split("-")
        state.gate(name, [int(t) for t in targets] or [0])
    return state


class Simulator(unittest.TestCase):
    def test_textbook_values(self):
        self.assertEqual(run("").probability(0, 0), (1, 0))
        self.assertEqual(run("H").probability(0, 1), (F(1, 2), 0))
        self.assertEqual(run("H S S H").probability(0, 1), (1, 0))
        self.assertEqual(run("H T H").probability(0, 0), (F(1, 2), F(1, 4)))  # cos^2(pi/8)
        self.assertAlmostEqual(float(as_fraction((F(1, 2), F(1, 4)))), math.cos(math.pi / 8)**2, 15)

    def test_entangled_pair_agrees(self):
        state = run("H-0 CX-0-1", 2)
        state.collapse(0, 1)
        self.assertEqual(state.probability(1, 1), (1, 0))
        self.assertEqual(state.probability(1, 0), (0, 0))

    def test_random_circuits(self):
        rng = random.Random(1010)
        for _ in range(40):
            state, vector = State(3), [1] + [0] * 7
            for step in range(40):
                name = rng.choice(["H", "X", "Y", "Z", "S", "T", "CX", "H", "T"])
                qubits = rng.sample(range(3), 2 if name == "CX" else 1)
                state.gate(name, qubits)
                vector = apply(vector, name, qubits)
                if step % 13 != 12:
                    continue
                q = rng.randrange(3)
                chance = sum(abs(x)**2 for i, x in enumerate(vector) if i >> q & 1)
                self.assertAlmostEqual(float(as_fraction(state.probability(q, 1))), chance, 10)
                value = int(chance > 0.5)
                scale = math.sqrt(chance if value else 1 - chance)
                vector = [x / scale if i >> q & 1 == value else 0 for i, x in enumerate(vector)]
                state.collapse(q, value)

    def test_bad_requests(self):
        for qubits in (0, 13, -1, "2", None, True, 1.0):
            with self.subTest(qubits=qubits), self.assertRaises(ValueError):
                State(qubits)
        for name, qubits in (("H", [2]), ("H", [-1]), ("H", 0), ("H", []), ("H", [True]),
                             ("CX", [0, 0]), ("CX", [0]), ("RZ", [0]), (None, [0]), ("H", [[]])):
            with self.subTest(name=name, qubits=qubits), self.assertRaises(ValueError):
                State(2).gate(name, qubits)
