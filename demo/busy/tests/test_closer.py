"""The second model: made-up measurements that follow a known model must give it back, and
the break-even must be where the faster way changes.
Run: python3 -m unittest discover -s demo/busy/tests"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import closer  # noqa: E402

PLAIN, COPIES = [0.3, 0.4, 0.0002], [4.0, 0.35, 0.0003, 0.005]
PREPARED = {"open-20": 0.07, "open-400": 0.96, "open-1600": 3.7, "past-1000": 1.3, "past-4000": 4.9}
TRUE = {"plain": PLAIN, "copies": COPIES}


def first():
    """A measurement that follows TRUE to the letter."""
    compared = {}
    for state in PREPARED:
        for count in (6, 53):
            plain, copies, ready = closer.terms(how := f"{state} now {count}", PREPARED)
            took = {"plain": sum(a * b for a, b in zip(PLAIN, plain)),
                    "copies": ready + sum(a * b for a, b in zip(COPIES, copies))}
            compared[how] = {way: {"seconds": {"median": seconds}} for way, seconds in took.items()}
    return {"preparation_seconds": PREPARED, "compared": {**compared, "open-400 cut 6": {}}}


class Closer(unittest.TestCase):
    def test_the_model_is_found_again_and_planted_faults_are_no_part_of_it(self):
        for way, numbers in closer.learn(first()).items():
            for found, true in zip(numbers, TRUE[way], strict=True):
                self.assertAlmostEqual(found, true, 6)

    def test_break_even_is_where_the_faster_way_changes(self):
        count = closer.even_futures(TRUE, PREPARED, "open-400")
        times = [closer.says(TRUE, f"open-400 now {n}", PREPARED)["times"] for n in (count - 2, count + 2)]
        self.assertLessEqual(times[0], 1)
        self.assertGreater(times[1], 1)
        even = closer.even_preparation(TRUE, PREPARED, "past", 53)
        for number, wins in ((even["customers"] * 0.9, False), (even["customers"] * 1.1, True)):
            state = f"past-{int(number)}"
            start, each = closer.slope(PREPARED, "past")
            self.assertIs(closer.says(TRUE, f"{state} now 53", {state: start + each * number})["times"] > 1, wins)

    def test_no_break_even_is_none(self):
        self.assertIsNone(closer.even_futures(TRUE, PREPARED, "open-20"))
        self.assertIsNone(closer.even_preparation(TRUE, PREPARED, "open", 2))

    def test_every_next_point_is_new(self):
        measured = json.loads((Path(__file__).resolve().parents[3] / "results" / "busy.json").read_text())
        self.assertFalse(set(closer.NEXT) & measured["compared"].keys())
        self.assertEqual(closer.expected(measured).keys(), set(closer.NEXT))


if __name__ == "__main__":
    unittest.main()
