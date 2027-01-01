"""A second reading of the same data, written apart from decode.py and record.py.

usage: python3 -m ibm.reference ORIGINAL CIRCUIT            prints the failure rate
       python3 -m ibm.reference ORIGINAL CIRCUIT RECORDS    also compares each world

It shares no code with the program in the machines. It starts from IBM's own
text in original.json, treats each outcome as a number (bit n of the number is
classical bit n), and looks for the mistake, not for the right answer.
RECORDS is an export of the engine, one world on each line.

`ideal` calculates what a perfect quantum computer would give. Amplitudes of H,
X and CX are whole numbers over a power of the square root of 2, so it is exact.
"""

from __future__ import annotations

import json
import re
import sys
from fractions import Fraction


def ideal(qasm: str) -> dict[int, Fraction]:
    """The chance of each number that the circuit can give."""
    amplitudes, halvings = {0: 1}, 0
    for gate, targets in re.findall(r"^(\w+) ([^;]*);$", qasm, re.M):
        if gate in ("OPENQASM", "include", "qreg", "creg", "barrier", "measure"):
            continue
        places = [int(n) for n in re.findall(r"q\[(\d+)\]", targets)]
        moved: dict[int, int] = {}
        for number, amplitude in amplitudes.items():
            bit = 1 << places[-1]
            if gate == "h":
                sign = -1 if number & bit else 1
                parts = [(number & ~bit, amplitude), (number | bit, sign * amplitude)]
            elif gate == "x" or (gate == "cx" and number >> places[0] & 1):
                parts = [(number ^ bit, amplitude)]
            elif gate == "cx":
                parts = [(number, amplitude)]
            else:
                raise ValueError(f"gate {gate} is not known here")
            for to, share in parts:
                moved[to] = moved.get(to, 0) + share
        amplitudes, halvings = moved, halvings + (gate == "h")
    return {n: Fraction(a * a, 2**halvings) for n, a in amplitudes.items() if a}


def wrong(circuit: str, number: int) -> bool:
    if circuit == "repetition":
        lost = 0b111 & ~number  # copies that no longer hold the 1
        return lost & (lost - 1) != 0  # two or more
    return number not in {"bell": (0, 0b11), "ghz": (0, 0b111)}[circuit]


def read(path: str, circuit: str) -> list[int]:
    """Each shot as a number, in order."""
    with open(path, encoding="utf-8") as file:
        [found] = [c for c in json.load(file)["circuits"] if c["name"] == circuit]
    return [int(text, 2) for text in found["shots_in_order"].split()]


def failure_rate(circuit: str, shots: list[int]) -> Fraction:
    return Fraction(sum(wrong(circuit, number) for number in shots), len(shots))


def world_problems(circuit: str, shots: list[int], records: list[dict]) -> list[str]:
    """Each different outcome must be one world with our verdict and share."""
    different = list(dict.fromkeys(shots))
    worlds = {r["answer"]: r for r in records if r["answer"] is not None}
    found = [] if len(worlds) == len(different) == len(records) - 1 else [
        f"{len(records) - 1} worlds for {len(different)} different outcomes"]
    for place, number in enumerate(different):
        world = worlds.get(str(place))
        state = "failed" if wrong(circuit, number) else "passed"
        share = Fraction(shots.count(number), len(shots))
        if not world or world["state"] != state or Fraction(world["p"]) != share:
            found.append(f"outcome {place} should be {state} with {share}: {world}")
    return found


def main(arguments: list[str]) -> int:
    if len(arguments) not in (2, 3):
        print(__doc__, file=sys.stderr)
        return 2
    shots = read(arguments[0], arguments[1])
    if len(arguments) == 3:
        with open(arguments[2], encoding="utf-8") as file:
            found = world_problems(arguments[1], shots, [json.loads(line) for line in file])
        if found:
            print("\n".join(f"PROBLEM: {problem}" for problem in found), file=sys.stderr)
            return 1
    print(failure_rate(arguments[1], shots))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
