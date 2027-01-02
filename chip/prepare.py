"""usage: python3 -m chip.prepare RECORDING FOLDER

Writes what chip.world, the engine and the checker need. Prints the failure rate
that follows from Google's published answers, as an exact fraction.
"""

import sys
from fractions import Fraction
from pathlib import Path

from . import dataset


def main(args: list[str]) -> int:
    """Writes the files and prints the rate. Returns 2 for a wrong call, and 1 when the recording cannot be read."""
    if len(args) != 2:
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 2
    recording = Path(args[0])
    try:
        dataset.prepare(recording, Path(args[1]), "shots")
        flips = [shot.flipped for shot in dataset.shots(recording)]
        theirs = dataset.published(recording)
    except OSError as error:
        print(f"cannot prepare {recording}: {error}", file=sys.stderr)
        return 1
    if not flips or len(theirs) != len(flips):
        print("not one published answer for each shot", file=sys.stderr)
        return 1
    print(Fraction(sum(a != b for a, b in zip(flips, theirs)), len(flips)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
