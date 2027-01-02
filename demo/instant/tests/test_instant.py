"""The small parts of demo/instant: the engine's tables, when a process counts as ended,
the words of plain.py, and what two looks at a machine have in common.
Run: python3 -m unittest discover -s demo/instant/tests"""

import sys
import unittest
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import look  # noqa: E402
import models  # noqa: E402
import mission  # noqa: E402
import plain  # noqa: E402


class Models(unittest.TestCase):
    def test_every_table_adds_to_one_and_the_machine_goes_on_first(self):
        for name, table in models.models(7, 30).items():
            shares = [Fraction(share) for share in table["one_of"]]
            self.assertEqual(sum(shares), 1, name)
            self.assertEqual(max(shares), shares[0], name)


class Ended(unittest.TestCase):
    """What Linux says of a process in /proc/PID/status."""

    def said(self, state, *more):
        return "\n".join(["Name:\tnginx", f"State:\t{state}", *more, "Threads:\t1"]) + "\n"

    def test_one_that_has_given_its_memory_back_has_ended(self):
        """Found on a real machine: it came between the report of a crash and the end."""
        self.assertTrue(mission.over(self.said("R (running)")))

    def test_a_process_whose_crash_is_being_reported_has_ended(self):
        for state in ("S (sleeping)", "R (running)", "D (disk sleep)"):
            self.assertTrue(mission.over(self.said(state, "VmSize:\t9000 kB", "CoreDumping:\t1")), state)

    def test_one_that_nobody_collected_has_ended(self):
        self.assertTrue(mission.over(self.said("Z (zombie)")))
        self.assertTrue(mission.over(self.said("X (dead)", "CoreDumping:\t0")))

    def test_one_that_runs_or_waits_has_not_ended(self):
        for state in ("S (sleeping)", "R (running)", "t (tracing stop)"):
            self.assertFalse(mission.over(self.said(state, "VmSize:\t9000 kB", "CoreDumping:\t0")), state)


class Plain(unittest.TestCase):
    def test_futures_can_be_repeated(self):
        self.assertEqual(plain.futures(["30x3", "4,5"]), ["30", "30", "30", "4,5"])


class Look(unittest.TestCase):
    def test_a_difference_is_named(self):
        state = {"nginx": [1], "files": {"a": "1"}}
        self.assertEqual(look.differences(state, dict(state)), [])
        self.assertEqual(look.differences(state, {**state, "files": {}}), ["files"])
        self.assertNotEqual(look.whole(state), look.whole({**state, "files": {}}))


if __name__ == "__main__":
    unittest.main()
