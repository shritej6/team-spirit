"""Tests the error models: every possible answer to a `draw`, the likeliest first.

A `Model` has independent errors, and an answer is the set of those that happened. A
`Table` has outcomes of which exactly one happens. The engine starts copies in this
order, so a wrong order or chance would make the range F to F + U wrong or wide.
"""

import unittest
from fractions import Fraction
from itertools import combinations

from engine.draws import Model, Table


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

    def test_chances_that_differ_by_less_than_a_float_can_say_are_in_order(self) -> None:
        """A float has about 16 digits. The five error chances differ only after 23 decimals."""
        for base in range(2, 40):
            tiny = Fraction(1, 10 ** 25)
            model = Model(tuple(Fraction(1, base + 1) + step * tiny for step in (0, 14, 13, 15, 1)))
            chances = [model.chance(pattern.errors) for pattern in model.patterns()]
            self.assertEqual(chances, sorted(chances, reverse=True), base)

    def test_the_share_covered_grows_as_worked_out_by_hand(self) -> None:
        """Of 200 errors of 1/1000: none has 0.999^200. All single ones add 200 times
        0.001 x 0.999^199, and the model lists them next."""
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


class Tables(unittest.TestCase):
    def test_each_outcome_comes_once_likeliest_first(self) -> None:
        table = Table(tuple(map(Fraction, ("1/8", "1/2", "1/8", "1/4"))))
        self.assertEqual([record.text for record in table.patterns()], ["1", "3", "0", "2"])
        self.assertEqual(sum(record.chance for record in table.patterns()), 1)

    def test_a_table_that_is_not_whole_is_refused(self) -> None:
        for chances in ((), ("1/2",), ("1/2", "1/2", "1/1000000"), ("1", "0"), ("3/2", "-1/2")):
            with self.assertRaises(ValueError):
                Table(tuple(map(Fraction, chances)))
