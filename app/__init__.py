"""Mission Control, the page of this project: start a run, watch its futures, see why one failed.

A future is one copy of the machine with the random answers that it got. The engine calls it a world."""

import sys

# Python refuses to change a whole number of more than 4,300 digits into text, or back. The
# exact chance of a long history can have more, so the limit is off, as in the engine.
sys.set_int_max_str_digits(0)
