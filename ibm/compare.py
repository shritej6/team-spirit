"""Ideal, simulated, recorded and replayed failure rates, side by side.

usage: python3 -m ibm.compare DATA... [--replayed SUMMARY...]

DATA are data sets, SUMMARY are the files that scripts/test-ibm.sh printed. A
value that we do not have is null. The interval is the exact one of Clopper and
Pearson, 95%. It takes the shots as independent, all with the same chance, and
so leaves out a processor that drifts during the run.

Exit code 0: every replay has exactly the rate of its records. 1: one has not.
2: a data set or a file was refused.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from pathlib import Path

from . import record
from .circuits import CIRCUITS
from .decode import judge
from .reference import ideal

WARNING = ("Each circuit is read in one basis only. Bits that agree show a correlation, "
           "which two coins that somebody laid down the same way have too. It is no proof of entanglement.")
REPLAY = ("A replay runs the same records through copies of a classical machine. It adds no "
          "new measurement, so its interval is that of the records.")


def at_most(count: int, shots: int, chance: float) -> float:
    """The chance of `count` failures or fewer. It adds logarithms, because the factors are too large."""
    if chance <= 0 or chance >= 1:
        return 1.0 if chance <= 0 or count >= shots else 0.0
    return math.fsum(math.exp(
        math.lgamma(shots + 1) - math.lgamma(k + 1) - math.lgamma(shots - k + 1)
        + k * math.log(chance) + (shots - k) * math.log1p(-chance)) for k in range(count + 1))


def interval(count: int, shots: int, sure: float = 0.95) -> tuple[float, float]:
    """The interval of Clopper and Pearson: every chance that the count does not rule out."""
    tail = (1 - sure) / 2

    def solve(below) -> float:  # where `below` turns from true to false
        low, high = 0.0, 1.0
        for _ in range(60):  # each step halves the range, so 60 are as exact as a float
            middle = (low + high) / 2
            low, high = (middle, high) if below(middle) else (low, middle)
        return (low + high) / 2

    low = 0.0 if count == 0 else solve(lambda p: 1 - at_most(count - 1, shots, p) < tail)
    high = 1.0 if count == shots else solve(lambda p: at_most(count, shots, p) > tail)
    return low, high


def rate(failed: int, shots: int) -> dict:
    """A failure rate as an exact fraction, as a number, and with its interval."""
    return {"failed_shots": failed, "shots": shots, "failure_rate": str(Fraction(failed, shots)),
            "about": round(failed / shots, 5), "interval_95": [round(x, 5) for x in interval(failed, shots)]}


def measured(name: str, outcomes: list[dict], perfect: dict[int, Fraction]) -> dict:
    """The rate of one circuit in one data set, and its distance from the ideal.

    The distance is half the sum of all differences between the shares: 0 is equal, and 1
    has nothing in common."""
    shots = sum(o["count"] for o in outcomes)
    shares = {int(o["outcome"][::-1], 2): Fraction(o["count"], shots) for o in outcomes}
    found = rate(sum(o["count"] for o in outcomes if not judge(name, o["outcome"])[0]), shots)
    found["different_outcomes"] = len(outcomes)
    found["distance_from_ideal"] = str(sum(
        abs(shares.get(n, Fraction(0)) - perfect.get(n, Fraction(0))) for n in {*shares, *perfect}) / 2)
    if name == "repetition":
        found["one_copy_alone"] = [rate(sum(o["count"] for o in outcomes if o["outcome"][place] == "0"), shots)
                                   for place in range(3)]
    return found


def compare(folders: list[Path], summaries: list[dict]) -> dict:
    """The whole comparison, by circuit. Raises DataError when two data sets have the same source."""
    sets: dict[str, dict] = {}
    for folder in folders:
        original, normal = record.load(folder)
        if original["source"] in sets:
            raise record.DataError(f"two data sets are {original['source']}")
        sets[original["source"]] = normal
    rows = []
    for number, circuit in enumerate(CIRCUITS):
        perfect = ideal(circuit.qasm)
        values = {source: measured(circuit.name, next(
            c["outcomes"] for c in normal["circuits"] if c["name"] == circuit.name), perfect)
            for source, normal in sets.items()}
        failed = sum(p for n, p in perfect.items()
                     if not judge(circuit.name, f"{n:0{circuit.bits}b}"[::-1])[0])
        replayed = [{"source": s["source"], "original_sha256": s["original_sha256"],
                     "failure_rate": c["failed"], "unknown": c["unknown"], "equal_to_the_records":
                     c["unknown"] == "0" and s["source"] in sets and c["failed"] == values[s["source"]]["failure_rate"]
                     and s["original_sha256"] == sets[s["source"]]["original"]["sha256"]}
                    for s in summaries for c in s["circuits"] if c["circuit"] == circuit.name]
        rows.append({"circuit": circuit.name, "ideal": {"failure_rate": str(failed)},
                     "simulated": values.get(record.SIMULATED), "recorded": values.get(record.PHYSICAL),
                     "replayed": replayed or None})
    return {"interval": "Clopper and Pearson, 95%", "warning": WARNING, "replay": REPLAY,
            "backends": {source: normal["backend"] for source, normal in sets.items()}, "circuits": rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("data", nargs="+", type=Path)
    parser.add_argument("--replayed", nargs="*", default=[], type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.data, [json.loads(path.read_text()) for path in args.replayed])
    except (record.DataError, OSError, ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return int(not all(r["equal_to_the_records"] for row in result["circuits"] for r in row["replayed"] or []))


if __name__ == "__main__":
    sys.exit(main())
