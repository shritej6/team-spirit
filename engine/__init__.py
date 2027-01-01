"""Runs the possible futures of a machine and bounds how often it fails."""

import sys

# The exact chance of a long history has more digits than Python writes unless
# it is told to. No guest can send a long number: its device takes 32 bits.
sys.set_int_max_str_digits(0)
