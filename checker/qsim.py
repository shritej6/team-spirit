"""A small exact simulator of quantum gates: H X Y Z S T CX.

The checker uses it to calculate the chance of each measurement again. The engine has
a simulator of its own, and no code is shared.

Every amplitude is a + b*w + c*w^2 + d*w^3 with whole numbers and w = e^(i*pi/4).
H should also divide by sqrt(2). We leave that out: it is the same for the whole
state, and a probability here is always one part of the state over all of it.
So nothing is rounded.
"""
from fractions import Fraction
from math import gcd, isqrt

SQRT2 = Fraction(isqrt(2 * 10**120), 10**60)
PHASES = {"Z": 4, "S": 2, "T": 1}  # powers of w given to |1>
MAX_QUBITS = 12
ZERO = (0, 0, 0, 0)


def _turn(x, power):
    """Multiplies an amplitude by w^power. Since w^4 is -1, the last part comes back first, with a minus."""
    for _ in range(power):
        x = (-x[3], x[0], x[1], x[2])
    return x


def _norm(amplitudes):
    """Sum of |x|^2 as (u, v), which means u + v*sqrt(2)."""
    u = v = 0
    for a, b, c, d in amplitudes:
        u += a * a + b * b + c * c + d * d
        v += a * b + b * c + c * d - d * a
    return u, v


class State:
    """The state of some qubits. Bit q of an index in `amp` is the value of qubit q."""

    def __init__(self, qubits):
        if type(qubits) is not int or not 1 <= qubits <= MAX_QUBITS:
            raise ValueError("bad number of qubits")
        self.qubits = qubits
        self.amp = [(1, 0, 0, 0)] + [ZERO] * (2**qubits - 1)

    def check(self, qubits, count):
        """Refuses qubits that do not exist, that come twice, or that are not `count` in number."""
        if (not isinstance(qubits, list) or len(qubits) != count or len(set(map(str, qubits))) != count
                or any(type(q) is not int or not 0 <= q < self.qubits for q in qubits)):
            raise ValueError("bad qubit")

    def gate(self, name, qubits):
        """Applies one gate. For CX the control comes first. Raises ValueError for a bad request."""
        if name not in ("H", "X", "Y", "Z", "S", "T", "CX"):
            raise ValueError("unknown gate")
        self.check(qubits, 2 if name == "CX" else 1)
        bit, control, amp = 1 << qubits[-1], 1 << qubits[0], self.amp
        for i in range(len(amp)):
            if i & bit:
                continue  # the pair of i and i | bit is done once, at i
            j, zero, one = i | bit, amp[i], amp[i | bit]
            if name == "H":
                amp[i] = tuple(x + y for x, y in zip(zero, one))
                amp[j] = tuple(x - y for x, y in zip(zero, one))
            elif name == "X" or (name == "CX" and i & control):
                amp[i], amp[j] = one, zero
            elif name == "Y":
                amp[i], amp[j] = _turn(one, 6), _turn(zero, 2)
            elif name in PHASES:
                amp[j] = _turn(one, PHASES[name])
        self._shrink()

    def _shrink(self):
        """Keep the whole numbers small. A common factor does not change the state."""
        common = gcd(*(part for x in self.amp for part in x))
        if common > 1:
            self.amp = [tuple(part // common for part in x) for x in self.amp]

    def probability(self, qubit, value):
        """The exact chance of `value`, as (r, s), which means r + s*sqrt(2)."""
        self.check([qubit], 1)
        u, v = _norm(x for i, x in enumerate(self.amp) if (i >> qubit) & 1 == value)
        n, m = _norm(self.amp)
        # (u + v*sqrt 2) / (n + m*sqrt 2), with top and bottom multiplied by n - m*sqrt 2.
        bottom = n * n - 2 * m * m
        return Fraction(u * n - 2 * v * m, bottom), Fraction(v * n - u * m, bottom)

    def collapse(self, qubit, value):
        """Keeps only the part of the state in which `qubit` has `value`, as after a measurement."""
        self.amp = [x if (i >> qubit) & 1 == value else ZERO for i, x in enumerate(self.amp)]
        self._shrink()


def as_fraction(pair):
    """The value of r + s*sqrt(2), with sqrt(2) right to 60 decimal places."""
    return pair[0] + pair[1] * SQRT2
