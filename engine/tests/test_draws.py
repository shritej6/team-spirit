import unittest
from fractions import Fraction
from itertools import combinations

from engine.draws import Model


class Patterns(unittest.TestCase):
    MODEL = Model(tuple(map(Fraction, ("1/10", "1/5", "1/100", "1/5", "49/100"))))

    def test_every_pattern_comes_once_with_its_exact_chance(self) -> None:
        patterns = list(self.MODEL.patterns())
        every = {errors for count in range(6) for errors in combinations(range(5), count)}
        self.assertEqual({pattern.errors for pattern in patterns}, every)
        self.assertEqual(len(patterns), len(every))
        self.assertEqual(sum(pattern.chance for pattern in patterns), 1)
        for pattern in patterns:
            self.assertEqual(pattern.chance, self.MODEL.chance(pattern.errors))

    def test_no_pattern_is_likelier_than_one_before_it(self) -> None:
        chances = [pattern.chance for pattern in self.MODEL.patterns()]
        self.assertEqual(chances, sorted(chances, reverse=True))

    def test_the_share_covered_grows_as_worked_out_by_hand(self) -> None:
        model = Model((Fraction(1, 1000),) * 200)
        covered = Fraction(0)
        for number, pattern in enumerate(model.patterns(), 1):
            covered += pattern.chance
            if number == 1:
                self.assertAlmostEqual(float(covered), 0.8186488, 6)
            if number == 201:
                self.assertAlmostEqual(float(covered), 0.9825425, 6)
                break

    def test_no_errors_and_certain_errors(self) -> None:
        self.assertEqual([pattern.text for pattern in Model(()).patterns()], ["none"])
        for chance in (0, Fraction(1, 2), 1):
            with self.assertRaises(ValueError):
                Model((Fraction(chance),))
