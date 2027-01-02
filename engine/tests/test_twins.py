"""Each machine of a group that starts is known by its own name."""

import threading
import time
import unittest

from engine.tests.alone import HALF, Alone


def taking_turns(frame, event, _):
    """Another thread goes on at every line of the engine, as it may on a busy computer."""
    if "/engine/conductor.py" not in frame.f_code.co_filename:
        return None
    if event == "line":
        time.sleep(0.0005)
    return taking_turns


class Twins(Alone):
    def test_no_two_machines_of_a_group_are_taken_for_one(self) -> None:
        self.addCleanup(threading.settrace, threading.gettrace())
        threading.settrace(taking_turns)  # for the threads that start the machines
        group = tuple(f"m{number}" for number in range(8))
        one = self.conductor(*group)
        one.answer("m0", 0, HALF)
        self.assertEqual(len(set(self.start(one, "root:1"))), 8)


if __name__ == "__main__":
    unittest.main()
