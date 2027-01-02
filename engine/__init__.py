"""Runs the possible futures of a machine and bounds how often it fails."""

import sys

# Python refuses to write a number of more than 4,300 digits. The exact chance of a
# long history can have more, so the limit is taken away. It protects against long numbers from
# strangers, and a guest (the program in the machine) can only send numbers of 32 bits.
sys.set_int_max_str_digits(0)
