"""The classical program that reads one outcome of a circuit and judges it.

It runs in each Virtax machine. An outcome is the classical bits, c[0] first.
"""

from __future__ import annotations


def _same(bits: str) -> tuple[bool, str]:
    """Right when all bits are the same."""
    agree = len(set(bits)) == 1
    return agree, f"read {bits}: {'all the same' if agree else 'not the same'}"


def _majority(bits: str) -> tuple[bool, str]:
    """Right when two of the three copies still hold the 1. The alarms are only told, not used."""
    copies, alarms = bits[:3], bits[3:]
    value = "1" if copies.count("1") >= 2 else "0"
    return value == "1", f"read {copies}, alarms {alarms}: decoded {value}, stored 1"


# For each circuit: how many bits it has, and who judges them.
DECODERS = {"bell": (2, _same), "ghz": (3, _same), "repetition": (5, _majority)}


def judge(circuit: str, bits: str) -> tuple[bool, str]:
    """Whether the outcome is right, and why in words. Raises ValueError for other bits than the circuit has."""
    width, decoder = DECODERS[circuit]
    if len(bits) != width or set(bits) - {"0", "1"}:
        raise ValueError(f"not an outcome of {circuit}: {bits!r}")
    return decoder(bits)
