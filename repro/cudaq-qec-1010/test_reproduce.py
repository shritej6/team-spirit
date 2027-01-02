"""Tests reproduce.py with NVIDIA's real library: the bug is there, the control has none, and
the script says "broken" when the experiment itself is wrong.

Run: python -m unittest discover -s repro/cudaq-qec-1010
"""
import random
import unittest

import reproduce as r


class Issue1010(unittest.TestCase):
    def test_second_shot_is_wrong_after_clear(self):
        self.assertEqual(r.two_shots(r.BUG), (1, 1))

    def test_control_is_right(self):
        self.assertEqual(r.two_shots(r.CONTROL), (1, 0))

    def test_nothing_differs_when_both_sides_reset(self):
        self.assertEqual(r.random_shots(r.CONTROL, 0.02, 500, 1)["answers_differ"], 0)

    def test_random_shots_show_the_bug(self):
        self.assertGreater(r.random_shots(r.BUG, 0.02, 500, 1)["answers_differ"], 0)

    def test_verdict_trips_on_planted_faults(self):
        good = (1, 0)
        self.assertEqual(r.verdict((1, 1), good), 0)
        self.assertEqual(r.verdict(good, good), 1)      # bug fixed: no claim
        self.assertEqual(r.verdict((1, 1), (1, 1)), 2)  # control broken
        self.assertEqual(r.verdict((0, 1), good), 2)    # first shot broken

    def test_no_noise_gives_an_empty_shot(self):
        self.assertEqual(r.sample_shot(random.Random(1), 0), (r.CLEAN, 0))


if __name__ == "__main__":
    unittest.main()
