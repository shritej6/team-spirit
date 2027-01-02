"""Prints the error models of the payment mission, or its exact failure rate, worked
out without the engine. The chances are assumed, not measured. usage: models.py model | exact HOW
"""

import json
import sys
from fractions import Fraction

LOST, KILLED = Fraction(1, 100), Fraction(1, 1000)
ORDERS, TRIES = 3, 3


def order_fails(how, left=TRIES, taken=0):
    """The chance that one order ends wrong, over every way its tries can go. `taken`
    is how often its money was taken so far."""
    if left == 0:
        return Fraction(taken > 1 or (taken > 0 and how != "now"))
    more = taken + 1 if how == "before" else 1
    # The request arrives, the service lives, and the answer arrives.
    answered = (1 - LOST) * (1 - KILLED) * (1 - LOST)
    return (LOST * order_fails(how, left - 1, taken) + answered * (more > 1)
            + (1 - LOST - answered) * order_fails(how, left - 1, more))


def exact(how):
    """The chance that at least one of the orders ends wrong."""
    return 1 - (1 - order_fails(how)) ** ORDERS


if __name__ == "__main__":
    if sys.argv[1:] == ["model"]:
        print(json.dumps({"request_lost": [str(LOST)], "killed": [str(KILLED)], "answer_lost": [str(LOST)]}))
    elif sys.argv[1:2] == ["exact"] and sys.argv[2] in ("before", "usual", "now"):
        print(exact(sys.argv[2]))
    else:
        sys.exit(__doc__)
