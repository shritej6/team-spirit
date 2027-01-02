"""Tests scripts/compare-order.py, which simulates other orders of work.

The engine starts the likeliest world first. The script asks whether another order
would make the range F to F + U narrow sooner. These tests check its clock by hand, and
that the published numbers in results/order.json come out again.
"""

import importlib.util
import json
import sys
import unittest
from fractions import Fraction
from itertools import accumulate

from engine.tests.test_explore import ROOT

# The name of the script has a hyphen, so `import` cannot load it. Its dataclasses need the
# module to be in sys.modules before its code runs.
spec = importlib.util.spec_from_file_location("compare_order", ROOT / "scripts/compare-order.py")
order = importlib.util.module_from_spec(spec)
sys.modules["compare_order"] = order
spec.loader.exec_module(order)
RESULTS = ROOT / "results"
NOW = order.ORDERS["chance (now)"]


class Order(unittest.TestCase):
    def test_a_schedule_worked_out_by_hand(self) -> None:
        """Each row: answer, chance, seconds, whether it fails. One world runs at a time."""
        rows = [("0", Fraction(1, 2), 4.0, False), ("1", Fraction(1, 3), 1.0, True),
                ("2", Fraction(1, 6), 1.0, False)]
        case = order.flat("by hand", rows, 1, "")
        self.assertEqual(order.simulate(case, NOW), [
            (4.0, Fraction(1, 2), False), (5.0, Fraction(1, 3), True), (6.0, Fraction(1, 6), False)])
        by_time = order.simulate(case, order.ORDERS["chance / true time"])
        self.assertEqual([chance for _, chance, _ in by_time],
                         [Fraction(1, 3), Fraction(1, 6), Fraction(1, 2)])

    def test_with_equal_times_no_order_is_ever_ahead_of_the_likeliest_first(self) -> None:
        for case in order.recorded(RESULTS):
            with self.subTest(case.name):
                best = list(accumulate(chance for _, chance, _ in order.simulate(case, NOW)))
                for seed in range(3):
                    other = list(accumulate(
                        chance for _, chance, _ in order.simulate(case, order.by_lot(seed))))
                    self.assertTrue(all(mine >= its for mine, its in zip(best, other, strict=True)))
                    self.assertEqual(best[-1], other[-1])

    def test_the_published_numbers_come_out_again(self) -> None:
        published = {one["case"]: one for one in json.loads((RESULTS / "order.json").read_text())}
        played = (RESULTS / "order-played.jsonl").read_bytes()
        for cases in (order.valkey, order.pay):
            for case in cases(RESULTS):
                with self.subTest(case.name):
                    self.assertEqual(json.loads(json.dumps(order.compare(case))), published[case.name])
        self.assertEqual((RESULTS / "order-played.jsonl").read_bytes(), played)  # nothing was run


if __name__ == "__main__":
    unittest.main()
