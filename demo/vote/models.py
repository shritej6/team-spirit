"""Prints the error model of the vote program, or its exact failure rate. The chance
that a stored copy flips, 1/1000, is assumed.

usage: models.py model|exact
"""

import json
import sys
from fractions import Fraction

BITS, FLIP = 60, Fraction(1, 1000)

if sys.argv[1:] == ["model"]:
    print(json.dumps({"vote": [str(FLIP)] * (3 * BITS)}))
elif sys.argv[1:] == ["exact"]:
    # One bit is wrong when exactly two of its three copies flipped, or all three.
    wrong = 3 * FLIP**2 * (1 - FLIP) + FLIP**3
    print(1 - (1 - wrong) ** BITS)
else:
    sys.exit(__doc__)
