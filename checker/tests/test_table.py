"""Recorded data: a table of outcomes, of which exactly one happens."""
import json
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path

from checker.replay import read_models
from checker.tests.test_ledger import row
from checker.tests.test_replay import Checked

SHOTS = "0110\n0000\n0110\n1000\n0110\n0000\n"  # 3, 2 and 1 of 6, as the table "shots" says


def rows():
    return [row("root:0", "1/2"), row("root:1", "1/3"), row("root:2", "1/6", "failed")]


class Repeated(Checked):
    def test_each_recorded_shot_is_repeated(self):
        code, report, _ = self.check(rows(), "--table")
        self.assertEqual((code, report["F"], report["P"], report["U"]), (0, "1/6", "5/6", "0"))

    def test_shots_that_were_not_run_are_unknown(self):
        code, report, _ = self.check(rows()[1:], "--table")
        self.assertEqual((code, report["failure_rate_between"]), (0, ["1/6", "2/3"]))

    def test_chances_of_two_shots_swapped(self):
        swapped = rows()
        swapped[1]["p"], swapped[2]["p"] = "1/6", "1/3"
        self.problem("should be 0.333", swapped, "--table")

    def test_a_chance_that_is_a_little_wrong(self):
        self.problem("p is", [row("root:1", f"{10**12}/{3 * 10**12 + 1}")], "--table")

    def test_verdict_changed(self):
        changed = rows()
        changed[2]["state"] = "passed"
        self.problem("the ledger says passed, the repeated run failed", changed, "--table")

    def test_answers_that_are_no_outcome(self):
        for bad in ("3", "none", "0,1", "01", "-1", "x", "²"):
            with self.subTest(answer=bad):
                self.problem("not the number of an outcome", [row(f"root:{bad}", "1/6")], "--table")


class Counted(Checked):
    """--records counts the shots again, so a wrong table is found too."""

    def compare(self, shots, table="shots"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "shots.txt")
            path.write_text(shots)
            return self.check(rows(), "--table", options=["--records", f"{table}={path}"])

    def test_the_records_give_the_table(self):
        self.assertEqual(self.compare(SHOTS)[0], 0)

    def test_planted_faults(self):
        for why, shots in {
                "outcome 0 has the chance 1/2, the records give 2/6": "a\nb\na\nc\nb\nb\n",
                "has 3 outcomes, the records 2": "a\na\na\nb\nb\nb\n",
                "outcome 0 has the chance 1/2, the records give 3/7": SHOTS + "1000\n",
                "has 3 outcomes, the records 4": SHOTS + "1111\n"}.items():
            with self.subTest(why=why):
                code, report, problems = self.compare(shots)
                self.assertEqual((code, report), (1, {}))
                self.assertIn(why, problems)

    def test_a_name_that_is_no_table(self):
        self.assertIn("no table 'three'", self.compare(SHOTS, "three")[2])


class Read(unittest.TestCase):
    def test_a_table_that_is_not_whole_is_refused(self):
        for chances in ([], ["1/2"], ["1/2", "1/2", "1/1000000"], ["1", "0"], ["3/2", "-1/2"],
                        [0.5, 0.5], "1", None):
            with self.subTest(chances=chances), self.assertRaises(ValueError):
                read_models(json.dumps({"t": {"one_of": chances}}))

    def test_other_fields_and_repeated_names_are_refused(self):
        for text in ('{"t": {"one_of": ["1"], "extra": 1}}', '{"t": {}}', '{"t": 1}', '[]',
                     '{"t": ["1/2"], "t": ["1/3"]}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                read_models(text)

    def test_both_kinds_in_one_file(self):
        self.assertEqual(read_models('{"e": ["1/2"], "t": {"one_of": ["1/4", "3/4"]}}'),
                         {"e": [F(1, 2)], "t": (F(1, 4), F(3, 4))})
