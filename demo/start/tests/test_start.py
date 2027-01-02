"""Tests of summary.py with made-up measurements.
Run: python3 -m unittest discover -s demo/start/tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from summary import crossing, summarize  # noqa: E402


class Crossing(unittest.TestCase):
    def test_between_two_starts(self):
        self.assertEqual(crossing([(0, 10, 0), (1, 10, 20)]), 0.5)

    def test_never_and_always(self):
        self.assertIsNone(crossing([(0, 10, 0), (1, 10, 5)]))
        self.assertIsNone(crossing([(0, 1, 5), (1, 1, 9)]))


class Summary(unittest.TestCase):
    def line(self, wanted, start, copies, restarts, rounds=1):
        cost = lambda seconds: {"seconds": seconds, "processor_seconds": seconds * 2}  # noqa: E731
        return {"wanted": str(wanted), "rounds": rounds, "futures": 9, "start_seconds": start, "copies": cost(copies), "restarts": cost(restarts)}

    def test_the_middle_run_counts_and_not_the_best(self):
        found = summarize([self.line(0, 0, copies, 1) for copies in (5, 30, 6)] + [self.line(9, 1, 6, 11)] * 3)
        self.assertEqual(found["levels"][0]["copies"]["seconds"], 6)
        self.assertEqual(found["levels"][0]["fastest_and_slowest"]["copies"], [5, 30])
        self.assertEqual(found["copies_win_from_a_start_of"]["seconds"], 0.5)

    def test_servers_of_different_speed_are_one_level(self):
        found = summarize([self.line(0.1, 0.1, 5, 1, rounds) for rounds in (200, 300, 310)])
        self.assertEqual([one["runs"] for one in found["levels"]], [3])


if __name__ == "__main__":
    unittest.main()
