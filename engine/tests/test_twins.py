"""The machines of a group start at the same time, and none is taken for another.

The engine once kept the machine that was added last, and two threads could both take
the same one. This is rare, so the test slows the engine until it would happen.
"""

import threading
import time
import unittest

from engine.tests.alone import HALF, Alone


def taking_turns(frame, event, _):
    """A trace function of Python. It sleeps at each line of conductor.py, so that another
    thread goes on there, as can happen on a busy computer."""
    if "/engine/conductor.py" not in frame.f_code.co_filename:
        return None
    if event == "line":
        time.sleep(0.0005)
    return taking_turns


class Twins(Alone):
    def test_no_two_machines_of_a_group_are_taken_for_one(self) -> None:
        self.addCleanup(threading.settrace, threading.gettrace())
        threading.settrace(taking_turns)  # for threads that begin from now on
        group = tuple(f"m{number}" for number in range(8))
        one = self.conductor(*group)
        one.answer("m0", 0, HALF)
        self.assertEqual(len(set(self.start(one, "root:1"))), 8)


if __name__ == "__main__":
    unittest.main()
