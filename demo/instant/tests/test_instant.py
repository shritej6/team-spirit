"""python3 -m unittest discover -s demo/instant/tests"""

import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import look  # noqa: E402
import models  # noqa: E402
import plain  # noqa: E402


class Models(unittest.TestCase):
    def test_every_table_adds_to_one_and_the_machine_goes_on_first(self):
        for name, table in models.models(7, 30).items():
            shares = [Fraction(share) for share in table["one_of"]]
            self.assertEqual(sum(shares), 1, name)
            self.assertEqual(max(shares), shares[0], name)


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
