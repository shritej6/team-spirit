"""usage: python3 -m chip.prepare RECORDING FOLDER

Writes what chip.world, the engine and the checker need. Prints the failure rate
that follows from Google's published answers, as an exact fraction.
"""

import sys
from fractions import Fraction
from pathlib import Path

from . import dataset

if __name__ == "__main__":
    recording = Path(sys.argv[1])
    dataset.prepare(recording, Path(sys.argv[2]), "shots")
    flips = [shot.flipped for shot in dataset.shots(recording)]
    theirs = dataset.published(recording)
    if len(theirs) != len(flips):
        sys.exit("not one published answer for each shot")
    print(Fraction(sum(a != b for a, b in zip(flips, theirs)), len(flips)))
