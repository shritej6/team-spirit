"""Prints one result of scripts/test-nvidia.sh as JSON. Exit code 1 if the program
with the bug never failed, or if its control did.

usage: summary.py CHANCE DIRECTORY PARALLEL REPEATED
CHANCE is that of each error. DIRECTORY has CALL.json (the engine's totals) and
CALL.seconds for both calls. PARALLEL is how many machines ran at once. REPEATED is
how many failed worlds the checker ran again without Virtax.
"""

import json
import sys
from fractions import Fraction
from pathlib import Path


def totals(folder: Path, call: str) -> dict[str, object]:
    """The range of the failure rate, the number of worlds and the seconds of one call."""
    found = json.loads((folder / f"{call}.json").read_text())
    return {
        "wrong_at_least": found["failure_rate_at_least"],
        "wrong_at_most": found["failure_rate_at_most"],
        "worlds": found["worlds"],
        "seconds": float((folder / f"{call}.seconds").read_text()),
    }


def random_shots_for(low: Fraction, high: Fraction) -> int:
    """Shots a random test needs for a 95% interval as narrow as this range.

    The usual formula, n = z^2 p (1 - p) / half^2, at the middle of the range.
    A calculation, not a measurement. Methods made for rare events need fewer.
    """
    middle, half = float(low + high) / 2, float(high - low) / 2
    return round(1.96**2 * middle * (1 - middle) / half**2)


def main(chance: str, folder: Path, parallel: int, repeated: int) -> None:
    bug, control = totals(folder, "clear_corrections"), totals(folder, "reset_decoder")
    exact = json.loads((folder / "clear_corrections.json").read_text())
    low = Fraction(exact["failed"])
    print(json.dumps({
        "issue": "https://github.com/NVIDIA/cudaq-qec/issues/1010",
        "chance_of_each_error": chance, "possible_errors": 136, "parallel": parallel,
        "clear_corrections": bug, "reset_decoder": control,
        "failed_worlds_repeated_without_virtax": repeated,
        "calculated_random_shots_for_the_same_width": random_shots_for(
            low, low + Fraction(exact["unknown"])),
    }, indent=2))
    if not low > 0 or control["wrong_at_least"] != 0:
        sys.exit("FAIL: the bug and its control do not differ as expected")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
