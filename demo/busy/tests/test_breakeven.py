"""The rule for a win, and the first model: made-up measurements that follow a known model
must give that model back. Run: python3 -m unittest discover -s demo/busy/tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import breakeven  # noqa: E402

MODEL = {"a": 0.43, "b": 0.3, "c": 0.4, "d": 0.0005, "fixed": 3.0,
         "preparation_of_open": {"start": 0.1, "each": 0.005}}


def level(seconds):
    """A time that was the same in every run."""
    return {"median": seconds, "least": seconds, "most": seconds}


class Winner(unittest.TestCase):
    def test_a_win_needs_ten_percent_and_every_host(self):
        say = lambda plain, copies: breakeven.winner(dict(enumerate(plain)), dict(enumerate(copies)))  # noqa: E731
        self.assertEqual(say([10, 10, 10], [9, 9, 9]), "copies")
        self.assertEqual(say([9, 9, 9], [10, 10, 10]), "plain")
        self.assertEqual(say([10, 10, 10], [9.1, 9.1, 9.1]), "tie")
        self.assertEqual(say([10, 10, 10], [5, 5, 11]), "tie")
        self.assertEqual(say([10, 10, 10], [5, 5]), "not complete")


class Model(unittest.TestCase):
    def made_up(self):
        """Measurements that follow MODEL to the letter."""
        prepared = {f"open-{n}": 0.1 + 0.005 * n for n in (20, 100, 400, 1600)} | {"past-4000": 8.0}
        compared, rows = {}, []
        for state, ready in prepared.items():
            for count in (6, 53):
                how, staying = f"{state} now {count}", breakeven.customers_of(state)[0]
                plain = breakeven.plain_seconds(MODEL, count, ready)
                copies = breakeven.copies_seconds(MODEL, count, ready, staying)
                compared[how] = {"plain": {"seconds": level(plain)}, "copies": {"seconds": level(copies), "at_once": 4}}
                stages = {"prepare": 2.0 + ready, "save": 0.5, "end": 0.5, "futures": copies - 3.0 - ready}
                rows.append({"how": how, "way": "copies", "at_once": 4,
                             "stages": {name: {"seconds": level(took)} for name, took in stages.items()}})
        return compared, rows, prepared

    def test_it_is_found_again_and_says_the_other_points(self):
        compared, rows, prepared = self.made_up()
        model = breakeven.learn(compared, rows, prepared)
        for name in ("a", "b", "c", "d", "fixed"):
            self.assertAlmostEqual(model[name], MODEL[name], 6)
        checked = breakeven.check(model, compared, prepared)
        self.assertEqual(len(checked), 2 * (len(compared) - len(breakeven.LEARNT)))
        self.assertEqual({one["error"] for one in checked}, {0.0})

    def test_points_that_do_not_fit_are_shown(self):
        compared, rows, prepared = self.made_up()
        model = breakeven.learn(compared, rows, prepared)
        compared["past-4000 now 53"]["plain"]["seconds"] = level(1000)
        worst = min(breakeven.check(model, compared, prepared), key=lambda one: one["error"])
        self.assertEqual((worst["how"], worst["way"]), ("past-4000 now 53", "plain"))

    def test_at_the_break_even_both_take_the_same_time(self):
        for count in (6, 16, 53):
            ready = breakeven.even_preparation(MODEL, count, False)
            self.assertAlmostEqual(breakeven.plain_seconds(MODEL, count, ready),
                                   breakeven.copies_seconds(MODEL, count, ready, 20), 1)
            ready = breakeven.even_preparation(MODEL, count, True)
            self.assertAlmostEqual(breakeven.plain_seconds(MODEL, count, ready),
                                   breakeven.copies_seconds(MODEL, count, ready, (ready - 0.1) / 0.005), 1)
        count = breakeven.even_futures(MODEL, 2.1, 400)
        self.assertAlmostEqual(breakeven.plain_seconds(MODEL, count, 2.1),
                               breakeven.copies_seconds(MODEL, count, 2.1, 400), 0)

    def test_copies_that_always_win_win_from_nothing(self):
        self.assertEqual(breakeven.even_preparation({**MODEL, "a": 9.0}, 53, False), 0.0)

    def test_no_break_even_is_said_and_not_invented(self):
        self.assertIsNone(breakeven.even_preparation(MODEL, 3, False))
        self.assertIsNone(breakeven.even_futures({**MODEL, "c": 9.0}, 2.1, 400))


if __name__ == "__main__":
    unittest.main()
